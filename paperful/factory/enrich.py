"""Corpus-card enrichments and live collection fingerprints."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..config import Config
from ..mirror import load_record, pdf_for_key
from .cite_render import _is_garbled_family, clean_author_label, clean_record_title

_SYNTHETIC_AUTHOR_RE = re.compile(
    r"(?i)\b(?:ai\s+assistant|chatbot|\w+\s+bot|chatgpt|claude\s+ai|openai\s+gpt|"
    r"copilot|perplexity\s+ai|ai[- ]generated|llm[- ]generated)\b"
)
_DOI_PREFIX_RE = re.compile(r"(?i)^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)")
_ALNUM_RE = re.compile(
    r"[^a-z0-9\u00c0-\u024f\u0400-\u04ff\u0600-\u06ff\u4e00-\u9fff]+"
)


def screen_corpus_records(
    cfg: Config,
    keys: list[str],
    *,
    records: dict[str, Any] | None = None,
) -> tuple[set[str], list[str]]:
    """Quarantine non-bibliographic/AI notes and flag structurally garbled creators."""
    allow_synthetic = bool(getattr(cfg, "factory_allow_synthetic_items", False))
    quarantined: set[str] = set()
    warnings: list[str] = []
    rec_map = records or {}
    for raw_key in keys:
        key = str(raw_key or "").strip()
        if not key:
            continue
        rec = rec_map.get(key)
        if not isinstance(rec, dict):
            try:
                rec = load_record(cfg.out_dir, key) or {}
            except Exception:
                rec = {}
        if not rec:
            continue
        itype = str(rec.get("item_type") or "").strip().lower()
        title = str(rec.get("title") or "").strip()
        first_author = str(rec.get("first_author") or "").strip()
        creators = rec.get("creators") or rec.get("authors") or []
        creator_blob = (
            first_author + " " + json.dumps(creators, ensure_ascii=False)
            if creators
            else first_author
        )
        tags_blob = json.dumps(rec.get("tags") or [], ensure_ascii=False)
        if not allow_synthetic:
            if itype in {"note", "attachment", "annotation"}:
                quarantined.add(key)
                warnings.append(f"quarantined_non_biblio:{key}:{itype}")
                continue
            if _SYNTHETIC_AUTHOR_RE.search(creator_blob) or _SYNTHETIC_AUTHOR_RE.search(
                tags_blob
            ):
                quarantined.add(key)
                warnings.append(f"quarantined_synthetic:{key}")
                continue
        parts = first_author.split(",", 1) if first_author else [""]
        surname = parts[0].strip()
        given = parts[1].strip() if len(parts) > 1 else ""
        if not surname and isinstance(creators, list) and creators:
            c0 = creators[0]
            if isinstance(c0, dict):
                surname = str(
                    c0.get("lastName") or c0.get("family") or c0.get("name") or ""
                ).strip()
                given = str(c0.get("firstName") or c0.get("given") or "").strip()
            elif isinstance(c0, str):
                cparts = c0.split(",", 1)
                surname = cparts[0].strip()
                given = cparts[1].strip() if len(cparts) > 1 else ""
        if surname and _is_garbled_family(surname, key, given=given):
            warnings.append(f"garbled_author:{key}:{surname}")
        if not title:
            warnings.append(f"missing_title:{key}")
    return quarantined, warnings


def _pdf_fast_fingerprint(path: Path) -> str:
    import hashlib

    try:
        size = path.stat().st_size
        if size < 1024:
            return ""
        h = hashlib.sha256()
        h.update(str(size).encode("ascii"))
        with path.open("rb") as fh:
            h.update(fh.read(65536))
            if size > 65536:
                fh.seek(max(0, size - 65536))
                h.update(fh.read(65536))
        return f"{size}:{h.hexdigest()[:24]}"
    except OSError:
        return ""


def deduplicate_corpus_records(
    cfg: Config,
    keys: list[str],
    *,
    records: dict[str, Any] | None = None,
) -> tuple[dict[str, str], list[str]]:
    """Cluster duplicate library records read-only; return (dup->canon, warnings)."""
    rec_map = records or {}
    entries: list[dict[str, Any]] = []
    for idx, raw_key in enumerate(keys):
        key = str(raw_key or "").strip()
        if not key:
            continue
        rec = rec_map.get(key)
        if not isinstance(rec, dict):
            try:
                rec = load_record(cfg.out_dir, key) or {}
            except Exception:
                rec = {}
        if not rec:
            continue
        raw_doi = str(rec.get("doi") or rec.get("DOI") or "").strip()
        doi = _DOI_PREFIX_RE.sub("", raw_doi).strip().lower()
        clean_title = clean_record_title(str(rec.get("title") or ""))
        norm_title = _ALNUM_RE.sub(" ", clean_title.casefold()).strip()
        year = str(rec.get("year") or "").strip()
        author = clean_author_label(rec, key=key)
        pdf_path = pdf_for_key(cfg.out_dir, key)
        pdf_fp = _pdf_fast_fingerprint(pdf_path) if pdf_path else ""
        entries.append(
            {
                "key": key,
                "idx": idx,
                "doi": doi,
                "clean_title": clean_title,
                "norm_title": norm_title,
                "year": year,
                "has_author": bool(author),
                "has_pdf": bool(pdf_path),
                "pdf_fp": pdf_fp,
            }
        )

    parent = {e["key"]: e["key"] for e in entries}

    def _find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def _union(a: str, b: str) -> None:
        ra, rb = _find(a), _find(b)
        if ra != rb:
            parent[rb] = ra

    seen_sig: dict[str, str] = {}
    for entry in entries:
        sigs: list[str] = []
        if entry["doi"].startswith("10.") and "/" in entry["doi"]:
            sigs.append(f"doi:{entry['doi']}")
        if entry["pdf_fp"]:
            sigs.append(f"pdf:{entry['pdf_fp']}")
        compact_title = entry["norm_title"].replace(" ", "")
        if len(compact_title) >= 24:
            sigs.append(f"ty:{entry['norm_title']}|{entry['year']}")
        for sig in sigs:
            prev = seen_sig.get(sig)
            if prev is None:
                seen_sig[sig] = entry["key"]
            else:
                _union(prev, entry["key"])

    by_root: dict[str, list[dict[str, Any]]] = {}
    for entry in entries:
        by_root.setdefault(_find(entry["key"]), []).append(entry)

    dedup_map: dict[str, str] = {}
    warnings: list[str] = []
    for group in by_root.values():
        if len(group) < 2:
            continue
        ranked = sorted(
            group,
            key=lambda e: (
                1 if e["has_pdf"] else 0,
                1 if e["doi"] else 0,
                1 if e["has_author"] else 0,
                len(e["clean_title"]),
                -int(e["idx"]),
            ),
            reverse=True,
        )
        canon = str(ranked[0]["key"])
        for dup in ranked[1:]:
            dkey = str(dup["key"])
            dedup_map[dkey] = canon
            warnings.append(f"deduplicated:{dkey}->{canon}")
    return dedup_map, warnings


def indexed_keys(cfg: Config, collection: str) -> set[str]:
    from ..rag.index import ledger_path
    from ..rag.ledger import STATUS_OK, STATUS_STUB, Ledger
    from ..rag.retrieve import scope_keys

    path = ledger_path(cfg)
    if not path.is_file():
        return set()
    ledger = Ledger(path)
    scoped = scope_keys(ledger, collections=[collection]) or set()
    out: set[str] = set()
    for key in scoped:
        row = ledger.get(key)
        if row is None:
            continue
        if row.status in {STATUS_OK, STATUS_STUB}:
            out.add(key)
    return out


def live_collection_fingerprint(cfg: Config, collection: str) -> str:
    import hashlib

    keys = sorted(indexed_keys(cfg, collection))
    parts = ["keys:" + ",".join(keys)]
    for key in keys:
        rec = load_record(cfg.out_dir, key) or {}
        parts.append(
            f"{key}:{rec.get('version') or rec.get('dateModified') or ''}:"
            f"{rec.get('doi') or ''}"
        )
        if pdf_for_key(cfg.out_dir, key):
            parts.append(f"{key}:pdf")
    blob = "\n".join(parts).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:16]


def detect_methods_passages(cfg: Config, keys: list[str]) -> bool:
    if not keys:
        return False
    root = Path(cfg.state_dir) / "sections"
    for key in keys:
        path = root / f"{key}.json"
        if not path.is_file():
            continue
        try:
            blob = path.read_text(encoding="utf-8").lower()
        except OSError:
            continue
        if "methodology" in blob or '"methods"' in blob:
            return True
    # Fallback when `extract-sections` sidecars were not pre-built: check RAG index.
    try:
        from ..rag.index import ledger_path
        from ..rag.retrieve import search

        if not ledger_path(cfg).is_file():
            return False
        hits = search(
            cfg,
            "methodology materials and methods research design inclusion criteria",
            k=min(8, max(2, len(keys))),
            keys=set(keys),
        )
        method_markers = (
            "methodology",
            "materials and methods",
            "research design",
            "search strategy",
            "inclusion criteria",
            "data collection",
        )
        for hit in hits or []:
            sec = str(getattr(hit, "section", "") or "").lower()
            txt = str(getattr(hit, "text", "") or "").lower()
            if "method" in sec or any(m in txt for m in method_markers):
                return True
    except Exception:
        return False
    return False


def _stamp_enrich(
    result: Any,
    name: str,
    started: float,
    *,
    log: Any = None,
    factory_id: str = "",
    label: str = "",
) -> None:
    import time

    elapsed = round(time.monotonic() - started, 3)
    timings = getattr(result, "stage_timings", None)
    if isinstance(timings, dict):
        timings[name] = elapsed
    if log is not None and factory_id:
        log.print(f"factory {factory_id}: enrich · {label or name} +{elapsed:.1f}s")


def enrich_corpus(
    cfg: Config,
    *,
    prompt: str,
    collection: str,
    result: Any,
    log: Any = None,
    factory_id: str = "",
) -> None:
    """Mutate ``result`` with RAG/precedent notes. Soft-skip when offline."""
    import time

    keys = sorted(set(result.held) | set(result.new_parents) | set(result.held_no_file))
    try:
        indexed = indexed_keys(cfg, collection)
    except Exception as exc:
        result.notes.append(f"index_unavailable:{exc}")
        indexed = set()
    t_screen = time.monotonic()
    try:
        quarantined, meta_warns = screen_corpus_records(
            cfg, sorted(set(keys) | indexed)
        )
    except Exception as exc:
        quarantined, meta_warns = set(), [f"screen_records_skipped:{exc}"]
    finally:
        _stamp_enrich(
            result, "screen_records_s", t_screen, log=log, factory_id=factory_id, label="screen"
        )
    if quarantined:
        indexed = indexed - quarantined
        result.excluded_synthetic_keys = sorted(quarantined)
        result.notes.append(f"quarantined_synthetic:{len(quarantined)}")
    t_dedup = time.monotonic()
    try:
        surviving = sorted((set(keys) | indexed) - quarantined)
        dedup_map, dedup_warns = deduplicate_corpus_records(cfg, surviving)
    except Exception as exc:
        dedup_map, dedup_warns = {}, [f"dedup_records_skipped:{exc}"]
    finally:
        _stamp_enrich(
            result, "dedup_s", t_dedup, log=log, factory_id=factory_id, label="dedup"
        )
    if dedup_map:
        dup_set = set(dedup_map)
        indexed = indexed - dup_set
        result.held = [k for k in result.held if k not in dup_set]
        result.held_no_file = [k for k in result.held_no_file if k not in dup_set]
        result.new_parents = [k for k in result.new_parents if k not in dup_set]
        result.deduplicated_keys = dict(sorted(dedup_map.items()))
        result.notes.append(f"deduplicated_records:{len(dedup_map)}")
    all_warns = [*meta_warns, *dedup_warns]
    if all_warns:
        result.metadata_warnings = all_warns[:50]
    result.indexed_keys = sorted(indexed)
    if not indexed:
        result.notes.append("index_empty")
    t_methods = time.monotonic()
    try:
        result.methods_passages = detect_methods_passages(cfg, keys or sorted(indexed))
    except Exception as exc:
        result.notes.append(f"methods_skipped:{exc}")
        result.methods_passages = False
    finally:
        _stamp_enrich(
            result,
            "methods_s",
            t_methods,
            log=log,
            factory_id=factory_id,
            label="methods",
        )
    t_prec = time.monotonic()
    _attach_precedent(cfg, prompt, collection, result)
    _stamp_enrich(
        result, "precedent_s", t_prec, log=log, factory_id=factory_id, label="precedent"
    )
    t_q = time.monotonic()
    _attach_questions(cfg, collection, indexed, result)
    _stamp_enrich(
        result, "questions_s", t_q, log=log, factory_id=factory_id, label="questions"
    )


def _attach_precedent(  # pragma: no cover
    cfg: Config, prompt: str, collection: str, result: Any
) -> None:
    try:
        from ..identity import LibraryFingerprint
        from ..precedent import collect_pack, write_pack
        from ..scope import load_scope
        from ..catalogue import open_library
        from ..library import mirrored

        items: list[Any] = []
        try:
            try:
                lib = open_library(cfg, read_only=True)
            except TypeError:
                lib = open_library(cfg)
            backend = mirrored(cfg, lib)
            items = list(load_scope(backend, collections=[collection]).items)
        except Exception:
            items = []
        fp = LibraryFingerprint.from_items(
            items, scope="collection", collection=collection
        )
        rows, findings, counts, _partial = collect_pack(
            cfg, prompt, fp, collections=[collection]
        )
        write_pack(cfg.state_dir, collection, prompt, rows, findings, counts)
        held = [
            r.doi or r.title
            for r in rows
            if getattr(r, "evidence", "") != "public-metadata-only"
        ]
        public = [
            r.doi
            for r in rows
            if getattr(r, "evidence", "") == "public-metadata-only" and r.doi
        ]
        result.precedent_held = [str(x) for x in held if x]
        result.public_metadata_dois = [str(d) for d in public if d]
        pub_lower = {str(d).strip().lower() for d in result.public_metadata_dois if d}
        if pub_lower and items:
            matched_pub_keys = [
                str(getattr(it, "key", "") or "").strip()
                for it in items
                if str(getattr(it, "doi", "") or "").strip().lower() in pub_lower
                and str(getattr(it, "key", "") or "").strip()
            ]
            result.public_metadata_keys = sorted(dict.fromkeys(matched_pub_keys))
    except Exception as exc:
        result.notes.append(f"precedent_skipped:{exc}")


def _attach_questions(  # pragma: no cover
    cfg: Config, collection: str, indexed: set[str], result: Any
) -> None:
    if not indexed:
        return
    try:
        from ..rag.index import ledger_path
        from ..rag.ledger import Ledger
        from ..rag.questions import extract_scope
        from ..rag.answered import run_answered

        ledger = Ledger(ledger_path(cfg))
        items = extract_scope(
            cfg, ledger=ledger, collections=[collection], use_llm=False
        )
        questions = []
        tuples: list[tuple[str, str, int | None]] = []
        for item in items:
            for q in getattr(item, "questions", None) or []:
                text = str(getattr(q, "text", None) or q)
                if text:
                    questions.append(text)
                    tuples.append(
                        (text, str(item.item_key), getattr(item, "year", None))
                    )
        result.questions = questions[:40]
        if tuples:
            pack = run_answered(cfg, tuples[:20], keys=indexed)
            verdicts = []
            for row in getattr(pack, "rows", None) or []:
                verdicts.append(
                    {
                        "question": getattr(row, "question", "") or "",
                        "verdict": getattr(row, "verdict", "") or "",
                    }
                )
            result.answered = verdicts
    except Exception as exc:
        result.notes.append(f"questions_skipped:{exc}")
