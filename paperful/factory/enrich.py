"""Corpus-card enrichments and live collection fingerprints."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..config import Config
from ..mirror import load_record, pdf_for_key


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
    return False


def enrich_corpus(
    cfg: Config,
    *,
    prompt: str,
    collection: str,
    result: Any,
) -> None:
    """Mutate ``result`` with RAG/precedent notes. Soft-skip when offline."""
    keys = sorted(set(result.held) | set(result.new_parents) | set(result.held_no_file))
    try:
        indexed = indexed_keys(cfg, collection)
    except Exception as exc:
        result.notes.append(f"index_unavailable:{exc}")
        indexed = set()
    result.indexed_keys = sorted(indexed)
    if not indexed:
        result.notes.append("index_empty")
    try:
        result.methods_passages = detect_methods_passages(cfg, keys or sorted(indexed))
    except Exception as exc:
        result.notes.append(f"methods_skipped:{exc}")
        result.methods_passages = False
    _attach_precedent(cfg, prompt, collection, result)
    _attach_questions(cfg, collection, indexed, result)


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
            backend = mirrored(cfg, open_library(cfg))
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
