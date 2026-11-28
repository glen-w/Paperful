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
from .queries import QueryPack, distill_queries
from .schemas import CORPUS_SCHEMA, factory_dir, factory_search_window, utc_now


def _factory_console():
    """Same Rich console the CLI uses. Quiet under pytest capture."""
    import os

    from rich.console import Console

    if os.environ.get("PYTEST_CURRENT_TEST"):
        return Console(quiet=True)
    from ..cli_runtime import console

    return console


SnowballFn = Callable[[Config, str, str], dict[str, Any]]
GreyFn = Callable[[Config, str, str], dict[str, Any]]
DistillFn = Callable[[Config, str], QueryPack]
RunFn = Callable[[Config, str], dict[str, Any]]
GapsFn = Callable[[Config, str], list[str]]
IngestFn = Callable[[Config, str], None]
EnsureFn = Callable[[Any, str], str]


class FactoryCollectError(ValueError):
    def __init__(self, message: str, *, code: int = 1):
        super().__init__(message)
        self.code = code


class FactoryCollectInterrupt(Exception):
    """Ctrl-C during OA fetch; cursor already records collect_run."""

    def __init__(self, message: str = "collect_run interrupted"):
        super().__init__(message)
        self.code = 130


@dataclass
class CollectHooks:
    snowball: SnowballFn | None = None
    grey: GreyFn | None = None
    distill: DistillFn | None = None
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
    indexed_keys: list[str] = field(default_factory=list)
    methods_passages: bool = False
    precedent_held: list[str] = field(default_factory=list)
    public_metadata_dois: list[str] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)
    answered: list[dict[str, Any]] = field(default_factory=list)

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
            "indexed_keys": list(self.indexed_keys),
            "methods_passages": self.methods_passages,
            "precedent_held": list(self.precedent_held),
            "public_metadata_dois": list(self.public_metadata_dois),
            "questions": list(self.questions),
            "answered": list(self.answered),
        }


def result_from_card(card: dict[str, Any]) -> CollectResult:
    span = list(card.get("year_span") or [None, None])
    year_min = span[0] if span else None
    year_max = span[1] if len(span) > 1 else None
    return CollectResult(
        collection=str(card.get("collection") or ""),
        held=list(card.get("held_pdfs") or []),
        held_no_file=list(card.get("held_no_file") or []),
        new_parents=list(card.get("new_parents") or []),
        missing_pdfs=list(card.get("missing_pdfs") or []),
        year_min=int(year_min) if year_min is not None else None,
        year_max=int(year_max) if year_max is not None else None,
        grey=str(card.get("grey") or "skipped"),
        grey_reason=str(card.get("grey_reason") or ""),
        notes=list(card.get("notes") or []),
        fingerprint=str(card.get("fingerprint") or ""),
    )


def _scope_keys(backend: Any, collection: str) -> set[str]:
    if backend is None:
        return set()
    from ..scope import load_scope

    try:
        scoped = load_scope(backend, collections=[collection])
    except Exception:
        return set()
    return {it.key for it in scoped.items if getattr(it, "key", None)}


def _row_year(row: dict[str, Any]) -> int | None:
    biblio = row.get("biblio") if isinstance(row.get("biblio"), dict) else {}
    year = biblio.get("year") if biblio else None
    if year is None:
        year = row.get("year")
    try:
        return int(year) if year is not None else None
    except (TypeError, ValueError):
        return None


def _row_exists_key(row: dict[str, Any]) -> str:
    match = row.get("exists_match")
    if isinstance(match, dict) and match.get("item_key"):
        return str(match["item_key"]).strip()
    return str(row.get("item_key") or "").strip()


def _item_has_pdf(cfg: Config, backend: Any, key: str, row: dict[str, Any]) -> bool:
    if pdf_for_key(cfg.out_dir, key) or row.get("has_pdf"):
        return True
    if backend is None or not key:
        return False
    try:
        item = backend.get_item(key)
    except Exception:
        return False
    return bool(item is not None and getattr(item, "has_pdf", False))


def _row_identity(row: dict[str, Any]) -> str:
    ids = row.get("ids") if isinstance(row.get("ids"), dict) else {}
    doi = str((ids or {}).get("doi") or row.get("doi") or "").strip().lower()
    if doi:
        return f"doi:{doi}"
    oa = str((ids or {}).get("openalex") or row.get("openalex_id") or "").strip()
    if oa:
        return f"openalex:{oa}"
    created = str(row.get("created_key") or "").strip()
    if created:
        return f"key:{created}"
    exists = _row_exists_key(row)
    if exists:
        return f"key:{exists}"
    return ""


