"""Draft one section at a time from retrieved passages."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..config import Config
from ..fsio import atomic_write_json, atomic_write_text
from .absence import has_absence_claim, is_absence_question
from .schemas import BANNER, factory_dir

RetrieveFn = Callable[[str, list[str]], list[dict[str, Any]]]
CompleteFn = Callable[[str], str]
WriteSectionCb = Callable[[str, int, int, dict[str, Any]], None]

MARKER_RE = re.compile(
    r"\[(?:see\s+)?@(?P<key>[A-Za-z0-9]+)(?:,\s*(?:p\.\s*|pp\.\s*)?(?P<loc>\d+(?:\s*[-–—]\s*\d+)?|abstract|body))?\]",
    re.I,
)
_BARE_KEY_CITE_RE = re.compile(
    r"\[(?!@|see\s)(?P<key>[A-Z0-9]{8})(?:,\s*(?:p\.\s*|pp\.\s*)?(?P<loc>\d+(?:\s*[-–—]\s*\d+)?|abstract|body))?\]"
)
SENTENCE_MARKER_RE = re.compile(
    r"(?:\[(?:see\s+)?@(?P<key>[A-Za-z0-9]+)(?:,\s*(?:p\.\s*|pp\.\s*)?(?P<loc>\d+(?:\s*[-–—]\s*\d+)?|abstract|body))?\]\s*){1,3}[.?!]?\s*$",
    re.I,
)
_GROUPED_CITE_BRACKET_RE = re.compile(r"\[([^\[\]\n]*@[A-Za-z0-9][^\[\]\n]*)\]")
_LOC_PREFIX_IN_CITE_RE = re.compile(
    r"(?i)(,\s*)loc\.?\s+(?=(?:pp?\.?\s*)?\d|abstract\b|body\b)"
)


def normalize_citation_brackets(text: str) -> str:
    """Normalize ``loc pp.`` prefixes and Pandoc ``[@K1, p. 1; @K2, p. 2]`` groups."""
    if not text or "@" not in text:
        return text or ""

    def _norm_bracket(match: re.Match[str]) -> str:
        inner = _LOC_PREFIX_IN_CITE_RE.sub(r"\1", match.group(1).strip())
        parts = [
            p.strip()
            for p in re.split(
                r"\s*;\s*|\s*,\s*(?=(?:see\s+)?@[A-Za-z0-9])",
                inner,
                flags=re.I,
            )
            if p.strip()
        ]
        if len(parts) > 1 and all(
            re.match(r"(?i)^(?:see\s+)?@[A-Za-z0-9]", p) for p in parts
        ):
            cleaned_parts = [_LOC_PREFIX_IN_CITE_RE.sub(r"\1", p) for p in parts]
            return " ".join(f"[{p}]" for p in cleaned_parts)
        return f"[{inner}]"

    return _GROUPED_CITE_BRACKET_RE.sub(_norm_bracket, text)


LATEX_CITE_RE = re.compile(r"\\cite\{", re.I)
DOI_RE = re.compile(r"10\.\d{4,}/[^\s]+")


class FactoryWriteError(ValueError):
    def __init__(self, message: str, *, code: int = 1):
        super().__init__(message)
        self.code = code


_ABBREV_DOT_RE = re.compile(
    r"\b(?:pp?|et\s+al|e\.g|i\.e|cf|vs?|viz|paras?|arts?|secs?|figs?|nos?|vols?|eds?|ch|inc|ltd|co|dr|prof|mr|mrs|ms)\.",
    re.I,
)
_QUOTE_SPAN_RE = re.compile(r'"[^"\n]{1,800}"|[“][^”\n]{1,800}[”]')


def split_draft_sentences(text: str) -> list[str]:
    """Split sentences without treating scholarly abbreviations (``p.``, ``et al.``, ``Art.``) as boundaries."""
    blobs: list[str] = []

    def _stash(match: re.Match[str]) -> str:
        blobs.append(match.group(0))
        return f"\x00{len(blobs) - 1}\x00"

    normalized = normalize_citation_brackets(text or "")
    protected = MARKER_RE.sub(_stash, normalized)
    # Stuff weaves quoted passages that often contain internal periods
    # (treaty articles, numbered lists). Those must stay one host sentence.
    protected = _QUOTE_SPAN_RE.sub(_stash, protected)
    protected = _ABBREV_DOT_RE.sub(lambda m: m.group(0).replace(".", "\x01"), protected)
    parts = re.split(r"(?<=[.?!])\s+", protected)
    out: list[str] = []
    for part in parts:
        restored = re.sub(r"\x00(\d+)\x00", lambda m: blobs[int(m.group(1))], part)
        restored = restored.replace("\x01", ".").strip()
        if restored:
            out.append(restored)
    return out


def _body_paragraphs(text: str) -> list[str]:
    parts = re.split(r"\n\s*\n", (text or "").strip())
    return [p.strip() for p in parts if p.strip()]


def _page_token(raw: str) -> str:
    token = (raw or "").strip().lower().replace("–", "-").replace(" ", "")
    return re.sub(r"^pp?\.", "", token)


def _expand_page_tokens(raw: str) -> set[str]:
    token = _page_token(raw)
    if not token:
        return set()
    out = {token}
    m = re.match(r"^(\d+)-(\d+)$", token)
    if m:
        start, end = int(m.group(1)), int(m.group(2))
        if 0 < start <= end and (end - start) <= 12:
            for p in range(start, end + 1):
                out.add(str(p))
    return out


def _locator_id(row: dict[str, Any]) -> tuple[str, str]:
    key = str(row.get("item_key") or "").strip()
    pages = str(row.get("pages") or "abstract").strip().lower()
    return key, pages


def write_cover_cap(cfg: Config) -> int:
    return max(1, int(getattr(cfg, "factory_write_cover_cap", 24) or 24))


def write_per_key(cfg: Config) -> int:
    return max(1, int(getattr(cfg, "factory_write_per_key", 3) or 3))


def write_batch_size(cfg: Config) -> int:
    return max(1, int(getattr(cfg, "factory_write_batch", 4) or 4))


def write_qa_enabled(cfg: Config) -> bool:
    return bool(getattr(cfg, "factory_write_qa", True))


def write_qa_max(cfg: Config) -> int:
    return max(1, min(8, int(getattr(cfg, "factory_write_qa_max", 4) or 4)))


def passage_batches(
    passages: list[dict[str, Any]], size: int
) -> list[list[dict[str, Any]]]:
    n = max(1, int(size or 1))
    return [passages[i : i + n] for i in range(0, len(passages), n)] if passages else []


def pin_foundational_passages(
    batches: list[list[dict[str, Any]]],
    passages: list[dict[str, Any]],
    counts: dict[str, int | None],
    *,
    slots: int = 2,
) -> list[list[dict[str, Any]]]:
    """Keep the highest-cited retrieved passages in every batch."""
    if not batches or not passages:
        return batches
    seen: list[str] = []
    for row in passages:
        key = str(row.get("item_key") or "").strip()
        if key and key not in seen and counts.get(key) is not None:
            seen.append(key)
    if not seen:
        return batches

    def _rank(key: str) -> tuple[int, str]:
        return (-(counts.get(key) or 0), key)

    pins: list[dict[str, Any]] = []
    pin_keys: set[str] = set()
    for key in sorted(seen, key=_rank):
        if len(pins) >= max(0, slots):
            break
        for row in passages:
            if str(row.get("item_key") or "").strip() != key:
                continue
            pinned = dict(row)
            pinned["foundational"] = True
            if counts.get(key) is not None:
                pinned["cited_by_count"] = counts[key]
            pins.append(pinned)
            pin_keys.add(key)
            break
    if not pins:
        return batches
    out: list[list[dict[str, Any]]] = []
    for batch in batches:
        rest = [
            row
            for row in batch
            if str(row.get("item_key") or "").strip() not in pin_keys
        ]
        out.append([*pins, *rest])
    return out


def cited_counts_for(
    cfg: Config | None, keys: set[str] | list[str]
) -> dict[str, int | None]:
    """Local metrics-cache citation counts. Missing keys stay ``None`` (no network)."""
    if cfg is None:
        return {str(key): None for key in keys}
    try:
        from ..metrics import cited_by_count_for, load_cache

        cache = load_cache(cfg)
    except Exception:
        cache = {}
    out: dict[str, int | None] = {}
    for key in keys:
        token = str(key or "").strip()
        if not token:
            continue
        row = cache.get(token) if isinstance(cache, dict) else None
        out[token] = cited_by_count_for(row if isinstance(row, dict) else None)
    return out


def write_units(sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Flatten outline sections plus optional ``subsections`` into write jobs."""
    units: list[dict[str, Any]] = []
    for section in sections or []:
        if not isinstance(section, dict):
            continue
        parent = dict(section)
        parent["level"] = int(section.get("level") or 2)
        units.append(parent)
        for sub in section.get("subsections") or []:
            if not isinstance(sub, dict):
                continue
            row = dict(sub)
            row["level"] = 3
            if not row.get("item_keys"):
                row["item_keys"] = list(section.get("item_keys") or [])
            units.append(row)
    return units


