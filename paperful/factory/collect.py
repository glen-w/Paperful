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
from .schemas import (
    CORPUS_SCHEMA,
    admit_canonical,
    factory_dir,
    factory_search_window,
    parse_admit,
    sources_for_admit,
    utc_now,
)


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
    grey_review: list[str] = field(default_factory=list)
    admit: str = "oa"
    fetch_sources: list[str] = field(default_factory=list)
    held_by_label: dict[str, int] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    fingerprint: str = ""
    indexed_keys: list[str] = field(default_factory=list)
    methods_passages: bool = False
    precedent_held: list[str] = field(default_factory=list)
    public_metadata_dois: list[str] = field(default_factory=list)
    public_metadata_keys: list[str] = field(default_factory=list)
    excluded_synthetic_keys: list[str] = field(default_factory=list)
    deduplicated_keys: dict[str, str] = field(default_factory=dict)
    metadata_warnings: list[str] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)
    answered: list[dict[str, Any]] = field(default_factory=list)
    snowball_screened_out: int = 0
    recency_year: int | None = None
    stage_timings: dict[str, float] = field(default_factory=dict)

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
            "grey_review": list(self.grey_review),
            "admit": self.admit,
            "fetch_sources": list(self.fetch_sources),
            "fingerprint": self.fingerprint,
            "notes": list(self.notes),
            "counts": {
                "held_pdfs": len(self.held),
                "held_no_file": len(self.held_no_file),
                "new_parents": len(self.new_parents),
                "missing_pdfs": len(self.missing_pdfs),
                "held_by_label": dict(self.held_by_label),
                "grey_review": len(self.grey_review),
                "excluded_synthetic": len(self.excluded_synthetic_keys),
                "deduplicated": len(self.deduplicated_keys),
                "snowball_screened_out": int(self.snowball_screened_out),
            },
            "indexed_keys": list(self.indexed_keys),
            "methods_passages": self.methods_passages,
            "precedent_held": list(self.precedent_held),
            "public_metadata_dois": list(self.public_metadata_dois),
            "public_metadata_keys": list(self.public_metadata_keys),
            "excluded_synthetic_keys": list(self.excluded_synthetic_keys),
            "deduplicated_keys": dict(self.deduplicated_keys),
            "metadata_warnings": list(self.metadata_warnings),
            "questions": list(self.questions),
            "answered": list(self.answered),
            "recency_year": self.recency_year,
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
        grey_review=list(card.get("grey_review") or []),
        admit=str(card.get("admit") or "oa"),
        fetch_sources=list(card.get("fetch_sources") or []),
        held_by_label=dict((card.get("counts") or {}).get("held_by_label") or {}),
        notes=list(card.get("notes") or []),
        fingerprint=str(card.get("fingerprint") or ""),
        indexed_keys=list(card.get("indexed_keys") or []),
        methods_passages=bool(card.get("methods_passages")),
        precedent_held=list(card.get("precedent_held") or []),
        public_metadata_dois=list(card.get("public_metadata_dois") or []),
        public_metadata_keys=list(card.get("public_metadata_keys") or []),
        excluded_synthetic_keys=list(card.get("excluded_synthetic_keys") or []),
        deduplicated_keys=dict(card.get("deduplicated_keys") or {}),
        metadata_warnings=list(card.get("metadata_warnings") or []),
        questions=list(card.get("questions") or []),
        answered=list(card.get("answered") or []),
        snowball_screened_out=int(
            (card.get("counts") or {}).get("snowball_screened_out") or 0
        ),
        recency_year=(
            int(card["recency_year"])
            if card.get("recency_year") not in (None, "")
            else None
        ),
    )


def _held_by_label(cfg: Config, keys: list[str]) -> dict[str, int]:
    from ..fetch_wins import load_wins, wins_path
    from ..provenance import provenance_label

    wanted = {str(k) for k in keys if k}
    if not wanted:
        return {}
    counts: dict[str, int] = {}
    seen: set[str] = set()
    for row in load_wins(wins_path(cfg)):
        key = str(row.get("item_key") or "")
        if key not in wanted or key in seen:
            continue
        seen.add(key)
        label = provenance_label(
            str(row.get("source") or ""),
            playbook=str(row.get("playbook") or "") or None,
        )
        family = label.split(":", 1)[0] if ":" in label else (label or "web")
        counts[family] = counts.get(family, 0) + 1
    return counts


