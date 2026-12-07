"""Ingest held PDFs into ``sources/<KEY>.md``."""

from __future__ import annotations

import html as html_lib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from ..config import Config
from ..grounding import budget_slice, metadata_block, pdf_pages_for
from ..llm.client import CompletionRequest
from ..progress import Track
from ..store import Manifest, items_from_mirror
from ..zot import Item
from .concepts import refresh_concepts, refresh_overview
from .keep import allowed_from_pages, keep_markdown, passages_from_pages
from .pages import (
    fingerprint_for,
    prepare_root,
    rebuild_index,
    write_page,
)
from .paths import append_dropped, append_log, write_sidecar

CompleteFn = Callable[[str], str]

_RECEIPT_LI = re.compile(
    r"<li>\s*(p\.\s*(?P<page>\d+)|(?P<loc>[^:<]+))\s*:\s*[“\"](?P<quote>.*?)[”\"]\s*</li>",
    re.I | re.S,
)
_CONCEPTS_LINE = re.compile(r"^CONCEPTS:\s*(.+)$", re.I | re.M)


@dataclass
class IngestResult:
    wrote: int = 0
    skipped: int = 0
    locked: int = 0
    failed: int = 0
    reasons: list[str] = field(default_factory=list)


def wiki_items(
    cfg: Config,
    collection: str,
    *,
    keys: list[str] | None = None,
    limit: int | None = None,
    stale: bool = False,
) -> list[Item]:
    items = items_from_mirror(cfg.out_dir, [collection] if collection else None)
    if keys:
        wanted = {k for k in keys if k}
        items = [it for it in items if it.key in wanted]
    if stale:
        items = [it for it in items if source_is_stale(cfg, collection, it)]
    if limit is not None:
        items = items[: max(0, int(limit))]
    return items


def ingest_collection(
    cfg: Config,
    collection: str,
    *,
    keys: list[str] | None = None,
    limit: int | None = None,
    force: bool = False,
    dry_run: bool = False,
    stale: bool = False,
    complete: CompleteFn | None = None,
    concepts: bool | None = None,
    track: Track | None = None,
    items: list[Item] | None = None,
) -> IngestResult:
    if concepts is None:
        concepts = bool(getattr(cfg, "wiki_concepts", True))
    if items is None:
        items = wiki_items(
            cfg, collection, keys=keys, limit=limit, stale=stale
        )
    result = IngestResult()
    if dry_run:
        result.reasons.append(f"would ingest {len(items)} items")
        result.wrote = len(items)
        return result
    root = prepare_root(cfg, collection)
    manifest = Manifest(cfg.manifest_path)
    rows = track(items) if track is not None else items
    for item in rows:
        status, why = ingest_source(
            cfg,
            collection,
            item,
            manifest=manifest,
            force=force,
            complete=complete,
        )
        if status == "wrote":
            result.wrote += 1
        elif status == "locked":
            result.locked += 1
            result.skipped += 1
        elif status == "unchanged":
            result.skipped += 1
        else:
            result.failed += 1
            if why:
                result.reasons.append(f"{item.key}: {why}")
    if concepts and result.wrote:
        overview_complete = complete
        if overview_complete is None and cfg.llm_enabled:
            overview_complete = _llm_complete(cfg)
        refresh_concepts(cfg, collection, complete=complete)
        refresh_overview(cfg, collection, complete=overview_complete)
    rebuild_index(root, collection=collection)
    from .pages import list_pages

    write_sidecar(
        root,
        collection=collection,
        extra={
            "wrote": result.wrote,
            "skipped": result.skipped,
            "pages": len(list_pages(root)),
            "last_ingest": "ingest",
        },
    )
    append_log(
        root,
        f"ingest | wrote {result.wrote} skipped {result.skipped} failed {result.failed}",
    )
    return result


