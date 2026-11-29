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
WriteSectionCb = Callable[[str, int, int, dict[str, int]], None]

MARKER_RE = re.compile(
    r"\[(?:see\s+)?@(?P<key>[A-Za-z0-9]+)(?:,\s*(?:p\.\s*|pp\.\s*)?(?P<loc>\d+(?:\s*-\s*\d+)?|abstract|body))?\]",
    re.I,
)
SENTENCE_MARKER_RE = re.compile(
    r"\[(?:see\s+)?@(?P<key>[A-Za-z0-9]+)(?:,\s*(?:p\.\s*|pp\.\s*)?(?P<loc>\d+(?:\s*-\s*\d+)?|abstract|body))?\]\s*[.?!]?\s*$",
    re.I,
)
LATEX_CITE_RE = re.compile(r"\\cite\{", re.I)
DOI_RE = re.compile(r"10\.\d{4,}/[^\s]+")


class FactoryWriteError(ValueError):
    def __init__(self, message: str, *, code: int = 1):
        super().__init__(message)
        self.code = code


def split_draft_sentences(text: str) -> list[str]:
    """Split sentences without treating ``p. 12`` / ``pp. 2-3`` as a boundary."""
    blobs: list[str] = []

    def _stash(match: re.Match[str]) -> str:
        blobs.append(match.group(0))
        return f"\x00{len(blobs) - 1}\x00"

    protected = MARKER_RE.sub(_stash, text or "")
    protected = re.sub(r"\bpp?\.", lambda m: m.group(0).replace(".", "·"), protected)
    parts = re.split(r"(?<=[.?!])\s+", protected)
    out: list[str] = []
    for part in parts:
        restored = re.sub(r"\x00(\d+)\x00", lambda m: blobs[int(m.group(1))], part)
        restored = restored.replace("pp·", "pp.").replace("p·", "p.")
        restored = restored.strip()
        if restored:
            out.append(restored)
    return out


def _body_paragraphs(text: str) -> list[str]:
    parts = re.split(r"\n\s*\n", (text or "").strip())
    return [p.strip() for p in parts if p.strip()]


def _page_token(raw: str) -> str:
    token = (raw or "").strip().lower().replace(" ", "")
    return re.sub(r"^pp?\.", "", token)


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


