"""Create new parents, then optionally fill PDFs with the existing pipeline."""

from __future__ import annotations

from typing import Any

from rich.console import Console

from ..config import (
    CAMOFOX_DISCLAIMER,
    RECOVER_DISCLAIMER,
    SCIHUB_DISCLAIMER,
    Config,
    parse_fetch_pdfs,
)
from ..identity import from_seed_tag, merge_tags
from ..interop.load import parent_payload
from ..library import LibraryBackend, LibraryError
from ..pipeline import Pipeline, RunStats
from ..remarks import linked_sentence, say
from ..routing import with_camofox_lane, with_recover_lane, with_serpapi_lane
from ..store import Manifest
from ..lint import normalize_saved_title, usable_work_title
from ..zot import Item, person_creators
from .candidate import Candidate

TAG = "paperful-snowball"


def _creators(names: list[str]) -> list[dict[str, str]]:
    creators: list[dict[str, str]] = []
    for name in names:
        parts = name.split()
        if len(parts) == 1:
            creators.append({"creatorType": "author", "name": parts[0]})
            continue
        creators.append(
            {
                "creatorType": "author",
                "firstName": " ".join(parts[:-1]),
                "lastName": parts[-1],
            }
        )
    return creators


def _item_type(openalex_type: str) -> str:
    if openalex_type in {"article", "journal-article"}:
        return "journalArticle"
    if openalex_type == "posted-content":
        return "preprint"
    if openalex_type in {"book", "book-chapter"}:
        return "book" if openalex_type == "book" else "bookSection"
    return "document"