def ingest_source(
    cfg: Config,
    collection: str,
    item: Item,
    *,
    manifest: Manifest | None = None,
    force: bool = False,
    complete: CompleteFn | None = None,
    receipts_only: bool = False,
) -> tuple[str, str]:
    root = prepare_root(cfg, collection)
    pages = [
        (n, text)
        for n, text in enumerate(
            pdf_pages_for(cfg, item, manifest, None) or [], start=1
        )
        if str(text).strip()
    ]
    if not pages:
        append_log(root, f"skip | {item.key} | no PDF text (needs ocr)")
        return "failed", "no PDF text (needs ocr)"
    hay = "\n".join(t for _, t in pages)
    prompt_sha = fingerprint_for(cfg.llm_model or "", item.key)
    fp = fingerprint_for(item.key, hay, cfg.llm_model or "", prompt_sha)
    receipts_md = ""
    if not (force and not receipts_only):
        receipts_md = _from_summary_receipts(cfg, item.key, pages)
    body = receipts_md
    concepts: list[str] = []
    if not body:
        if receipts_only:
            append_log(root, f"skip | {item.key} | no receipts")
            return "failed", "no receipts"
        if complete is None and not cfg.llm_enabled:
            append_log(root, f"skip | {item.key} | llm disabled")
            return "failed", "llm disabled"
        draft_pages = slice_pages_for_draft(cfg, item.key, pages)
        raw, concepts = _draft_source(cfg, item, draft_pages, complete=complete)
        allowed = allowed_from_pages(item.key, pages)
        retrieved = {item.key}
        body, dropped = keep_markdown(
            raw,
            allowed=allowed,
            retrieved_keys=retrieved,
            passages=passages_from_pages(item.key, pages),
            hay=hay,
        )
        for sent, reason in dropped:
            append_dropped(root, sent, reason or "dropped")
    if not (body or "").strip():
        append_log(root, f"skip | {item.key} | no kept sentences")
        return "failed", "no kept sentences"
    title = item.title or item.key
    md = f"# {title}\n\n{body.strip()}\n"
    if concepts:
        md += "\n" + " ".join(f"[[concepts/{c}]]" for c in concepts) + "\n"
    meta = {
        "kind": "source",
        "key": item.key,
        "locked": False,
        "model": cfg.llm_model,
        "fingerprint": fp,
        "source_keys": [item.key],
        "concepts": concepts,
        "prompt_sha": prompt_sha,
    }
    status = write_page(root, f"sources/{item.key}.md", md, meta, force=force)
    append_log(root, f"source | {item.key} | {status}")
    return status, "" if status == "wrote" else status


def _from_summary_receipts(
    cfg: Config, key: str, pages: list[tuple[int, str]]
) -> str:
    path = cfg.summaries_dir / f"{key}.html"
    if not path.is_file():
        return ""
    html = path.read_text(encoding="utf-8")
    if "<h2>Receipts</h2>" not in html and "Receipts" not in html:
        return ""
    lines: list[str] = []
    for match in _RECEIPT_LI.finditer(html):
        quote = html_lib.unescape(match.group("quote") or "").strip()
        page = match.group("page") or ""
        if not quote or not page:
            continue
        loc_ok = any(int(page) == n for n, _t in pages)
        if not loc_ok:
            continue
        lines.append(f"The paper states “{quote}” [@{key}, p. {page}].")
    if not lines:
        return ""
    allowed = allowed_from_pages(key, pages)
    hay = "\n".join(t for _, t in pages)
    body, _dropped = keep_markdown(
        "\n".join(lines),
        allowed=allowed,
        retrieved_keys={key},
        passages=passages_from_pages(key, pages),
        hay=hay,
    )
    return body


