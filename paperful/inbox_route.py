"""Route unmatched inbox PDFs to an existing collection.

Drop-folder sessions use topical lanes (fingerprint / RAG / LLM) plus
DOI/jsonl hits. Handoff sessions may use last ``-C`` and snowball recency.
Never invents a topical path.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import Config
from .fsio import atomic_write_json
from .dedupe import normalize_dedupe_title
from .inbox_match import MatchResult, _JUNK_STEMS
from .resolve import normalize_doi
from .zot import Collection, Item

TIE_EPSILON = 0.08
SCORE_SNOWBALL_DOI = 0.95
SCORE_WATCH_DOI = 0.93
SCORE_DOI_LIBRARY = 0.90
SCORE_SNOWBALL_RECENCY = 0.78
SCORE_LAST_SCOPE = 0.76
SCORE_CONTENT_FLOOR = 0.58
SCORE_CONTENT_SPAN = 0.28
SCORE_CONTENT_MAX = 0.86
CATALOG_TOKEN_CAP = 2000
MIN_CONTENT_OVERLAP = 4
MIN_CONTENT_FRAC = 0.25
RAG_NEIGHBOR_K = 8
RAG_MIN_HITS = 3
RECENT_RUNS = 8
LLM_CANDIDATE_CAP = 8
CATALOG_SAMPLE_TITLES = 5
FINGERPRINT_TERM_CAP = 80
FINGERPRINT_SCHEMA = "paperful.inbox.fingerprints.v1"
_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")
_STOP = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "from",
        "this",
        "that",
        "into",
        "over",
        "under",
        "about",
        "after",
        "before",
        "between",
        "among",
        "review",
        "article",
        "journal",
        "volume",
        "issue",
        "pages",
        "http",
        "https",
        "www",
        "pdf",
        "full",
        "text",
        *_JUNK_STEMS,
    }
)
_SKIP_SNOWBALL_DIRS = frozenset({"cache", "watches"})


@dataclass
class RouteResult:
    collection: str = ""
    how: str = (
        "none"
        # snowball | watch | last_scope | doi_library | title | fingerprint | rag | llm | lanes | uncategorised | none
    )
    confidence: float = 0.0
    reason: str = ""
    collections: list[str] = field(default_factory=list)
    candidates: list[tuple[str, float, str]] = field(default_factory=list)


def route_proposal_fields(routed: RouteResult) -> dict[str, Any]:
    chosen = list(routed.collections or ([routed.collection] if routed.collection else []))
    return {
        "route_how": routed.how,
        "route_confidence": routed.confidence,
        "route_reason": routed.reason,
        "route_collections": chosen,
        "route_candidates": [
            {"collection": path, "score": score, "signal": signal}
            for path, score, signal in routed.candidates[:LLM_CANDIDATE_CAP]
        ],
    }


def route_collection(
    cfg: Config,
    backend: Any,
    matched: MatchResult,
    *,
    text: str = "",
    filename: str = "",
    items: list[Item] | None = None,
    llm_route: Callable[..., RouteResult | None] | None = None,
    rag_search: Callable[..., Any] | None = None,
    content_only: bool = False,
    skip_collections: Iterable[str] | None = None,
    session: str = "drop",
) -> RouteResult:
    existing = _existing_collections(backend)
    if not existing:
        return RouteResult(reason="no collections")
    pool = items or []
    skip = {
        _resolve_existing(path, existing)
        for path in (skip_collections or [])
        if path
    }
    skip.discard("")
    drop = session != "handoff"
    hits_only = drop
    if content_only:
        base = [*_doi_library_votes(matched, pool, existing)]
    else:
        base = [
            *_snowball_votes(cfg, matched, existing, hits_only=hits_only),
            *_watch_votes(cfg, matched, existing, hits_only=hits_only),
            *([] if drop else _last_scope_votes(cfg, existing)),
            *_doi_library_votes(matched, pool, existing),
            *_title_votes(matched, filename, text, existing),
        ]
    hit_votes = _collapse(row for row in base if row[0] not in skip)
    thin_hits, hit_chosen = _pick_collections(hit_votes, cfg)
    fingerprint = (
        _fingerprint_votes(cfg, matched, text, pool, existing)
        if _want_fingerprint(cfg, thin=thin_hits or not hit_chosen)
        else []
    )
    fingerprint = [row for row in fingerprint if row[0] not in skip]
    rag = (
        _rag_neighbor_votes(
            cfg, text or matched.text, pool, existing, rag_search=rag_search
        )
        if _want_rag(cfg, thin=thin_hits or not hit_chosen)
        else []
    )
    rag = [row for row in rag if row[0] not in skip]
    lane_votes = _collapse([*fingerprint, *rag, *hit_votes])
    llm_rows: list[tuple[str, float, str]] = []
    llm_hit: RouteResult | None = None
    if not content_only and _want_llm(cfg, thin=thin_hits or not hit_chosen):
        ranker = llm_route or _llm_route
        llm_candidates = _collapse([*fingerprint, *rag]) or hit_votes
        llm_hit = ranker(
            cfg,
            matched,
            text=text,
            filename=filename,
            candidates=llm_candidates,
            existing=existing,
            items=pool,
        )
        if llm_hit is not None and llm_hit.collection:
            llm_rows = [
                (llm_hit.collection, llm_hit.confidence or 0.0, "llm")
            ]
            llm_hit.candidates = lane_votes or llm_hit.candidates
    chosen = _combine_lanes(
        cfg,
        anchors=hit_chosen,
        fingerprint=_lane_picks(fingerprint, cfg),
        rag=_lane_picks(rag, cfg),
        llm=_lane_picks(llm_rows, cfg),
    )
    all_votes = _collapse([*hit_votes, *fingerprint, *rag, *llm_rows])
    if chosen:
        result = _result_from_chosen(chosen, all_votes)
        if len({row[2] for row in chosen if row[2] in {"fingerprint", "rag", "llm"}}) >= 2:
            result.how = "lanes"
            result.reason = f"lanes {result.confidence:.2f}"
        return result
    if llm_hit is not None and not llm_hit.collection:
        llm_hit.candidates = all_votes or llm_hit.candidates
        return llm_hit
    reason = "conflict" if all_votes else "thin"
    if thin_hits and hit_votes and not fingerprint and not rag and not llm_rows:
        reason = "conflict"
    return RouteResult(how="none", reason=reason, candidates=all_votes)


def _existing_collections(backend: Any) -> dict[str, Collection]:
    if backend is None or not hasattr(backend, "collections"):
        return {}
    try:
        raw = backend.collections()
    except Exception:
        return {}
    if not isinstance(raw, dict):
        return {}
    out: dict[str, Collection] = {}
    for col in raw.values():
        path = str(getattr(col, "path", "") or "").strip().strip("/")
        if path:
            out[path] = col
    return out


def _resolve_existing(spec: str, existing: dict[str, Collection]) -> str:
    want = (spec or "").strip().strip("/")
    if not want:
        return ""
    if want in existing:
        return want
    hits = [
        path
        for path, col in existing.items()
        if col.name == want or path.endswith(f"/{want}")
    ]
    if len(hits) == 1:
        return hits[0]
    return ""


def _collapse(
    votes: Iterable[tuple[str, float, str]],
) -> list[tuple[str, float, str]]:
    best: dict[str, tuple[float, str]] = {}
    for path, score, signal in votes:
        if not path or score <= 0:
            continue
        prev = best.get(path)
        if prev is None or score > prev[0]:
            best[path] = (score, signal)
    return sorted(
        ((path, score, signal) for path, (score, signal) in best.items()),
        key=lambda row: -row[1],
    )


def _unique_winner(
    votes: list[tuple[str, float, str]], min_confidence: float
) -> tuple[bool, tuple[str, float, str] | None]:
    if not votes:
        return True, None
    best = votes[0]
    if best[1] < min_confidence:
        return True, None
    if len(votes) > 1 and (best[1] - votes[1][1]) < TIE_EPSILON:
        return True, None
    return False, best


def _max_collections(cfg: Config) -> int:
    return max(1, min(8, int(getattr(cfg, "inbox_max_collections", 1) or 1)))


def _pick_collections(
    votes: list[tuple[str, float, str]], cfg: Config
) -> tuple[bool, list[tuple[str, float, str]]]:
    cap = _max_collections(cfg)
    min_conf = cfg.inbox_route_min_confidence
    if cap <= 1:
        thin, winner = _unique_winner(votes, min_conf)
        return thin, ([winner] if winner is not None else [])
    eligible = [row for row in votes if row[1] >= min_conf]
    if not eligible:
        return True, []
    return False, eligible[:cap]


def _lane_picks(
    votes: list[tuple[str, float, str]], cfg: Config
) -> list[tuple[str, float, str]]:
    return _pick_collections(votes, cfg)[1]


def _combine_lanes(
    cfg: Config,
    *,
    anchors: list[tuple[str, float, str]],
    fingerprint: list[tuple[str, float, str]],
    rag: list[tuple[str, float, str]],
    llm: list[tuple[str, float, str]],
) -> list[tuple[str, float, str]]:
    cap = _max_collections(cfg)
    auto_min = cfg.inbox_route_auto_min
    min_conf = cfg.inbox_route_min_confidence
    named: dict[str, set[str]] = {}
    best: dict[str, tuple[float, str]] = {}

    def _add(lane: str, rows: list[tuple[str, float, str]], *, unique: bool) -> None:
        for path, score, signal in rows:
            named.setdefault(path, set()).add(lane)
            prev = best.get(path)
            if prev is None or score > prev[0]:
                best[path] = (score, signal)
        if unique and rows:
            path, score, signal = rows[0]
            if score >= min_conf:
                named.setdefault(path, set()).add(f"{lane}-unique")
                best[path] = (max(score, best.get(path, (0.0, signal))[0]), signal)

    _add("anchor", anchors, unique=bool(anchors))
    _add(
        "fingerprint",
        fingerprint,
        unique=_unique_winner(fingerprint, min_conf)[1] is not None,
    )
    fingerprint_unique = _unique_winner(fingerprint, min_conf)[1] is not None
    _add("rag", rag, unique=_unique_winner(rag, min_conf)[1] is not None)
    _add("llm", llm, unique=_unique_winner(llm, min_conf)[1] is not None)
    accepted: list[tuple[str, float, str]] = []
    for path, lanes in named.items():
        score, signal = best[path]
        topical = {name for name in lanes if name in {"fingerprint", "rag", "llm"}}
        unique_ok = any(name.endswith("-unique") for name in lanes)
        if path in {row[0] for row in anchors}:
            accepted.append((path, score, signal))
            continue
        extra_fp = fingerprint_unique and "fingerprint" in lanes and score >= min_conf
        if len(topical) >= 2 or score >= auto_min or unique_ok or extra_fp:
            accepted.append((path, score, signal))
    accepted.sort(key=lambda row: -row[1])
    return accepted[:cap]


def _result_from_chosen(
    chosen: list[tuple[str, float, str]],
    votes: list[tuple[str, float, str]],
) -> RouteResult:
    path, score, signal = chosen[0]
    extras = [row[0] for row in chosen]
    return RouteResult(
        collection=path,
        collections=extras,
        how=signal,
        confidence=score,
        reason=f"{signal} {score:.2f}",
        candidates=votes,
    )


def _merge_llm_choice(
    chosen: list[tuple[str, float, str]],
    llm_hit: RouteResult,
    cfg: Config,
) -> RouteResult | None:
    path = (llm_hit.collection or "").strip()
    if not path:
        return None
    cap = _max_collections(cfg)
    paths = [row[0] for row in chosen]
    if path not in paths:
        paths.append(path)
    paths = paths[:cap]
    llm_hit.collection = paths[0]
    llm_hit.collections = paths
    return llm_hit


def _want_llm(cfg: Config, *, thin: bool) -> bool:
    return _lane_mode_on(
        cfg,
        cfg.inbox_llm_route,
        thin=thin,
        enabled=cfg.llm_enabled,
    )


def _want_content(cfg: Config, *, thin: bool) -> bool:
    return _want_fingerprint(cfg, thin=thin)


def _lane_mode_on(cfg: Config, mode: str, *, thin: bool, enabled: bool) -> bool:
    if not enabled or mode == "off":
        return False
    if cfg.inbox_route == "auto":
        return True
    if mode == "always":
        return True
    if mode == "when_thin":
        return thin
    return False


def _want_fingerprint(cfg: Config, *, thin: bool) -> bool:
    mode = getattr(cfg, "inbox_content_route", "off") or "off"
    return _lane_mode_on(cfg, mode, thin=thin, enabled=True)


def _want_rag(cfg: Config, *, thin: bool) -> bool:
    if not getattr(cfg, "rag_enabled", False):
        return False
    if cfg.inbox_route == "auto":
        return True
    mode = getattr(cfg, "inbox_content_route", "off") or "off"
    return _lane_mode_on(cfg, mode, thin=thin, enabled=True)


def _item_collection_paths(
    item: Item, existing: dict[str, Collection]
) -> list[str]:
    out: list[str] = []
    for path in item.collection_paths or []:
        if not path or path == "_uncollected":
            continue
        resolved = _resolve_existing(path, existing)
        if resolved:
            out.append(resolved)
    return out


def _content_votes(
    matched: MatchResult,
    text: str,
    items: list[Item],
    existing: dict[str, Collection],
) -> list[tuple[str, float, str]]:
    return _fingerprint_votes_from_bags(matched, text, items, existing, cfg=None)


def _token_list(text: str) -> list[str]:
    return [tok for tok in _TOKEN_RE.findall(text.lower()) if tok not in _STOP]


def _grams(tokens: list[str]) -> list[str]:
    out = list(tokens)
    out.extend(f"{a} {b}" for a, b in zip(tokens, tokens[1:]))
    return out


def _fingerprint_cache_path(cfg: Config) -> Path:
    return cfg.state_dir / "inbox" / "fingerprints.json"


def _fingerprint_corpus_hash(
    items: list[Item], existing: dict[str, Collection]
) -> str:
    rows: list[tuple[str, int, str]] = []
    counts: dict[str, int] = {path: 0 for path in existing}
    samples: dict[str, str] = {}
    for item in items:
        title = (item.title or "")[:80]
        for path in _item_collection_paths(item, existing):
            counts[path] = counts.get(path, 0) + 1
            samples.setdefault(path, title)
    for path in sorted(existing):
        rows.append((path, counts.get(path, 0), samples.get(path, "")))
    blob = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def _load_fingerprint_cache(
    cfg: Config, corpus_hash: str
) -> dict[str, list[str]] | None:
    path = _fingerprint_cache_path(cfg)
    raw = _read_json(path)
    if raw.get("schema") != FINGERPRINT_SCHEMA:
        return None
    if str(raw.get("hash") or "") != corpus_hash:
        return None
    collections = raw.get("collections")
    if not isinstance(collections, dict):
        return None
    out: dict[str, list[str]] = {}
    for key, terms in collections.items():
        if isinstance(terms, list):
            out[str(key)] = [str(t) for t in terms if t]
    return out


def _save_fingerprint_cache(
    cfg: Config, corpus_hash: str, collections: dict[str, list[str]]
) -> None:
    dest = _fingerprint_cache_path(cfg)
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(
            dest,
            {
                "schema": FINGERPRINT_SCHEMA,
                "hash": corpus_hash,
                "collections": collections,
            },
        )
    except OSError:
        return


def _build_fingerprint_terms(
    items: list[Item], existing: dict[str, Collection]
) -> dict[str, list[str]]:
    tf: dict[str, Counter[str]] = {path: Counter() for path in existing}
    for item in items:
        grams = _grams(_token_list(f"{item.title} {item.abstract or ''}"))
        if not grams:
            continue
        for path in _item_collection_paths(item, existing):
            bag = tf[path]
            if sum(bag.values()) >= CATALOG_TOKEN_CAP:
                continue
            bag.update(grams[: CATALOG_TOKEN_CAP - sum(bag.values())])
    df: Counter[str] = Counter()
    for bag in tf.values():
        df.update(set(bag))
    n_docs = max(1, len(existing))
    out: dict[str, list[str]] = {}
    for path, bag in tf.items():
        if not bag:
            continue
        scored: list[tuple[float, str]] = []
        for term, count in bag.items():
            idf = math.log((n_docs + 1) / (df[term] + 1)) + 0.25
            scored.append((count * idf, term))
        scored.sort(key=lambda row: (-row[0], row[1]))
        out[path] = [term for _score, term in scored[:FINGERPRINT_TERM_CAP]]
    return out


def _fingerprint_votes(
    cfg: Config,
    matched: MatchResult,
    text: str,
    items: list[Item],
    existing: dict[str, Collection],
) -> list[tuple[str, float, str]]:
    return _fingerprint_votes_from_bags(matched, text, items, existing, cfg=cfg)


def _fingerprint_votes_from_bags(
    matched: MatchResult,
    text: str,
    items: list[Item],
    existing: dict[str, Collection],
    *,
    cfg: Config | None,
) -> list[tuple[str, float, str]]:
    query = _grams(
        _token_list(
            " ".join(
                part
                for part in (matched.title, (text or matched.text or "")[:4000])
                if part
            )
        )
    )
    query_set = set(query)
    if len(query_set) < MIN_CONTENT_OVERLAP:
        return []
    terms_by_path: dict[str, list[str]] | None = None
    corpus_hash = ""
    if cfg is not None and items:
        corpus_hash = _fingerprint_corpus_hash(items, existing)
        terms_by_path = _load_fingerprint_cache(cfg, corpus_hash)
    if terms_by_path is None:
        terms_by_path = _build_fingerprint_terms(items, existing)
        if cfg is not None and corpus_hash:
            _save_fingerprint_cache(cfg, corpus_hash, terms_by_path)
    n_docs = max(1, len(existing))
    df: Counter[str] = Counter()
    sets: dict[str, set[str]] = {}
    for path, terms in terms_by_path.items():
        bag = set(terms)
        sets[path] = bag
        df.update(bag)
    votes: list[tuple[str, float, str]] = []
    query_weight = 0.0
    q_idf: dict[str, float] = {}
    for term in query_set:
        q_idf[term] = math.log((n_docs + 1) / (df.get(term, 0) + 1)) + 0.25
        query_weight += q_idf[term]
    if query_weight <= 0:
        return []
    for path, bag in sets.items():
        if not bag:
            continue
        overlap = query_set & bag
        if len(overlap) < 2:
            continue
        weight = sum(q_idf[term] for term in overlap)
        frac = weight / query_weight
        if frac < 0.08:
            continue
        score = min(SCORE_CONTENT_FLOOR + SCORE_CONTENT_SPAN * min(1.0, frac * 3), SCORE_CONTENT_MAX)
        votes.append((path, score, "fingerprint"))
    return votes


def _rag_neighbor_votes(
    cfg: Config,
    text: str,
    items: list[Item],
    existing: dict[str, Collection],
    *,
    rag_search: Callable[..., Any] | None = None,
) -> list[tuple[str, float, str]]:
    if not getattr(cfg, "rag_enabled", False):
        return []
    excerpt = (text or "").strip()[:4000]
    if not excerpt or not items:
        return []
    try:
        if rag_search is not None:
            hits = rag_search(excerpt)
        else:
            from .rag.retrieve import search

            hits = search(cfg, excerpt, k=RAG_NEIGHBOR_K)
    except Exception:
        return []
    by_key = {item.key: item for item in items}
    counts: dict[str, int] = {}
    n = 0
    for hit in hits or []:
        key = ""
        if isinstance(hit, dict):
            key = str(hit.get("item_key") or "")
        else:
            key = str(getattr(hit, "item_key", "") or "")
        item = by_key.get(key)
        if item is None:
            continue
        paths = _item_collection_paths(item, existing)
        if not paths:
            continue
        share = 1.0 / len(paths)
        for path in paths:
            counts[path] = counts.get(path, 0) + share
        n += 1
    if n < RAG_MIN_HITS:
        return []
    votes: list[tuple[str, float, str]] = []
    for path, count in counts.items():
        frac = count / n
        if frac < 0.5:
            continue
        score = min(SCORE_CONTENT_FLOOR + SCORE_CONTENT_SPAN * frac, SCORE_CONTENT_MAX)
        votes.append((path, score, "rag"))
    return votes


def _catalog_sample_block(
    items: list[Item],
    paths: list[str],
    existing: dict[str, Collection],
) -> str:
    if not items or not paths:
        return ""
    lines: list[str] = []
    for path in paths:
        titles: list[str] = []
        for item in items:
            if path not in _item_collection_paths(item, existing):
                continue
            title = (item.title or "").strip()
            if title:
                titles.append(title[:120])
            if len(titles) >= CATALOG_SAMPLE_TITLES:
                break
        if not titles:
            continue
        lines.append(f"{path} holds:")
        lines.extend(f"- {title}" for title in titles)
    if not lines:
        return ""
    return "\n\nHeld papers (sample):\n" + "\n".join(lines) + "\n"


def _snowball_votes(
    cfg: Config,
    matched: MatchResult,
    existing: dict[str, Collection],
    *,
    hits_only: bool = False,
) -> list[tuple[str, float, str]]:
    root = cfg.state_dir / "snowball"
    if not root.is_dir():
        return []
    votes: list[tuple[str, float, str]] = []
    runs = [
        child
        for child in root.iterdir()
        if child.is_dir() and child.name not in _SKIP_SNOWBALL_DIRS
    ]
    runs.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    for child in runs[:RECENT_RUNS]:
        summary = _read_json(child / "summary.json")
        target = _resolve_existing(
            str(summary.get("target_collection") or ""), existing
        )
        if not target:
            continue
        if _jsonl_hit(child / "candidates.jsonl", matched):
            votes.append((target, SCORE_SNOWBALL_DOI, "snowball"))
        elif not hits_only:
            votes.append((target, SCORE_SNOWBALL_RECENCY, "snowball"))
    return votes


def _watch_votes(
    cfg: Config,
    matched: MatchResult,
    existing: dict[str, Collection],
    *,
    hits_only: bool = False,
) -> list[tuple[str, float, str]]:
    root = cfg.state_dir / "snowball" / "watches"
    if not root.is_dir():
        return []
    votes: list[tuple[str, float, str]] = []
    for child in root.iterdir():
        if not child.is_dir():
            continue
        body = _read_json(child / "watch.json")
        target = _resolve_existing(_watch_target(cfg, body), existing)
        if not target:
            continue
        if _jsonl_hit(child / "inbox.jsonl", matched):
            votes.append((target, SCORE_WATCH_DOI, "watch"))
        elif not hits_only:
            votes.append((target, SCORE_SNOWBALL_RECENCY, "watch"))
    return votes


def _watch_target(cfg: Config, body: dict[str, Any]) -> str:
    profile = str(body.get("profile") or "").strip()
    if profile:
        try:
            from .snowball.profile import load_profile

            raw = load_profile(cfg, profile)
            chosen = str(raw.get("target_collection") or "").strip()
            if chosen:
                return chosen
        except Exception:  # noqa: S110 -- best-effort cleanup; intentionally ignored
            pass
    return str(cfg.snowball_target_collection or "").strip()


def _last_scope_votes(
    cfg: Config, existing: dict[str, Collection]
) -> list[tuple[str, float, str]]:
    votes: list[tuple[str, float, str]] = []
    last = cfg.state_dir / "last-run.json"
    if last.is_file():
        path = _resolve_existing(
            _scope_collection(_read_json(last).get("scope")), existing
        )
        if path:
            votes.append((path, SCORE_LAST_SCOPE, "last_scope"))
    runs = cfg.state_dir / "runs"
    if runs.is_dir() and not votes:
        files = sorted(
            runs.glob("*.json"), key=lambda path: path.stat().st_mtime, reverse=True
        )
        for path in files[:12]:
            scope = _resolve_existing(
                _scope_collection(_read_json(path).get("scope")), existing
            )
            if scope:
                votes.append((scope, SCORE_LAST_SCOPE, "last_scope"))
                break
    target = _resolve_existing(str(cfg.snowball_target_collection or ""), existing)
    if target:
        votes.append((target, SCORE_LAST_SCOPE - 0.02, "last_scope"))
    return votes


def _scope_collection(scope: Any) -> str:
    raw = str(scope or "").strip()
    if not raw or raw.startswith("whole library"):
        return ""
    first = raw.split(",")[0].strip()
    if first.startswith("years ") or first.startswith("types "):
        return ""
    return first


def _doi_library_votes(
    matched: MatchResult, items: list[Item], existing: dict[str, Collection]
) -> list[tuple[str, float, str]]:
    doi = normalize_doi(matched.doi)
    if not doi:
        return []
    hits = [item for item in items if normalize_doi(item.doi) == doi]
    if len(hits) != 1:
        return []
    paths = [
        _resolve_existing(path, existing)
        for path in (hits[0].collection_paths or [])
        if path and path != "_uncollected"
    ]
    paths = [path for path in paths if path]
    unique = sorted(set(paths))
    if len(unique) != 1:
        return []
    return [(unique[0], SCORE_DOI_LIBRARY, "doi_library")]


def _title_votes(
    matched: MatchResult,
    filename: str,
    text: str,
    existing: dict[str, Collection],
) -> list[tuple[str, float, str]]:
    stem = Path(filename).stem.replace("_", " ").replace("-", " ")
    query = _tokens(
        " ".join(part for part in (matched.title, stem, matched.host) if part)
    )
    body = _tokens((text or matched.text or "")[:2000])
    if not query and not body:
        return []
    votes: list[tuple[str, float, str]] = []
    for path, col in existing.items():
        target = _tokens(f"{path.replace('/', ' ')} {col.name}")
        if not target:
            continue
        coverage = _coverage(query, target)
        if coverage < 0.4:
            coverage = 0.6 * _coverage(body, target)
        if coverage < 0.4:
            continue
        score = 0.86 if coverage >= 0.99 else 0.50 + 0.30 * coverage
        votes.append((path, min(score, 0.88), "title"))
    return votes


def _tokens(text: str) -> set[str]:
    return {tok for tok in _TOKEN_RE.findall(text.lower()) if tok not in _STOP}


def _coverage(query: set[str], target: set[str]) -> float:
    if not query or not target:
        return 0.0
    return len(query & target) / len(target)


def _jsonl_hit(path: Path, matched: MatchResult) -> bool:
    if not path.is_file():
        return False
    doi = normalize_doi(matched.doi)
    title = normalize_dedupe_title(matched.title) if matched.title else ""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(row, dict):
            continue
        ids = row.get("ids") if isinstance(row.get("ids"), dict) else {}
        if doi and normalize_doi(str(ids.get("doi") or row.get("doi") or "")) == doi:
            return True
        biblio = row.get("biblio") if isinstance(row.get("biblio"), dict) else {}
        row_title = str(biblio.get("title") or row.get("title") or "")
        if title and normalize_dedupe_title(row_title) == title:
            return True
    return False


def _read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _llm_route(
    cfg: Config,
    matched: MatchResult,
    *,
    text: str,
    filename: str,
    candidates: list[tuple[str, float, str]],
    existing: dict[str, Collection],
    items: list[Item] | None = None,
) -> RouteResult | None:
    if not cfg.llm_enabled:
        return None
    short = [row[0] for row in candidates if row[0] in existing][:LLM_CANDIDATE_CAP]
    if not short:
        short = list(existing)[:LLM_CANDIDATE_CAP]
    excerpt = (text or matched.text or matched.title or filename or "").strip()
    if not short or not excerpt:
        return None
    try:
        from .llm import CompletionRequest, get_client
    except Exception:
        return None
    client = get_client(cfg)
    model = cfg.inbox_model or cfg.llm_model
    listing = "\n".join(f"- {path}" for path in short)
    samples = ""
    if getattr(cfg, "inbox_content_route", "off") != "off":
        samples = _catalog_sample_block(items or [], short, existing)
    prompt = (
        "Which existing collection should this PDF be filed in? "
        'Reply JSON only: {"collection": "...", "match": true|false, '
        '"confidence": 0-1, "reason": "..."}. Use a path from the list. '
        "If none fit, match=false.\n\n"
        f"Collections:\n{listing}\n"
        f"{samples}\n"
        f"Title: {matched.title}\nDOI: {matched.doi or ''}\n"
        f"Filename: {filename}\n\nPDF excerpt:\n{excerpt[:6000]}"
    )
    try:
        data = client.complete_json(
            CompletionRequest(
                model=model,
                prompt=prompt,
                timeout_seconds=cfg.llm_timeout_s,
                json_mode=True,
            )
        )
    except Exception:
        return None
    if data.get("match") is not True:
        return None
    try:
        conf = float(data.get("confidence"))
    except (TypeError, ValueError):
        conf = 0.0
    if conf < cfg.inbox_route_min_confidence:
        return RouteResult(
            how="llm",
            confidence=conf,
            reason=f"low confidence {conf:.2f}",
            candidates=candidates,
        )
    path = _resolve_existing(str(data.get("collection") or ""), existing)
    if not path:
        return RouteResult(
            how="none", reason="llm path not in library", candidates=candidates
        )
    return RouteResult(
        collection=path,
        collections=[path],
        how="llm",
        confidence=conf,
        reason=str(data.get("reason") or "llm"),
        candidates=candidates,
    )
