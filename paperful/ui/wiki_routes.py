"""Workbench Wiki tab."""

from __future__ import annotations

from pathlib import Path

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse
from . import commands, jobs
from .context import UiContext
from .pages import ask_page_flags, command_by_id, last_job_result
from .prefs import prefs_from_request
from ..wiki.health import health_pack, latest_health
from ..wiki.pages import list_pages, lock_page, page_rel_ok, parse_frontmatter, wiki_safe_path
from ..wiki.paths import collection_slug, wiki_dir


def _page_list(root: Path, *, q: str = "") -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    needle = (q or "").strip().lower()
    for rel in list_pages(root):
        if needle and needle not in rel.lower():
            continue
        path = wiki_safe_path(root, rel)
        locked = False
        if path is not None and path.is_file():
            meta, _body = parse_frontmatter(path.read_text(encoding="utf-8"))
            locked = bool(meta.get("locked"))
        group = rel.split("/", 1)[0] if "/" in rel else "root"
        rows.append(
            {
                "rel": rel,
                "label": rel[:-3] if rel.endswith(".md") else rel,
                "locked": locked,
                "group": group,
            }
        )
    return rows


def _grouped_pages(pages: list[dict[str, object]]) -> list[dict[str, object]]:
    order = ["root", "sources", "concepts", "queries", "outputs"]
    labels = {
        "root": "Pages",
        "sources": "Sources",
        "concepts": "Concepts",
        "queries": "Queries",
        "outputs": "Outputs",
    }
    buckets: dict[str, list[dict[str, object]]] = {}
    for row in pages:
        buckets.setdefault(str(row.get("group") or "root"), []).append(row)
    out: list[dict[str, object]] = []
    seen = set()
    for key in order:
        if key in buckets:
            out.append({"id": key, "label": labels.get(key, key), "pages": buckets[key]})
            seen.add(key)
    for key, rows in buckets.items():
        if key not in seen:
            out.append({"id": key, "label": key, "pages": rows})
    return out


def _last_auto(root: Path) -> str:
    log = root / "log.md"
    if not log.is_file():
        return ""
    lines = [ln.strip() for ln in log.read_text(encoding="utf-8").splitlines() if ln.startswith("## [")]
    for line in reversed(lines):
        if "auto |" in line:
            return line.lstrip("# ").strip()
    return lines[-1].lstrip("# ").strip() if lines else ""


def handle_page_wiki(
    ui: UiContext,
    request: Request,
    page: str = "",
    run: str = "",
    error: str = "",
    q: str = "",
) -> HTMLResponse:
    prefs = prefs_from_request(request)
    flags = ask_page_flags(ui.cfg)
    coll = (prefs.collection or "").strip()
    coach = ""
    if not coll:
        coach = "Pick a collection on Library. The wiki is scoped to the collection chip."
    elif not flags.get("llm_on"):
        coach = "Turn on [llm] (and usually [rag]) in config to ingest. You can still read pages already on disk."
    root = wiki_dir(ui.cfg, coll) if coll else None
    pages: list[dict[str, object]] = []
    page_body = ""
    current_rel = ""
    page_locked = False
    wiki_path = ""
    if root is not None and root.is_dir():
        wiki_path = str(root)
        pages = _page_list(root, q=q)
        current_rel = (page or "").strip()
        if not current_rel:
            if (root / "overview.md").is_file() and (root / "overview.md").stat().st_size:
                current_rel = "overview.md"
            elif (root / "index.md").is_file():
                current_rel = "index.md"
        if current_rel:
            if not page_rel_ok(current_rel):
                error = error or "unsafe"
            else:
                path = wiki_safe_path(root, current_rel)
                if path is None or not path.is_file():
                    error = error or "missing"
                else:
                    meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
                    page_locked = bool(meta.get("locked"))
                    page_body = body
    last_auto = _last_auto(root) if root is not None else ""
    health_findings: list[dict[str, object]] = []
    if root is not None:
        pack = latest_health(root)
        if pack:
            health_findings = list(pack.get("findings") or [])
    err = {
        "missing": "That page is not in this wiki.",
        "unsafe": "That path is not a wiki page.",
        "llm": "LLM is off.",
        "collection": "Pick a collection on Library.",
    }.get(error, error)
    status = 404 if error in ("unsafe", "missing") else 200
    return ui.templates.TemplateResponse(
        request,
        "wiki.html",
        ui.ctx(
            request,
            "wiki",
            error=err,
            poll_run=run,
            ingest_result=last_job_result(ui.cfg, "wiki", run),
            run_rec=command_by_id(ui.cfg, run) if run else None,
            flags=flags,
            coach=coach,
            pages=pages,
            page_groups=_grouped_pages(pages),
            q=q,
            page_body=page_body,
            current_rel=current_rel,
            page_locked=page_locked,
            wiki_path=wiki_path,
            last_auto=last_auto,
            health_findings=health_findings,
            message="Compiled pages for papers you already hold.",
            slug=collection_slug(coll) if coll else "",
        ),
        status_code=status,
    )