def _merge_candidate_rows(
    batches: list[list[dict[str, Any]]], *, window: int
) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()
    for batch in batches:
        for row in batch:
            ident = _row_identity(row)
            if ident and ident in seen:
                continue
            if ident:
                seen.add(ident)
            merged.append(row)
            if window > 0 and len(merged) >= window:
                return merged
    return merged


def _load_candidates(run_dir: Any) -> list[dict[str, Any]]:
    path = Path(run_dir) / "candidates.jsonl" if run_dir else None
    if not path or not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def _count_new_parents(rows: list[dict[str, Any]]) -> int:
    keys: list[str] = []
    for row in rows:
        status = str(row.get("status") or row.get("kind") or "").lower()
        created = str(row.get("created_key") or "").strip()
        if status in {"new", ""} and created:
            keys.append(created)
    return len(dict.fromkeys(keys))


def _run_multi_snowball(
    cfg: Config, pack: QueryPack, collection: str
) -> dict[str, Any]:
    from ..snowball.command import SnowballRequest, run_search

    queries = [q for q in (pack.queries or []) if str(q).strip()]
    if not queries:
        queries = [pack.core or pack.prompt]
    queries = [str(q).strip() for q in queries if str(q).strip()]
    if not queries:
        return {"run_dir": "", "rows": [], "run_dirs": []}

    core = (pack.core or queries[0]).strip()
    window = factory_search_window(cfg)
    cap = int(cfg.factory_cap)
    remaining = cap
    batches: list[list[dict[str, Any]]] = []
    run_dirs: list[str] = []
    console = _factory_console()

    for query in queries:
        if window > 0 and len(_merge_candidate_rows(batches, window=0)) >= window:
            break
        gate = "auto" if cfg.factory_auto_apply and remaining > 0 else "dry-run"
        request = SnowballRequest(
            gate=gate,
            collection=collection,
            fetch_pdfs=False,
            depth=int(cfg.factory_hop_depth),
            max_candidates=window,
            per_hop_limit=int(cfg.factory_per_hop_limit),
            per_hop_rank=str(cfg.factory_per_hop_rank),
            auto_apply_max=remaining if gate == "auto" else 0,
            dedupe_after="off",
            cites_query=core,
        )
        result = run_search(cfg, query, request, console=console)
        run_dir = getattr(result, "run_dir", None)
        if run_dir:
            run_dirs.append(str(run_dir))
        rows = _load_candidates(run_dir)
        batches.append(rows)
        if gate == "auto":
            remaining = max(
                0, cap - _count_new_parents(_merge_candidate_rows(batches, window=0))
            )

    merged = _merge_candidate_rows(batches, window=window)
    return {
        "run_dir": run_dirs[-1] if run_dirs else "",
        "run_dirs": run_dirs,
        "rows": merged,
    }


def _default_grey(
    cfg: Config,
    queries: list[str],
    collection: str,
    *,
    backend: Any = None,
    remaining: int = 0,
) -> dict[str, Any]:
    from ..search.apply import apply_candidates, mark_exists
    from ..search.run import run_search as grey_search
    from ..search.store import SearchError

    log = _factory_console()
    mode = (cfg.factory_grey or "if_configured").strip().lower()
    if mode == "off":
        log.print("[dim]grey search off[/]")
        return {"status": "skipped", "reason": "grey_off", "rows": [], "keys": []}
    if not (cfg.searxng_base_url or "").strip() and mode != "on":
        log.print("[dim]grey search skipped (SearXNG unset)[/]")
        return {
            "status": "skipped",
            "reason": "grey_search_skipped",
            "rows": [],
            "keys": [],
        }
    terms = [str(q).strip() for q in queries if str(q).strip()]
    if not terms:
        return {
            "status": "skipped",
            "reason": "grey_search_skipped",
            "rows": [],
            "keys": [],
        }
    try:
        log.print(f"factory: grey search {terms!r}")
        bundle = grey_search(
            cfg,
            terms,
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
            "keys": [],
        }
    rows = list(bundle.get("candidates") or [])
    if backend is not None:
        mark_exists(cfg, rows, backend=backend)
    keys: list[str] = []
    if cfg.factory_auto_apply and remaining > 0 and backend is not None:
        sliced = [row for row in rows if str(row.get("status") or "") == "new"][
            :remaining
        ]
        if sliced:
            applied = apply_candidates(cfg, sliced, collection, backend=backend)
            keys = [str(k) for k in (applied.get("keys") or []) if k]
    return {"status": "ran", "reason": "", "rows": rows, "keys": keys}


