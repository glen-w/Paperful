"""``paperful.cite_support.v1``: per-citation support vs the cited work.

Lexical overlap and TRACE numbers run on held pages (or the ingested
abstract stub). Optional local NLI covers three jobs string search misses:
abstract entailment, same-nouns-opposite-verb, and unrelated/neutral.
Not a truth verdict. Never fetches Crossref/OpenAlex abstracts.
"""

from __future__ import annotations

import importlib.util
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import Config
from .factory.write import MARKER_RE, resolve_citekey, split_draft_sentences
from .fsio import atomic_write_text
from .peer_review import peer_review_id
from .peer_review_claims import (
    THIN_MIN_SCORE,
    THIN_MIN_SHARED,
    bind_claim,
    content_words,
    quote_in_text,
)
from .peer_review_extract import ExtractedDoc, loc_of_span
from .peer_review_overlap import _drop_biblio
from .peer_review_units import Unit
from .store import write_json
from .stuff import StuffSkip

SCHEMA = "paperful.cite_support.v1"
NLI_MODEL = "cross-encoder/nli-deberta-v3-small"
MIXED_NOTE = "passages touch this topic and do not state the claim"

CITE_SUPPORT_PACK_KEYS = frozenset(
    {
        "schema",
        "cite_support_id",
        "created_at",
        "scope",
        "input",
        "counts",
        "rows",
        "skips",
        "nli",
    }
)
HONESTY_BANNER = (
    "Each cite is checked against held text of that work (pages, or the "
    "ingested abstract stub). Lexical overlap and number/unit TRACE always "
    "run. Optional local NLI is not a better search of the PDF body: it "
    "scores paraphrase of a held abstract, opposite-verb contradiction on "
    "high overlap, and unrelated topic words. This is not a truth verdict."
)

COMMENT_CODES = (
    "cite_source_unsupported",
    "cite_source_contradicted",
    "cite_numeric_mismatch",
    "cite_source_unrelated",
)

_UP = frozenset(
    {
        "increase",
        "increases",
        "increased",
        "increasing",
        "higher",
        "greater",
        "rise",
        "rises",
        "risen",
        "rose",
        "improve",
        "improves",
        "improved",
        "faster",
        "more",
    }
)
_DOWN = frozenset(
    {
        "decrease",
        "decreases",
        "decreased",
        "decreasing",
        "lower",
        "fewer",
        "reduce",
        "reduces",
        "reduced",
        "reduction",
        "fall",
        "falls",
        "fell",
        "slower",
        "less",
        "decline",
        "declines",
        "declined",
    }
)
_POLARITY = _UP | _DOWN
_NUM_UNIT = re.compile(
    r"(?P<num>\d+(?:\.\d+)?)\s*(?P<unit>milliseconds|ms|seconds|secs|sec|s|percent|%)?",
    re.I,
)
_YEAR = re.compile(r"^(?:19|20)\d{2}$")
NliFn = Callable[[str, list[str]], str]


@dataclass
class HeldWork:
    item_key: str
    pages: list[tuple[int, str]] = field(default_factory=list)
    abstract: str = ""


@dataclass
class CiteHit:
    item_key: str
    loc: str = ""
    status: str = "unchecked"
    quote: str = ""
    note: str = ""
    nli: str = ""
    source_kind: str = ""  # pages | abstract | none


@dataclass
class CiteSupportRow:
    quote: str
    loc: str = ""
    status: str = "unsupported"
    note: str = ""
    cites: list[CiteHit] = field(default_factory=list)


def cite_support_id(*, kind: str, item_key: str = "", original_name: str = "") -> str:
    return peer_review_id(kind=kind, item_key=item_key, original_name=original_name)


def extra_available() -> bool:
    """True when sentence-transformers can be imported. Does not load the model."""
    try:
        return importlib.util.find_spec("sentence_transformers") is not None
    except ValueError:
        return False


def strip_markers(text: str) -> str:
    return re.sub(r"\s+", " ", MARKER_RE.sub(" ", text or "")).strip()


def parse_markers(text: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for match in MARKER_RE.finditer(text or ""):
        key = (match.group("key") or "").strip()
        loc = (match.group("loc") or "").strip()
        if key:
            out.append((key, loc))
    return out


def _polarity(words: set[str]) -> str:
    up = bool(words & _UP)
    down = bool(words & _DOWN)
    if up and not down:
        return "up"
    if down and not up:
        return "down"
    return ""


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text or "")
    return [p.strip() for p in parts if p.strip()]