def _draft_source(
    cfg: Config,
    item: Item,
    pages: list[tuple[int, str]],
    *,
    complete: CompleteFn | None,
) -> tuple[str, list[str]]:
    passages = "\n".join(
        f"- {item.key} p. {n}: {budget_slice(text, 1200)}" for n, text in pages[:12]
    )
    prompt = (
        "Write a markdown brief of this paper (question, method, findings, limits).\n"
        f"Every body sentence MUST end with [@{item.key}, p. N] using only these passages.\n"
        "Headings may omit markers. End with a line CONCEPTS: slug, slug (1-6 kebab slugs).\n\n"
        f"{metadata_block(item)}\n\nPassages:\n{passages}\n"
    )
    if complete is not None:
        raw = complete(prompt)
    else:
        from ..llm import get_client

        client = get_client(cfg)
        raw = client.complete(
            CompletionRequest(
                model=cfg.llm_model,
                prompt=prompt,
                timeout_seconds=cfg.llm_timeout_s,
            )
        )
    concepts: list[str] = []
    match = _CONCEPTS_LINE.search(raw or "")
    if match:
        concepts = [
            _slug(p) for p in match.group(1).split(",") if _slug(p)
        ][:6]
        raw = _CONCEPTS_LINE.sub("", raw)
    return raw or "", concepts


def _llm_complete(cfg: Config) -> CompleteFn:
    def _run(prompt: str) -> str:
        from ..llm import get_client

        client = get_client(cfg)
        return client.complete(
            CompletionRequest(
                model=cfg.llm_model,
                prompt=prompt,
                timeout_seconds=cfg.llm_timeout_s,
            )
        )

    return _run


def _slug(raw: str) -> str:
    from ..dedupe import scope_slug

    return scope_slug(raw)[:40]


_FIELD_ORDER = (
    "abstract",
    "introduction",
    "methods",
    "results",
    "discussion",
    "conclusion",
    "limitations",
)


def slice_pages_for_draft(
    cfg: Config, key: str, pages: list[tuple[int, str]]
) -> list[tuple[int, str]]:
    """Prefer IMRaD pages from extract-sections; else head+tail, not a silent 12-cap."""
    wanted = _section_page_set(cfg, key)
    if wanted:
        sliced = [(n, t) for n, t in pages if n in wanted]
        if sliced:
            return sliced
    if len(pages) <= 16:
        return pages
    return pages[:8] + pages[-4:]


def _section_page_set(cfg: Config, key: str) -> set[int]:
    path = cfg.state_dir / "sections" / f"{key}.json"
    if not path.is_file():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()
    fields = data.get("fields") if isinstance(data, dict) else None
    if not isinstance(fields, dict):
        return set()
    out: set[int] = set()
    for name in _FIELD_ORDER:
        raw = fields.get(name)
        pages = ""
        if isinstance(raw, dict):
            pages = str(raw.get("pages") or "")
        out.update(_parse_page_spec(pages))
    return out


def _parse_page_spec(raw: str) -> set[int]:
    out: set[int] = set()
    for part in (raw or "").replace(" ", "").split(","):
        if not part:
            continue
        if "-" in part:
            a, _, b = part.partition("-")
            if a.isdigit() and b.isdigit():
                lo, hi = int(a), int(b)
                out.update(range(lo, hi + 1))
        elif part.isdigit():
            out.add(int(part))
    return out


def source_fingerprint_for(
    cfg: Config, item: Item, pages: list[tuple[int, str]]
) -> str:
    hay = "\n".join(t for _, t in pages)
    prompt_sha = fingerprint_for(cfg.llm_model or "", item.key)
    return fingerprint_for(item.key, hay, cfg.llm_model or "", prompt_sha)


def source_is_stale(cfg: Config, collection: str, item: Item) -> bool:
    from .pages import read_page
    from .paths import wiki_dir

    from ..store import Manifest

    pages = [
        (n, text)
        for n, text in enumerate(
            pdf_pages_for(cfg, item, Manifest(cfg.manifest_path), None) or [],
            start=1,
        )
        if str(text).strip()
    ]
    root = wiki_dir(cfg, collection)
    page = read_page(root, f"sources/{item.key}.md")
    if page is None:
        return True
    if not pages:
        return True
    return page.fingerprint != source_fingerprint_for(cfg, item, pages)