async def handle_wiki_ingest(ui: UiContext, request: Request) -> RedirectResponse:
    prefs = prefs_from_request(request)
    coll = (prefs.collection or "").strip()
    if not coll:
        return RedirectResponse(url=ui.page_url("/wiki", error="collection"), status_code=303)
    if not ui.cfg.llm_enabled:
        return RedirectResponse(url=ui.page_url("/wiki", error="llm"), status_code=303)
    form = await request.form()
    limit = None
    raw = str(form.get("limit") or "").strip()
    if raw:
        try:
            limit = ui.optional_int(raw, positive=True)
        except ValueError:
            return RedirectResponse(url=ui.page_url("/wiki", error="limit"), status_code=303)
    force = str(form.get("force") or "") == "1"

    def _run(cmd_id: str) -> None:
        jobs.wiki_ingest(
            ui.cfg, cmd_id, collection=coll, limit=limit, force=force
        )

    cmd_id = commands.enqueue(ui.cfg, "wiki", _run, args={"collection": coll})
    return ui.after_job("/wiki", cmd_id)


async def handle_wiki_lock(
    ui: UiContext, request: Request, *, locked: bool
) -> RedirectResponse:
    prefs = prefs_from_request(request)
    coll = (prefs.collection or "").strip()
    form = await request.form()
    page = str(form.get("page") or "").strip()
    root = wiki_dir(ui.cfg, coll) if coll else None
    if root is None or not lock_page(root, page, locked=locked):
        return RedirectResponse(
            url=ui.page_url("/wiki", page=page, error="missing"), status_code=303
        )
    return RedirectResponse(url=ui.page_url("/wiki", page=page), status_code=303)


async def handle_wiki_health(ui: UiContext, request: Request) -> RedirectResponse:
    prefs = prefs_from_request(request)
    coll = (prefs.collection or "").strip()
    if not coll:
        return RedirectResponse(url=ui.page_url("/wiki", error="collection"), status_code=303)
    health_pack(ui.cfg, coll)
    return RedirectResponse(url=ui.page_url("/wiki"), status_code=303)


def register_wiki(ui: UiContext) -> None:
    app = ui.app

    @app.get("/wiki", response_class=HTMLResponse)
    def page_wiki(
        request: Request, page: str = "", run: str = "", error: str = "", q: str = ""
    ) -> HTMLResponse:
        return handle_page_wiki(
            ui, request=request, page=page, run=run, error=error, q=q
        )

    @app.post("/wiki/ingest")
    async def wiki_ingest(request: Request) -> RedirectResponse:
        return await handle_wiki_ingest(ui, request=request)

    @app.post("/wiki/lock")
    async def wiki_lock(request: Request) -> RedirectResponse:
        return await handle_wiki_lock(ui, request, locked=True)

    @app.post("/wiki/unlock")
    async def wiki_unlock(request: Request) -> RedirectResponse:
        return await handle_wiki_lock(ui, request, locked=False)

    @app.post("/wiki/health")
    async def wiki_health(request: Request) -> RedirectResponse:
        return await handle_wiki_health(ui, request)