def _parse_loc_pages(loc: str) -> set[int]:
    raw = (loc or "").strip().lower()
    if not raw or raw in {"abstract", "body"}:
        return set()
    raw = raw.replace(" ", "")
    if "-" in raw:
        a, b = raw.split("-", 1)
        try:
            lo, hi = int(a), int(b)
        except ValueError:
            return set()
        if lo > hi:
            lo, hi = hi, lo
        return set(range(lo, hi + 1))
    try:
        return {int(raw)}
    except ValueError:
        return set()


def select_window(work: HeldWork, loc: str) -> tuple[str, str, str]:
    """Return (text, loc_label, source_kind)."""
    want_abstract = (loc or "").strip().lower() == "abstract"
    pages = list(work.pages or [])
    abstract = (work.abstract or "").strip()
    wanted = _parse_loc_pages(loc)
    if wanted and pages:
        picked = [(n, t) for n, t in pages if n in wanted]
        if picked:
            text = "\n".join(t for _n, t in picked)
            labels = [str(n) for n, _t in picked]
            loc_s = f"p. {labels[0]}" if len(labels) == 1 else f"pp. {labels[0]}-{labels[-1]}"
            return text, loc_s, "pages"
    if want_abstract:
        if abstract:
            return abstract, "abstract", "abstract"
        if len(pages) == 1:
            return pages[0][1], "abstract", "abstract"
    if pages:
        text = "\n".join(t for _n, t in pages)
        return text, "body", "pages"
    if abstract:
        return abstract, "abstract", "abstract"
    return "", "", "none"


def quantity_forms(text: str) -> list[list[str]]:
    """Per-number search forms (skip years). Includes ms↔s."""
    groups: list[list[str]] = []
    for match in _NUM_UNIT.finditer(text or ""):
        raw = match.group("num")
        if _YEAR.match(raw):
            continue
        unit = (match.group("unit") or "").lower()
        try:
            value = float(raw)
        except ValueError:
            continue
        cands = [raw]
        if unit in {"ms", "milliseconds"}:
            secs = value / 1000.0
            cands.extend([_fmt_num(secs), f"{_fmt_num(secs)} s", f"{raw} ms"])
        elif unit in {"s", "sec", "secs", "seconds"}:
            ms = value * 1000.0
            cands.extend([f"{raw} s", f"{_fmt_num(ms)} ms"])
        elif unit in {"%", "percent"}:
            cands.extend([f"{raw}%", f"{raw} percent"])
        groups.append(list(dict.fromkeys(cands)))
    return groups


def _fmt_num(value: float) -> str:
    if abs(value - round(value)) < 1e-9:
        return str(int(round(value)))
    text = f"{value:.6f}".rstrip("0").rstrip(".")
    return text


def _form_in_text(form: str, hay: str) -> bool:
    if not form:
        return False
    if form in hay or form.casefold() in hay.casefold():
        return True
    compact = form.replace(" ", "").casefold()
    return compact in hay.replace(" ", "").casefold()


def trace_numeric_mismatch(claim: str, cited: str) -> bool:
    hay = cited or ""
    groups = quantity_forms(claim)
    if not groups:
        return False
    for forms in groups:
        if not any(_form_in_text(form, hay) for form in forms):
            return True
    return False


def trace_polarity_contradiction(claim: str, cited: str) -> bool:
    """Opposite polarity in a cited sentence that shares non-polarity stems."""
    claim_words = content_words(claim)
    claim_pol = _polarity(claim_words | {w.lower() for w in re.findall(r"[A-Za-z]+", claim or "")})
    if not claim_pol:
        return False
    stems = claim_words - _POLARITY
    if len(stems) < 2:
        return False
    for sent in _sentences(cited):
        sent_words = content_words(sent)
        raw = {w.lower() for w in re.findall(r"[A-Za-z]+", sent)}
        sent_pol = _polarity(sent_words | raw)
        if not sent_pol or sent_pol == claim_pol:
            continue
        shared = stems & (sent_words - _POLARITY)
        if len(shared) >= 2:
            return True
    return False


