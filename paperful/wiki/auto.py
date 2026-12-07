"""Opt-in filing of Ask / summarize / digest / factory artifacts into the wiki."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

from ..config import Config
from .keep import keep_markdown
from .pages import (
    fingerprint_for,
    prepare_root,
    rebuild_index,
    write_page,
)
from .paths import (
    WIKI_FROM_DEFAULT,
    WIKI_FROM_KNOWN,
    append_dropped,
    append_log,
    write_sidecar,
)

log = logging.getLogger("paperful.wiki")


def wiki_auto_on(cfg: Config, lane: str) -> bool:
    if not bool(getattr(cfg, "wiki_auto_ingest", False)):
        return False
    if not bool(getattr(cfg, "llm_enabled", False)):
        return False
    if lane == "ask" and not bool(getattr(cfg, "rag_enabled", False)):
        return False
    lanes = tuple(getattr(cfg, "wiki_from", WIKI_FROM_DEFAULT) or WIKI_FROM_DEFAULT)
    return lane in lanes and lane in WIKI_FROM_KNOWN


def maybe_file(
    cfg: Config,
    *,
    lane: str,
    collection: str,
    payload: dict[str, Any] | None = None,
) -> str:
    """File a wiki page from a finished parent verb. Never raises to the caller."""
    try:
        return _file(cfg, lane=lane, collection=collection, payload=payload or {})
    except Exception as exc:
        log.exception("wiki auto-ingest failed for lane %s", lane)
        log.warning("wiki auto-ingest skipped: %s; paperful wiki ingest catches up", exc)
        return "error"


def _file(
    cfg: Config, *, lane: str, collection: str, payload: dict[str, Any]
) -> str:
    if not wiki_auto_on(cfg, lane):
        return "off"
    coll = (collection or "").strip()
    if not coll:
        return "no_collection"
    root = prepare_root(cfg, coll)
    if lane == "ask":
        status = _file_ask(root, payload)
    elif lane == "summarize":
        from .ingest import ingest_source
        from ..store import Manifest, items_from_mirror

        key = str(payload.get("key") or "")
        items = [it for it in items_from_mirror(cfg.out_dir, [coll]) if it.key == key]
        if not items:
            append_log(root, f"auto | summarize | skip missing {key}")
            return "skip"
        status, _why = ingest_source(
            cfg,
            coll,
            items[0],
            manifest=Manifest(cfg.manifest_path),
            receipts_only=True,
        )
    elif lane == "digest":
        status = _file_copy(
            root,
            rel=f"outputs/digest-{_stamp(payload)}.md",
            body=str(payload.get("markdown") or ""),
            kind="digest",
            locked=False,
            keys=list(payload.get("keys") or []),
        )
    elif lane == "factory":
        status = _file_copy(
            root,
            rel=f"outputs/factory-{payload.get('factory_id') or _stamp(payload)}.md",
            body=str(payload.get("markdown") or ""),
            kind="factory",
            locked=True,
            keys=list(payload.get("keys") or []),
        )
    else:
        return "unknown"
    rebuild_index(root, collection=coll)
    write_sidecar(
        root,
        collection=coll,
        extra={"last_auto": lane, "last_auto_status": status},
    )
    append_log(root, f"auto | {lane} | {status}")
    return status


def _file_ask(root: Path, payload: dict[str, Any]) -> str:
    question = str(payload.get("question") or "Ask").strip()
    answer = str(payload.get("answer") or "").strip()
    stamp = _stamp(payload)
    keys = [
        str(s.get("itemKey") or s.get("item_key") or "")
        for s in (payload.get("sources") or [])
        if isinstance(s, dict)
    ]
    keys = [k for k in keys if k]
    answer = rewrite_paren_cites(answer, payload.get("sources") or [])
    links = " ".join(f"[[sources/{k}]]" for k in keys)
    raw = f"# {question}\n\n{answer}\n\n{links}\n"
    allowed = _allowed_from_markers(answer, keys)
    kept, dropped = keep_markdown(
        raw,
        allowed=allowed,
        retrieved_keys=set(keys),
        hay=answer,
    )
    for sent, reason in dropped:
        append_dropped(root, sent, reason or "dropped")
    if "[@" not in answer:
        return "skip"
    body = kept if kept.strip() else ""
    if "[@" not in body:
        return "skip"
    return write_page(
        root,
        f"queries/{stamp}.md",
        body,
        {
            "kind": "query",
            "locked": False,
            "grounded": True,
            "source_keys": keys,
            "fingerprint": fingerprint_for("ask", question, answer[:2000]),
        },
    )


def _file_copy(
    root: Path,
    *,
    rel: str,
    body: str,
    kind: str,
    locked: bool,
    keys: list[str],
) -> str:
    text = (body or "").strip()
    if not text:
        return "skip"
    retrieved = set(keys) if keys else set()
    if kind == "factory":
        # Already factory-gated. Copy; do not rewrite.
        kept = text
    elif keys:
        kept, dropped = keep_markdown(
            text,
            allowed=_allowed_from_markers(text, keys),
            retrieved_keys=retrieved,
            hay=text,
        )
        for sent, reason in dropped:
            append_dropped(root, sent, reason or "dropped")
        if not kept.strip():
            # Digest bullets without markers stay as metadata lists.
            kept = text
    else:
        kept = text
    grounded = "[@" in kept
    return write_page(
        root,
        rel,
        kept if kept.endswith("\n") else kept + "\n",
        {
            "kind": kind,
            "locked": locked,
            "grounded": True if kind == "factory" else grounded,
            "source_keys": keys,
            "fingerprint": fingerprint_for(kind, rel, text[:4000]),
        },
    )


def _allowed_from_markers(text: str, keys: list[str]) -> dict[str, set[str]]:
    from ..factory.write import MARKER_RE

    allowed = {k: {"abstract", "body"} for k in keys}
    for found in MARKER_RE.finditer(text or ""):
        key = (found.group("key") or "").strip()
        loc = (found.group("loc") or "abstract").strip().lower().replace(" ", "")
        bucket = allowed.setdefault(key, {"abstract", "body"})
        bucket.add(loc)
        if loc.startswith("p."):
            bucket.add(loc[2:])
        elif loc.isdigit():
            bucket.add(f"p.{loc}")
    return allowed


_PAREN_CITE = re.compile(
    r"\(([^()\n]{2,80}),\s*p\.\s*(\d+)\)",
    re.I,
)


def rewrite_paren_cites(answer: str, sources: list[Any]) -> str:
    """Rewrite ``(Author, p. N)`` to ``[@KEY, p. N]`` when the page is unique in RAG hits."""
    by_page: dict[str, set[str]] = {}
    for row in sources:
        if not isinstance(row, dict):
            continue
        key = str(row.get("itemKey") or row.get("item_key") or "").strip()
        if not key:
            continue
        pages = row.get("pages") or []
        if isinstance(pages, str):
            pages = [pages]
        for page in pages:
            token = str(page).strip()
            if token.isdigit() or str(token).replace("p.", "").isdigit():
                num = str(token).replace("p.", "").strip()
                by_page.setdefault(num, set()).add(key)

    def _repl(match: Any) -> str:
        page = match.group(2)
        keys = by_page.get(page) or set()
        if len(keys) == 1:
            return f"[@{next(iter(keys))}, p. {page}]"
        return match.group(0)

    return _PAREN_CITE.sub(_repl, answer or "")


def _stamp(payload: dict[str, Any]) -> str:
    raw = str(payload.get("stamp") or payload.get("id") or "")
    if raw:
        return "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in raw)[:40]
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