def create_new(
    backend: LibraryBackend,
    rows: list[Candidate],
    collection: str,
    *,
    tag_prefix: str = TAG,
    extra_tags: list[str] | None = None,
    note_provenance: bool = True,
    console: Console | None = None,
    tally: Any = None,
    remarks_surface: str = "note",
    local_cites: Any = None,
    allowlist: frozenset[str] | None = None,
    operator_note: str = "",
) -> tuple[list[Item], dict[str, int]]:
    """Create status=new rows. One LibraryError does not abort the rest."""
    collection_key = backend.ensure_collection_path(collection)
    created_items: list[Item] = []
    created = 0
    skipped_exists = 0
    failed = 0
    prefix = tag_prefix or TAG
    pending = sum(1 for row in rows if row.status == "new" and row.keep is not False)
    if console is not None:
        console.print(f"[green]creating {pending} items in {collection}[/]")
    if tally is not None:
        tally.stage = "creating"
        tally.track(pending)
    if local_cites is not None and getattr(local_cites, "prepare", None):
        client = getattr(local_cites, "client", None)
        if client is not None:
            local_cites.prepare(rows, client)
    for row in rows:
        if row.status in {"exists", "version"}:
            skipped_exists += 1
            continue
        if row.status != "new" or row.keep is False:
            continue
        biblio = row.biblio
        year = biblio.get("year")
        authors = list(biblio.get("authors") or [])
        title = normalize_saved_title(str(biblio.get("title") or ""), allowlist)
        if not usable_work_title(title):
            failed += 1
            row.status = "error"
            if "(title)" not in (row.why or ""):
                row.why = f"{row.why} (title)".strip()
            if tally is not None:
                tally.advance(1)
            continue
        tags = [
            {"tag": prefix},
            {"tag": f"{prefix}:{row.provenance.get('backend') or 'openalex'}"},
        ]
        if row.run_id:
            tags.append({"tag": f"paperful-run:{row.run_id}"})
        staged = list((row.operator or {}).get("tags") or [])
        for extra in merge_tags(extra_tags, staged, [from_seed_tag(row.seed)]):
            tags.append({"tag": extra})
        row_collection = str((row.operator or {}).get("collection") or "").strip()
        use_collection_key = collection_key
        if row_collection:
            try:
                use_collection_key = backend.ensure_collection_path(row_collection)
            except LibraryError:
                use_collection_key = collection_key
        record = {
            "item_type": _item_type(str(biblio.get("type") or "")),
            "title": title,
            "creators": _creators(authors),
            "date": str(year) if year else "",
            "doi": row.ids.get("doi") or "",
            "url": biblio.get("oa_url") or "",
            "publication_title": "",
            "tags": tags,
        }
        if record["item_type"] == "bookSection":
            book = (
                str(biblio.get("book_title") or "").strip()
                or str(biblio.get("venue") or "").strip()
            )
            series = str(biblio.get("series_title") or "").strip()
            pages = str(biblio.get("pages") or "").strip()
            if book:
                record["book_title"] = book
            if series:
                record["series_title"] = series
            if pages:
                record["pages"] = pages
            # Fallback: series alone is better than an empty bookTitle.
            if not book and series:
                record["book_title"] = series
        else:
            record["publication_title"] = biblio.get("venue") or ""
        payload = parent_payload(record, [use_collection_key])
        try:
            key = backend.create_parent(payload)
        except LibraryError as exc:
            failed += 1
            row.status = "error"
            row.why = str(exc)
            if tally is not None:
                tally.advance(1)
            continue
        created += 1
        row.created_key = key
        if tally is not None:
            tally.created = created
            tally.advance(1)
        note = (
            f"<p>snowball {row.schema}<br>"
            f"seed: {row.seed.get('type')} {row.seed.get('value')}<br>"
            f"direction: {row.direction} hop: {row.hop}<br>"
            f"why: {row.why}<br>"
            f"run: {row.run_id}</p>"
        )
        if note_provenance:
            from ..notehtml import wrap

            note = wrap(
                note,
                note_type="snowball",
                verb="snowball",
                extra=f"{row.direction} hop {row.hop}",
                run_id=str(row.run_id or ""),
            )
            backend.create_or_update_note(key, note, prefix)
        staged_note = str(
            (row.operator or {}).get("note") or operator_note or ""
        ).strip()
        if staged_note:
            from ..notehtml import wrap as wrap_note

            body = wrap_note(
                f"<p>{staged_note}</p>",
                note_type="map",
                verb="discover-map",
                run_id=str(row.run_id or ""),
            )
            backend.create_or_update_note(key, body, f"{prefix}:map")
        cite_count = 0
        if local_cites is not None:
            cite_count = local_cites.count(
                openalex=str(row.ids.get("openalex") or ""),
                doi=str(row.ids.get("doi") or ""),
            )
        line = linked_sentence(
            hop=row.hop,
            direction=row.direction,
            overlap=int(row.biblio.get("overlap") or 0),
            cite_count=cite_count,
            library=bool(getattr(local_cites, "library", False)),
        )
        if line:
            say(backend, key, "linked", line, surface=remarks_surface)
        creators = _creators(authors)
        first = authors[0].split()[-1] if authors else None
        created_items.append(
            Item(
                key=key,
                item_type=record["item_type"],
                title=str(record["title"]),
                doi=record["doi"] or None,
                arxiv_id=None,
                url=record["url"] or None,
                year=int(year) if year else None,
                first_author=first,
                collection_paths=[collection],
                doi_source="crossref" if record["doi"] else "none",
                creator_surnames=[
                    c.get("lastName") or c.get("name") or "" for c in creators
                ],
                creator_people=person_creators(creators),
            )
        )
    return created_items, {
        "created": created,
        "skipped_exists": skipped_exists,
        "failed": failed,
    }