def retrieve_section_passages(
    cfg: Config,
    retrieve: RetrieveFn,
    query: str,
    keys: list[str],
    *,
    heading: str = "",
    job: str = "",
    cap: int | None = None,
) -> list[dict[str, Any]]:
    """Stratified cover so write is not a single rag_top_k window."""
    from .options import cover_passages

    extra = [part for part in (heading, job) if part]
    limit = cap if cap is not None else write_cover_cap(cfg)
    try:
        return cover_passages(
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
        token = _page_token(pages)
        if token:
            out[pkey].add(token)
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
    def _repl(match: re.Match[str]) -> str:
        raw = match.group("key")
        resolved = resolve_citekey(raw, retrieved_keys)
        if not resolved or resolved == raw:
            return match.group(0)
        return match.group(0).replace(raw, resolved, 1)

    return MARKER_RE.sub(_repl, text or "")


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
    return any(want == _page_token(p) or loc == p.strip().lower() for p in pages)


def filter_sentence(
    sentence: str,
    *,
    allowed: dict[str, set[str]],
    public_dois: set[str],
    unread: set[str],
    retrieved_keys: set[str],
    hay: str = "",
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
    if hay:
        from ..rewrite_grounding import numbers_ok

        stripped = MARKER_RE.sub("", text)
        if not numbers_ok(stripped, hay):
            return None, "invented_number"
    if _is_fragment(text):
        return None, "fragment"
    if _is_factory_voice(text):
        return None, "factory_voice"
    return text, None


_AUTHOR_YEAR_FRAG = re.compile(
    r"^[A-Z][A-Za-z''’-]+(?:\s+et al\.?)\s*\.?$"
)


_HELD_VOICE = re.compile(
    r"\bheld (?:work|literature|corpus|studies|pdfs?)\b|\bthe held\b(?!\s+shelf)",
    re.I,
)
_FRONT_HEADINGS = frozenset({"abstract", "methods"})
_PROMPT_HEADINGS = frozenset(
    {
        "abstract",
        "cross-cutting themes",
        "cross cutting",
        "cross-cutting",
        "policy implications",
    }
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
    key = (heading or "").strip().casefold()
    if key in _PROMPT_HEADINGS:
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


def _record_years(
    records: dict[str, Any] | None, keys: list[str] | set[str]
) -> list[int]:
    years: list[int] = []
    blob = records or {}
    for key in keys:
        rec = blob.get(str(key)) if isinstance(blob, dict) else None
        if not isinstance(rec, dict):
            continue
        raw = rec.get("year")
        try:
            year = int(raw) if raw is not None and str(raw).strip() else None
        except (TypeError, ValueError):
            year = None
        if year:
            years.append(year)
    return years


def mixed_year_span(years: list[int], *, delta: int = 8) -> bool:
    if len(years) < 2:
        return False
    return max(years) - min(years) >= delta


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
    dest = factory_dir(cfg, factory_id) / "paper"
    dest.mkdir(parents=True, exist_ok=True)
    allowed = allowed_locators(option)
    public = set(selection.get("public_metadata_dois") or [])
    unread_keys = set(unread or [])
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
        kept_n = sum(
            1
            for sent in split_draft_sentences("\n".join(kept_lines))
            if MARKER_RE.search(sent)
        )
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
    for sec_i, section in enumerate(units, start=1):
        heading = str(section.get("heading") or "Section")
        level = int(section.get("level") or 2)
        md_head = "#" * max(2, min(level, 3)) + f" {heading}"
        if heading in done_headings:
            continue
        section_kept_start = kept_n
        section_drop_start = drop_n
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
        job = str(section.get("job") or "")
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
            cap=8 if front else None,
        )
        pool_keys = set(keys) | allowed_keys
        section_allowed = expand_allowed_locators(
            allowed,
            passages,
            allowed_keys=pool_keys,
            unread=unread_keys,
            public=public,
        )
        hay = _hay_for(passages, records)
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
        kept_lines.append(md_head)
        kept_lines.append("")
        section_kept = False
        already: list[str] = []
        section_paras: list[str] = []
        cited_ids: set[tuple[str, str]] = set()
        cap = section_word_cap(heading)
        dup_against = list(abstract_paras) if heading.casefold() != "abstract" else []
        years = _record_years(records, retrieved_all)
        mixed_dates = mixed_year_span(years)
        if mixed_dates:
            mixed_date_notes.append(
                f"mixed-claim: {heading} years {sorted(set(years))}"
            )
        for batch in passage_batches(passages, write_batch_size(cfg)):
            if section_paras and _word_count("\n\n".join(section_paras)) >= cap:
                break
            if front and section_paras:
                break
            retrieved_keys = {
                str(p.get("item_key") or "") for p in batch if p.get("item_key")
            }
            prompt = _section_prompt(
                heading,
                section,
                batch,
                prior,
                question=question,
                already_covered=already,
                mixed_dates=mixed_dates,
            )
            body = complete(prompt)
            added, drop_n, cites, dropped_lines = _keep_body(
                body,
                section_allowed=section_allowed,
                public=public,
                unread_keys=unread_keys,
                retrieved_keys=retrieved_keys,
                hay=hay,
                passages=passages,
                cites=cites,
                dropped_lines=dropped_lines,
                drop_n=drop_n,
                already_paras=dup_against + section_paras,
            )
            for para in added:
                trial = "\n\n".join(section_paras + [para])
                if section_paras and _word_count(trial) > cap:
                    drop_n += 1
                    dropped_lines.append(para)
                    dropped_lines.append("reason: over_cap")
                    dropped_lines.append("")
                    continue
                section_paras.append(para)
                already.extend(split_draft_sentences(para))
                kept_n += len(split_draft_sentences(para))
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
        over_cap = _word_count("\n\n".join(section_paras)) >= cap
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
                trial = "\n\n".join(section_paras + [para])
                if _word_count(trial) > cap:
                    drop_n += 1
                    dropped_lines.append(para)
                    dropped_lines.append("reason: over_cap")
                    dropped_lines.append("")
                    continue
                if near_duplicate_paragraph(para, dup_against + section_paras):
                    drop_n += 1
                    dropped_lines.append(para)
                    dropped_lines.append("reason: repeated_claim")
                    dropped_lines.append("")
                    continue
                section_paras.append(para)
                already.extend(split_draft_sentences(para))
                kept_n += len(split_draft_sentences(para))
            cited_ids |= set(qa.get("cited_ids") or set())
        for para in section_paras:
            kept_lines.append(para)
            kept_lines.append("")
        if heading.casefold() == "abstract":
            abstract_paras = list(section_paras)
        all_passages = list(passages) + qa_passages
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
            if kept_lines and kept_lines[-1] == "":
                kept_lines.pop()
            if kept_lines and kept_lines[-1] == md_head:
                kept_lines.pop()
            dropped_lines.append(f"{md_head} omitted (all sentences dropped)")
        else:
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
        str(u.get("heading") or ""): u for u in write_units(option.get("sections") or [])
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
            allowed_keys=allowed_keys | {str(k) for k in section.get("item_keys") or []},
            unread=unread_keys,
            public=public,
        )
        hay = _hay_for(snippets, records)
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
            already.extend(sent for para in added for sent in split_draft_sentences(para))
        if paras:
            text = _inject_paragraphs(text, heading, paras)
    atomic_write_text(draft_path, text if text.endswith("\n") else text + "\n")
    return text


def _hay_for(
    passages: list[dict[str, Any]], records: dict[str, Any] | None
) -> str:
    return " ".join(
        str(p.get("text") or "")
        + " "
        + str((records or {}).get(str(p.get("item_key") or ""), {}).get("year") or "")
        for p in passages
    )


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
        for sentence in split_draft_sentences(para):
            kept, reason = filter_sentence(
                sentence,
                allowed=section_allowed,
                public_dois=public,
                unread=unread_keys,
                retrieved_keys=retrieved_keys,
                hay=hay,
            )
            if kept is None:
                drop_n += 1
                dropped_lines.append(sentence.strip())
                dropped_lines.append(f"reason: {reason}")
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
    rec: dict[str, Any] = {}
    if records and key in records:
        rec = dict(records[key] or {})
    else:
        try:
            from ..mirror import load_record

            rec = load_record(cfg.out_dir, key) or {}
        except Exception:
            rec = {}
    title = str(rec.get("title") or key)
    year = rec.get("year") or ""
    doi = rec.get("doi") or ""
    creators = rec.get("creators") or []
    author = key
    if isinstance(creators, list) and creators:
        first = creators[0] if isinstance(creators[0], dict) else {}
        author = str(first.get("lastName") or first.get("name") or key)
    elif rec.get("first_author"):
        author = str(rec["first_author"])
    extra = f" DOI: {doi}" if doi else ""
    return f"- {author} ({year}). {title}.{extra} [{key}]"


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
    hay = _hay_for(new_passages, records)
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
            kept_paras.append(" ".join(keep_sents) if len(keep_sents) > 1 else keep_sents[0])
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


def _section_prompt(
    heading: str,
    section: dict[str, Any],
    passages: list[dict[str, Any]],
    prior: list[str],
    question: str = "",
    already_covered: list[str] | None = None,
    extra_rules: list[str] | None = None,
    mixed_dates: bool = False,
) -> str:
    keys = sorted(
        {str(row.get("item_key") or "") for row in passages if row.get("item_key")}
    )
    head = (heading or "").strip().casefold()
    lines = [
        "Write this section from the passages only.",
        "Write paragraphs separated by blank lines, not one sentence per line.",
        "Every sentence must end with a marker [@KEY] or [@KEY, p. N] or [@KEY, abstract].",
        "Copy KEY characters exactly. Do not invent numbers, DOIs, or keys.",
        "Do not pad. Do not repeat claims already covered.",
        f"Allowed keys: {', '.join(keys)}",
        f"Heading: {heading}",
        f"Job: {section.get('job') or ''}",
    ]
    if head == "abstract":
        lines.append("At most eight sentences and about 250 words.")
        lines.append("Do not recap methods or restate every outline heading.")
    elif head == "methods":
        lines.append(
            "One paragraph on inclusion from the held shelf and how the paper "
            "is organised."
        )
        lines.append(
            "Do not recap cited papers' search strategies or database hit counts."
        )
    else:
        lines.append(
            "Develop the section job: mechanisms, disagreements, and how "
            "institutions interact."
        )
    if mixed_dates:
        lines.append(
            "Passages span distant years; do not collapse distinct dates into "
            "one event."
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
        lines.append("Already written: " + ", ".join(prior))
    if already_covered:
        lines.append("Already covered in this section (do not repeat):")
        for sent in already_covered[-12:]:
            lines.append(f"- {sent}")
    lines.append("Passages:")
    for row in passages:
        key = row.get("item_key")
        pages = row.get("pages") or "abstract"
        lines.append(f"- {key} {pages}: {row.get('text') or ''}")
    return "\n".join(lines)