def _admit_fetch_meta(cfg: Config) -> tuple[str, list[str], list[str]]:
    """Canonical admit string, intended fetch list, extra notes."""
    from ..cli_runtime import _source_list
    from ..routing import with_author_site_lane, with_serpapi_lane

    admit_set = parse_admit(cfg.factory_admit)
    label = admit_canonical(admit_set)
    names, enable_scihub = sources_for_admit(admit_set)
    listed = _source_list(cfg, ",".join(names), enable_scihub)
    listed = with_author_site_lane(cfg, with_serpapi_lane(cfg, listed))
    notes: list[str] = []
    if "campus" in admit_set and not (cfg.ezproxy_base or "").strip():
        notes.append("ezproxy_skipped")
    if "author_site" in admit_set:
        from ..twenty import author_site_lane_wanted

        if not author_site_lane_wanted(cfg):
            notes.append("author_site_unconfigured")
    if "scholar" in admit_set and "scholar" not in listed:
        notes.append("scholar_unconfigured")
    if "scihub" in admit_set and "scihub" not in listed:
        notes.append("scihub_unconfigured")
    return label, listed, notes


def _refuse_bare_eoi(cfg: Config) -> None:
    preset = (cfg.factory_preset or "oa").strip().lower()
    if preset != "eoi":
        return
    admit_set = parse_admit(cfg.factory_admit)
    if "campus" not in admit_set:
        raise FactoryCollectError(
            "[factory].preset eoi needs campus admit (admit campus or all) "
            "and is refused unattended without it"
        )


def _scope_keys(backend: Any, collection: str) -> set[str]:
    if backend is None:
        return set()
    from ..scope import load_scope

    try:
        scoped = load_scope(backend, collections=[collection])
    except Exception as exc:
        if "ambiguous" in str(exc).lower():
            raise FactoryCollectError(str(exc), code=2) from exc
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


def _newest_snowball_run_dir(cfg: Config) -> Path | None:
    root = cfg.state_dir / "snowball"
    if not root.is_dir():
        return None
    best: Path | None = None
    best_mtime = -1.0
    for child in root.iterdir():
        if not child.is_dir():
            continue
        cand = child / "candidates.jsonl"
        if not cand.is_file():
            continue
        mtime = cand.stat().st_mtime
        if mtime > best_mtime:
            best_mtime = mtime
            best = child
    return best


def _merge_scope_into_held(
    cfg: Config,
    backend: Any,
    collection: str,
    held: list[str],
    held_no_file: list[str],
    years: list[int],
) -> tuple[list[str], list[str], list[int]]:
    if backend is None:
        return held, held_no_file, years
    from ..scope import load_scope

    try:
        scoped = load_scope(backend, collections=[collection])
    except Exception:
        return held, held_no_file, years
    seen = set(held) | set(held_no_file)
    for item in scoped.items:
        key = str(getattr(item, "key", "") or "")
        if not key or key in seen:
            continue
        seen.add(key)
        y = getattr(item, "year", None)
        if y is not None:
            try:
                years.append(int(y))
            except (TypeError, ValueError):
                pass
        if _item_has_pdf(cfg, backend, key, {}):
            held.append(key)
        else:
            held_no_file.append(key)
    return held, held_no_file, years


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


def candidate_relevance_score(row: dict[str, Any], pack: QueryPack) -> float:
    """Lexical relevance of a snowball/grey candidate against the distilled query pack."""
    from .genre import prompt_fit_tokens

    bib_raw = row.get("biblio")
    bib: dict[str, Any] = bib_raw if isinstance(bib_raw, dict) else {}
    title = str(row.get("title") or bib.get("title") or "").strip()
    abstract = str(row.get("abstract") or bib.get("abstract") or "").strip()
    if not title:
        # Fixture / created stubs without title metadata pass through untouched.
        return 1.0
    hay = f"{title} {abstract}".lower()
    core = (pack.core or "").strip().lower()
    if core and len(core) >= 4 and core in hay:
        return 1.0
    core_tokens = prompt_fit_tokens(pack.core or "")
    all_tokens = prompt_fit_tokens(
        " ".join([pack.core or "", *(pack.queries or []), pack.prompt or ""])
    )
    if not all_tokens:
        return 1.0
    doc_tokens = prompt_fit_tokens(hay)
    if not doc_tokens:
        return 0.0
    if core_tokens and (core_tokens & doc_tokens):
        base = 0.35
    else:
        base = 0.0
    overlap = len(all_tokens & doc_tokens) / max(1, min(len(all_tokens), 6))
    return min(1.0, base + overlap)