def _default_run(cfg: Config, collection: str, backend: Any) -> dict[str, Any]:  # pragma: no cover
    from ..catalogue import items_without_stored_pdf
    from ..cli_runtime import _flush, _source_list
    from ..pipeline import Pipeline
    from ..routing import with_camofox_lane, with_recover_lane
    from ..scope import load_scope
    from ..store import Manifest

    if backend is None:
        return {"ok": True, "todo": 0}
    scoped = load_scope(backend, collections=[collection]).items
    lacking = items_without_stored_pdf(scoped)
    manifest = Manifest(cfg.manifest_path)
    todo = [it for it in lacking if manifest.should_process(it.key, False)]
    sources = _source_list(cfg, None, False, preset="oa")
    sources = with_recover_lane(cfg, sources, during_run=False)
    sources = with_camofox_lane(cfg, sources, during_run=False)
    from .. import cli_runtime as cli_mod

    live = _factory_console()
    pipe = Pipeline(
        cfg,
        manifest,
        live,
        sources=sources,
        attacher=backend
        if getattr(backend, "supports_write", lambda: False)()
        else None,
        try_all=None,
    )
    with cli_mod._item_progress() as progress:
        task_id = progress.add_task("Fetching PDFs", total=len(todo))
        pipe.progress = lambda: progress.advance(task_id)
        pipe.live_progress = progress
        try:
            pipe.run(todo)
        except KeyboardInterrupt:
            pipe.stop()
            pipe.live_progress = None
            raise
        pipe.live_progress = None
    if pipe._stop.is_set():
        raise KeyboardInterrupt
    _flush(backend)
    return {"ok": True, "todo": len(todo)}


def _default_gaps(cfg: Config, collection: str, backend: Any) -> list[str]:
    if backend is None:
        return []
    from ..scope import load_scope

    missing: list[str] = []
    for item in load_scope(backend, collections=[collection]).items:
        key = str(item.key)
        if not getattr(item, "has_pdf", False) and not pdf_for_key(cfg.out_dir, key):
            missing.append(key)
    return sorted(set(missing))


def _default_ingest(cfg: Config, collection: str) -> None:  # pragma: no cover
    from .. import cli_runtime as cli_mod
    from ..rag.ingest import ingest_entries, select_entries

    entries = select_entries(cfg, collections=[collection])
    with cli_mod._item_progress() as progress:
        ingest_entries(
            cfg,
            entries,
            track=cli_mod._track(progress, "Indexing new PDFs"),
            ocr_track=cli_mod._track(progress, "Running OCR"),
        )


def _file_exists_into_collection(
    backend: Any, collection: str, keys: list[str]
) -> None:
    if backend is None or not keys:
        return
    from ..collections_add import apply_adds, classify_rows

    col_key = backend.ensure_collection_path(collection)
    batch = classify_rows(
        keys, backend, collection_key=col_key, collection_path=collection
    )
    apply_adds(backend, batch, col_key)


def _copy_held_pdfs(cfg: Config, backend: Any, keys: list[str]) -> None:
    if backend is None or not keys:
        return
    from .. import cli_runtime as cli_mod
    from ..sync import SyncStats, copy_pdfs

    with cli_mod._item_progress() as progress:
        copy_pdfs(
            cfg,
            backend,
            keys,
            SyncStats(),
            track=cli_mod._track(progress, "Copying PDFs"),
        )


def _split_rows(
    cfg: Config,
    rows: list[dict[str, Any]],
    *,
    cap: int,
    backend: Any = None,
) -> tuple[list[str], list[str], list[str], list[int]]:
    held: list[str] = []
    held_no_file: list[str] = []
    new_parents: list[str] = []
    years: list[int] = []
    for row in rows:
        year = _row_year(row)
        if year is not None:
            years.append(year)
        status = str(row.get("status") or row.get("kind") or "").lower()
        key = _row_exists_key(row)
        if status in {"exists", "held"} and key:
            if _item_has_pdf(cfg, backend, key, row):
                held.append(key)
            else:
                held_no_file.append(key)
            continue
        if status in {"new", ""}:
            if len(new_parents) >= cap:
                continue
            created = str(row.get("created_key") or "").strip()
            if created:
                new_parents.append(created)
    return held, held_no_file, new_parents, years