def pending_pdf_items(
    rows: list[Any], created: list[Item], manifest: Any
) -> list[Item]:
    """Created items plus library rows that still need a PDF. Successes stay put."""
    pending: list[Item] = []
    seen: set[str] = set()
    for item in created:
        if item.key in seen:
            continue
        if manifest.should_process(item.key, False):
            pending.append(item)
            seen.add(item.key)
    for row in rows:
        match = getattr(row, "exists_match", None) or {}
        key = str(match.get("item_key") or "")
        if not key or key in seen or not manifest.should_process(key, False):
            continue
        biblio = getattr(row, "biblio", None) or {}
        authors = list(biblio.get("authors") or [])
        year = biblio.get("year")
        creators = _creators(authors)
        pending.append(
            Item(
                key=key,
                item_type="journalArticle",
                title=str(biblio.get("title") or ""),
                doi=(getattr(row, "ids", None) or {}).get("doi") or None,
                arxiv_id=None,
                url=biblio.get("oa_url") or None,
                year=int(year) if isinstance(year, int) else None,
                first_author=authors[0].split()[-1] if authors else None,
                collection_paths=[],
                creator_surnames=[
                    c.get("lastName") or c.get("name") or "" for c in creators
                ],
                creator_people=person_creators(creators),
            )
        )
        seen.add(key)
    return pending


def fill_pdfs(
    cfg: Config,
    backend: Any,
    items: list[Item],
    console: Console,
    *,
    tally: Any = None,
    mode: str = "fast",
) -> RunStats:
    """Fill PDFs for the keys just created.

    ``fast`` is the open-access first pass (no vault browser). ``full`` runs
    that pass, then the same source stack as ``run`` — browser lanes and the
    recover agent when configured — on items the manifest still wants.
    """
    mode = parse_fetch_pdfs(mode)
    if mode == "off" or not items:
        return RunStats()
    attacher = backend if cfg.attach else None
    fill_sources = _fill_sources(cfg, items)
    fast = _run_fill(
        cfg,
        items,
        console,
        attacher=attacher,
        sources=fill_sources,
        use_browser=False,
        tally=tally,
        stage="fetching PDFs",
    )
    if mode == "fast":
        return fast
    manifest = Manifest(cfg.manifest_path)
    left = [it for it in items if manifest.should_process(it.key, False)]
    if not left:
        return fast
    sources = with_serpapi_lane(
        cfg, with_camofox_lane(cfg, with_recover_lane(cfg, fill_sources))
    )
    if "scihub" in sources:
        console.print(f"[red]{SCIHUB_DISCLAIMER}[/]")
    if "camofox" in sources:
        console.print(f"[orange3]{CAMOFOX_DISCLAIMER}[/]")
    if "browser_agent" in sources:
        console.print(f"[orange3]{RECOVER_DISCLAIMER}[/]")
    console.print(
        f"full stack: {len(left)} still without a PDF. Sources: {', '.join(sources)}"
    )
    full = _run_fill(
        cfg,
        left,
        console,
        attacher=attacher,
        sources=sources,
        use_browser=True,
        tally=tally,
        stage="fetching PDFs (full)",
        prior_ok=int(fast.ok),
    )
    fast.ok += full.ok
    fast.attached += full.attached
    fast.attach_failed = full.attach_failed
    return fast


def _run_fill(
    cfg: Config,
    items: list[Item],
    console: Console,
    *,
    attacher: Any,
    sources: list[str],
    use_browser: bool,
    tally: Any,
    stage: str,
    prior_ok: int = 0,
) -> RunStats:
    def _tick() -> None:
        if tally is not None:
            tally.advance(1)

    pipe = Pipeline(
        cfg,
        Manifest(cfg.manifest_path),
        console,
        sources=sources,
        attacher=attacher,
        use_browser=use_browser,
        progress=_tick if tally is not None else None,
    )
    if tally is not None:
        tally.stage = stage
        tally.track(len(items))
        tally.bind_pdfs(
            lambda: prior_ok + int(getattr(getattr(pipe, "stats", None), "ok", 0) or 0)
        )
    return pipe.run(items)


def _fill_sources(cfg: Config, _items: list[Item]) -> list[str]:
    from ..routing import with_author_site_lane

    return with_author_site_lane(cfg, list(cfg.sources))