def filter_relevant_candidates(
    rows: list[dict[str, Any]],
    pack: QueryPack,
    *,
    min_relevance: float = 0.25,
) -> tuple[list[dict[str, Any]], int]:
    """Filter off-topic ``status=='new'`` candidates before spending ``factory.cap`` slots."""
    if min_relevance <= 0:
        return list(rows), 0
    kept: list[dict[str, Any]] = []
    screened_out = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        status = str(row.get("status") or "").lower()
        already_created = bool(
            str(row.get("created_key") or row.get("item_key") or "").strip()
        )
        if status != "new" or already_created:
            kept.append(row)
            continue
        if candidate_relevance_score(row, pack) >= min_relevance:
            kept.append(row)
        else:
            screened_out += 1
    return kept, screened_out


def _apply_capped_snowball_queue(
    cfg: Config,
    run_dir: Path,
    pack: QueryPack,
    request: Any,
    *,
    cap: int,
    min_relevance: float,
    console: Any,
) -> None:
    """When ``gate=auto`` aborts on ``auto_apply_max``, apply the top ``cap`` relevant new rows."""
    if cap <= 0:
        return
    from ..snowball.command import run_apply
    from ..snowball.queue import load_queue, rewrite_candidates

    try:
        dest, q_rows = load_queue(cfg.state_dir, run_dir.name)
    except Exception:
        return
    eligible: list[tuple[tuple[float, float, int, int], Any]] = []
    for r in q_rows:
        if r.status != "new" or r.keep is False:
            continue
        rel = candidate_relevance_score(r.to_dict(), pack)
        if min_relevance > 0 and rel < min_relevance:
            continue
        bib = r.biblio if isinstance(r.biblio, dict) else {}
        cites = int(bib.get("cited_by_count") or 0)
        year = int(bib.get("year") or 0)
        eligible.append(((rel, float(r.score or 0.0), cites, year), r))
    if not eligible:
        return
    eligible.sort(key=lambda pair: pair[0], reverse=True)
    chosen = {id(r) for _, r in eligible[:cap]}
    for r in q_rows:
        if id(r) in chosen:
            r.keep = True
        elif r.keep is True:
            r.keep = False
    rewrite_candidates(dest, q_rows)
    try:
        run_apply(cfg, run_dir.name, request, console=console)
    except Exception as exc:
        console.print(f"[yellow]snowball capped apply skipped ({exc})[/]")


