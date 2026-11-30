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
TELEMETRY_SCHEMA = "paperful.factory.telemetry.v1"
LLM_LEDGER_SCHEMA = "paperful.factory.llm_ledger.v1"

CURSOR_OPTIONAL_KEYS = frozenset(
    {
        "gates",
        "resume_after",
        "finish_step",
        "degraded_steps",
        "pid",
        "stage_timings",
        "declaration_detail",
        "declaration_scope",
    }
)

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
        "grey_review",
        "admit",
        "fetch_sources",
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
    "collect_run",
    "options",
    "needs_human",
    "strengthen",
    "write",
    "compose",
    "review",
    "rewrite",
    "polish",
    "assess",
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
PLAIN_SIDECAR_NOTE = "Readability sidecar. Not the record. Canonical draft is draft.md."

GATE_NAMES = frozenset({"option", "corpus", "outline", "claims"})
ADMIT_NAMES = frozenset({"oa", "campus", "author_site", "scholar", "scihub"})
ADMIT_ALL = frozenset(ADMIT_NAMES)


class AdmitError(ValueError):
    """Unknown or empty admit token."""


def factory_dir(cfg: Config, factory_id: str) -> Path:
    return Path(cfg.state_dir) / "factory" / factory_id


def factory_search_window(cfg: Config) -> int:
    if cfg.factory_max_candidates is not None:
        return int(cfg.factory_max_candidates)
    return max(200, int(cfg.factory_cap))


def parse_admit(raw: str | None) -> frozenset[str]:
    """Fetch-lane families for factory collect. Default ``oa``. ``all`` / ``auto`` = every token."""
    text = (raw or "oa").strip().lower() or "oa"
    if text in {"all", "auto"}:
        return ADMIT_ALL
    tokens = [p.strip() for p in text.replace(" ", ",").split(",") if p.strip()]
    if not tokens:
        return frozenset({"oa"})
    out: set[str] = set()
    for tok in tokens:
        if tok in {"all", "auto"}:
            return ADMIT_ALL
        if tok not in ADMIT_NAMES:
            raise AdmitError(
                f"factory admit {raw!r} must be oa, campus, author_site, scholar, "
                "scihub, all, auto, or a comma list of those"
            )
        out.add(tok)
    if "oa" not in out and out & {"campus", "author_site", "scholar", "scihub"}:
        out.add("oa")
    return frozenset(out) if out else frozenset({"oa"})


def admit_canonical(admit: frozenset[str]) -> str:
    if admit >= ADMIT_ALL:
        return "all"
    if admit == frozenset({"oa"}) or not admit:
        return "oa"
    order = ("oa", "campus", "author_site", "scholar", "scihub")
    return ",".join(tok for tok in order if tok in admit)


def sources_for_admit(admit: frozenset[str]) -> tuple[list[str], bool]:
    """Source names plus whether to append Sci-Hub. OA is always the base."""
    from ..config import EOI_SOURCES, OA_SOURCES

    campus = "campus" in admit
    listed = list(EOI_SOURCES if campus else OA_SOURCES)
    if "author_site" in admit and "author_site" not in listed:
        listed.append("author_site")
    if "scholar" in admit and "scholar" not in listed:
        listed.append("scholar")
    enable_scihub = "scihub" in admit
    return listed, enable_scihub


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