def _top_sentences(claim: str, text: str, n: int = 2) -> list[str]:
    ranked: list[tuple[int, str]] = []
    left = content_words(claim)
    for sent in _sentences(text):
        shared = len(left & content_words(sent))
        ranked.append((shared, sent))
    ranked.sort(key=lambda row: (-row[0], -len(row[1])))
    return [s for _n, s in ranked[:n] if s]


def _high_overlap(status: str, score: float, shared: int) -> bool:
    if status in {"supported", "thin"}:
        return True
    return score >= THIN_MIN_SCORE and shared >= THIN_MIN_SHARED


def score_cite(
    claim: str,
    work: HeldWork,
    loc: str,
    *,
    nli_fn: NliFn | None = None,
    nli_enabled: bool = False,
) -> CiteHit:
    window, loc_label, kind = select_window(work, loc)
    hit = CiteHit(item_key=work.item_key, loc=loc_label or loc, source_kind=kind)
    if not window.strip():
        hit.status = "unchecked"
        hit.note = "no held text"
        return hit
    unit = Unit(heading="", loc=loc_label or loc or kind, text=window)
    bound = bind_claim(claim, [unit])
    status = str(bound.get("status") or "unsupported")
    quote = str(bound.get("support_quote") or "")
    score = float(bound.get("score") or 0.0)
    shared = len(content_words(claim) & content_words(window))
    if status == "supported" and quote and not quote_in_text(quote, window):
        status = "unsupported"
        quote = ""
    if trace_numeric_mismatch(claim, window):
        hit.status = "numeric_mismatch"
        hit.quote = quote
        hit.note = "claim number not in cited work text"
        return hit
    if trace_polarity_contradiction(claim, window):
        hit.status = "contradicted"
        hit.quote = quote
        hit.note = "same nouns, opposite verb in cited window"
        return hit
    nli_label = ""
    if nli_enabled and nli_fn is not None:
        premises = _top_sentences(claim, window, 2)
        if premises:
            nli_label = nli_fn(claim, premises)
            hit.nli = nli_label
            if nli_label == "contradicted" and _high_overlap(status, score, shared):
                hit.status = "contradicted"
                hit.quote = quote
                hit.note = "NLI contradiction on high-overlap sentences"
                return hit
            if (
                nli_label == "entailed"
                and status in {"unsupported", "thin"}
                and kind == "abstract"
            ):
                hit.status = "nli_abstract_entailed"
                hit.quote = ""
                hit.note = "NLI entailment from held abstract (not a body quote)"
                return hit
            if nli_label == "neutral" and status != "supported":
                hit.status = "unrelated"
                hit.quote = quote
                hit.note = "NLI neutral on topic overlap"
                return hit
    if status == "thin":
        hit.status = "thin"
        hit.quote = quote
        hit.note = MIXED_NOTE
        return hit
    hit.status = status
    hit.quote = quote
    if status not in {"supported"}:
        hit.note = MIXED_NOTE if shared else ""
    return hit


def rollup_status(hits: list[CiteHit]) -> tuple[str, str]:
    if not hits:
        return "unsupported", ""
    statuses = {h.status for h in hits}
    if "supported" in statuses:
        return "supported", ""
    if "numeric_mismatch" in statuses:
        return "numeric_mismatch", "claim number not in cited work text"
    if "contradicted" in statuses:
        return "contradicted", "same nouns, opposite verb"
    if "nli_abstract_entailed" in statuses and statuses <= {
        "nli_abstract_entailed",
        "thin",
        "unchecked",
        "unsupported",
        "unrelated",
    }:
        return "nli_abstract_entailed", "NLI entailment from held abstract"
    if statuses <= {"unrelated", "thin", "unsupported"} and "unrelated" in statuses:
        if "supported" not in statuses:
            return "unrelated", "cited text is unrelated to the claim"
    if statuses <= {"unchecked"}:
        return "unchecked", "no held text"
    if "thin" in statuses:
        return "thin", MIXED_NOTE
    return "unsupported", ""


def load_held_work(
    cfg: Config,
    key: str,
    *,
    works: dict[str, HeldWork] | None = None,
) -> HeldWork:
    if works is not None:
        return works.get(key) or HeldWork(item_key=key)
    from .peer_review_overlap import load_library_pages
    from .store import load_json

    pages = load_library_pages(cfg, keys={key}).get(key) or []
    abstract = ""
    path = cfg.rag_dir / "text" / f"{key}.json"
    stored = load_json(path) if path.is_file() else {}
    if isinstance(stored, dict):
        abstract = str(stored.get("abstract") or "").strip()
    return HeldWork(item_key=key, pages=pages, abstract=abstract)