def prioritize_uncited_passages(
    passages: list[dict[str, Any]],
    already_cited_keys: set[str] | None = None,
    *,
    section_keys: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Lead Round-1 passages with section-bound keys not yet cited in earlier sections."""
    if not passages:
        return []
    cited = set(already_cited_keys or ())
    bound = set(section_keys or ())
    seen_first: set[str] = set()
    b_uncited: list[dict[str, Any]] = []
    other_uncited: list[dict[str, Any]] = []
    b_cited: list[dict[str, Any]] = []
    other_cited: list[dict[str, Any]] = []
    followups: list[dict[str, Any]] = []
    for row in passages:
        pkey = str(row.get("item_key") or "").strip()
        if not pkey or pkey in seen_first:
            followups.append(row)
            continue
        seen_first.add(pkey)
        is_bound = not bound or pkey in bound
        is_cited = pkey in cited
        if is_bound and not is_cited:
            b_uncited.append(row)
        elif not is_cited:
            other_uncited.append(row)
        elif is_bound:
            b_cited.append(row)
        else:
            other_cited.append(row)
    return [*b_uncited, *other_uncited, *b_cited, *other_cited, *followups]


def retrieve_section_passages(
    cfg: Config,
    retrieve: RetrieveFn,
    query: str,
    keys: list[str],
    *,
    heading: str = "",
    job: str = "",
    cap: int | None = None,
    already_cited_keys: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Stratified cover so write is not a single rag_top_k window."""
    from .options import cover_passages

    extra = [part for part in (heading, job) if part]
    limit = cap if cap is not None else write_cover_cap(cfg)
    try:
        rows = cover_passages(
            retrieve,
            query or heading,
            keys,
            cap=limit,
            per_key=write_per_key(cfg),
            queries=extra,
        )
    except Exception as exc:
        from ..rag.index import missing_lance_fragment

        if missing_lance_fragment(exc):
            return []
        raise
    from .passage_class import is_boilerplate_passage

    filtered = [
        row
        for row in rows
        if not is_boilerplate_passage(str(row.get("text") or row.get("passage") or ""))
    ]
    rows = filtered or rows
    return prioritize_uncited_passages(
        rows,
        already_cited_keys,
        section_keys=keys,
    )


def expand_allowed_locators(
    allowed: dict[str, set[str]],
    passages: list[dict[str, Any]],
    *,
    allowed_keys: set[str],
    unread: set[str],
    public: set[str],
) -> dict[str, set[str]]:
    out = {k: set(v) for k, v in allowed.items()}
    for passage in passages:
        pkey = str(passage.get("item_key") or "")
        if not pkey or pkey not in allowed_keys:
            continue
        if pkey in unread or pkey in public:
            continue
        pages = str(passage.get("pages") or "abstract").strip().lower()
        out.setdefault(pkey, set()).add(pages)
        out[pkey].update(_expand_page_tokens(pages))
    return out


def _one_edit(left: str, right: str) -> bool:
    if left == right:
        return False
    if abs(len(left) - len(right)) > 1:
        return False
    if len(left) == len(right):
        return sum(a != b for a, b in zip(left, right, strict=True)) == 1
    short, long = (left, right) if len(left) < len(right) else (right, left)
    i = j = diffs = 0
    while i < len(short) and j < len(long):
        if short[i] == long[j]:
            i += 1
            j += 1
            continue
        diffs += 1
        if diffs > 1:
            return False
        j += 1
    return diffs + (len(long) - j) == 1


def resolve_citekey(key: str, retrieved_keys: set[str]) -> str | None:
    """Exact retrieved key, or the unique retrieved key one edit away."""
    key = (key or "").strip()
    if not key:
        return None
    if key in retrieved_keys:
        return key
    hits = [
        cand
        for cand in retrieved_keys
        if cand and (cand.lower() == key.lower() or _one_edit(key, cand))
    ]
    if len(hits) == 1:
        return hits[0]
    return None


def rewrite_near_keys(text: str, retrieved_keys: set[str]) -> str:
    def _bare(match: re.Match[str]) -> str:
        raw = match.group("key")
        if raw not in retrieved_keys and resolve_citekey(raw, retrieved_keys) is None:
            return match.group(0)
        return "[@" + match.group(0)[1:]

    def _repl(match: re.Match[str]) -> str:
        raw = match.group("key")
        resolved = resolve_citekey(raw, retrieved_keys)
        if not resolved or resolved == raw:
            return match.group(0)
        return match.group(0).replace(raw, resolved, 1)

    filled = _BARE_KEY_CITE_RE.sub(_bare, normalize_citation_brackets(text or ""))
    return MARKER_RE.sub(_repl, filled)


@dataclass
class WriteResult:
    draft_path: Path
    dropped_path: Path
    cites_path: Path
    kept: int = 0
    dropped: int = 0
    cites: list[dict[str, str]] = field(default_factory=list)
    unused_snippets: list[dict[str, Any]] = field(default_factory=list)
    used_locators: list[dict[str, str]] = field(default_factory=list)
    meta_path: Path | None = None


def allowed_locators(option: dict[str, Any]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    units = write_units(list(option.get("sections") or []))
    for section in units:
        for loc in section.get("locators") or []:
            key = str(loc.get("item_key") or "").strip()
            pages = str(loc.get("pages") or "abstract").strip().lower()
            if not key:
                continue
            out.setdefault(key, set()).add(pages)
        for key in section.get("item_keys") or []:
            out.setdefault(str(key), set()).add("abstract")
    return out


def locator_ok(
    key: str,
    loc: str,
    *,
    allowed: dict[str, set[str]],
    public_dois: set[str],
    unread: set[str],
) -> bool:
    key = key.strip()
    loc = (loc or "abstract").strip().lower()
    if key in unread:
        return loc in {"abstract", "body", ""}
    if key in public_dois:
        return False
    pages = allowed.get(key)
    if not pages:
        return False
    if loc in {"abstract", "body", ""}:
        return "abstract" in pages or loc in pages
    want = _page_token(loc)
    expanded: set[str] = set()
    for p in pages:
        expanded.add(p.strip().lower())
        expanded.update(_expand_page_tokens(p))
    return want in expanded or loc in expanded


def _passage_supports(
    sentence: str,
    key: str,
    passages: list[dict[str, Any]],
    *,
    n_markers: int = 1,
) -> bool:
    """True when ``key``'s passages share enough content tokens with ``sentence``."""
    sent_toks = _pair_content_tokens(MARKER_RE.sub("", sentence))
    if len(sent_toks) < 2:
        return False
    blob = " ".join(
        str(p.get("text") or "")
        for p in passages
        if str(p.get("item_key") or "").strip() == key
    )
    overlap = sent_toks & _pair_content_tokens(blob)
    min_ratio = 0.14 if n_markers >= 2 else 0.25
    return len(overlap) >= 2 and (len(overlap) / len(sent_toks)) >= min_ratio


def filter_sentence(
    sentence: str,
    *,
    allowed: dict[str, set[str]],
    public_dois: set[str],
    unread: set[str],
    retrieved_keys: set[str],
    hay: str = "",
    passages: list[dict[str, Any]] | None = None,
) -> tuple[str | None, str | None]:
    text = rewrite_near_keys((sentence or "").strip(), retrieved_keys)
    if not text:
        return None, None
    if LATEX_CITE_RE.search(text):
        return None, "latex_cite"
    match = SENTENCE_MARKER_RE.search(text)
    if not match:
        return None, "no_marker"
    markers = list(MARKER_RE.finditer(text))
    if not markers:
        return None, "no_marker"
    cites: list[tuple[str, str]] = []
    for found in markers:
        key = found.group("key").strip()
        loc = (found.group("loc") or "abstract").strip().lower()
        loc = loc.replace(" ", "")
        resolved = resolve_citekey(key, retrieved_keys)
        if not resolved:
            return None, "marker_not_retrieved"
        key = resolved
        if not locator_ok(
            key, loc, allowed=allowed, public_dois=public_dois, unread=unread
        ):
            if loc not in {"abstract", "body"} and key in unread:
                return None, "unread_page_cite"
            if key in public_dois:
                return None, "public_metadata_page_cite"
            return None, "marker_outside_allowed"
        cites.append((key, loc))
    if len(markers) > 3:
        return None, "too_many_markers"
    if len(markers) > 1 and passages:
        kept_bits: list[str] = []
        for found, (key, _loc) in zip(markers, cites, strict=True):
            if _passage_supports(text, key, passages, n_markers=len(markers)):
                kept_bits.append(found.group(0).strip())
        if len(kept_bits) != len(markers):
            if not kept_bits:
                return None, "no_marker"
            bare = MARKER_RE.sub(" ", text)
            bare = re.sub(r"\s+", " ", bare).strip().rstrip(".!?")
            text = f"{bare} {' '.join(kept_bits)}."
    if hay:
        from ..rewrite_grounding import numbers_ok

        stripped = MARKER_RE.sub("", text)
        if not numbers_ok(stripped, hay):
            return None, "invented_number"
    if _is_fragment(text):
        return None, "fragment"
    if _is_factory_voice(text):
        return None, "factory_voice"
    if _is_hijacked_method(text):
        return None, "hijacked_method"
    return text, None


_HIJACKED_METHOD_RE = re.compile(
    r"\b(?:this\s+(?:study|review|paper|research|article|synthesis)|we)\s+"
    r"(?:observed|interviewed|recruited|surveyed|conducted\s+(?:fieldwork|interviews|ethnograph|a\s+survey|trials|experiments)|"
    r"attended\s+(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)|"
    r"collected\s+(?:field|primary\s+data|samples)|coded\s+field)\b|"
    r"\b(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|several)\s+"
    r"researchers\s+observed\b|"
    r"\bempirical\s+foundation\s+for\s+this\s+review\s+is\s+derived\s+from\s+direct\s+observation\b",
    re.I,
)


def _is_hijacked_method(sentence: str) -> bool:
    body = MARKER_RE.sub("", sentence or "")
    return bool(_HIJACKED_METHOD_RE.search(body))


_AUTHOR_YEAR_FRAG = re.compile(r"^[A-Z][A-Za-z''’-]+(?:\s+et al\.?)\s*\.?$")


_HELD_VOICE = re.compile(
    r"\bheld (?:work|literature|corpus|studies|pdfs?)\b|"
    r"\bthe held\b(?!\s+shelf)|"
    r"\b(?:in|from|within|across|beyond)\s+the\s+(?:provided|retrieved|supplied|given|cited)\s+"
    r"(?:passages?|texts?|snippets?|extracts?|excerpts?)\b|"
    r"\bthe\s+(?:provided|retrieved|supplied)\s+(?:passages?|texts?|snippets?|extracts?)\s+"
    r"(?:do|does|did|cannot|can|lack|omit|focus|consist)\b|"
    r"\bbased\s+solely\s+on\s+(?:this|the\s+provided)\s+passage\b|"
    r"\bno\s+substantive\s+content\s+can\s+be\s+generated\b|"
    r"\ban\s+unattributed\s+(?:19|20)\d{2}\s+(?:analysis|study|paper|article|report)\b",
    re.I,
)
_FRONT_HEADINGS = frozenset({"abstract", "methods"})
_FRAMING_HEADING_RE = re.compile(
    r"(?i)^(?:abstract|introduction|overview|discussion|conclusions?|synthesis|summary)\b|"
    r"\b(?:implications?|outlook|future\s+directions?)\b"
)
ABSTRACT_WORD_CAP = 250
METHODS_WORD_CAP = 400
BODY_SECTION_WORD_CAP = 1500
NEAR_DUP_JACCARD = 0.82


def _is_factory_voice(sentence: str) -> bool:
    body = MARKER_RE.sub("", sentence or "")
    return bool(_HELD_VOICE.search(body))


def _is_fragment(sentence: str) -> bool:
    body = MARKER_RE.sub("", sentence or "").strip()
    if not body:
        return True
    quote = body.lstrip("\"'")
    if quote and quote[0].islower():
        return True
    stripped = body.lstrip()
    if stripped.startswith('"') and (
        "http://" in stripped[:120] or "https://" in stripped[:120]
    ):
        return True
    if stripped.startswith('"') or stripped.startswith("“"):
        if stripped.count('"') + stripped.count("“") + stripped.count("”") == 1:
            return True
        if not re.search(r'[.?!]["”]?\s*$', body):
            return True
    return bool(_AUTHOR_YEAR_FRAG.match(body))


def _para_tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9']{3,}", MARKER_RE.sub("", text or "").lower()))


def near_duplicate_paragraph(
    para: str, prior: list[str], *, threshold: float = NEAR_DUP_JACCARD
) -> bool:
    a = _para_tokens(para)
    if len(a) < 8:
        return False
    for other in prior:
        b = _para_tokens(other)
        if not b:
            continue
        denom = len(a | b)
        if denom and len(a & b) / denom >= threshold:
            return True
    return False


def section_word_cap(heading: str) -> int:
    key = (heading or "").strip().casefold()
    if key == "abstract":
        return ABSTRACT_WORD_CAP
    if key == "methods":
        return METHODS_WORD_CAP
    return BODY_SECTION_WORD_CAP


def _word_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9']+", MARKER_RE.sub("", text or "")))


def _inject_operator_prompt(heading: str, question: str) -> bool:
    if not (question or "").strip():
        return False
    if _FRAMING_HEADING_RE.search((heading or "").strip()):
        return True
    from .genre import prompt_genre

    return prompt_genre(question) == "briefing"


def _work_resume(text: str) -> tuple[list[str], set[str]]:
    lines = (text or "").splitlines()
    heading_at: list[tuple[int, str]] = []
    for i, line in enumerate(lines):
        if line.startswith("### "):
            heading_at.append((i, line[4:].strip()))
        elif line.startswith("## "):
            heading_at.append((i, line[3:].strip()))
    if heading_at:
        last_i, last_h = heading_at[-1]
        rest = "\n".join(lines[last_i + 1 :])
        if last_h.casefold() != "references" and not rest.strip():
            lines = lines[:last_i]
            heading_at = heading_at[:-1]
    done = {
        name
        for _, name in heading_at
        if name.casefold() not in {"references", "not read"}
    }
    return lines, done


def _flush_work(path: Path, lines: list[str]) -> None:
    atomic_write_text(path, "\n".join(lines).rstrip() + "\n")


_TITLE_PAREN_YEAR_RE = re.compile(r"\((?:[A-Za-z]{3,9}\s+)?((?:19|20)\d{2})\)")


def _lookup_record(
    key: str,
    records: dict[str, Any] | None,
    cfg: Config | None,
    cache: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    k = str(key or "").strip()
    if not k:
        return {}
    if isinstance(records, dict) and isinstance(records.get(k), dict):
        return records[k]
    if cache is not None and k in cache:
        return cache[k]
    rec: dict[str, Any] = {}
    if cfg is not None:
        try:
            from ..mirror import load_record

            rec = load_record(cfg.out_dir, k) or {}
        except Exception:
            rec = {}
    if cache is not None:
        cache[k] = rec
    return rec


def _record_year_str(rec: dict[str, Any]) -> str:
    raw = rec.get("year")
    if raw is not None and str(raw).strip():
        return str(raw).strip()
    raw_data = rec.get("data")
    data: dict[str, Any] = raw_data if isinstance(raw_data, dict) else {}
    date_raw = str(rec.get("date") or data.get("date") or "").strip()
    if date_raw:
        dm = re.search(r"\b((?:19|20)\d{2})\b", date_raw)
        if dm:
            return dm.group(1)
    title_raw = str(rec.get("title") or data.get("title") or "")
    m = _TITLE_PAREN_YEAR_RE.search(title_raw)
    return m.group(1) if m else ""


def _record_years(
    records: dict[str, Any] | None,
    keys: list[str] | set[str],
    *,
    cfg: Config | None = None,
) -> list[int]:
    years: list[int] = []
    cache: dict[str, dict[str, Any]] = {}
    for key in keys:
        rec = _lookup_record(str(key), records, cfg, cache)
        if not rec:
            continue
        raw = _record_year_str(rec)
        try:
            year = int(raw) if raw else None
        except (TypeError, ValueError):
            year = None
        if year:
            years.append(year)
    return years


def mixed_year_span(years: list[int], *, delta: int = 8) -> bool:
    if len(years) < 2:
        return False
    return max(years) - min(years) >= delta


def write_corpus_methods(
    *,
    corpus: dict[str, Any],
    queries_pack: dict[str, Any] | None,
    option: dict[str, Any],
    selection: dict[str, Any],
) -> str:
    """Render deterministic, card-grounded scholarly Methods prose from run artifacts."""
    from .contract import CORPUS_METHODS_CLOSE, CORPUS_METHODS_OPEN

    n_held = len(corpus.get("held_pdfs") or [])
    n_unread = len(corpus.get("held_no_file") or [])
    n_new = len(corpus.get("new_parents") or [])
    allowed_n = len(selection.get("allowed_keys") or option.get("allowed_keys") or [])
    year_span = corpus.get("year_span") or [None, None]
    y_start = (
        year_span[0] if isinstance(year_span, list) and len(year_span) >= 1 else None
    )
    y_end = (
        year_span[1] if isinstance(year_span, list) and len(year_span) >= 2 else None
    )
    grey_mode = str(corpus.get("grey") or "skipped")
    grey_reason = str(corpus.get("grey_reason") or "")
    library_only = grey_reason == "library_only" or (
        n_new == 0
        and "library_only" in " ".join(str(x) for x in (corpus.get("notes") or []))
    )

    sents: list[str] = []
    recency = corpus.get("recency_year")
    span_clause = ""
    if recency not in (None, "") and y_end and int(recency) <= int(y_end):
        span_clause = f" with an analytical focus on literature from {int(recency)} onward (through {y_end})"
    elif recency not in (None, ""):
        span_clause = (
            f" with an analytical focus on literature from {int(recency)} onward"
        )
    elif y_start and y_end and y_start != y_end:
        span_clause = f" spanning publication years {y_start} to {y_end}"
    elif y_start:
        span_clause = f" published in {y_start}"

    q_terms = [
        str(q).strip()
        for q in ((queries_pack or {}).get("queries") or [])
        if str(q).strip()
    ]
    if library_only:
        sents.append(
            f"This scoping review synthesises an assembled corpus of {n_held} full-text "
            f"scholarly and policy works{span_clause}."
        )
    else:
        q_clause = (
            f" using {len(q_terms)} structured search queries"
            + (f" ({'; '.join(repr(q) for q in q_terms[:4])})" if q_terms else "")
            if q_terms
            else ""
        )
        sents.append(
            f"Literature identification combined citation snowballing and bibliographic search"
            f"{q_clause}, yielding an eligible full-text corpus of {n_held} works"
            + (f" ({n_new} newly retrieved during this search)" if n_new else "")
            + f"{span_clause}."
        )
        if grey_mode and grey_mode not in {"skipped", "library_only"}:
            sents.append(
                "Targeted web discovery of institutional reports and grey literature "
                "supplemented peer-reviewed bibliographic databases."
            )

    n_quar = len(corpus.get("excluded_synthetic_keys") or [])
    n_dedup = len(corpus.get("deduplicated_keys") or {})
    if n_quar > 0 and n_dedup > 0:
        sents.append(
            f"Title and record screening excluded {n_quar} non-bibliographic records and "
            f"collapsed {n_dedup} duplicate entries prior to full-text synthesis."
        )
    elif n_quar > 0:
        sents.append(
            f"Title and record screening excluded {n_quar} non-bibliographic records "
            "prior to full-text synthesis."
        )
    elif n_dedup > 0:
        sents.append(
            f"Deduplication collapsed {n_dedup} duplicate entries prior to full-text synthesis."
        )
    if n_unread > 0:
        sents.append(
            f"An additional {n_unread} bibliographic records lacking accessible full text "
            "were excluded from page-level synthesis."
        )

    theme_heads = [
        str(s.get("heading") or "").strip()
        for s in (option.get("sections") or [])
        if isinstance(s, dict)
        and str(s.get("heading") or "").strip().casefold()
        not in {"abstract", "methods", "references", "not read"}
    ]
    if theme_heads and allowed_n > 0:
        sents.append(
            f"Across the {allowed_n} focal sources retained for thematic synthesis, "
            "evidence was extracted at the passage level and structured across sections examining "
            + "; ".join(theme_heads)
            + "."
        )
    sents.append(
        "All analytical claims are grounded in verifiable full-text passages or abstracts, "
        "and claims of literature absence are excluded where full-population coverage cannot be guaranteed."
    )
    return f"{CORPUS_METHODS_OPEN}\n" + " ".join(sents) + f"\n{CORPUS_METHODS_CLOSE}"


def write_draft(
    cfg: Config,
    *,
    factory_id: str,
    option: dict[str, Any],
    selection: dict[str, Any],
    retrieve: RetrieveFn,
    complete: CompleteFn,
    unread: set[str] | None = None,
    records: dict[str, Any] | None = None,
    on_section: WriteSectionCb | None = None,
) -> WriteResult:
    run_root = factory_dir(cfg, factory_id)
    dest = run_root / "paper"
    dest.mkdir(parents=True, exist_ok=True)
    allowed = allowed_locators(option)
    public = set(selection.get("public_metadata_keys") or []) | set(
        selection.get("public_metadata_dois") or []
    )
    unread_keys = set(unread or [])
    corpus_card_path = run_root / "corpus.json"
    corpus_card: dict[str, Any] | None = None
    queries_card: dict[str, Any] | None = None
    if corpus_card_path.is_file():
        try:
            corpus_card = json.loads(corpus_card_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            corpus_card = None
    q_path = run_root / "queries.json"
    if q_path.is_file():
        try:
            queries_card = json.loads(q_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            queries_card = None
    prior: list[str] = []
    kept_lines: list[str] = []
    dropped_lines: list[str] = []
    cites: list[dict[str, str]] = []
    kept_n = 0
    drop_n = 0
    unused_snippets: list[dict[str, Any]] = []
    used_locators: list[dict[str, str]] = []
    section_meta: list[dict[str, Any]] = []
    abstract_paras: list[str] = []
    mixed_date_notes: list[str] = []
    work_path = dest / "draft.work.md"
    resume_text = work_path.read_text(encoding="utf-8") if work_path.is_file() else ""
    done_headings: set[str] = set()
    if resume_text.strip():
        kept_lines, done_headings = _work_resume(resume_text)
        prior = list(done_headings)
        resumed_blob = "\n".join(kept_lines)
        kept_n = sum(
            1 for sent in split_draft_sentences(resumed_blob) if MARKER_RE.search(sent)
        )
        for found in MARKER_RE.finditer(resumed_blob):
            rk = found.group("key").strip()
            rloc = (found.group("loc") or "abstract").strip().lower()
            if rk:
                cites.append({"item_key": rk, "citekey": rk, "pages": rloc})
    else:
        kept_lines.append(f"<!-- {BANNER} -->")
        kept_lines.append("")
        kept_lines.append(f"# {option.get('title') or 'Draft'}")
        kept_lines.append("")

    units = write_units(list(option.get("sections") or []))
    total_sections = len(units)
    allowed_keys = set(
        selection.get("allowed_keys") or option.get("allowed_keys") or []
    )
    has_body_units = any(
        str(u.get("heading") or "").strip().casefold() not in _FRONT_HEADINGS
        for u in units
    )
    indexed_units = list(enumerate(units))
    if has_body_units:
        indexed_units = [
            pair
            for pair in indexed_units
            if str(pair[1].get("heading") or "").strip().casefold() != "abstract"
        ] + [
            pair
            for pair in indexed_units
            if str(pair[1].get("heading") or "").strip().casefold() == "abstract"
        ]

    header_lines = list(kept_lines)
    unit_blocks: dict[int, list[str]] = {}
    unit_cites: dict[int, list[dict[str, str]]] = {}
    section_claim_ledger: list[str] = []
    body_cited_passages: list[dict[str, Any]] = []
    body_cited_loc_seen: set[tuple[str, str]] = set()

    def _rebuild_kept_lines() -> list[str]:
        out_lines = list(header_lines)
        for idx in range(total_sections):
            out_lines.extend(unit_blocks.get(idx, []))
        return out_lines

    for exec_pos, (doc_idx, section) in enumerate(indexed_units, start=1):
        sec_i = exec_pos
        heading = str(section.get("heading") or "Section")
        level = int(section.get("level") or 2)
        md_head = "#" * max(2, min(level, 3)) + f" {heading}"
        if heading in done_headings:
            continue
        section_kept_start = kept_n
        section_drop_start = drop_n
        cites_before = len(cites)
        keys = [
            str(k)
            for k in section.get("item_keys") or []
            if str(k) not in unread_keys and str(k) not in public
        ]
        if on_section is not None:
            on_section(
                heading,
                sec_i,
                total_sections,
                {"phase": "start", "keys": len(keys)},
            )
        question = str(selection.get("question") or option.get("question") or "")
        approach = (
            str(selection.get("approach") or option.get("approach") or "review")
            .strip()
            .lower()
        )
        job = str(section.get("job") or "")
        if (
            heading.casefold() == "methods"
            and approach in {"review", "policy", "argument"}
            and isinstance(corpus_card, dict)
        ):
            methods_block = write_corpus_methods(
                corpus=corpus_card,
                queries_pack=queries_card,
                option=option,
                selection=selection,
            )
            unit_blocks[doc_idx] = [md_head, "", methods_block, ""]
            kept_lines = _rebuild_kept_lines()
            n_m_sents = len(
                [
                    s
                    for line in methods_block.splitlines()
                    if not line.strip().startswith("<!--")
                    for s in split_draft_sentences(line)
                ]
            )
            kept_n += max(1, n_m_sents)
            prior.append(heading)
            section_meta.append(
                {
                    "heading": heading,
                    "kept": max(1, n_m_sents),
                    "dropped": 0,
                    "passages": 0,
                    "unused": [],
                    "corpus_methods": True,
                }
            )
            if on_section is not None:
                on_section(
                    heading,
                    sec_i,
                    total_sections,
                    {
                        "kept": max(1, n_m_sents),
                        "dropped": 0,
                        "passages": 0,
                        "omitted": 0,
                    },
                )
            _flush_work(work_path, kept_lines)
            continue
        if _inject_operator_prompt(heading, question):
            retrieve_q = " ".join(part for part in (question, heading, job) if part)
        else:
            retrieve_q = " ".join(part for part in (heading, job) if part)
        front = heading.casefold() in _FRONT_HEADINGS
        passages = retrieve_section_passages(
            cfg,
            retrieve,
            retrieve_q or heading,
            keys,
            heading=heading,
            job=job,
            cap=8 if front else max(24, min(32, len(keys))),
            already_cited_keys=(
                None
                if front
                else {str(c.get("item_key") or "") for c in cites if c.get("item_key")}
            ),
        )
        if heading.casefold() == "abstract" and body_cited_passages:
            seen_abs_locs = {_locator_id(p) for p in passages if p.get("item_key")}
            merged_abs: list[dict[str, Any]] = list(body_cited_passages[:8])
            merged_locs = {_locator_id(p) for p in merged_abs if p.get("item_key")}
            for p in passages:
                lid = _locator_id(p)
                if lid[0] and lid not in merged_locs:
                    merged_abs.append(p)
                    merged_locs.add(lid)
                if len(merged_abs) >= 12:
                    break
            passages = merged_abs or passages
            del seen_abs_locs
        pool_keys = set(keys) | allowed_keys
        section_allowed = expand_allowed_locators(
            allowed,
            passages,
            allowed_keys=pool_keys,
            unread=unread_keys,
            public=public,
        )
        hay = _hay_for(passages, records, cfg=cfg)
        retrieved_all = {
            str(p.get("item_key") or "") for p in passages if p.get("item_key")
        }
        if not retrieved_all:
            dropped_lines.append(md_head)
            dropped_lines.append("omitted: no retrieved passage")
            dropped_lines.append("")
            if on_section is not None:
                on_section(
                    heading,
                    sec_i,
                    total_sections,
                    {"kept": 0, "dropped": 0, "passages": 0, "omitted": 1},
                )
            continue
        section_kept = False
        already: list[str] = []
        section_paras: list[str] = []
        cited_ids: set[tuple[str, str]] = set()
        cap = section_word_cap(heading)
        dup_against = list(abstract_paras) if heading.casefold() != "abstract" else []
        years = _record_years(records, retrieved_all, cfg=cfg)
        for p in passages:
            raw_py = p.get("year")
            try:
                py = (
                    int(str(raw_py))
                    if raw_py is not None and str(raw_py).strip()
                    else None
                )
            except (TypeError, ValueError):
                py = None
            if py:
                years.append(py)
        mixed_dates = mixed_year_span(years, delta=3)
        if mixed_dates:
            mixed_date_notes.append(
                f"mixed-claim: {heading} years {sorted(set(years))}"
            )
        batches = pin_foundational_passages(
            list(passage_batches(passages, write_batch_size(cfg))),
            passages,
            cited_counts_for(cfg, retrieved_all),
        )
        multi_batch = len(batches) >= 2 and not front
        qa_reserve = 0.16 if (multi_batch and write_qa_enabled(cfg)) else 0.0
        target_pool = int(cap * (1.0 - qa_reserve)) if multi_batch else cap
        for batch_idx, batch in enumerate(batches):
            current_words = _word_count("\n\n".join(section_paras))
            if section_paras and current_words >= int(cap * 0.85):
                break
            if front and section_paras:
                break
            remaining_batches = max(1, len(batches) - batch_idx)
            slot_cap = (
                max(
                    120,
                    min(
                        cap - current_words,
                        max(120, target_pool - current_words) // remaining_batches,
                    ),
                )
                if multi_batch
                else max(80, cap - current_words)
            )
            budget_rules: list[str] = []
            if multi_batch:
                budget_rules.append(
                    f"Word budget for this passage batch ({batch_idx + 1} of "
                    f"{len(batches)}): write at most {slot_cap} words across concise "
                    "multi-source paragraphs."
                )
            elif current_words > 0:
                rem = max(80, cap - current_words)
                budget_rules.append(
                    f"Word budget remaining for this section: at most {rem} words."
                )
            prompt = _section_prompt(
                heading,
                section,
                batch,
                prior,
                question=question,
                already_covered=already,
                prior_claims=section_claim_ledger,
                extra_rules=budget_rules or None,
                mixed_dates=mixed_dates,
                records=records,
                cfg=cfg,
            )
            body = complete(prompt)
            added, drop_n, cites, dropped_lines = _keep_body(
                body,
                section_allowed=section_allowed,
                public=public,
                unread_keys=unread_keys,
                retrieved_keys=retrieved_all,
                hay=hay,
                passages=passages,
                cites=cites,
                dropped_lines=dropped_lines,
                drop_n=drop_n,
                already_paras=dup_against + section_paras,
            )
            batch_kept_n = 0
            batch_words = 0
            for para in added:
                para_words = _word_count(para)
                if (
                    multi_batch
                    and batch_kept_n >= 1
                    and (batch_words + para_words) > int(slot_cap * 1.18)
                ):
                    drop_n += 1
                    dropped_lines.append(para)
                    dropped_lines.append("reason: batch_over_cap")
                    dropped_lines.append("")
                    continue
                fitted, drop_n, dropped_lines = _fit_para_under_cap(
                    para,
                    section_paras,
                    cap=cap,
                    drop_n=drop_n,
                    dropped_lines=dropped_lines,
                )
                if fitted is None:
                    continue
                section_paras.append(fitted)
                batch_kept_n += 1
                batch_words += _word_count(fitted)
                already.extend(split_draft_sentences(fitted))
                kept_n += len(split_draft_sentences(fitted))
                section_kept = True
                for sent in split_draft_sentences(para):
                    for found in MARKER_RE.finditer(sent):
                        cited_ids.add(
                            (
                                found.group("key").strip(),
                                (found.group("loc") or "abstract").strip().lower(),
                            )
                        )
        qa_meta: dict[str, Any] = {
            "qa_questions": [],
            "qa_dropped_absence": [],
            "qa_no_hits": [],
            "qa_kept": 0,
        }
        cover_ids = {_locator_id(p) for p in passages if p.get("item_key")}
        qa_passages: list[dict[str, Any]] = []
        over_cap = _word_count("\n\n".join(section_paras)) >= int(cap * 0.88)
        if section_kept and write_qa_enabled(cfg) and not front and not over_cap:
            qa = _section_qa(
                cfg,
                heading=heading,
                section=section,
                question=question,
                already=already,
                retrieve=retrieve,
                complete=complete,
                keys=keys,
                pool_keys=pool_keys,
                cover_ids=cover_ids,
                section_allowed=section_allowed,
                public=public,
                unread_keys=unread_keys,
                records=records,
                on_section=on_section,
                sec_i=sec_i,
                total_sections=total_sections,
            )
            qa_meta = {
                "qa_questions": qa.get("qa_questions") or [],
                "qa_dropped_absence": qa.get("qa_dropped_absence") or [],
                "qa_no_hits": qa.get("qa_no_hits") or [],
                "qa_kept": int(qa.get("qa_kept") or 0),
            }
            qa_passages = list(qa.get("passages") or [])
            drop_n += int(qa.get("drop_n") or 0)
            dropped_lines.extend(qa.get("dropped_lines") or [])
            cites.extend(qa.get("cites") or [])
            for para in qa.get("added") or []:
                fitted, drop_n, dropped_lines = _fit_para_under_cap(
                    para,
                    section_paras,
                    cap=cap,
                    drop_n=drop_n,
                    dropped_lines=dropped_lines,
                )
                if fitted is None:
                    continue
                if near_duplicate_paragraph(fitted, dup_against + section_paras):
                    drop_n += 1
                    dropped_lines.append(fitted)
                    dropped_lines.append("reason: repeated_claim")
                    dropped_lines.append("")
                    continue
                section_paras.append(fitted)
                already.extend(split_draft_sentences(fitted))
                kept_n += len(split_draft_sentences(fitted))
            cited_ids |= set(qa.get("cited_ids") or set())
        if heading.casefold() == "abstract":
            abstract_paras = list(section_paras)
        all_passages = list(passages) + qa_passages
        if not front and section_paras:
            for s in split_draft_sentences(section_paras[0])[:2]:
                clean_s = MARKER_RE.sub("", s).strip()
                if clean_s and len(section_claim_ledger) < 24:
                    section_claim_ledger.append(f"[{heading}] {clean_s[:160]}")
            for p in all_passages:
                lid = _locator_id(p)
                if lid in cited_ids and lid not in body_cited_loc_seen:
                    body_cited_loc_seen.add(lid)
                    body_cited_passages.append(p)
        unused_here = [
            {
                "heading": heading,
                "item_key": str(p.get("item_key") or ""),
                "pages": str(p.get("pages") or "abstract"),
                "text": str(p.get("text") or ""),
            }
            for p in all_passages
            if _locator_id(p) not in cited_ids and p.get("item_key")
        ]
        unused_snippets.extend(unused_here)
        used_locators.extend(
            {"item_key": k, "pages": loc} for k, loc in sorted(cited_ids)
        )
        if not section_kept:
            dropped_lines.append(f"{md_head} omitted (all sentences dropped)")
        else:
            block_out = [md_head, ""]
            for para in section_paras:
                block_out.append(para)
                block_out.append("")
            unit_blocks[doc_idx] = block_out
            unit_cites[doc_idx] = list(cites[cites_before:])
            kept_lines = _rebuild_kept_lines()
            prior.append(heading)
        section_meta.append(
            {
                "heading": heading,
                "kept": kept_n - section_kept_start,
                "dropped": drop_n - section_drop_start,
                "passages": len(all_passages),
                "unused": unused_here,
                **qa_meta,
            }
        )
        if on_section is not None:
            on_section(
                heading,
                sec_i,
                total_sections,
                {
                    "kept": kept_n - section_kept_start,
                    "dropped": drop_n - section_drop_start,
                    "passages": len(passages),
                    "omitted": 0 if section_kept else 1,
                },
            )
        if section_kept:
            _flush_work(work_path, kept_lines)

    if kept_n == 0:
        notes = dest / "notes.md"
        atomic_write_text(
            notes,
            (notes.read_text(encoding="utf-8") if notes.is_file() else "")
            + "empty draft: zero kept sentences\n",
        )
        atomic_write_text(
            dest / "dropped.md",
            ("\n".join(dropped_lines).rstrip() + "\n") if dropped_lines else "",
        )
        raise FactoryWriteError("empty draft; refuse hollow paper")

    if unit_cites:
        ordered_cites: list[dict[str, str]] = []
        for idx in range(total_sections):
            ordered_cites.extend(unit_cites.get(idx, []))
        if ordered_cites:
            cites = ordered_cites
    kept_lines = _rebuild_kept_lines()
    not_read = sorted(public | unread_keys)
    kept_lines.append("## References")
    kept_lines.append("")
    for cite in _unique_cites(cites, by_key=True):
        kept_lines.append(_reference_line(cfg, cite["item_key"], records))
    notes_extra = ""
    if not_read:
        notes_extra = (
            f"not_read_keys: {len(not_read)}\n"
            + "\n".join(f"- {key}" for key in not_read)
            + "\n"
        )
    qa_notes: list[str] = []
    for row in section_meta:
        heading = str(row.get("heading") or "")
        for probe in row.get("qa_no_hits") or []:
            qa_notes.append(f"qa_no_hits: {heading}: {probe}")
        for probe in row.get("qa_dropped_absence") or []:
            qa_notes.append(f"qa_dropped_absence: {heading}: {probe}")
    if qa_notes:
        notes_extra += "\n".join(qa_notes) + "\n"
    if mixed_date_notes:
        notes_extra += "\n".join(mixed_date_notes) + "\n"

    draft_path = dest / "draft.md"
    dropped_path = dest / "dropped.md"
    cites_path = dest / "cites.jsonl"
    meta_path = dest / "write_meta.json"
    atomic_write_text(draft_path, "\n".join(kept_lines).rstrip() + "\n")
    if work_path.is_file():
        try:
            work_path.unlink()
        except OSError:
            pass
    atomic_write_text(
        dropped_path,
        ("\n".join(dropped_lines).rstrip() + "\n") if dropped_lines else "",
    )
    atomic_write_text(
        cites_path,
        "".join(json.dumps(row) + "\n" for row in _unique_cites(cites)),
    )
    atomic_write_json(
        meta_path,
        {
            "schema": "paperful.factory.write_meta.v1",
            "sections": section_meta,
            "used_locators": used_locators,
            "unused_snippets": unused_snippets,
        },
    )
    notes = dest / "notes.md"
    prior_notes = notes.read_text(encoding="utf-8") if notes.is_file() else ""
    atomic_write_text(notes, prior_notes + notes_extra)
    return WriteResult(
        draft_path=draft_path,
        dropped_path=dropped_path,
        cites_path=cites_path,
        kept=kept_n,
        dropped=drop_n,
        cites=_unique_cites(cites),
        unused_snippets=unused_snippets,
        used_locators=used_locators,
        meta_path=meta_path,
    )


def deepen_draft(
    cfg: Config,
    *,
    factory_id: str,
    option: dict[str, Any],
    selection: dict[str, Any],
    retrieve: RetrieveFn,
    complete: CompleteFn,
    headings: set[str],
    unused_snippets: list[dict[str, Any]] | None = None,
    unread: set[str] | None = None,
    records: dict[str, Any] | None = None,
    text: str | None = None,
) -> str:
    """One extra write pass for thin headings using leftover snippets."""
    dest = factory_dir(cfg, factory_id) / "paper"
    draft_path = dest / "draft.md"
    if text is None:
        text = draft_path.read_text(encoding="utf-8") if draft_path.is_file() else ""
    if not text or not headings:
        return text
    public = set(selection.get("public_metadata_dois") or [])
    unread_keys = set(unread or [])
    allowed = allowed_locators(option)
    allowed_keys = set(
        selection.get("allowed_keys") or option.get("allowed_keys") or []
    )
    question = str(selection.get("question") or option.get("question") or "")
    leftover = list(unused_snippets or [])
    units = {
        str(u.get("heading") or ""): u
        for u in write_units(option.get("sections") or [])
    }
    for heading in headings:
        section = units.get(heading) or {"heading": heading, "job": ""}
        snippets = [
            row
            for row in leftover
            if str(row.get("heading") or "") == heading and row.get("item_key")
        ]
        if not snippets:
            snippets = [
                row
                for row in leftover
                if str(row.get("item_key") or "")
                in {str(k) for k in section.get("item_keys") or []}
            ]
        if not snippets:
            keys = [
                str(k)
                for k in section.get("item_keys") or []
                if str(k) not in unread_keys and str(k) not in public
            ]
            retrieve_q = " ".join(
                part for part in (question, heading, section.get("job") or "") if part
            )
            snippets = retrieve_section_passages(
                cfg,
                retrieve,
                retrieve_q or heading,
                keys,
                heading=heading,
                job=str(section.get("job") or ""),
            )
        if not snippets:
            continue
        section_allowed = expand_allowed_locators(
            allowed,
            snippets,
            allowed_keys=allowed_keys
            | {str(k) for k in section.get("item_keys") or []},
            unread=unread_keys,
            public=public,
        )
        hay = _hay_for(snippets, records, cfg=cfg)
        already = _section_sentences(text, heading)
        paras: list[str] = []
        for batch in passage_batches(snippets, write_batch_size(cfg)):
            retrieved_keys = {
                str(p.get("item_key") or "") for p in batch if p.get("item_key")
            }
            prompt = _section_prompt(
                heading,
                section,
                batch,
                [],
                question=question,
                already_covered=already,
                records=records,
                cfg=cfg,
            )
            body = complete(prompt)
            added, _drop, _cites, _dropped = _keep_body(
                body,
                section_allowed=section_allowed,
                public=public,
                unread_keys=unread_keys,
                retrieved_keys=retrieved_keys,
                hay=hay,
                passages=snippets,
                cites=[],
                dropped_lines=[],
                drop_n=0,
            )
            paras.extend(added)
            already.extend(
                sent for para in added for sent in split_draft_sentences(para)
            )
        if paras:
            text = _inject_paragraphs(text, heading, paras)
    atomic_write_text(draft_path, text if text.endswith("\n") else text + "\n")
    return text


_PAIR_STOPWORDS = frozenset(
    {
        "about",
        "above",
        "across",
        "after",
        "against",
        "although",
        "among",
        "analysis",
        "approach",
        "argues",
        "argued",
        "article",
        "author",
        "authors",
        "because",
        "before",
        "between",
        "beyond",
        "concerning",
        "context",
        "current",
        "despite",
        "different",
        "during",
        "example",
        "existing",
        "first",
        "following",
        "further",
        "furthermore",
        "general",
        "given",
        "however",
        "important",
        "including",
        "indicate",
        "indicates",
        "moreover",
        "notably",
        "overall",
        "paper",
        "particular",
        "particularly",
        "present",
        "provide",
        "provides",
        "rather",
        "recent",
        "regarding",
        "remain",
        "remains",
        "review",
        "second",
        "section",
        "several",
        "should",
        "significant",
        "similar",
        "specific",
        "specifically",
        "still",
        "study",
        "studies",
        "suggest",
        "suggests",
        "their",
        "there",
        "therefore",
        "these",
        "those",
        "through",
        "under",
        "various",
        "whereas",
        "whether",
        "which",
        "while",
        "within",
        "without",
        "would",
    }
)


def _pair_content_tokens(text: str) -> set[str]:
    cleaned = MARKER_RE.sub("", text or "").lower()
    return {
        tok for tok in re.findall(r"[a-z]{5,}", cleaned) if tok not in _PAIR_STOPWORDS
    }


def _hay_for(
    passages: list[dict[str, Any]],
    records: dict[str, Any] | None,
    *,
    cfg: Config | None = None,
) -> str:
    cache: dict[str, dict[str, Any]] = {}
    parts: list[str] = []
    for p in passages:
        key = str(p.get("item_key") or "").strip()
        rec = _lookup_record(key, records, cfg, cache)
        rec_yr = _record_year_str(rec)
        parts.append(
            " ".join(
                bit
                for bit in (
                    str(p.get("text") or ""),
                    str(p.get("pages") or ""),
                    str(p.get("year") or ""),
                    rec_yr,
                    str(rec.get("title") or ""),
                )
                if bit
            )
        )
    return " ".join(parts)


def _fit_para_under_cap(
    para: str,
    section_paras: list[str],
    *,
    cap: int,
    drop_n: int,
    dropped_lines: list[str],
) -> tuple[str | None, int, list[str]]:
    """Keep a prefix of ``para`` when the whole paragraph would exceed ``cap``."""
    trial = "\n\n".join(section_paras + [para])
    if not section_paras or _word_count(trial) <= cap:
        return para, drop_n, dropped_lines
    kept_sents: list[str] = []
    rest: list[str] = []
    overflow = False
    for sent in split_draft_sentences(para):
        if overflow:
            rest.append(sent)
            continue
        cand = " ".join(kept_sents + [sent])
        if _word_count("\n\n".join(section_paras + [cand])) > cap:
            overflow = True
            rest.append(sent)
            continue
        kept_sents.append(sent)
    if rest:
        drop_n += 1
        dropped_lines.append(" ".join(rest))
        dropped_lines.append("reason: over_cap")
        dropped_lines.append("")
    if not kept_sents:
        return None, drop_n, dropped_lines
    return " ".join(kept_sents), drop_n, dropped_lines


def _inherit_prev_marker(
    sentence: str,
    prev_kept: str,
    *,
    passages: list[dict[str, Any]],
    section_allowed: dict[str, set[str]],
    public: set[str],
    unread_keys: set[str],
    retrieved_keys: set[str],
    hay: str,
) -> str | None:
    """Attach the previous kept sentence's last marker when the passage still supports it."""
    raw = (sentence or "").strip()
    if "[@" in raw or len(re.findall(r"[A-Za-z0-9']+", raw)) < 7:
        return None
    if has_absence_claim(raw):
        return None
    prev_markers = list(MARKER_RE.finditer(prev_kept or ""))
    if not prev_markers:
        return None
    inh_key = prev_markers[-1].group("key").strip()
    inh_marker = prev_markers[-1].group(0).strip()
    sent_toks = _pair_content_tokens(raw)
    if len(sent_toks) < 2:
        return None
    passage_blob = " ".join(
        str(p.get("text") or "")
        for p in passages
        if str(p.get("item_key") or "").strip() == inh_key
    )
    overlap = sent_toks & _pair_content_tokens(passage_blob)
    if len(overlap) < 2 or (len(overlap) / len(sent_toks)) < 0.25:
        return None
    repaired = re.sub(r"([.!?]+)$", f" {inh_marker}\\1", raw)
    if repaired == raw:
        repaired = f"{raw} {inh_marker}."
    kept, _ = filter_sentence(
        repaired,
        allowed=section_allowed,
        public_dois=public,
        unread=unread_keys,
        retrieved_keys=retrieved_keys,
        hay=hay,
        passages=passages,
    )
    return kept


def _recover_pair_marker(
    sentence: str,
    next_sentence: str,
    *,
    passages: list[dict[str, Any]],
    section_allowed: dict[str, set[str]],
    public: set[str],
    unread_keys: set[str],
    retrieved_keys: set[str],
    hay: str,
) -> str | None:
    """Attach the next sentence's single ``[@KEY, loc]`` when passage-supported."""
    raw = (sentence or "").strip()
    if (
        "[@" in raw
        or len(re.findall(r"[A-Za-z0-9']+", raw)) < 7
        or has_absence_claim(raw)
    ):
        return None
    next_markers = list(MARKER_RE.finditer(next_sentence or ""))
    if len(next_markers) != 1:
        return None
    next_kept, _ = filter_sentence(
        next_sentence,
        allowed=section_allowed,
        public_dois=public,
        unread=unread_keys,
        retrieved_keys=retrieved_keys,
        hay=hay,
    )
    if next_kept is None:
        return None
    inh_key = next_markers[0].group("key").strip()
    inh_marker = next_markers[0].group(0).strip()
    sent_toks = _pair_content_tokens(raw)
    if len(sent_toks) < 2:
        return None
    passage_blob = " ".join(
        str(p.get("text") or "")
        for p in passages
        if str(p.get("item_key") or "").strip() == inh_key
    )
    pass_toks = _pair_content_tokens(passage_blob)
    overlap = sent_toks & pass_toks
    if len(overlap) < 2 or (len(overlap) / len(sent_toks)) < 0.25:
        return None
    repaired = re.sub(r"([.!?]+)$", f" {inh_marker}\\1", raw)
    if repaired == raw:
        repaired = f"{raw} {inh_marker}."
    kept, _ = filter_sentence(
        repaired,
        allowed=section_allowed,
        public_dois=public,
        unread=unread_keys,
        retrieved_keys=retrieved_keys,
        hay=hay,
    )
    return kept


def _keep_body(
    body: str,
    *,
    section_allowed: dict[str, set[str]],
    public: set[str],
    unread_keys: set[str],
    retrieved_keys: set[str],
    hay: str,
    passages: list[dict[str, Any]],
    cites: list[dict[str, str]],
    dropped_lines: list[str],
    drop_n: int,
    already_paras: list[str] | None = None,
) -> tuple[list[str], int, list[dict[str, str]], list[str]]:
    added: list[str] = []
    seen = list(already_paras or [])
    for para in _body_paragraphs(body):
        para_kept: list[str] = []
        sents = split_draft_sentences(para)
        for idx, sentence in enumerate(sents):
            kept, reason = filter_sentence(
                sentence,
                allowed=section_allowed,
                public_dois=public,
                unread=unread_keys,
                retrieved_keys=retrieved_keys,
                hay=hay,
                passages=passages,
            )
            if kept is None and reason == "no_marker" and idx + 1 < len(sents):
                kept = _recover_pair_marker(
                    sentence,
                    sents[idx + 1],
                    passages=passages,
                    section_allowed=section_allowed,
                    public=public,
                    unread_keys=unread_keys,
                    retrieved_keys=retrieved_keys,
                    hay=hay,
                )
            if kept is None and reason == "no_marker" and para_kept:
                kept = _inherit_prev_marker(
                    sentence,
                    para_kept[-1],
                    passages=passages,
                    section_allowed=section_allowed,
                    public=public,
                    unread_keys=unread_keys,
                    retrieved_keys=retrieved_keys,
                    hay=hay,
                )
            if kept is None:
                drop_n += 1
                dropped_lines.append(sentence.strip())
                dropped_lines.append(f"reason: {reason}")
                dropped_lines.append("")
                continue
            if has_absence_claim(kept):
                drop_n += 1
                dropped_lines.append(kept)
                dropped_lines.append("reason: absence_claim")
                dropped_lines.append("")
                continue
            if DOI_RE.search(MARKER_RE.sub("", kept)) and not _doi_in_passages(
                kept, passages
            ):
                drop_n += 1
                dropped_lines.append(kept)
                dropped_lines.append("reason: invented_doi")
                dropped_lines.append("")
                continue
            para_kept.append(kept)
            for found in MARKER_RE.finditer(kept):
                cites.append(
                    {
                        "item_key": found.group("key").strip(),
                        "citekey": found.group("key").strip(),
                        "pages": (found.group("loc") or "abstract").strip().lower(),
                    }
                )
        if para_kept:
            joined = " ".join(para_kept)
            if near_duplicate_paragraph(joined, seen):
                drop_n += 1
                dropped_lines.append(joined)
                dropped_lines.append("reason: repeated_claim")
                dropped_lines.append("")
                continue
            added.append(joined)
            seen.append(joined)
    return added, drop_n, cites, dropped_lines


def _section_sentences(text: str, heading: str) -> list[str]:
    body = _heading_body(text, heading)
    out: list[str] = []
    for para in _body_paragraphs(body):
        out.extend(split_draft_sentences(para))
    return out


def _heading_body(text: str, heading: str) -> str:
    for prefix in ("## ", "### "):
        needle = f"{prefix}{heading}"
        idx = (text or "").find(needle)
        if idx < 0:
            continue
        rest = text[idx + len(needle) :]
        nxt = re.search(r"\n#{2,3} ", rest)
        return rest[: nxt.start()] if nxt else rest
    return ""


def _inject_paragraphs(text: str, heading: str, paras: list[str]) -> str:
    block = "\n\n".join(paras)
    if not block:
        return text
    for prefix in ("## ", "### "):
        needle = f"{prefix}{heading}"
        idx = (text or "").find(needle)
        if idx < 0:
            continue
        rest_start = idx + len(needle)
        rest = text[rest_start:]
        nxt = re.search(r"\n#{2,3} ", rest)
        insert_at = rest_start + (nxt.start() if nxt else len(rest.rstrip()))
        return text[:insert_at].rstrip() + "\n\n" + block + "\n" + text[insert_at:]
    return text


def _reference_line(cfg: Config, key: str, records: dict[str, Any] | None) -> str:
    from .cite_render import clean_author_label, clean_record_title

    rec: dict[str, Any] = {}
    if records and key in records:
        rec = dict(records[key] or {})
    else:
        try:
            from ..mirror import load_record

            rec = load_record(cfg.out_dir, key) or {}
        except Exception:
            rec = {}
    title = clean_record_title(str(rec.get("title") or "")) or key
    year = _record_year_str(rec)
    doi = rec.get("doi") or ""
    author = clean_author_label(rec, key=key)
    extra = f" DOI: {doi}" if doi else ""
    year_str = f" ({year})" if year else ""
    if author:
        return f"- {author}{year_str}. {title}.{extra} [{key}]"
    return f"- {title}{year_str}.{extra} [{key}]"


def _unique_cites(
    rows: list[dict[str, str]], *, by_key: bool = False
) -> list[dict[str, str]]:
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, str]] = []
    for row in rows:
        item = row.get("item_key") or ""
        key = (item, "") if by_key else (item, row.get("pages") or "")
        if key in seen:
            continue
        seen.add(key)
        out.append(row)
    return out


def _doi_in_passages(sentence: str, passages: list[dict[str, Any]]) -> bool:
    blob = " ".join(str(p.get("text") or "") for p in passages)
    for match in DOI_RE.findall(sentence):
        if match not in blob:
            return False
    return True


def _parse_qa_questions(raw: str, *, cap: int) -> list[str]:
    from ..peer_review_llm import parse_llm_json

    data = parse_llm_json(raw) or {}
    out: list[str] = []
    for item in data.get("questions") or []:
        text = str(item).strip()
        if not text:
            continue
        out.append(text)
        if len(out) >= cap:
            break
    return out


def _qa_questions_prompt(
    heading: str,
    section: dict[str, Any],
    *,
    question: str,
    already: list[str],
    cap: int,
) -> str:
    lines = [
        'Return JSON only: {"questions": ["probing question", "..."]}',
        f"Ask at most {cap} questions about this drafted section that held "
        "passages might still answer.",
        "Do not ask whether the literature, corpus, or anyone lacks work.",
        "Do not invent titles, DOIs, or keys.",
        f"Heading: {heading}",
        f"Job: {section.get('job') or ''}",
    ]
    if question:
        lines.append(f"Operator prompt: {question}")
    lines.append("Drafted sentences:")
    for sent in already[-12:]:
        lines.append(f"- {sent}")
    return "\n".join(lines)


def _section_qa(
    cfg: Config,
    *,
    heading: str,
    section: dict[str, Any],
    question: str,
    already: list[str],
    retrieve: RetrieveFn,
    complete: CompleteFn,
    keys: list[str],
    pool_keys: set[str],
    cover_ids: set[tuple[str, str]],
    section_allowed: dict[str, set[str]],
    public: set[str],
    unread_keys: set[str],
    records: dict[str, Any] | None,
    on_section: WriteSectionCb | None,
    sec_i: int,
    total_sections: int,
) -> dict[str, Any]:
    """Question → RAG → complete for one kept section. Never writes absence prose."""
    cap = write_qa_max(cfg)
    if on_section is not None:
        on_section(
            heading,
            sec_i,
            total_sections,
            {"phase": "qa", "keys": len(keys)},
        )
    raw = complete(
        _qa_questions_prompt(
            heading,
            section,
            question=question,
            already=already,
            cap=cap,
        )
    )
    posed: list[str] = []
    dropped_absence: list[str] = []
    for item in _parse_qa_questions(raw, cap=cap):
        if is_absence_question(item):
            dropped_absence.append(item)
            continue
        posed.append(item)
    no_hits: list[str] = []
    new_passages: list[dict[str, Any]] = []
    seen_new: set[tuple[str, str]] = set()
    asked: list[str] = []
    for probe in posed:
        hits = retrieve_section_passages(
            cfg,
            retrieve,
            probe,
            sorted(pool_keys),
            heading=heading,
            job=str(section.get("job") or ""),
        )
        fresh: list[dict[str, Any]] = []
        for row in hits:
            loc = _locator_id(row)
            if not loc[0] or loc in cover_ids or loc in seen_new:
                continue
            if str(row.get("item_key") or "") not in pool_keys:
                continue
            seen_new.add(loc)
            fresh.append(row)
        if not fresh:
            no_hits.append(probe)
            continue
        asked.append(probe)
        new_passages.extend(fresh)
    empty = {
        "qa_questions": posed,
        "qa_dropped_absence": dropped_absence,
        "qa_no_hits": no_hits,
        "qa_kept": 0,
        "added": [],
        "cites": [],
        "dropped_lines": [],
        "drop_n": 0,
        "passages": [],
        "cited_ids": set(),
    }
    if not new_passages:
        return empty
    section_allowed = expand_allowed_locators(
        section_allowed,
        new_passages,
        allowed_keys=pool_keys,
        unread=unread_keys,
        public=public,
    )
    hay = _hay_for(new_passages, records, cfg=cfg)
    prompt = _section_prompt(
        heading,
        section,
        new_passages,
        [],
        question=question,
        already_covered=already,
        extra_rules=[
            "Answer only the follow-up questions these passages support.",
            "Do not write that the literature, corpus, or anyone lacks a topic.",
            "Questions:",
            *[f"- {q}" for q in asked],
        ],
        records=records,
        cfg=cfg,
    )
    body = complete(prompt)
    retrieved_keys = {
        str(p.get("item_key") or "") for p in new_passages if p.get("item_key")
    }
    added, drop_n, cites, dropped_lines = _keep_body(
        body,
        section_allowed=section_allowed,
        public=public,
        unread_keys=unread_keys,
        retrieved_keys=retrieved_keys,
        hay=hay,
        passages=new_passages,
        cites=[],
        dropped_lines=[],
        drop_n=0,
        already_paras=list(already),
    )
    kept_paras: list[str] = []
    cited_ids: set[tuple[str, str]] = set()
    qa_kept = 0
    for para in added:
        keep_sents: list[str] = []
        for sent in split_draft_sentences(para):
            if has_absence_claim(sent):
                drop_n += 1
                dropped_lines.append(sent.strip())
                dropped_lines.append("reason: absence_claim")
                dropped_lines.append("")
                continue
            keep_sents.append(sent)
            qa_kept += 1
            for found in MARKER_RE.finditer(sent):
                cited_ids.add(
                    (
                        found.group("key").strip(),
                        (found.group("loc") or "abstract").strip().lower(),
                    )
                )
        if keep_sents:
            kept_paras.append(
                " ".join(keep_sents) if len(keep_sents) > 1 else keep_sents[0]
            )
    return {
        "qa_questions": posed,
        "qa_dropped_absence": dropped_absence,
        "qa_no_hits": no_hits,
        "qa_kept": qa_kept,
        "added": kept_paras,
        "cites": cites,
        "dropped_lines": dropped_lines,
        "drop_n": drop_n,
        "passages": new_passages,
        "cited_ids": cited_ids,
        "section_allowed": section_allowed,
    }


def _passage_provenance_tag(
    row: dict[str, Any],
    *,
    records: dict[str, Any] | None = None,
    cfg: Config | None = None,
) -> str:
    from .cite_render import clean_author_label

    key = str(row.get("item_key") or "").strip()
    rec: dict[str, Any] = {}
    if isinstance(records, dict) and isinstance(records.get(key), dict):
        rec = records[key]
    elif cfg is not None and key:
        try:
            from ..mirror import load_record

            rec = load_record(cfg.out_dir, key) or {}
        except Exception:
            rec = {}
    year = str(row.get("year") or rec.get("year") or "").strip()
    author = clean_author_label(
        rec, key=key, fallback_author=str(row.get("author") or "").strip()
    )
    itype = str(row.get("item_type") or rec.get("item_type") or "").strip()
    who = author or ("Unattributed" if year else "")
    bits = [b for b in (" ".join(x for x in (who, year) if x), itype) if b]
    return f" [{', '.join(bits)}]" if bits else ""


def _section_prompt(
    heading: str,
    section: dict[str, Any],
    passages: list[dict[str, Any]],
    prior: list[str],
    question: str = "",
    already_covered: list[str] | None = None,
    prior_claims: list[str] | None = None,
    extra_rules: list[str] | None = None,
    mixed_dates: bool = False,
    records: dict[str, Any] | None = None,
    cfg: Config | None = None,
) -> str:
    keys = sorted(
        {str(row.get("item_key") or "") for row in passages if row.get("item_key")}
    )
    head = (heading or "").strip().casefold()
    lines = [
        "Write this section from the passages only.",
        "Write paragraphs separated by blank lines, not one sentence per line.",
        "Copy KEY characters exactly. Do not invent numbers, DOIs, or keys.",
        "Do not pad. Do not repeat claims already covered.",
        "Never adopt a cited study's empirical fieldwork, interviews, or observations as your own methodology.",
        "Never refer to a source as 'unattributed' in prose; state the substantive finding directly and end with [@KEY, p. N].",
        f"Allowed keys: {', '.join(keys)}",
        f"Heading: {heading}",
        f"Job: {section.get('job') or ''}",
    ]
    if head == "abstract":
        lines.append(
            "Every sentence must end with one to three separate bracket markers "
            "[@KEY] or [@KEY, p. N] or [@KEY, abstract] (never write 'loc')."
        )
        lines.append(
            "Write a cohesive journal abstract in 5-8 sentences (at most 250 words) "
            "synthesising: (1) research problem and scope, (2) synthesis focus, "
            "(3) cross-cutting findings across the manuscript's sections, and "
            "(4) governance, theoretical, or policy implications."
        )
        lines.append(
            "Synthesise concepts directly rather than listing authors chronologically "
            "(do not open sentences with 'Writing in YYYY, ...'). "
            "Do not recap search mechanics or restate every outline heading."
        )
    elif head == "methods":
        lines.append(
            "Every sentence must end with a marker [@KEY] or [@KEY, p. N] or [@KEY, abstract]."
        )
        lines.append(
            "One paragraph on inclusion from the held shelf and how the paper "
            "is organised."
        )
        lines.append(
            "Do not recap cited papers' search strategies or database hit counts."
        )
    else:
        lines.append(
            "Every sentence ends with one, two, or three separate bracket markers "
            "(for example [@KEY, p. 4] or [@KEY1, p. 4] [@KEY2, pp. 8-9] or [@KEY, abstract]; "
            "never write the literal word 'loc'). A sentence that reports one passage's "
            "finding, quote, or number ends with that one marker. A sentence that states a "
            "comparative or cross-cutting point supported by multiple passages in this batch "
            "ends with two or three adjacent markers, one per supporting passage, highest "
            "cited_by_count first. Do not end five consecutive sentences on the "
            "same single key when the batch contains other supporting passages. "
            "Never write an unmarked setup sentence. Omit sub-points not covered by the "
            "passages; never mention 'the provided passages' or 'the cited texts'."
        )
        lines.append(
            "Develop the section job: core arguments, mechanisms, evidence, and "
            "points of disagreement."
        )
        if "inventory" in head or "thematic" in head:
            lines.append(
                "When the job is an inventory or thematic map, open with a markdown "
                "table (Theme | Instruments or examples | Sources) citing allowed "
                "keys, then use ### subheadings for distinct themes."
            )
    if mixed_dates:
        lines.append(
            "Passages span multiple publication years; attribute time-sensitive or "
            "superseded claims to their source year in past tense, and never state in "
            "present tense that a milestone or treaty adoption is still pending when a "
            "newer passage reports its completion. Vary sentence openings: lead with "
            "concepts, mechanisms, or comparative clauses rather than repeating "
            "'Writing in YYYY, Author noted...' (use 'Writing in YYYY' at most once)."
        )
    for rule in extra_rules or []:
        lines.append(rule)
    if question and _inject_operator_prompt(heading, question):
        lines.append(f"Operator prompt: {question}")
        lines.append(
            "Answer that prompt in this section. Do not recap cited papers' "
            "search strategies or database hit counts unless the heading is "
            "Methods of this briefing."
        )
    if prior:
        lines.append("Already written sections: " + ", ".join(prior))
    if prior_claims and head != "abstract":
        lines.append(
            "Facts and baseline definitions already established in earlier sections "
            "(do not re-introduce from scratch; reference briefly and advance the argument):"
        )
        for claim in prior_claims[-16:]:
            lines.append(f"- {claim}")
    elif prior_claims and head == "abstract":
        lines.append(
            "Core section takeaways drafted in the body (synthesise across these themes "
            "using only facts supported by the Passages below):"
        )
        for claim in prior_claims[:12]:
            lines.append(f"- {claim}")
    if already_covered:
        lines.append("Already covered in this section (do not repeat):")
        for sent in already_covered[-16:]:
            clean_sent = MARKER_RE.sub("", sent).strip()
            lines.append(f"- {clean_sent or sent}")
    titles: list[str] = []
    for row in passages:
        key = str(row.get("item_key") or "").strip()
        rec = _lookup_record(key, records, cfg, {})
        title = str(rec.get("title") or "").strip()
        if title:
            titles.append(title)
    if titles:
        from .finish import acronym_prompt_rule

        rule = acronym_prompt_rule("\n".join(titles))
        if rule:
            lines.append(rule)
    lines.append("Passages:")
    for row in passages:
        pkey = str(row.get("item_key") or "")
        pages = row.get("pages") or "abstract"
        prov = _passage_provenance_tag(row, records=records, cfg=cfg)
        found = " foundational" if row.get("foundational") else ""
        count = row.get("cited_by_count")
        count_bit = f" cited_by={count}" if count is not None else ""
        lines.append(
            f"- {pkey}{prov}{found}{count_bit} {pages}: {row.get('text') or ''}"
        )
    return "\n".join(lines)
