"""Prompt → capped collection, OA fetch, miss list, RAG ingest."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..config import Config
from ..fsio import atomic_write_json
from ..mirror import pdf_for_key
from .schemas import CORPUS_SCHEMA, factory_dir, factory_search_window, utc_now

SnowballFn = Callable[[Config, str, str], dict[str, Any]]
GreyFn = Callable[[Config, str, str], dict[str, Any]]
RunFn = Callable[[Config, str], dict[str, Any]]
GapsFn = Callable[[Config, str], list[str]]
IngestFn = Callable[[Config, str], None]
EnsureFn = Callable[[Any, str], str]


class FactoryCollectError(ValueError):
    def __init__(self, message: str, *, code: int = 1):
        super().__init__(message)
        self.code = code


@dataclass
class CollectHooks:
    snowball: SnowballFn | None = None
    grey: GreyFn | None = None
    run_pdfs: RunFn | None = None
    gaps: GapsFn | None = None
    rag_ingest: IngestFn | None = None
    ensure_collection: EnsureFn | None = None
    copy_held: Callable[[Config, str, str], bool] | None = None


@dataclass
class CollectResult:
    collection: str
    held: list[str] = field(default_factory=list)
    held_no_file: list[str] = field(default_factory=list)
    new_parents: list[str] = field(default_factory=list)
    missing_pdfs: list[str] = field(default_factory=list)
    year_min: int | None = None
    year_max: int | None = None
    grey: str = "skipped"
    grey_reason: str = ""
    notes: list[str] = field(default_factory=list)
    fingerprint: str = ""

    def as_card(self) -> dict[str, Any]:
        return {
            "schema": CORPUS_SCHEMA,
            "created_at": utc_now(),
            "collection": self.collection,
            "held_pdfs": list(self.held),
            "held_no_file": list(self.held_no_file),
            "new_parents": list(self.new_parents),
            "missing_pdfs": list(self.missing_pdfs),
            "year_span": [self.year_min, self.year_max],
            "grey": self.grey,
            "grey_reason": self.grey_reason,
            "fingerprint": self.fingerprint,
            "notes": list(self.notes),
            "counts": {
                "held_pdfs": len(self.held),
                "held_no_file": len(self.held_no_file),
                "new_parents": len(self.new_parents),
                "missing_pdfs": len(self.missing_pdfs),
            },
        }


def _default_snowball(cfg: Config, prompt: str, collection: str) -> dict[str, Any]:
    from rich.console import Console

    from ..snowball.command import SnowballRequest, run_search

    request = SnowballRequest(
        gate="auto" if cfg.factory_auto_apply else "dry-run",
        collection=collection,
        fetch_pdfs=False,
        depth=int(cfg.factory_hop_depth),
        max_candidates=factory_search_window(cfg),
        per_hop_limit=int(cfg.factory_per_hop_limit),
        per_hop_rank=str(cfg.factory_per_hop_rank),
        auto_apply_max=int(cfg.factory_cap),
    )
    result = run_search(cfg, prompt, request, console=Console(quiet=True))
    rows: list[dict[str, Any]] = []
    run_dir = getattr(result, "run_dir", None)
    path = Path(run_dir) / "candidates.jsonl" if run_dir else None
    if path and path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return {"run_dir": str(run_dir or ""), "rows": rows}


def _default_grey(cfg: Config, prompt: str, collection: str) -> dict[str, Any]:
    from ..search.run import run_search as grey_search
    from ..search.store import SearchError

    mode = (cfg.factory_grey or "if_configured").strip().lower()
    if mode == "off":
        return {"status": "skipped", "reason": "grey_off", "rows": []}
    if not (cfg.searxng_base_url or "").strip() and mode != "on":
        return {"status": "skipped", "reason": "grey_search_skipped", "rows": []}
    try:
        bundle = grey_search(
            cfg,
            [prompt],
            hosts="",
            filetype="pdf",
            max_hits=cfg.search_max,
            probe=False,
        )
    except SearchError as exc:
        return {
            "status": "skipped",
            "reason": str(exc) or "grey_search_skipped",
            "rows": [],
        }
    rows = list(bundle.get("candidates") or [])
    return {
        "status": "ran",
        "reason": "",
        "rows": rows,
        "apply": cfg.factory_auto_apply,
    }


def _default_run(cfg: Config, collection: str) -> dict[str, Any]:
    del cfg, collection
    return {"ok": True}


def _default_gaps(cfg: Config, collection: str) -> list[str]:
    del cfg, collection
    return []


def _default_ingest(cfg: Config, collection: str) -> None:
    del cfg, collection
    return None


def _split_rows(
    cfg: Config,
    rows: list[dict[str, Any]],
    *,
    cap: int,
) -> tuple[list[str], list[str], list[str], list[int]]:
    held: list[str] = []
    held_no_file: list[str] = []
    new_parents: list[str] = []
    years: list[int] = []
    for row in rows:
        year = row.get("year")
        try:
            if year is not None:
                years.append(int(year))
        except (TypeError, ValueError):
            pass
        status = str(row.get("status") or row.get("kind") or "").lower()
        key = str(
            row.get("item_key") or row.get("exists_match", {}).get("item_key") or ""
        )
        if status in {"exists", "held"} and key:
            if pdf_for_key(cfg.out_dir, key) or row.get("has_pdf"):
                held.append(key)
            else:
                held_no_file.append(key)
            continue
        if status in {"new", ""} or not key:
            if len(new_parents) >= cap:
                continue
            created = str(row.get("created_key") or row.get("item_key") or "")
            if created:
                new_parents.append(created)
            elif key:
                new_parents.append(key)
    return held, held_no_file, new_parents, years


def collect(
    cfg: Config,
    *,
    prompt: str,
    collection: str,
    factory_id: str,
    backend: Any = None,
    hooks: CollectHooks | None = None,
) -> CollectResult:
    hooks = hooks or CollectHooks()
    notes: list[str] = []
    if (cfg.factory_preset or "oa").strip().lower() == "eoi":
        raise FactoryCollectError(
            "[factory].preset eoi needs a campus login and is refused unattended"
        )
    ensure = hooks.ensure_collection
    if ensure and backend is not None:
        ensure(backend, collection)
    elif backend is not None and hasattr(backend, "ensure_collection_path"):
        backend.ensure_collection_path(collection)

    snowball = hooks.snowball or _default_snowball
    pack = snowball(cfg, prompt, collection)
    rows = list(pack.get("rows") or [])

    grey_fn = hooks.grey if hooks.grey is not None else _default_grey
    grey_pack = grey_fn(cfg, prompt, collection)
    grey_status = str(grey_pack.get("status") or "skipped")
    grey_reason = str(grey_pack.get("reason") or "")
    if grey_status == "ran":
        extra = list(grey_pack.get("rows") or [])
        remaining = max(
            0,
            int(cfg.factory_cap)
            - sum(1 for r in rows if str(r.get("status") or "").lower() == "new"),
        )
        for row in extra:
            if remaining <= 0:
                break
            if str(row.get("status") or "new").lower() == "new":
                remaining -= 1
            rows.append(row)
    else:
        if not grey_reason:
            grey_reason = "grey_search_skipped"
        notes.append(grey_reason)

    held, held_no_file, new_parents, years = _split_rows(
        cfg, rows, cap=int(cfg.factory_cap)
    )
    copy_fn = hooks.copy_held
    if copy_fn:
        for key in list(held):
            copy_fn(cfg, collection, key)

    run_fn = hooks.run_pdfs or _default_run
    run_fn(cfg, collection)

    gaps_fn = hooks.gaps or _default_gaps
    missing = list(gaps_fn(cfg, collection) or [])

    ingest_fn = hooks.rag_ingest or _default_ingest
    ingest_fn(cfg, collection)

    keys = sorted(set(held) | set(held_no_file) | set(new_parents))
    fingerprint = _fingerprint(keys)
    result = CollectResult(
        collection=collection,
        held=held,
        held_no_file=held_no_file,
        new_parents=new_parents,
        missing_pdfs=missing,
        year_min=min(years) if years else None,
        year_max=max(years) if years else None,
        grey=grey_status,
        grey_reason=grey_reason,
        notes=notes,
        fingerprint=fingerprint,
    )
    dest = factory_dir(cfg, factory_id)
    dest.mkdir(parents=True, exist_ok=True)
    atomic_write_json(dest / "corpus.json", result.as_card())
    return result


def _fingerprint(keys: list[str]) -> str:
    import hashlib

    blob = "\n".join(keys).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:16]