def _needs_library(hooks: CollectHooks, backend: Any) -> bool:
    if backend is not None:
        return False
    return any(
        getattr(hooks, name) is None
        for name in ("snowball", "grey", "run_pdfs", "gaps", "rag_ingest")
    )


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
    if _needs_library(hooks, backend):
        from ..catalogue import open_library
        from ..cli_runtime import _spinner
        from ..library import mirrored

        with _spinner("Connecting to library scope…"):
            backend = mirrored(cfg, open_library(cfg))

    ensure = hooks.ensure_collection
    if ensure and backend is not None:
        ensure(backend, collection)
    elif backend is not None and hasattr(backend, "ensure_collection_path"):
        backend.ensure_collection_path(collection)

    before_keys = _scope_keys(backend, collection)

    from ..snowball.command import SnowballError

    log = _factory_console()
    distill = hooks.distill or distill_queries
    query_pack = distill(cfg, prompt)
    dest = factory_dir(cfg, factory_id)
    dest.mkdir(parents=True, exist_ok=True)
    queries_path = dest / "queries.json"
    atomic_write_json(queries_path, query_pack.as_dict())
    log.print(
        f"factory {factory_id}: queries · core={query_pack.core!r} · "
        f"{len(query_pack.queries)} terms ({query_pack.mode})"
    )
    notes.append(f"queries:{query_pack.mode}:{len(query_pack.queries)}")
    notes.extend(str(n) for n in (query_pack.notes or []) if n)

    def _snowball_default(c: Config, _prompt: str, coll: str) -> dict[str, Any]:
        return _run_multi_snowball(c, query_pack, coll)

    snowball = hooks.snowball or _snowball_default
    log.print(f"factory {factory_id}: snowball → {collection}")
    try:
        pack = snowball(cfg, prompt, collection)
    except SnowballError as exc:
        held_already = bool(before_keys)
        if held_already:
            notes.append("snowball_partial_or_skipped")
            pack = {"rows": [], "run_dir": ""}
        else:
            raise FactoryCollectError(str(exc), code=1) from exc
    rows = list(pack.get("rows") or [])

    remaining = max(
        0,
        int(cfg.factory_cap)
        - sum(1 for r in rows if str(r.get("status") or "").lower() == "new"),
    )
    if hooks.grey is not None:
        grey_pack = hooks.grey(cfg, prompt, collection)
    else:
        grey_pack = _default_grey(
            cfg,
            list(query_pack.queries or []),
            collection,
            backend=backend,
            remaining=remaining,
        )
    grey_status = str(grey_pack.get("status") or "skipped")
    grey_reason = str(grey_pack.get("reason") or "")
    grey_keys = [str(k) for k in (grey_pack.get("keys") or []) if k]
    if grey_status == "ran":
        extra = list(grey_pack.get("rows") or [])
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
        cfg, rows, cap=int(cfg.factory_cap), backend=backend
    )
    after_keys = _scope_keys(backend, collection)
    for key in sorted(after_keys - before_keys):
        if key not in new_parents and len(new_parents) < int(cfg.factory_cap):
            new_parents.append(key)
    for key in grey_keys:
        if key not in new_parents and len(new_parents) < int(cfg.factory_cap):
            new_parents.append(key)

    exists_keys = list(dict.fromkeys([*held, *held_no_file]))
    _file_exists_into_collection(backend, collection, exists_keys)

    copy_fn = hooks.copy_held
    missing_on_mirror = [
        key for key in exists_keys if not pdf_for_key(cfg.out_dir, key)
    ]
    if copy_fn:
        for key in list(held):
            copy_fn(cfg, collection, key)
    else:
        _copy_held_pdfs(cfg, backend, missing_on_mirror)

    try:
        log.print(f"factory {factory_id}: run (PDFs)")
        if hooks.run_pdfs is not None:
            hooks.run_pdfs(cfg, collection)
        else:
            _default_run(cfg, collection, backend)
    except KeyboardInterrupt as exc:
        from contextlib import suppress

        from .cursor import FactoryCursorError, load_cursor, set_stage

        with suppress(FactoryCursorError):
            cursor = load_cursor(cfg, factory_id)
            set_stage(cfg, cursor, stage="collect_run", status="interrupted")
        raise FactoryCollectInterrupt() from exc

    if hooks.gaps is not None:
        missing = list(hooks.gaps(cfg, collection) or [])
    else:
        missing = list(_default_gaps(cfg, collection, backend) or [])

    log.print(f"factory {factory_id}: rag ingest")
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
    from .enrich import enrich_corpus, live_collection_fingerprint

    enrich_corpus(cfg, prompt=prompt, collection=collection, result=result)
    try:
        live = live_collection_fingerprint(cfg, collection)
        if result.indexed_keys:
            result.fingerprint = live
    except Exception as exc:
        result.notes.append(f"fingerprint_live_skipped:{exc}")
    dest.mkdir(parents=True, exist_ok=True)
    atomic_write_json(dest / "corpus.json", result.as_card())
    return result


def _fingerprint(keys: list[str]) -> str:
    import hashlib

    blob = "\n".join(keys).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:16]