def _run_multi_snowball(
    cfg: Config, pack: QueryPack, collection: str
) -> dict[str, Any]:
    from ..snowball.command import SnowballRequest, SnowballError, run_search

    queries = [q for q in (pack.queries or []) if str(q).strip()]
    if not queries:
        queries = [pack.core or pack.prompt]
    queries = [str(q).strip() for q in queries if str(q).strip()]
    if not queries:
        return {"run_dir": "", "rows": [], "run_dirs": []}

    core = (pack.core or queries[0]).strip()
    window = factory_search_window(cfg)
    n_queries = len(queries)
    per_query_window = (
        max(50, (window + n_queries - 1) // n_queries)
        if window > 0 and n_queries > 1
        else window
    )
    cap = int(cfg.factory_cap)
    remaining = cap
    batches: list[list[dict[str, Any]]] = []
    run_dirs: list[str] = []
    console = _factory_console()
    admit_set = parse_admit(cfg.factory_admit)
    want_author_preflight = "author_site" in admit_set

    for query in queries:
        if window > 0 and len(_merge_candidate_rows(batches, window=0)) >= window:
            break
        gate = "auto" if cfg.factory_auto_apply and remaining > 0 else "dry-run"
        min_rel = float(getattr(cfg, "factory_collect_min_relevance", 0.25) or 0.0)
        request = SnowballRequest(
            gate=gate,
            collection=collection,
            fetch_pdfs=False,
            depth=int(cfg.factory_hop_depth),
            max_candidates=per_query_window,
            per_hop_limit=int(cfg.factory_per_hop_limit),
            per_hop_rank=str(cfg.factory_per_hop_rank),
            auto_apply_max=remaining if gate == "auto" else 0,
            dedupe_after="off",
            cites_query=core,
            author_site_preflight=want_author_preflight,
            keyword_min_score=min_rel if min_rel > 0 else None,
        )
        aborted_cap = False
        try:
            result = run_search(cfg, query, request, console=console)
        except SnowballError as exc:
            console.print(f"[yellow]{exc}[/]")
            aborted_cap = "auto_apply_max" in str(exc)
            result = None
        run_dir = getattr(result, "run_dir", None) if result is not None else None
        if not run_dir:
            run_dir = _newest_snowball_run_dir(cfg)
        if run_dir:
            run_dirs.append(str(run_dir))
            if aborted_cap and gate == "auto" and remaining > 0:
                per_query_cap = (
                    min(remaining, max(1, (cap + n_queries - 1) // n_queries))
                    if n_queries > 1
                    else remaining
                )
                _apply_capped_snowball_queue(
                    cfg,
                    Path(run_dir),
                    pack,
                    request,
                    cap=per_query_cap,
                    min_relevance=min_rel,
                    console=console,
                )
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
    factory_id: str = "",
    query_pack: QueryPack | None = None,
) -> dict[str, Any]:
    from ..search.apply import apply_candidates, mark_exists
    from ..search.rank import normalize_filetype
    from ..search.run import merge_search_bundles, run_search as grey_search
    from ..search.store import SearchError
    from ..search.watch import append_inbox, save_watch

    log = _factory_console()
    mode = (cfg.factory_grey or "if_configured").strip().lower()
    if mode == "off":
        log.print("[dim]grey search off[/]")
        return {
            "status": "skipped",
            "reason": "grey_off",
            "rows": [],
            "keys": [],
            "review": [],
        }
    if not (cfg.searxng_base_url or "").strip() and mode != "on":
        log.print("[dim]grey search skipped (SearXNG unset)[/]")
        return {
            "status": "skipped",
            "reason": "grey_search_skipped",
            "rows": [],
            "keys": [],
            "review": [],
        }
    terms = [str(q).strip() for q in queries if str(q).strip()]
    if not terms:
        return {
            "status": "skipped",
            "reason": "grey_search_skipped",
            "rows": [],
            "keys": [],
            "review": [],
        }
    file_kind = normalize_filetype(
        getattr(cfg, "factory_grey_filetype", None) or "both"
    )
    bundles: list[dict[str, Any]] = []
    try:
        for query in terms:
            log.print(f"factory: grey search {query!r}")
            bundles.append(
                grey_search(
                    cfg,
                    [query],
                    hosts="",
                    filetype=file_kind,
                    max_hits=cfg.search_max,
                    probe=cfg.search_probe,
                )
            )
    except SearchError as exc:
        return {
            "status": "skipped",
            "reason": str(exc) or "grey_search_skipped",
            "rows": [],
            "keys": [],
            "review": [],
        }
    bundle = merge_search_bundles(bundles)
    summary = bundle.get("summary") or {}
    if summary.get("engine_suspended"):
        return {
            "status": "skipped",
            "reason": "engine_suspended",
            "rows": [],
            "keys": [],
            "review": [],
        }
    rows = list(bundle.get("candidates") or [])
    if backend is not None:
        mark_exists(cfg, rows, backend=backend)
    review = [row for row in rows if str(row.get("status") or "") == "review"]
    watch_name = ""
    if review and factory_id:
        watch_name = f"factory-{factory_id}"[:100]
        try:
            save_watch(
                cfg,
                watch_name,
                terms=terms[:1],
                filetype=file_kind,
                interval_days=0,
            )
            append_inbox(cfg, watch_name, review)
        except SearchError as exc:
            log.print(f"[dim]grey review inbox skipped ({exc})[/]")
            watch_name = ""
    keys: list[str] = []
    screened_grey = 0
    if cfg.factory_auto_apply and remaining > 0 and backend is not None:
        new_rows = [row for row in rows if str(row.get("status") or "") == "new"]
        if query_pack is not None:
            new_rows, screened_grey = filter_relevant_candidates(
                new_rows,
                query_pack,
                min_relevance=float(
                    getattr(cfg, "factory_collect_min_relevance", 0.25) or 0.0
                ),
            )
        sliced = new_rows[:remaining]
        if sliced:
            applied = apply_candidates(cfg, sliced, collection, backend=backend)
            keys = [str(k) for k in (applied.get("keys") or []) if k]
    return {
        "status": "ran",
        "reason": "",
        "rows": rows,
        "keys": keys,
        "review": [str(r.get("url") or "") for r in review if r.get("url")],
        "watch": watch_name,
        "screened_out": screened_grey,
    }


def _camofox_healthy(cfg: Config) -> bool:
    """Fast preflight check so a broken Camofox server does not fail 50+ items serially."""
    base = str(getattr(cfg, "camofox_base_url", "") or "").strip().rstrip("/")
    if not base:
        return False
    try:
        from ..http import client as http_client

        with http_client(
            timeout=2.0, follow_redirects=False, guard=False, retries=0
        ) as http:
            resp = http.get(f"{base}/health")
            if resp.status_code >= 500:
                return False
            tab_probe = http.post(f"{base}/tabs", json={"url": "about:blank"})
            if tab_probe.status_code >= 500:
                return False
            if tab_probe.status_code < 300:
                from contextlib import suppress

                with suppress(Exception):
                    tid = (tab_probe.json() or {}).get("id") or (
                        tab_probe.json() or {}
                    ).get("tab_id")
                    if tid:
                        http.delete(f"{base}/tabs/{tid}")
        return True
    except Exception:
        return False


def _default_run(
    cfg: Config, collection: str, backend: Any
) -> dict[str, Any]:  # pragma: no cover
    from ..catalogue import items_without_stored_pdf
    from ..cli_runtime import _flush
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
    _admit, sources, _notes = _admit_fetch_meta(cfg)
    sources = with_recover_lane(cfg, sources, during_run=False)
    sources = with_camofox_lane(cfg, sources, during_run=False)
    if "camofox" in sources and todo and not _camofox_healthy(cfg):
        sources = [s for s in sources if s != "camofox"]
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


def _heartbeat_track(
    inner: Any,
    *,
    log: Any,
    prefix: str,
    emit_non_tty: bool,
    every_items: int = 20,
    every_seconds: float = 60.0,
) -> Any:
    """Wrap a ``Track`` generator so non-TTY logs emit periodic item heartbeats."""
    import time

    def _track(rows: Any):
        todo = list(rows)
        total = len(todo)
        t0 = time.monotonic()
        last_t = t0
        for idx, item in enumerate(inner(todo), start=1):
            yield item
            now = time.monotonic()
            if (
                emit_non_tty
                and log is not None
                and total > 0
                and (
                    idx == 1
                    or idx == total
                    or idx % every_items == 0
                    or (now - last_t) >= every_seconds
                )
            ):
                log.print(f"[dim]{prefix} · {idx}/{total} items (+{now - t0:.1f}s)[/]")
                last_t = now

    return _track


def _default_ingest(
    cfg: Config,
    collection: str,
    *,
    factory_id: str = "",
    log: Any = None,
) -> None:  # pragma: no cover
    import time

    from .. import cli_runtime as cli_mod
    from ..rag.ingest import ingest_entries, select_entries

    t_ing = time.monotonic()
    entries = select_entries(cfg, collections=[collection])
    prefix = f"factory {factory_id}: rag ingest" if factory_id else "rag ingest"
    with cli_mod._item_progress() as progress:
        emit_non_tty = bool(
            log is not None and not getattr(progress.console, "is_terminal", True)
        )
        base_track = cli_mod._track(progress, "Indexing new PDFs")
        ocr_base = cli_mod._track(progress, "Running OCR")
        batch = ingest_entries(
            cfg,
            entries,
            track=_heartbeat_track(
                base_track, log=log, prefix=prefix, emit_non_tty=emit_non_tty
            ),
            ocr_track=_heartbeat_track(
                ocr_base, log=log, prefix=f"{prefix} (ocr)", emit_non_tty=emit_non_tty
            ),
        )
    if emit_non_tty and log is not None:
        rows = getattr(batch, "rows", []) or []
        pdf_n = sum(1 for r in rows if getattr(r, "status", "") in {"pdf", "ocr"})
        web_n = sum(1 for r in rows if getattr(r, "status", "") == "web")
        unchanged_n = sum(1 for r in rows if getattr(r, "status", "") == "unchanged")
        log.print(
            f"[dim]{prefix} · done ({pdf_n} pdf, {web_n} web, "
            f"{unchanged_n} unchanged · +{time.monotonic() - t_ing:.1f}s)[/]"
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
    before_keys: set[str] | None = None,
    query_pack: QueryPack | None = None,
    min_relevance: float = 0.0,
) -> tuple[list[str], list[str], list[str], list[int]]:
    held: list[str] = []
    held_no_file: list[str] = []
    new_parents: list[str] = []
    years: list[int] = []
    for row in rows:
        status = str(row.get("status") or row.get("kind") or "").lower()
        key = _row_exists_key(row)
        if status in {"exists", "held"} and key:
            if (
                before_keys is not None
                and key not in before_keys
                and query_pack is not None
                and min_relevance > 0
                and candidate_relevance_score(row, query_pack) < min_relevance
            ):
                continue
            year = _row_year(row)
            if year is not None:
                years.append(year)
            if _item_has_pdf(cfg, backend, key, row):
                held.append(key)
            else:
                held_no_file.append(key)
            continue
        year = _row_year(row)
        if year is not None:
            years.append(year)
        if status in {"new", ""}:
            if len(new_parents) >= cap:
                continue
            created = str(row.get("created_key") or "").strip()
            if created:
                new_parents.append(created)
    return held, held_no_file, new_parents, years


def _prompt_recency_year(prompt: str) -> int | None:
    from .options import recency_year_for

    return recency_year_for(prompt)


def _empty_library_message(backend: Any, collection: str) -> str:
    key = ""
    parent_n: int | None = None
    siblings: list[str] = []
    try:
        col = backend.resolve_collection(collection) if backend is not None else None
        key = str(getattr(col, "key", "") or "")
        counts = backend.collection_counts() if backend is not None else {}
        parent_path = str(collection).rsplit("/", 1)[0] if "/" in collection else ""
        if parent_path and hasattr(backend, "resolve_collection"):
            parent = backend.resolve_collection(parent_path)
            pk = str(getattr(parent, "key", "") or "")
            if pk and pk in counts:
                parent_n = int(counts[pk][0])
        tree = backend.collections() if backend is not None else {}
        for item in (tree or {}).values():
            path = str(getattr(item, "path", "") or getattr(item, "name", "") or "")
            ik = str(getattr(item, "key", "") or "")
            n = int((counts.get(ik) or (0, 0))[0]) if ik else 0
            if n <= 0 or path == collection:
                continue
            if parent_path and not (
                path.startswith(parent_path + "/") or path == parent_path
            ):
                continue
            siblings.append(f"{path} ({n})")
            if len(siblings) >= 3:
                break
    except Exception:  # noqa: S110 -- best-effort diagnostic hint only
        pass
    bits = [f"collection {collection!r} is empty; library-only collect refused"]
    if key:
        bits.append(f"key {key}")
    if parent_n is not None:
        bits.append(f"parent has {parent_n} items")
    msg = " · ".join(bits)
    if siblings:
        msg += ". Non-empty nearby: " + "; ".join(siblings)
    msg += f". Fill it (`uv run paperful run -C {collection}`) or drop --skip-collect."
    return msg


def _needs_library(hooks: CollectHooks, backend: Any) -> bool:
    if backend is not None:
        return False
    return any(
        getattr(hooks, name) is None
        for name in ("snowball", "grey", "run_pdfs", "gaps", "rag_ingest")
    )


def collect_library(
    cfg: Config,
    *,
    prompt: str,
    collection: str,
    factory_id: str,
    backend: Any = None,
    hooks: CollectHooks | None = None,
) -> CollectResult:
    """Build a corpus card from items already in the collection (no crawl or PDF fetch)."""
    hooks = hooks or CollectHooks()
    notes: list[str] = ["library_only"]
    _refuse_bare_eoi(cfg)
    if _needs_library(hooks, backend):
        from ..catalogue import open_library
        from ..cli_runtime import _spinner
        from ..library import mirrored

        with _spinner("Connecting to library scope…"):
            try:
                lib = open_library(cfg, read_only=True)
            except TypeError:
                lib = open_library(cfg)
            backend = mirrored(cfg, lib)

    log = _factory_console()
    import time as _time

    collect_timings: dict[str, float] = {}
    dest = factory_dir(cfg, factory_id)
    dest.mkdir(parents=True, exist_ok=True)
    from ..scope import load_scope

    held: list[str] = []
    held_no_file: list[str] = []
    years: list[int] = []
    for item in load_scope(backend, collections=[collection]).items:
        key = str(item.key)
        year = getattr(item, "year", None)
        if year is not None:
            try:
                years.append(int(year))
            except (TypeError, ValueError):
                pass
        if _item_has_pdf(cfg, backend, key, {}):
            held.append(key)
        else:
            held_no_file.append(key)

    log.print(
        f"factory {factory_id}: library corpus · {len(held)} with PDF · "
        f"{len(held_no_file)} metadata-only"
    )
    if not held and not held_no_file:
        from .preflight import empty_skip_collect_message

        raise FactoryCollectError(empty_skip_collect_message(backend, collection))

    queries_path = dest / "queries.json"
    if not queries_path.is_file():
        t_q = _time.monotonic()
        query_pack = distill_queries(cfg, prompt)
        collect_timings["queries_s"] = round(_time.monotonic() - t_q, 3)
        atomic_write_json(queries_path, query_pack.as_dict())
        log.print(
            f"factory {factory_id}: queries · core={query_pack.core!r} · "
            f"{len(query_pack.queries)} terms ({query_pack.mode})"
        )

    if hooks.gaps is not None:
        missing = list(hooks.gaps(cfg, collection) or [])
    else:
        missing = list(_default_gaps(cfg, collection, backend) or [])

    log.print(f"factory {factory_id}: rag ingest [dim]@ {utc_now()}[/]")
    t_rag = _time.monotonic()
    if hooks.rag_ingest is not None:
        hooks.rag_ingest(cfg, collection)
    else:
        _default_ingest(cfg, collection, factory_id=factory_id, log=log)
    collect_timings["rag_ingest_s"] = round(_time.monotonic() - t_rag, 3)

    keys = sorted(set(held) | set(held_no_file))
    fingerprint = _fingerprint(keys)
    admit_label, fetch_sources, admit_notes = _admit_fetch_meta(cfg)
    notes.extend(admit_notes)
    result = CollectResult(
        collection=collection,
        held=sorted(dict.fromkeys(held)),
        held_no_file=sorted(dict.fromkeys(held_no_file)),
        new_parents=[],
        missing_pdfs=missing,
        year_min=min(years) if years else None,
        year_max=max(years) if years else None,
        grey="skipped",
        grey_reason="library_only",
        admit=admit_label,
        fetch_sources=fetch_sources,
        held_by_label=_held_by_label(cfg, keys),
        notes=notes,
        fingerprint=fingerprint,
        recency_year=_prompt_recency_year(prompt),
        stage_timings=collect_timings,
    )
    from .enrich import enrich_corpus, live_collection_fingerprint

    enrich_corpus(
        cfg,
        prompt=prompt,
        collection=collection,
        result=result,
        log=log,
        factory_id=factory_id,
    )
    try:
        live = live_collection_fingerprint(cfg, collection)
        if result.indexed_keys:
            result.fingerprint = live
    except Exception as exc:
        result.notes.append(f"fingerprint_live_skipped:{exc}")
    atomic_write_json(dest / "corpus.json", result.as_card())
    return result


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
    _refuse_bare_eoi(cfg)
    if _needs_library(hooks, backend):
        from ..catalogue import open_library
        from ..cli_runtime import _spinner
        from ..library import mirrored

        with _spinner("Connecting to library scope…"):
            backend = mirrored(cfg, open_library(cfg))

    ensure = hooks.ensure_collection
    col_key = ""
    if ensure and backend is not None:
        ensure(backend, collection)
    elif backend is not None and hasattr(backend, "ensure_collection_path"):
        try:
            col_key = str(backend.ensure_collection_path(collection) or "")
        except Exception as exc:
            raise FactoryCollectError(str(exc), code=2) from exc
    if col_key and backend is not None and hasattr(backend, "collections"):
        from contextlib import suppress

        with suppress(Exception):
            resolved_col: Any = (backend.collections() or {}).get(col_key)
            col_path = str(getattr(resolved_col, "path", None) or "")
            if col_path:
                collection = col_path

    before_keys = _scope_keys(backend, collection)

    from ..snowball.command import SnowballError

    import time as _time

    collect_timings: dict[str, float] = {}
    log = _factory_console()
    distill = hooks.distill or distill_queries
    t_q = _time.monotonic()
    query_pack = distill(cfg, prompt)
    collect_timings["queries_s"] = round(_time.monotonic() - t_q, 3)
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
            msg_low = str(exc).lower()
            if any(tok in msg_low for tok in ("429", "budget", "rate limit", "quota")):
                notes.append("openalex_rate_limited_partial")
            notes.append("snowball_partial_or_skipped")
            pack = {"rows": [], "run_dir": ""}
        else:
            raise FactoryCollectError(str(exc), code=1) from exc
    min_rel = float(getattr(cfg, "factory_collect_min_relevance", 0.25) or 0.0)
    rows, screened_out = filter_relevant_candidates(
        list(pack.get("rows") or []),
        query_pack,
        min_relevance=min_rel,
    )
    if screened_out:
        notes.append(f"snowball_screened_out:{screened_out}")

    created_snowball = max(
        _count_new_parents(rows),
        len(_scope_keys(backend, collection) - before_keys)
        if backend is not None
        else 0,
    )
    remaining = max(0, int(cfg.factory_cap) - created_snowball)
    if hooks.grey is not None:
        grey_pack = hooks.grey(cfg, prompt, collection)
    else:
        grey_pack = _default_grey(
            cfg,
            list(query_pack.queries or []),
            collection,
            backend=backend,
            remaining=remaining,
            factory_id=factory_id,
            query_pack=query_pack,
        )
    screened_out += int(grey_pack.get("screened_out") or 0)
    grey_status = str(grey_pack.get("status") or "skipped")
    grey_reason = str(grey_pack.get("reason") or "")
    grey_keys = [str(k) for k in (grey_pack.get("keys") or []) if k]
    grey_review = [str(u) for u in (grey_pack.get("review") or []) if str(u).strip()]
    if grey_status == "ran":
        extra = list(grey_pack.get("rows") or [])
        for row in extra:
            status = str(row.get("status") or "new").lower()
            if status == "review":
                rows.append(row)
                continue
            if remaining <= 0:
                break
            if status in {"new", "created"}:
                remaining -= 1
            rows.append(row)
    else:
        if not grey_reason:
            grey_reason = "grey_search_skipped"
        notes.append(grey_reason)

    held, held_no_file, new_parents, years = _split_rows(
        cfg,
        rows,
        cap=int(cfg.factory_cap),
        backend=backend,
        before_keys=before_keys,
        query_pack=query_pack,
        min_relevance=min_rel,
    )
    if before_keys:
        held, held_no_file, years = _merge_scope_into_held(
            cfg, backend, collection, held, held_no_file, years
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

    log.print(f"factory {factory_id}: rag ingest [dim]@ {utc_now()}[/]")
    t_rag = _time.monotonic()
    if hooks.rag_ingest is not None:
        hooks.rag_ingest(cfg, collection)
    else:
        _default_ingest(cfg, collection, factory_id=factory_id, log=log)
    collect_timings["rag_ingest_s"] = round(_time.monotonic() - t_rag, 3)

    keys = sorted(set(held) | set(held_no_file) | set(new_parents))
    fingerprint = _fingerprint(keys)
    admit_label, fetch_sources, admit_notes = _admit_fetch_meta(cfg)
    notes.extend(admit_notes)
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
        grey_review=grey_review,
        admit=admit_label,
        fetch_sources=fetch_sources,
        held_by_label=_held_by_label(cfg, keys),
        notes=notes,
        fingerprint=fingerprint,
        snowball_screened_out=screened_out,
        stage_timings=collect_timings,
    )
    from .enrich import enrich_corpus, live_collection_fingerprint

    enrich_corpus(
        cfg,
        prompt=prompt,
        collection=collection,
        result=result,
        log=log,
        factory_id=factory_id,
    )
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