def collect_cite_support(
    cfg: Config,
    doc: ExtractedDoc,
    *,
    allowed_keys: set[str] | None = None,
    works: dict[str, HeldWork] | None = None,
    nli_fn: NliFn | None = None,
    on_status: Callable[[str], None] | None = None,
) -> tuple[list[CiteSupportRow], list[StuffSkip], str]:
    say = on_status or (lambda _msg: None)
    min_sent = max(1, int(getattr(cfg, "stuff_min_sentence_words", 8) or 8))
    max_units = max(1, int(getattr(cfg, "stuff_max_units", 200) or 200))
    skips: list[StuffSkip] = []
    body = _drop_biblio(doc.text or "")
    sentences: list[tuple[str, str]] = []
    for sent in split_draft_sentences(body):
        loc = loc_of_span(doc, sent)
        words = len(strip_markers(sent).split())
        if words < min_sent:
            skips.append(StuffSkip(reason="short", quote=sent, loc=loc))
            continue
        sentences.append((sent, loc))
    if len(sentences) > max_units:
        extra = sentences[max_units:]
        sentences = sentences[:max_units]
        for quote, loc in extra:
            skips.append(StuffSkip(reason="over_cap", quote=quote, loc=loc))
    nli_skip = ""
    nli_enabled = bool(getattr(cfg, "cite_support_nli", False))
    scorer = nli_fn
    if nli_enabled and scorer is None:
        if extra_available():
            scorer = make_nli_scorer()
            if scorer is None:
                nli_skip = "nli_skipped: extra_missing"
                nli_enabled = False
        else:
            nli_skip = "nli_skipped: extra_missing"
            nli_enabled = False
    say(f"{len(sentences)} sentence(s) to check")
    pool = set(allowed_keys) if allowed_keys is not None else None
    rows: list[CiteSupportRow] = []
    cache: dict[str, HeldWork] = {}
    total = len(sentences)
    for i, (quote, sent_loc) in enumerate(sentences, start=1):
        say(f"Cite-support {i}/{total}")
        markers = parse_markers(quote)
        if not markers:
            skips.append(StuffSkip(reason="no_marker", quote=quote, loc=sent_loc))
            continue
        claim = strip_markers(quote)
        hits: list[CiteHit] = []
        for raw_key, cite_loc in markers:
            key = resolve_citekey(raw_key, pool) if pool is not None else raw_key
            if pool is not None and key is None:
                hits.append(
                    CiteHit(
                        item_key=raw_key,
                        loc=cite_loc,
                        status="unchecked",
                        note="key not in allowed set",
                    )
                )
                continue
            assert key is not None
            if key not in cache:
                cache[key] = load_held_work(cfg, key, works=works)
            hits.append(
                score_cite(
                    claim,
                    cache[key],
                    cite_loc,
                    nli_fn=scorer,
                    nli_enabled=nli_enabled,
                )
            )
        status, note = rollup_status(hits)
        rows.append(
            CiteSupportRow(
                quote=quote,
                loc=sent_loc,
                status=status,
                note=note,
                cites=hits,
            )
        )
    return rows, skips, nli_skip


def counts_of(rows: list[CiteSupportRow], skips: list[StuffSkip]) -> dict[str, int]:
    by_status: dict[str, int] = {}
    for row in rows:
        by_status[row.status] = by_status.get(row.status, 0) + 1
    return {
        "units": len(rows),
        "skips": len(skips),
        **by_status,
    }


def pack_payload(
    *,
    cid: str,
    scope: str,
    inp: dict[str, Any],
    rows: list[CiteSupportRow],
    skips: list[StuffSkip],
    nli: dict[str, Any],
    created_at: str | None = None,
) -> dict[str, Any]:
    from .stuff import _skip_to_dict

    return {
        "schema": SCHEMA,
        "cite_support_id": cid,
        "created_at": created_at or datetime.now(tz=timezone.utc).isoformat(),
        "scope": scope,
        "input": inp,
        "counts": counts_of(rows, skips),
        "rows": [_row_to_dict(row) for row in rows],
        "skips": [_skip_to_dict(skip) for skip in skips],
        "nli": nli,
    }


