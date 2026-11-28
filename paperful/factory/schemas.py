"""Schemas and shared constants for ``paperful factory``."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..config import Config

CURSOR_SCHEMA = "paperful.factory.cursor.v1"
OPTION_SCHEMA = "paperful.factory.option.v1"
SELECTION_SCHEMA = "paperful.factory.selection.v1"
CORPUS_SCHEMA = "paperful.factory.corpus.v1"
QUERIES_SCHEMA = "paperful.factory.queries.v1"

CURSOR_KEYS = frozenset(
    {
        "schema",
        "factory_id",
        "created_at",
        "updated_at",
        "stage",
        "status",
        "prompt",
        "collection",
        "fingerprint",
        "notes",
        "paths",
        "skipped",
    }
)
CORPUS_KEYS = frozenset(
    {
        "schema",
        "created_at",
        "collection",
        "held_pdfs",
        "held_no_file",
        "new_parents",
        "missing_pdfs",
        "year_span",
        "grey",
        "grey_reason",
        "fingerprint",
        "notes",
        "counts",
    }
)
OPTION_KEYS = frozenset(
    {
        "schema",
        "option_id",
        "title",
        "approach",
        "question",
        "sections",
        "will_not_claim",
        "thin",
        "allowed_keys",
    }
)
SELECTION_KEYS = frozenset(
    {
        "schema",
        "created_at",
        "option_id",
        "file_hash",
        "allowed_keys",
        "public_metadata_dois",
        "authorizes_prose",
        "fingerprint",
        "question",
        "approach",
        "outline_revised",
    }
)

STAGES = (
    "preflight",
    "collect",
    "options",
    "needs_human",
    "strengthen",
    "write",
    "finish",
    "cite",
    "done",
)

APPROACHES = frozenset({"review", "argument", "methods", "policy"})
ABSENCE_FORBIDDEN = (
    "nobody has done this",
    "has never been done",
    "no prior art",
    "no one has",
)

BANNER = (
    "This file is machine-written from held passages. It is not a submission. "
    "A human has to revise it."
)

GATE_NAMES = frozenset({"option", "corpus", "outline", "claims"})


def factory_dir(cfg: Config, factory_id: str) -> Path:
    return Path(cfg.state_dir) / "factory" / factory_id


def factory_search_window(cfg: Config) -> int:
    if cfg.factory_max_candidates is not None:
        return int(cfg.factory_max_candidates)
    return max(200, int(cfg.factory_cap))


def parse_gates(raw: str | None) -> frozenset[str]:
    text = (raw or "option").strip().lower() or "option"
    if text in {"none", "off"}:
        return frozenset()
    if text in {"all", "on"}:
        return frozenset(GATE_NAMES)
    tokens = [p.strip() for p in text.replace(" ", ",").split(",") if p.strip()]
    out: set[str] = set()
    for tok in tokens:
        if tok in {"all", "on"}:
            return frozenset(GATE_NAMES)
        if tok in {"none", "off"}:
            continue
        if tok in GATE_NAMES:
            out.add(tok)
    return frozenset(out)


def new_factory_id() -> str:
    from datetime import datetime, timezone
    from uuid import uuid4

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{uuid4().hex[:8]}"


def utc_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def empty_cursor(
    *,
    factory_id: str,
    prompt: str,
    collection: str,
    created_at: str | None = None,
) -> dict[str, Any]:
    stamp = created_at or utc_now()
    return {
        "schema": CURSOR_SCHEMA,
        "factory_id": factory_id,
        "created_at": stamp,
        "updated_at": stamp,
        "stage": "preflight",
        "status": "running",
        "prompt": prompt,
        "collection": collection,
        "fingerprint": "",
        "notes": [],
        "paths": {},
        "skipped": [],
    }