def _row_to_dict(row: CiteSupportRow) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "quote": row.quote,
        "loc": row.loc,
        "status": row.status,
        "cites": [
            {
                "item_key": hit.item_key,
                "loc": hit.loc,
                "status": hit.status,
                "quote": hit.quote,
                "source_kind": hit.source_kind,
                **({"note": hit.note} if hit.note else {}),
                **({"nli": hit.nli} if hit.nli else {}),
            }
            for hit in row.cites
        ],
    }
    if row.note:
        payload["note"] = row.note
    return payload


def render_markdown(pack: dict[str, Any]) -> str:
    inp = pack.get("input") or {}
    title = inp.get("title") or inp.get("item_key") or inp.get("path") or "draft"
    counts = pack.get("counts") or {}
    nli = pack.get("nli") or {}
    lines = [
        f"# Cite support — {title}",
        "",
        HONESTY_BANNER,
        "",
        f"Scope: {pack.get('scope') or ''}",
        "",
        (
            f"Sentences {counts.get('units', 0)}; "
            f"supported {counts.get('supported', 0)}; "
            f"skips {counts.get('skips', 0)}."
        ),
        "",
    ]
    skip_nli = str(nli.get("skipped") or "").strip()
    if skip_nli:
        lines.append(f"NLI: {skip_nli}")
        lines.append("")
    elif nli.get("enabled"):
        lines.append("NLI: on (optional extra; not a body-search replacement).")
        lines.append("")
    else:
        lines.append("NLI: off.")
        lines.append("")
    lines.extend(["## Sentences", ""])
    rows = [r for r in (pack.get("rows") or []) if isinstance(r, dict)]
    if not rows:
        lines.append("_None._")
        lines.append("")
    for i, row in enumerate(rows, start=1):
        status = str(row.get("status") or "unsupported")
        loc = str(row.get("loc") or "").strip()
        head = f"### {i}. {status}"
        if loc:
            head += f" ({loc})"
        lines.append(head)
        lines.append("")
        quote = str(row.get("quote") or "").strip()
        if quote:
            clip = quote if len(quote) <= 280 else quote[:279].rstrip() + "…"
            lines.append(f"> {clip}")
            lines.append("")
        note = str(row.get("note") or "").strip()
        if note:
            lines.append(note)
            lines.append("")
        for hit in row.get("cites") or []:
            if not isinstance(hit, dict):
                continue
            bits = [
                f"`{hit.get('item_key') or ''}`",
                str(hit.get("status") or ""),
                str(hit.get("loc") or ""),
            ]
            lines.append("- " + " · ".join(b for b in bits if b))
        lines.append("")
    skips = [s for s in (pack.get("skips") or []) if isinstance(s, dict)]
    if skips:
        lines.extend(["## Skips", ""])
        for skip in skips:
            reason = skip.get("reason") or ""
            quote = skip.get("quote") or ""
            lines.append(f"- `{reason}`: {quote[:80]}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_pack(
    cfg: Config,
    payload: dict[str, Any],
    *,
    stamp: str | None = None,
) -> Path:
    cid = str(payload.get("cite_support_id") or "file")
    stamp = stamp or datetime.now(tz=timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    folder = cfg.state_dir / "cite-support" / stamp
    folder.mkdir(parents=True, exist_ok=True)
    payload.setdefault("schema", SCHEMA)
    payload["created_at"] = (
        payload.get("created_at") or datetime.now(tz=timezone.utc).isoformat()
    )
    payload["cite_support_id"] = cid
    write_json(folder / "pack.json", payload)
    atomic_write_text(folder / "pack.md", render_markdown(payload))
    return folder


def comment_cite_support(text: str, rows: list[CiteSupportRow] | list[dict[str, Any]]) -> str:
    """Append HTML comments for per-cite misses. Does not drop sentences."""
    by_quote: dict[str, CiteSupportRow] = {}
    for raw in rows:
        if isinstance(raw, CiteSupportRow):
            row = raw
        elif isinstance(raw, dict):
            cites = [
                CiteHit(
                    item_key=str(h.get("item_key") or ""),
                    loc=str(h.get("loc") or ""),
                    status=str(h.get("status") or ""),
                    quote=str(h.get("quote") or ""),
                    note=str(h.get("note") or ""),
                    nli=str(h.get("nli") or ""),
                    source_kind=str(h.get("source_kind") or ""),
                )
                for h in (raw.get("cites") or [])
                if isinstance(h, dict)
            ]
            row = CiteSupportRow(
                quote=str(raw.get("quote") or ""),
                loc=str(raw.get("loc") or ""),
                status=str(raw.get("status") or ""),
                note=str(raw.get("note") or ""),
                cites=cites,
            )
        else:
            continue
        key = row.quote.strip()
        if key:
            by_quote[key] = row
    out: list[str] = []
    for line in (text or "").splitlines():
        stripped = line.strip()
        row = by_quote.get(stripped)
        if row is None:
            for part in split_draft_sentences(stripped) or [stripped]:
                row = by_quote.get(part.strip())
                if row is not None:
                    break
        bits: list[str] = []
        if row is not None:
            grouped: dict[str, list[str]] = {
                "cite_numeric_mismatch": [],
                "cite_source_contradicted": [],
                "cite_source_unsupported": [],
                "cite_source_unrelated": [],
            }
            if row.status == "unrelated":
                keys = [h.item_key for h in row.cites if h.item_key]
                grouped["cite_source_unrelated"].extend(keys)
            else:
                for hit in row.cites:
                    if hit.status == "numeric_mismatch":
                        grouped["cite_numeric_mismatch"].append(hit.item_key)
                    elif hit.status == "contradicted":
                        grouped["cite_source_contradicted"].append(hit.item_key)
                    elif hit.status == "unsupported":
                        grouped["cite_source_unsupported"].append(hit.item_key)
                    elif hit.status == "unrelated":
                        grouped["cite_source_unrelated"].append(hit.item_key)
            for code, keys in grouped.items():
                uniq = [k for k in dict.fromkeys(keys) if k]
                if uniq:
                    bits.append(f"<!-- {code}: {', '.join(uniq)} -->")
        if bits:
            out.append(line + " " + " ".join(bits))
        else:
            out.append(line)
    return "\n".join(out) + "\n"


def comment_preprint_vor(text: str, mapping: dict[str, str]) -> str:
    """``mapping`` is item_key → published DOI."""
    if not mapping:
        return text if text.endswith("\n") else (text + "\n" if text else "")
    lines = (text or "").splitlines()
    out: list[str] = []
    for line in lines:
        hit = [(k, doi) for k, doi in mapping.items() if k and k in line]
        if hit:
            bits = [f"{k} → {doi}" for k, doi in hit]
            out.append(line + f" <!-- cited_preprint_has_vor: {', '.join(bits)} -->")
        else:
            out.append(line)
    return "\n".join(out) + "\n"


def make_nli_scorer() -> NliFn | None:
    """Lazy CrossEncoder. Returns None if import or load fails."""
    try:
        from sentence_transformers import CrossEncoder  # type: ignore
    except Exception:
        return None
    try:
        model = CrossEncoder(NLI_MODEL)
    except Exception:
        return None

    def _score(claim: str, premises: list[str]) -> str:
        pairs = [(p, claim) for p in premises if p.strip()]
        if not pairs:
            return "neutral"
        try:
            raw = model.predict(pairs)
        except Exception:
            return "neutral"
        labels = _labels_from_scores(raw)
        if "contradicted" in labels:
            return "contradicted"
        if "entailed" in labels:
            return "entailed"
        return "neutral"

    return _score


def _labels_from_scores(raw: Any) -> list[str]:
    """Map CrossEncoder output to entailed / contradicted / neutral."""
    rows: list[Any]
    if hasattr(raw, "tolist"):
        rows = list(raw.tolist())
    elif isinstance(raw, (list, tuple)):
        rows = list(raw)
    else:
        rows = [raw]
    names = ("contradiction", "entailment", "neutral")
    out: list[str] = []
    for row in rows:
        if isinstance(row, (int, float)):
            continue
        seq = list(row) if isinstance(row, (list, tuple)) else []
        if len(seq) < 3:
            continue
        idx = max(range(3), key=lambda i: float(seq[i]))
        name = names[idx]
        if name == "contradiction":
            out.append("contradicted")
        elif name == "entailment":
            out.append("entailed")
        else:
            out.append("neutral")
    return out
