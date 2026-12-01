"""Propose grounded options and validate locators against retrieval."""

from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..config import Config
from ..fsio import atomic_write_json, atomic_write_text
from .genre import (
    headings_are_review_skeleton,
    prompt_genre,
    prompt_topic_core,
    prompt_wants_inventory,
)
from .absence import has_absence_claim
from .schemas import (
    APPROACHES,
    OPTION_SCHEMA,
    SELECTION_SCHEMA,
    factory_dir,
    utc_now,
)

ProposeFn = Callable[[dict[str, Any]], list[dict[str, Any]]]
RetrieveFn = Callable[[str, list[str]], list[dict[str, Any]]]
OptionsLogFn = Callable[[str], None]


class FactoryOptionsError(ValueError):
    def __init__(self, message: str, *, code: int = 1):
        super().__init__(message)
        self.code = code


@dataclass
class OptionResult:
    survivors: list[dict[str, Any]] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)
    needs_human: bool = True


_KEY_RE = re.compile(r"^[A-Z0-9]{8}$")
_EXPLICIT_RECENCY_YEAR_RE = re.compile(
    r"(?i)\b(?:since|after|from|post[- ]?)\s*((?:19|20)\d{2})\b|"
    r"\b((?:19|20)\d{2})\s*[–—-]\s*(?:present|now|current|(?:19|20)\d{2})\b"
)
_RELATIVE_YEARS_RE = re.compile(
    r"(?i)\b(?:in\s+the\s+|over\s+the\s+)?(?:last|past)\s+(\d{1,2})\s+years?\b"
)
_ANY_YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")
_ADOPTION_RECENCY_CUE_RE = re.compile(
    r"(?i)\bsince\b.{0,40}\b(?:adopt|enact|publish|launch|introduc)|\bpost[- ]adoption\b"
)
_SECTIONS_ON_RE = re.compile(
    r"(?i)\b(?:add\s+)?(?:dedicated\s+)?sections?\s+(?:on|covering|for)\s+([^.?!]+)"
)
_PAREN_ENUM_RE = re.compile(r"\(\s*\d+\s*\)\s*([^();.?!]{3,100})")
_LEADING_LIST_MARKER_RE = re.compile(
    r"^\s*(?:\(\s*\d+\s*\)|\d+[.)]|[-*•]|and\b)\s*", re.I
)
_FACET_CONTAINER_STOP = frozenset(
    {
        "a",
        "an",
        "the",
        "and",
        "or",
        "of",
        "in",
        "on",
        "for",
        "to",
        "with",
        "by",
        "from",
        "including",
        "include",
        "includes",
        "such",
        "as",
        "section",
        "sections",
        "dedicated",
        "theme",
        "themes",
        "element",
        "elements",
        "aspect",
        "aspects",
        "facet",
        "facets",
        "part",
        "parts",
        "issue",
        "issues",
        "topic",
        "topics",
    }
)
_BRIEFING_SECTIONS: tuple[tuple[str, str], ...] = (
    (
        "Core approaches and techniques",
        "Name the specific approaches, methods, or interventions in the passages "
        "that address the operator prompt. Skip database search hit counts.",
    ),
    (
        "Empirical findings and context",
        "Report what the cited studies found for those approaches, including "
        "populations, settings, or conditions distinguished in the passages.",
    ),
    (
        "Implementation and combinations",
        "Note how approaches are operationalised, combined, or delivered in the passages.",
    ),
    (
        "Scope and limitations",
        "State caveats and boundary conditions the passages themselves support. No absence claims.",
    ),
)


def _section_keys(section: dict[str, Any]) -> list[str]:
    keys: list[str] = []
    for raw in section.get("item_keys") or section.get("keys") or []:
        key = str(raw).strip()
        if key:
            keys.append(key)
    for loc in section.get("locators") or []:
        if isinstance(loc, dict) and loc.get("item_key"):
            keys.append(str(loc["item_key"]).strip())
        elif isinstance(loc, str) and loc.strip():
            keys.append(loc.strip().split()[0])
    return list(dict.fromkeys(keys))


def cover_key_cap(n_held: int, cfg: Config | None = None) -> int:
    """Bibliography-size cover for options. 24 snippets stay a separate cap."""
    configured = int(getattr(cfg, "factory_cover_cap", 0) or 0) if cfg else 0
    if configured > 0:
        return configured
    held = max(0, int(n_held))
    if held >= 100:
        return 100
    if held >= 25:
        return min(85, max(24, int(round(0.75 * held))))
    return min(24, held)


def recency_year_for(prompt: str) -> int | None:
    """Extract an explicit recency cutoff year from any prompt, or None if open-ended."""
    text = prompt or ""
    explicit = _EXPLICIT_RECENCY_YEAR_RE.search(text)
    if explicit:
        yr_str = explicit.group(1) or explicit.group(2)
        if yr_str:
            return int(yr_str)
    rel = _RELATIVE_YEARS_RE.search(text)
    if rel:
        from datetime import datetime, timezone

        span = int(rel.group(1))
        if 1 <= span <= 50:
            return datetime.now(timezone.utc).year - span
    if _ADOPTION_RECENCY_CUE_RE.search(text):
        years = [int(y) for y in _ANY_YEAR_RE.findall(text)]
        if years:
            return max(years)
    return None


def _clean_facet_phrase(raw: str) -> str:
    cleaned = _LEADING_LIST_MARKER_RE.sub("", (raw or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .,;:")
    return cleaned


def prompt_required_headings(prompt: str) -> list[str]:
    """Extract explicitly enumerated section/facet requests syntactically.

    Returns ``[]`` for open-ended prompts so the LLM proposer can design
    topic-appropriate headings without rigid pre-baked templates.
    """
    text = (prompt or "").strip()
    if not text:
        return []
    found: list[str] = []

    for sent in re.split(r"(?<=[.?!])\s+", text):
        if ";" in sent:
            first_semi = sent.find(";")
            colon = sent.rfind(":", 0, first_semi)
            list_body = sent[colon + 1 :] if colon >= 0 else sent
            parts = [_clean_facet_phrase(p) for p in list_body.split(";")]
            valid = [
                p
                for p in parts
                if 3 <= len(p) <= 110
                and len(p.split()) <= 14
                and not re.match(
                    r"(?i)^(?:write|draft|produce|organis[ez]|prepare)\b", p
                )
            ]
            if len(valid) >= 2:
                found.extend(valid)

    if not found:
        paren_items = [_clean_facet_phrase(m) for m in _PAREN_ENUM_RE.findall(text)]
        valid_paren = [
            p for p in paren_items if 3 <= len(p) <= 100 and len(p.split()) <= 14
        ]
        if len(valid_paren) >= 2:
            found.extend(valid_paren)

    if not found:
        for sent in re.split(r"(?<=[.?!])\s+", text):
            if ":" in sent and ";" not in sent:
                colon = sent.find(":")
                list_body = sent[colon + 1 :].strip()
                parts = [
                    _clean_facet_phrase(p)
                    for p in re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+", list_body)
                ]
                valid_comma = [
                    p
                    for p in parts
                    if 3 <= len(p) <= 85
                    and len(p.split()) <= 8
                    and not re.match(
                        r"(?i)^(?:write|draft|produce|organis[ez]|prepare)\b", p
                    )
                ]
                if len(valid_comma) >= 3:
                    found.extend(valid_comma)

    for match in _SECTIONS_ON_RE.finditer(text):
        tail = match.group(1).strip()
        raw_chunks = re.split(r"\s*;\s*|\s*,\s*(?:and\s+)?|\s+and\s+", tail)
        for chunk in raw_chunks:
            cleaned = _clean_facet_phrase(chunk)
            if 3 <= len(cleaned) <= 85 and len(cleaned.split()) <= 9:
                found.append(cleaned)

    deduped: list[str] = []
    seen: set[str] = set()
    for item in found:
        key = item.casefold()
        if key not in seen:
            seen.add(key)
            deduped.append(item)
    return deduped


def extract_prompt_facets(
    prompt: str, *, queries: list[str] | None = None
) -> list[str]:
    """Extract soft thematic facets from ``AND <facet>`` queries or 3+-item coordinations.

    Unlike ``prompt_required_headings``, these guide proposer hints, missing-facet
    coverage on medium/large reviews, and ``auto_pick_option`` scoring without
    turning 2-adjective open-ended prompts into rigid section mandates.
    """
    facets: list[str] = []
    seen: set[str] = set()

    def _add(raw: str) -> None:
        cleaned = _clean_facet_phrase(re.sub(r"[\"']", "", raw or ""))
        if (
            not cleaned
            or len(cleaned) < 4
            or len(cleaned) > 70
            or len(cleaned.split()) > 6
        ):
            return
        low = cleaned.casefold()
        if low in _FACET_CONTAINER_STOP or low in seen:
            return
        if re.fullmatch(r"(?:19|20)\d{2}(?:\s*[-–]\s*(?:19|20)\d{2})?", low):
            return
        seen.add(low)
        facets.append(cleaned)

    for label in prompt_required_headings(prompt):
        _add(label)

    q_list = [str(q).strip() for q in (queries or []) if str(q).strip()]
    if len(q_list) >= 2:
        for q in q_list[1:]:
            m = re.search(r"(?i)\bAND\s+([A-Za-z][A-Za-z0-9\s/-]{2,50})$", q)
            if m:
                _add(m.group(1))

    if len(facets) < 2 and prompt:
        stripped = re.sub(r"\([^)]{1,30}\)", " ", prompt)
        stripped = re.sub(
            r"(?i)\bwith\s+a\s+focus\s+on\s+(?:19|20)\d{2}\s*[-–]\s*(?:19|20)\d{2}\b",
            "",
            stripped,
        ).strip(" .,;:")
        m_coord = re.search(
            r"([A-Za-z][A-Za-z0-9/-]*(?:\s+[A-Za-z0-9/-]+){0,3})\s*,\s*"
            r"([A-Za-z][A-Za-z0-9/-]*(?:\s+[A-Za-z0-9/-]+){0,3})\s*,?\s+and\s+"
            r"([A-Za-z][A-Za-z0-9/-]*(?:\s+[A-Za-z0-9/-]+){0,3})\s*$",
            stripped,
        )
        if m_coord:
            p1, p2, p3 = m_coord.group(1), m_coord.group(2), m_coord.group(3)
            # Strip shared topic prefix off p1 when p1 = "<topic> <facet1>" (e.g. "removal techniques")
            core_toks = [
                t.casefold()
                for t in re.findall(r"[A-Za-z0-9]+", prompt_topic_core(prompt))
            ]
            p1_words = p1.split()
            while len(p1_words) > 1 and p1_words[0].casefold() in core_toks:
                p1_words.pop(0)
            for part in (" ".join(p1_words), p2, p3):
                _add(part)
    return facets


def display_heading_for(slug: str) -> str:
    text = (slug or "").strip()
    if not text:
        return ""
    return text[0].upper() + text[1:] if text[0].islower() else text


def expand_truncated_heading(heading: str, prompt: str = "") -> str:
    """Expand a 1-3 word heading prefix only when it truncates an explicit prompt facet."""
    raw = (heading or "").strip()
    if not raw or not prompt:
        return raw
    words = raw.split()
    if len(words) > 3:
        return raw
    norm_raw = re.sub(r"[-_/]+", " ", raw.casefold()).strip()
    if not norm_raw:
        return raw
    for facet in prompt_required_headings(prompt):
        norm_facet = re.sub(r"[-_/]+", " ", facet.casefold()).strip()
        if norm_facet != norm_raw and norm_facet.startswith(norm_raw + " "):
            return display_heading_for(facet)
    return raw


def review_title_for(prompt: str, named: list[str] | None = None) -> str:
    """Generic fallback title when offline scaffolding is invoked."""
    text = " ".join((prompt or "").split()).strip()
    core = prompt_topic_core(text, max_tokens=10)
    if core and 4 <= len(core) <= 85:
        return f"Literature review: {core}"
    if named:
        displays = [display_heading_for(label) for label in named[:3] if label]
        if displays:
            return "Literature review: " + "; ".join(displays)
    return "Literature review"


def _facet_tokens(text: str) -> set[str]:
    return {
        tok.casefold()
        for tok in re.findall(r"[A-Za-z0-9]{3,}", text or "")
        if tok.casefold() not in _FACET_CONTAINER_STOP
    }


def _headings_contain_label(headings: str, label: str) -> bool:
    low = (headings or "").casefold()
    target = (label or "").strip().casefold()
    if not target:
        return True
    if target in low:
        return True
    words = [
        w
        for w in re.findall(r"[A-Za-z]+", label or "")
        if w.casefold() not in _FACET_CONTAINER_STOP
    ]
    if len(words) >= 2:
        initials = "".join(w[0] for w in words).casefold()
        if len(initials) >= 3 and re.search(rf"\b{re.escape(initials)}s?\b", low):
            return True
    want_toks = _facet_tokens(label)
    have_toks = _facet_tokens(headings)
    if not want_toks:
        return True
    for wt in want_toks:
        for ht in have_toks:
            if wt == ht or (len(wt) >= 5 and len(ht) >= 5 and wt[:5] == ht[:5]):
                return True
    return False


def _wants_policy_section(prompt: str, approach: str) -> bool:
    if (approach or "").strip().lower() == "policy":
        return True
    return bool(re.search(r"(?i)\bpolic(?:y|ies)\b", prompt or ""))


def _headings_contain_review_skeleton(
    headings: str, *, prompt: str = "", approach: str = "review"
) -> bool:
    low = (headings or "").lower()
    if not headings_are_review_skeleton(low):
        return False
    if _wants_policy_section(prompt, approach):
        return "policy" in low or "implication" in low
    return True


COVER_FILL_PAGES = 12


def review_key_floor(
    *,
    pool_len: int,
    covered_len: int,
    approach: str,
    prompt: str = "",
    cfg: Config | None = None,
    bindable_len: int | None = None,
) -> int:
    """How many thematic keys a surviving outline must place.

    On medium and large shelves a review floor follows the keys the binder may
    actually place (the on-topic pool), scaling smoothly across 25..99 held PDFs
    and capping at 48 on broad shelves. Tiny fixture pools (<25) stay at 4.
    """
    del cfg
    if prompt_genre(prompt) == "briefing":
        return min(4, max(0, pool_len if pool_len < 4 else 4))
    if approach not in {"review", "policy"}:
        return 4
    if pool_len < 25:
        return min(4, max(0, pool_len))
    bindable = covered_len if bindable_len is None else int(bindable_len)
    if bindable <= 0:
        bindable = covered_len
    if pool_len < 100:
        if bindable < 8:
            return min(4, max(0, bindable))
        return min(bindable, max(12, min(36, int(round(0.55 * bindable)))))
    return min(bindable, max(16, min(48, bindable)))


def _load_run_queries(
    cfg: Config, *, factory_id: str, prompt: str
) -> tuple[str, list[str]]:
    """Load ``(core, queries)`` from ``queries.json`` when present, else distill."""
    if factory_id:
        q_path = factory_dir(cfg, factory_id) / "queries.json"
        if q_path.is_file():
            try:
                blob = json.loads(q_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                blob = None
            if isinstance(blob, dict):
                core = str(blob.get("core") or "").strip()
                qs = [
                    str(q).strip()
                    for q in (blob.get("queries") or [])
                    if str(q).strip()
                ]
                if qs or core:
                    return core, qs
    try:
        from .queries import distill_queries

        pack = distill_queries(cfg, prompt)
        return str(pack.core or "").strip(), list(pack.queries or [])
    except Exception:
        return "", []


def listed_cover_keys(
    cfg: Config,
    *,
    prompt: str,
    retrieve_fn: RetrieveFn,
    retrieved_keys: set[str],
    corpus: dict[str, Any],
    factory_id: str = "",
) -> list[str]:
    unread = set(corpus.get("held_no_file") or [])
    held = [k for k in sorted(retrieved_keys) if k not in unread]
    pool = held or sorted(retrieved_keys)
    _core, queries = _load_run_queries(cfg, factory_id=factory_id, prompt=prompt)
    key_cap = cover_key_cap(len(pool), cfg)
    covered, passages = cover_library(
        retrieve_fn,
        prompt,
        pool,
        cap=36,
        cap_keys=key_cap,
        queries=queries,
        recency_year=recency_year_for(prompt),
    )
    snippet_keys = {str(h.get("item_key") or "") for h in passages if h.get("item_key")}
    return list(dict.fromkeys([*covered, *sorted(snippet_keys)]))


def scaffold_review_option(
    *,
    prompt: str,
    covered_keys: list[str],
    approach: str = "review",
    option_id: int = 901,
) -> dict[str, Any]:
    """Deterministic wide-key review framing for large shelves."""
    keys = [k for k in covered_keys if _KEY_RE.match(str(k))]
    named = prompt_required_headings(prompt)
    section_specs: list[tuple[str, str]] = [
        (
            "Abstract",
            "Summarise the synthesis in at most eight sentences. Do not recap methods.",
        ),
        (
            "Methods",
            "One paragraph on inclusion from the held shelf and how the paper "
            "is organised. Do not recap cited papers' search strategies.",
        ),
    ]
    if named:
        for label in named:
            heading = display_heading_for(label)
            section_specs.append(
                (heading, f"Synthesise the literature on {heading.casefold()}.")
            )
    else:
        section_specs.extend(
            [
                (
                    "Conceptual foundations and scope",
                    "Synthesise core definitions, frameworks, and debates in the passages.",
                ),
                (
                    "Empirical evidence and methodological approaches",
                    "Compare findings, designs, and points of disagreement across sources.",
                ),
            ]
        )
    if _wants_policy_section(prompt, approach):
        section_specs.append(
            ("Policy implications", "Draw implications for policy and practice.")
        )
    else:
        section_specs.append(
            (
                "Synthesis and future directions",
                "Integrate cross-study conclusions and open questions grounded in the passages.",
            )
        )
    pool_len = max(len(keys), 100)
    floor = review_key_floor(
        pool_len=pool_len,
        covered_len=len(keys),
        approach=approach,
        prompt=prompt,
    )
    front_specs = [
        spec for spec in section_specs if spec[0].casefold() in {"abstract", "methods"}
    ]
    thematic_specs = [
        spec
        for spec in section_specs
        if spec[0].casefold() not in {"abstract", "methods"}
    ]
    per_thematic = max(
        3, (floor + max(1, len(thematic_specs)) - 1) // max(1, len(thematic_specs))
    )
    sections: list[dict[str, Any]] = []
    cursor = 0

    def _take(n: int) -> list[str]:
        nonlocal cursor
        chunk: list[str] = []
        if not keys:
            return chunk
        for _ in range(n):
            chunk.append(keys[cursor % len(keys)])
            cursor += 1
        return list(dict.fromkeys(chunk))

    taken = {
        spec[0]: _take(3 if spec in front_specs else per_thematic)
        for spec in section_specs
    }
    # The floor counts thematic keys only, so those sections must hold it.
    thematic_have: set[str] = set()
    for spec in thematic_specs:
        thematic_have.update(taken[spec[0]])
    while keys and len(thematic_have) < min(floor, len(keys)) and thematic_specs:
        spec = thematic_specs[len(thematic_have) % len(thematic_specs)]
        nxt = keys[cursor % len(keys)]
        cursor += 1
        if nxt not in taken[spec[0]]:
            taken[spec[0]].append(nxt)
        thematic_have.add(nxt)
        if cursor > len(keys) * 2:
            break
    for heading, job in section_specs:
        chunk = taken[heading]
        locators = [{"item_key": k, "pages": "abstract"} for k in chunk]
        sections.append(
            {
                "heading": heading,
                "job": job,
                "item_keys": chunk,
                "locators": locators,
            }
        )
    title = review_title_for(prompt, named)
    return {
        "option_id": option_id,
        "title": title,
        "approach": approach,
        "question": prompt[:500] if prompt else "What does the literature show?",
        "sections": sections,
        "will_not_claim": ["No claim of exhaustive global coverage beyond held PDFs."],
        "scaffold": True,
    }


def scaffold_briefing_option(
    *,
    prompt: str,
    covered_keys: list[str],
    retrieve_fn: RetrieveFn | None = None,
    option_id: int = 901,
) -> dict[str, Any]:
    """Technique-shaped framing for briefing/synthesis prompts."""
    keys = [k for k in covered_keys if _KEY_RE.match(str(k))]
    core = prompt_topic_core(prompt) or (prompt[:80] if prompt else "held work")
    per_section = 3 if keys else 0
    cursor = 0
    explicit = [display_heading_for(h) for h in prompt_required_headings(prompt)]
    briefing_plan: list[tuple[str, str]] = (
        [
            (
                "Scope & Context",
                "Frame the core question and boundaries in held sources.",
            ),
            *[(h, f"Synthesize held findings on {h.lower()}.") for h in explicit[:6]],
            ("Practical Takeaways", "Summarize actionable trade-offs and open limits."),
        ]
        if len(explicit) >= 2
        else list(_BRIEFING_SECTIONS)
    )
    sections: list[dict[str, Any]] = []
    seen_option_keys: set[str] = set()
    for heading, job in briefing_plan:
        chunk: list[str] = []
        if retrieve_fn is not None and keys:
            query = " ".join(part for part in (prompt, heading, job) if part)
            hits = list(retrieve_fn(query, keys) or [])
            for prefer_unseen in (True, False):
                for hit in hits:
                    key = str(hit.get("item_key") or "")
                    if key not in keys or key in chunk:
                        continue
                    if prefer_unseen and key in seen_option_keys:
                        continue
                    chunk.append(key)
                    if len(chunk) >= per_section:
                        break
                if len(chunk) >= per_section:
                    break
        if len(chunk) < max(2, per_section) and keys:
            for _ in range(len(keys)):
                candidate = keys[cursor % len(keys)]
                cursor += 1
                if candidate not in chunk:
                    chunk.append(candidate)
                if len(chunk) >= per_section:
                    break
        chunk = list(dict.fromkeys(chunk))
        seen_option_keys.update(chunk)
        locators = [{"item_key": k, "pages": "abstract"} for k in chunk]
        sections.append(
            {
                "heading": heading,
                "job": job,
                "item_keys": chunk,
                "locators": locators,
            }
        )
    return {
        "option_id": option_id,
        "title": f"Briefing: {core}",
        "approach": "review",
        "question": prompt[:500]
        if prompt
        else "What techniques does held work support?",
        "sections": sections,
        "will_not_claim": ["No claim of exhaustive global coverage beyond held PDFs."],
        "scaffold": True,
    }


def _hit_year(hit: dict[str, Any]) -> int | None:
    raw = hit.get("year")
    try:
        return int(raw) if raw is not None and str(raw).strip() else None
    except (TypeError, ValueError):
        return None


def cover_library(
    retrieve_fn: RetrieveFn,
    prompt: str,
    keys: list[str],
    *,
    cap: int = 24,
    cap_keys: int | None = None,
    per_key: int = 2,
    queries: list[str] | None = None,
    recency_year: int | None = None,
) -> tuple[list[str], list[dict[str, Any]]]:
    """Stratified retrieve: unique keys plus a short snippet sample.

    Does not walk the key pool one-by-one. ``cap`` is snippet count; ``cap_keys``
    is the bibliography cover. After one retrieve per query, extra pages search
    the remaining keys so a small RAG ``top_k`` cannot freeze cover at ~30 papers.
    """
    pool = [k for k in keys if k]
    if not pool:
        return [], []
    key_limit = int(cap_keys) if cap_keys is not None else int(cap)
    key_limit = max(0, key_limit)
    buckets: dict[str, list[dict[str, Any]]] = {k: [] for k in pool}
    order: list[str] = []
    broad_anchors = extract_prompt_anchors(prompt) if len(pool) >= 30 else set()

    def _take(hits: list[dict[str, Any]]) -> None:
        ranked = list(hits)
        selective_anchors: set[str] = set()
        if broad_anchors and len(ranked) >= 16:
            hit_blobs = [
                str(h.get("text") or h.get("passage") or "").lower() for h in ranked
            ]
            for anchor in broad_anchors:
                pat = re.compile(rf"\b{re.escape(anchor)}\b")
                frac = sum(1 for blob in hit_blobs if pat.search(blob)) / len(hit_blobs)
                if 0.05 <= frac <= 0.65:
                    selective_anchors.add(anchor)
        if recency_year is not None or selective_anchors:
            sel_pats = [
                re.compile(rf"\b{re.escape(a)}\b") for a in sorted(selective_anchors)
            ]

            def _rank(hit: dict[str, Any]) -> tuple[int, int]:
                anchor_tier = 0
                if sel_pats:
                    blob = str(hit.get("text") or hit.get("passage") or "").lower()
                    anchor_tier = 0 if any(p.search(blob) for p in sel_pats) else 1
                rec_tier = 0
                if recency_year is not None:
                    year = _hit_year(hit)
                    rec_tier = 0 if year is not None and year >= recency_year else 1
                return (anchor_tier, rec_tier)

            ranked = sorted(ranked, key=_rank)
        for hit in ranked:
            key = str(hit.get("item_key") or "").strip()
            if key not in buckets:
                continue
            if recency_year is not None:
                year = _hit_year(hit)
                if year is not None and year < recency_year:
                    continue
            if key not in order and len(order) >= key_limit:
                continue
            if len(buckets[key]) >= per_key:
                continue
            buckets[key].append(hit)
            if key not in order:
                order.append(key)

    def _remaining() -> list[str]:
        have = set(order)
        return [k for k in pool if k not in have]

    seen_q: list[str] = []
    for raw in [prompt, *(queries or [])]:
        q = str(raw or "").strip()
        if not q or q in seen_q:
            continue
        seen_q.append(q)
        if len(order) >= key_limit:
            break
        _take(list(retrieve_fn(q, pool) or []))
    pages = 0
    while len(order) < key_limit and pages < COVER_FILL_PAGES:
        rest = _remaining()
        if not rest:
            break
        fill_q = str(prompt or "").strip() or (seen_q[0] if seen_q else "")
        if not fill_q:
            break
        before = len(order)
        _take(list(retrieve_fn(fill_q, rest) or []))
        pages += 1
        if len(order) == before:
            break
    snippets: list[dict[str, Any]] = []
    depth = 0
    while len(snippets) < cap:
        progressed = False
        for key in order:
            bucket = buckets[key]
            if depth < len(bucket):
                snippets.append(bucket[depth])
                progressed = True
                if len(snippets) >= cap:
                    break
        if not progressed:
            break
        depth += 1
    return order, snippets


def cover_passages(
    retrieve_fn: RetrieveFn,
    prompt: str,
    keys: list[str],
    *,
    cap: int = 24,
    per_key: int = 2,
    cap_keys: int | None = None,
    queries: list[str] | None = None,
    recency_year: int | None = None,
) -> list[dict[str, Any]]:
    """Round-robin hits across keys so one paper cannot fill the proposer window."""
    _keys, snippets = cover_library(
        retrieve_fn,
        prompt,
        keys,
        cap=cap,
        cap_keys=cap_keys,
        per_key=per_key,
        queries=queries,
        recency_year=recency_year,
    )
    return snippets


def validate_option(
    option: dict[str, Any],
    *,
    retrieved_keys: set[str],
    methods_passages: bool,
    locator_index: dict[str, set[str]] | None = None,
    held_pdfs: set[str] | None = None,
    unread: set[str] | None = None,
    prompt: str = "",
    covered_keys: set[str] | None = None,
) -> str | None:
    """Return a drop reason, or None if the option may be shown."""
    approach = str(option.get("approach") or "review").strip().lower()
    if approach not in APPROACHES:
        return "unknown_approach"
    if approach == "methods" and not methods_passages:
        return "methods_without_passages"
    blob = json.dumps(option, ensure_ascii=False)
    if has_absence_claim(blob):
        return "absence_claim"
    sections = list(option.get("sections") or [])
    if not sections:
        return "no_sections"
    headings = " ".join(
        str(s.get("heading") or s.get("title") or "") for s in sections
    ).lower()
    if approach in {"review", "policy"}:
        needed = prompt_required_headings(prompt)
        for label in needed:
            if not _headings_contain_label(headings, label):
                return "missing_prompt_section"
    for section in sections:
        keys = _section_keys(section)
        if not keys:
            return "section_without_passage"
        for key in keys:
            if not _KEY_RE.match(key) or key not in retrieved_keys:
                return "free_text_key"
        if locator_index is not None:
            locators = section.get("locators") or []
            resolved = 0
            for loc in locators:
                if isinstance(loc, dict):
                    item_key = str(loc.get("item_key") or "")
                    pages = str(loc.get("pages") or loc.get("page") or "abstract")
                else:
                    item_key = str(loc).strip()
                    pages = "abstract"
                allowed = locator_index.get(item_key) or set()
                if item_key in retrieved_keys and (
                    not allowed or pages in allowed or pages in {"abstract", "body"}
                ):
                    resolved += 1
            if locators and resolved == 0:
                return "section_without_passage"
        if section.get("thin") and not keys:
            return "section_without_passage"
    unread_set = set(unread or [])
    held = set(held_pdfs or ())
    pool = (held & retrieved_keys) if held else (retrieved_keys - unread_set)
    used = {k for section in sections for k in _section_keys(section)}
    covered_n = len(covered_keys) if covered_keys else len(pool)
    genre = prompt_genre(prompt)
    raw_bindable = option.get("_bindable_n")
    try:
        bindable_n = int(raw_bindable) if raw_bindable is not None else covered_n
    except (TypeError, ValueError):
        bindable_n = covered_n
    floor = review_key_floor(
        pool_len=len(pool),
        covered_len=covered_n,
        approach=approach,
        prompt=prompt,
        bindable_len=bindable_n,
    )
    if approach in {"review", "policy"} and len(pool) >= 100 and genre != "briefing":
        if not _headings_contain_review_skeleton(
            headings, prompt=prompt, approach=approach
        ):
            return "missing_prompt_section"
    used_pool = used & pool
    if len(pool) >= 100:
        counted = used_pool
        if approach in {"review", "policy"} and genre != "briefing":
            counted = set()
            for section in sections:
                heading = str(
                    section.get("heading") or section.get("title") or ""
                ).casefold()
                if heading in {"abstract", "methods"}:
                    continue
                counted.update(_section_keys(section))
            counted &= pool
        if len(counted) < min(floor, len(pool)):
            return "thin_keyset"
    elif len(pool) >= 4 and len(used_pool) < min(4, len(pool)):
        return "thin_keyset"
    return None


def _normalize(
    option: dict[str, Any],
    index: int,
    *,
    unread: set[str] | None = None,
    prompt: str = "",
) -> dict[str, Any]:
    unread = set(unread or [])
    sections_out = []
    allowed: list[str] = []
    for section in option.get("sections") or []:
        keys = _section_keys(section)
        held_only = [k for k in keys if k not in unread]
        if held_only:
            keys = held_only
        locators = []
        for loc in section.get("locators") or []:
            if isinstance(loc, dict):
                item_key = str(loc.get("item_key") or "")
                pages = str(loc.get("pages") or loc.get("page") or "abstract")
            else:
                item_key = str(loc)
                pages = "abstract"
            if item_key in unread:
                continue
            locators.append({"item_key": item_key, "pages": pages})
        if not locators:
            locators = [{"item_key": k, "pages": "abstract"} for k in keys]
        allowed.extend(keys)
        sections_out.append(
            {
                "heading": expand_truncated_heading(
                    str(section.get("heading") or section.get("title") or ""),
                    prompt=prompt,
                ),
                "job": str(section.get("job") or ""),
                "item_keys": keys,
                "locators": locators,
                "thin": bool(section.get("thin")) or not keys,
            }
        )
    return {
        "schema": OPTION_SCHEMA,
        "option_id": int(option.get("option_id") or index),
        "title": str(option.get("title") or f"Option {index}"),
        "approach": str(option.get("approach") or "review").strip().lower(),
        "question": str(option.get("question") or ""),
        "sections": sections_out,
        "will_not_claim": list(option.get("will_not_claim") or []),
        "thin": any(s.get("thin") for s in sections_out),
        "allowed_keys": sorted(set(allowed)),
    }


def _record_author_surname(rec: dict[str, Any], *, key: str = "") -> str:
    from .cite_render import clean_author_label

    return clean_author_label(rec, key=key)


def format_key_card(
    key: str,
    *,
    rec: dict[str, Any] | None = None,
    fallback_year: str = "",
    fallback_snippet: str = "",
) -> str:
    from .cite_render import clean_record_title

    rec = rec or {}
    year = str(rec.get("year") or fallback_year or "").strip()
    itype = str(rec.get("item_type") or "").strip()
    author = _record_author_surname(rec, key=key)
    title = clean_record_title(str(rec.get("title") or "").strip())
    if not title:
        title = (fallback_snippet or "").replace("\n", " ").strip()
    meta_parts = [p for p in (year, itype) if p]
    meta = f"[{', '.join(meta_parts)}]" if meta_parts else ""
    lead = f"{author} — {title}" if author and title else (author or title)
    lead = lead[:100].rstrip()
    pieces = [f"- {key}"]
    if meta:
        pieces.append(meta)
    if lead:
        pieces.append(lead)
    return " ".join(pieces)


_REVIEW_METHODS_HEAD_RE = re.compile(
    r"^(?:(?:narrative|systematic|scoping|literature)\s+review\s+)?"
    r"method(?:s|ology|ological\s+(?:framework|approach))(?:\s+for\b.*)?$",
    re.I,
)


def normalize_review_frontmatter(
    raw_sections: list[dict[str, Any]],
    *,
    approach: str,
    genre: str,
    eff_pool_len: int,
    prompt: str = "",
    queries: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Split merged Abstract+Methods headings and enforce canonical review front-matter."""
    if approach not in {"review", "policy"} or genre == "briefing":
        return raw_sections

    sections: list[dict[str, Any]] = []
    carry_seeds: list[str] = []
    carry_locs: list[Any] = []
    carry_focus = ""
    carry_job = ""
    had_merged = False

    for idx, sec in enumerate(raw_sections):
        head = str(sec.get("heading") or "").strip()
        low = head.casefold()
        has_abs = "abstract" in low
        has_meth = "method" in low
        if has_abs and has_meth:
            had_merged = True
            for k in (
                *(sec.get("item_keys") or []),
                *(sec.get("seed_keys") or []),
                *(sec.get("keys") or []),
            ):
                ks = str(k).strip()
                if ks and ks not in carry_seeds:
                    carry_seeds.append(ks)
            carry_locs.extend(sec.get("locators") or [])
            carry_focus = (
                carry_focus
                or str(sec.get("focus_query") or sec.get("query") or "").strip()
            )
            carry_job = carry_job or str(sec.get("job") or "").strip()
            continue
        copy_sec = dict(sec)
        if idx <= 2 and low.startswith("abstract") and not has_meth:
            copy_sec["heading"] = "Abstract"
        elif idx <= 2 and approach == "review" and _REVIEW_METHODS_HEAD_RE.match(head):
            copy_sec["heading"] = "Methods"
        sections.append(copy_sec)

    if carry_seeds or carry_focus:
        thematic_idxs = [
            i
            for i, s in enumerate(sections)
            if str(s.get("heading") or "").strip().casefold()
            not in {"abstract", "methods"}
        ]
        has_intro = any(
            "introduction" in str(sections[i].get("heading") or "").casefold()
            for i in thematic_idxs
        )
        if not has_intro and had_merged:
            intro_sec: dict[str, Any] = {
                "heading": "Introduction and Analytical Context",
                "job": carry_job
                or "Situate the review scope, background trajectory, and central debates.",
                "seed_keys": carry_seeds,
            }
            if carry_locs:
                intro_sec["locators"] = carry_locs
            if carry_focus:
                intro_sec["focus_query"] = carry_focus
            insert_at = thematic_idxs[0] if thematic_idxs else len(sections)
            sections.insert(insert_at, intro_sec)
        elif thematic_idxs:
            first_th = sections[thematic_idxs[0]]
            merged_seeds = list(
                dict.fromkeys(
                    [
                        *(first_th.get("seed_keys") or []),
                        *(first_th.get("item_keys") or []),
                        *carry_seeds,
                    ]
                )
            )
            first_th["seed_keys"] = merged_seeds

    need_front = had_merged or approach == "review" or eff_pool_len >= 100
    if need_front:
        exact_heads = [str(s.get("heading") or "").strip().casefold() for s in sections]
        if "abstract" not in exact_heads:
            sections.insert(
                0,
                {
                    "heading": "Abstract",
                    "job": "Summarise the synthesis in at most eight sentences.",
                },
            )
        exact_heads = [str(s.get("heading") or "").strip().casefold() for s in sections]
        if "methods" not in exact_heads:
            insert_idx = 1 if exact_heads and exact_heads[0] == "abstract" else 0
            sections.insert(
                insert_idx,
                {
                    "heading": "Methods",
                    "job": "Describe corpus scope, selection, and thematic structure.",
                },
            )
    if prompt_wants_inventory(prompt) and approach in {"review", "policy"}:
        lower_heads = [str(s.get("heading") or "").casefold() for s in sections]
        if not any("inventory" in h or "mapping" in h for h in lower_heads):
            insert_idx = 0
            for i, head in enumerate(lower_heads):
                if head in {"abstract", "methods"}:
                    insert_idx = i + 1
            sections.insert(
                insert_idx,
                {
                    "heading": "Inventory of policy proposals",
                    "job": (
                        "Tabulate canonical maps of policy themes, instruments, "
                        "and sources; cite the mapping papers."
                    ),
                },
            )
    thematic_before = [
        str(s.get("heading") or "").casefold()
        for s in sections
        if str(s.get("heading") or "").casefold() not in {"abstract", "methods"}
    ]
    if (
        eff_pool_len >= 25
        and approach in {"review", "policy"}
        and len(thematic_before) < 4
        and not prompt_wants_inventory(prompt)
    ):
        has_intro_like = any(
            any(tok in h for tok in ("introduction", "background", "overview"))
            for h in thematic_before[:1]
        )
        if not has_intro_like:
            lower_heads = [str(s.get("heading") or "").casefold() for s in sections]
            insert_idx = 0
            for i, head in enumerate(lower_heads):
                if head in {"abstract", "methods"}:
                    insert_idx = i + 1
            sections.insert(
                insert_idx,
                {
                    "heading": "Introduction and Analytical Scope",
                    "job": (
                        "Define core concepts, establish problem motivation and scope boundaries, "
                        "and frame the central analytical questions across the literature."
                    ),
                },
            )
    if eff_pool_len >= 25 and approach in {"review", "policy"}:
        facets = extract_prompt_facets(prompt, queries=queries)
        if len(facets) >= 2:
            thematic_blob = " ".join(
                f"{s.get('heading') or ''} {s.get('job') or ''}"
                for s in sections
                if str(s.get("heading") or "").casefold() not in {"abstract", "methods"}
            ).casefold()
            insert_idx = 0
            for i, s in enumerate(sections):
                h_low = str(s.get("heading") or "").casefold()
                if h_low in {"abstract", "methods"} or "introduction" in h_low:
                    insert_idx = i + 1
            for facet in facets:
                ftoks = _facet_tokens(facet)
                if not ftoks or any(tok in thematic_blob for tok in ftoks):
                    continue
                head_label = display_heading_for(facet)
                sections.insert(
                    insert_idx,
                    {
                        "heading": head_label,
                        "job": f"Synthesise and compare approaches, mechanisms, and findings on {facet.casefold()}.",
                        "focus_query": f"{prompt_topic_core(prompt)} {facet}".strip(),
                    },
                )
                insert_idx += 1
                thematic_blob += " " + facet.casefold()
    wants_policy_close = _wants_policy_section(prompt, approach) or bool(
        re.search(
            r"(?i)\b(?:regulat(?:ion|ory)|governance|legal\s+frameworks?)\b",
            prompt or "",
        )
    )
    if eff_pool_len >= 20 and wants_policy_close:
        lower_heads = [str(s.get("heading") or "").lower() for s in sections]
        if not any("policy" in h or "implication" in h for h in lower_heads):
            sections.append(
                {
                    "heading": "Policy implications",
                    "job": "Synthesise governance, regulatory, and policy implications alongside implementation trade-offs.",
                }
            )
    elif (
        eff_pool_len >= 25
        and approach in {"review", "policy"}
        and len(thematic_before) < 4
    ):
        lower_heads = [str(s.get("heading") or "").lower() for s in sections]
        if not any(
            any(
                tok in h
                for tok in (
                    "synthesis",
                    "discussion",
                    "conclusion",
                    "implication",
                    "future",
                    "gap",
                    "priority",
                    "outlook",
                )
            )
            for h in lower_heads
            if h not in {"abstract", "methods"}
        ):
            sections.append(
                {
                    "heading": "Synthesis, Research Gaps, and Future Directions",
                    "job": "Integrate cross-cutting findings, methodological limitations, and priorities for future research.",
                }
            )
    return sections


_AFFINITY_STOPWORDS = frozenset(
    {
        "about",
        "across",
        "after",
        "also",
        "analysis",
        "analytical",
        "article",
        "between",
        "context",
        "current",
        "discuss",
        "evidence",
        "examine",
        "examining",
        "framework",
        "from",
        "have",
        "into",
        "literature",
        "method",
        "methods",
        "narrative",
        "overview",
        "paper",
        "papers",
        "review",
        "section",
        "studies",
        "study",
        "synthesis",
        "synthesize",
        "their",
        "these",
        "this",
        "through",
        "toward",
        "using",
        "which",
        "with",
        "within",
    }
)


_PROMPT_META_WORDS = frozenset(
    {
        "assess",
        "assessment",
        "brief",
        "briefing",
        "comprehensive",
        "critical",
        "evaluate",
        "evaluating",
        "evaluation",
        "literature",
        "narrative",
        "overview",
        "policy",
        "recent",
        "review",
        "scoping",
        "state",
        "survey",
        "synthesis",
        "systematic",
    }
)


def _affinity_tokens(text: str) -> set[str]:
    return {
        tok
        for tok in re.findall(r"[a-z0-9]{4,}", (text or "").lower())
        if tok not in _AFFINITY_STOPWORDS
    }


def extract_prompt_anchors(prompt: str, *, core_query: str = "") -> set[str]:
    """Extract candidate topic tokens & multi-word initials from an operator prompt."""
    source = f"{core_query} {prompt}".strip()
    out: set[str] = set()
    for tok in re.findall(r"[a-z0-9]{4,}", source.lower()):
        if tok not in _AFFINITY_STOPWORDS and tok not in _PROMPT_META_WORDS:
            out.add(tok)
    for acr in re.findall(r"\b[A-Z]{3,8}\b", source):
        out.add(acr.lower())
    # Derive 3-6 letter initialism from Title-Cased / hyphenated multi-word noun phrases
    # (e.g., "Clearing House Mechanism" or "Clearing-House mechanism" -> "chm").
    words = re.findall(r"[A-Za-z]{3,}", source)
    for idx in range(len(words) - 2):
        tri = words[idx : idx + 3]
        if (
            tri[0][0].isupper()
            and tri[1][0].isupper()
            and all(
                w.lower() not in _AFFINITY_STOPWORDS
                and w.lower() not in _PROMPT_META_WORDS
                for w in tri
            )
        ):
            init = "".join(w[0].lower() for w in tri)
            if 3 <= len(init) <= 6:
                out.add(init)
    return out


def select_subtopic_keys(
    keys: list[str],
    text_by_key: dict[str, str],
    *,
    prompt: str,
    core_query: str = "",
    pool_len: int = 0,
) -> tuple[list[str], set[str]]:
    """Prioritize selective sub-topic keys on broad shelves (``pool_len >= 200``).

    Returns ``(ordered_keys, off_anchor_keys)``. Collection-ubiquitous terms
    (>65% prevalence) and rare flukes (<5%) are ignored so broad prompts on a
    broad collection stay untouched.
    """
    if pool_len < 30 or len(keys) < 12 or not text_by_key:
        return list(keys), set()
    anchors = extract_prompt_anchors(prompt, core_query=core_query)
    if not anchors:
        return list(keys), set()
    blobs = {k: str(text_by_key.get(k) or "").lower() for k in keys}
    selective_pats: list[re.Pattern[str]] = []
    for anchor in sorted(anchors):
        pat = re.compile(rf"\b{re.escape(anchor)}\b")
        hits = sum(1 for k in keys if pat.search(blobs[k]))
        if 0.05 <= (hits / len(keys)) <= 0.65:
            selective_pats.append(pat)
    if not selective_pats:
        return list(keys), set()
    matched = [k for k in keys if any(p.search(blobs[k]) for p in selective_pats)]
    min_matched = 12 if pool_len >= 100 else max(6, min(12, len(keys) // 3))
    if len(matched) < min_matched:
        return list(keys), set()
    matched_set = set(matched)
    unmatched = [k for k in keys if k not in matched_set]
    return [*matched, *unmatched], set(unmatched)


_KEY_CARD_LEAD_RE = re.compile(r"^-\s*[A-Z0-9]{8}\s*(?:\[[^\]]+\]\s*)?")


def listed_key_title_abstract(
    key: str,
    *,
    key_cards: dict[str, str] | None = None,
    cover_snippets: dict[str, list[dict[str, Any]]] | None = None,
    records: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """Title and abstract-like text for prompt-fit filtering of a listed key."""
    rec = (records or {}).get(key) if records else None
    title = ""
    abstract = ""
    if isinstance(rec, dict):
        title = str(rec.get("title") or "").strip()
        abstract = str(rec.get("abstract") or "").strip()
    card = str((key_cards or {}).get(key) or "").strip()
    if not title and card:
        rest = _KEY_CARD_LEAD_RE.sub("", card).strip()
        rest = re.sub(r"^.*?\s+—\s+", "", rest, count=1).strip()
        title = rest
    snips = (cover_snippets or {}).get(key) or []
    if not abstract:
        abstract = " ".join(
            str(s.get("text") or s.get("passage") or "") for s in snips[:2]
        )
    return title, abstract


def listed_key_matches_prompt(
    title: str,
    abstract: str = "",
    *,
    pack: Any,
) -> bool:
    """Keep keys whose title matches the distilled core or ≥2 prompt tokens."""
    from .collect import candidate_relevance_score
    from .genre import prompt_fit_tokens

    title = (title or "").strip()
    if not title:
        return True
    score = candidate_relevance_score({"title": title, "abstract": abstract}, pack)
    if score >= 1.0:
        return True
    hay = f"{title} {abstract}"
    doc = prompt_fit_tokens(hay)
    all_tokens = prompt_fit_tokens(
        " ".join(
            [
                str(getattr(pack, "core", "") or ""),
                *list(getattr(pack, "queries", None) or []),
                str(getattr(pack, "prompt", "") or ""),
            ]
        )
    )
    if not all_tokens:
        return True
    return len(doc & all_tokens) >= 2


def filter_listed_keys_for_prompt(
    keys: list[str],
    *,
    prompt: str,
    core_query: str = "",
    queries: list[str] | None = None,
    key_cards: dict[str, str] | None = None,
    cover_snippets: dict[str, list[dict[str, Any]]] | None = None,
    records: dict[str, Any] | None = None,
) -> list[str]:
    """Drop listed keys that only share generic tokens with the operator prompt."""
    from .queries import QueryPack

    if not keys:
        return []
    pack = QueryPack(
        prompt=prompt or "",
        mode="passthrough",
        core=(core_query or prompt or "").strip(),
        queries=[str(q).strip() for q in (queries or []) if str(q).strip()],
    )
    kept: list[str] = []
    for key in keys:
        title, abstract = listed_key_title_abstract(
            key,
            key_cards=key_cards,
            cover_snippets=cover_snippets,
            records=records,
        )
        if listed_key_matches_prompt(title, abstract, pack=pack):
            kept.append(key)
    return kept


def bind_option_passages(
    raw_option: dict[str, Any],
    *,
    prompt: str,
    retrieve_fn: RetrieveFn | None,
    listed_keys: list[str],
    retrieved_keys: set[str],
    unread: set[str] | None = None,
    pool_len: int | None = None,
    cfg: Config | None = None,
    cover_snippets: dict[str, list[dict[str, Any]]] | None = None,
    key_cards: dict[str, str] | None = None,
    core_query: str = "",
    queries: list[str] | None = None,
) -> dict[str, Any]:
    """Deterministically bind retrieved keys and page locators onto a Phase A framing."""
    unread_set = set(unread or [])
    valid_pool = retrieved_keys - unread_set
    if not valid_pool:
        valid_pool = set(retrieved_keys)
    valid_listed = [k for k in listed_keys if k in valid_pool]
    if not valid_listed:
        valid_listed = sorted(valid_pool)
    from .passage_class import prioritize_spine_keys

    valid_listed = prioritize_spine_keys(
        valid_listed,
        cover_snippets=cover_snippets,
        key_cards=key_cards,
    )
    filtered_listed = filter_listed_keys_for_prompt(
        valid_listed,
        prompt=prompt,
        core_query=core_query,
        queries=queries,
        key_cards=key_cards,
        cover_snippets=cover_snippets,
    )
    if filtered_listed:
        valid_listed = filtered_listed
    eff_pool_len = int(pool_len) if pool_len is not None else len(valid_pool)
    off_anchor_keys: set[str] = set()
    if eff_pool_len >= 30 and (key_cards or cover_snippets):
        combined_text: dict[str, str] = {}
        for k in valid_listed:
            snip_txt = " ".join(
                str(h.get("text") or h.get("passage") or "")
                for h in (cover_snippets or {}).get(k, [])
            )
            combined_text[k] = f"{(key_cards or {}).get(k, '')} {snip_txt}".strip()
        valid_listed, off_anchor_keys = select_subtopic_keys(
            valid_listed,
            combined_text,
            prompt=prompt,
            core_query=core_query,
            pool_len=eff_pool_len,
        )
    approach = str(raw_option.get("approach") or "review").strip().lower()
    genre = prompt_genre(prompt)
    raw_sections = [
        dict(s) for s in (raw_option.get("sections") or []) if isinstance(s, dict)
    ]
    if not raw_sections:
        return raw_option

    for sec in raw_sections:
        sec["heading"] = expand_truncated_heading(
            str(sec.get("heading") or sec.get("title") or ""),
            prompt=prompt,
        )

    raw_sections = normalize_review_frontmatter(
        raw_sections,
        approach=approach,
        genre=genre,
        eff_pool_len=eff_pool_len,
        prompt=prompt,
        queries=queries,
    )

    provisional = review_key_floor(
        pool_len=eff_pool_len,
        covered_len=len(valid_listed),
        approach=approach,
        prompt=prompt,
        cfg=cfg,
    )
    on_anchor_count = len(valid_listed) - len(off_anchor_keys)
    min_anchor_needed = (
        min(provisional, 20) if eff_pool_len >= 100 else max(6, min(provisional, 12))
    )
    strict_subtopic = bool(off_anchor_keys) and on_anchor_count >= min_anchor_needed
    section_pool = (
        [k for k in valid_listed if k not in off_anchor_keys]
        if strict_subtopic
        else valid_listed
    )
    bindable = len(section_pool)
    floor = review_key_floor(
        pool_len=eff_pool_len,
        covered_len=bindable,
        approach=approach,
        prompt=prompt,
        cfg=cfg,
        bindable_len=bindable,
    )
    thematic_n = (
        sum(
            1
            for sec in raw_sections
            if str(sec.get("heading") or "").casefold() not in {"abstract", "methods"}
        )
        or len(raw_sections)
        or 1
    )
    per_section = min(8, max(3, (floor + thematic_n - 1) // thematic_n))
    recency = recency_year_for(prompt)
    if recency is not None and (key_cards or cover_snippets):

        def _is_recent_key(k: str) -> int:
            for s in (cover_snippets or {}).get(k) or []:
                hy = _hit_year(s)
                if hy is not None and hy >= recency:
                    return 0
            card_txt = (key_cards or {}).get(k) or ""
            ym = re.search(r"\b((?:19|20)\d{2})\b", card_txt)
            if ym and int(ym.group(1)) >= recency:
                return 0
            return 1

        section_pool = sorted(section_pool, key=_is_recent_key)
    hub_cap_active = len(valid_listed) >= 18

    bound_sections: list[dict[str, Any]] = []
    all_used: set[str] = set()
    key_section_counts: Counter[str] = Counter()

    for sec in raw_sections:
        heading = str(sec.get("heading") or "").strip()
        is_front = heading.casefold() in {"abstract", "methods"}
        job = str(sec.get("job") or "").strip()
        focus = str(sec.get("focus_query") or sec.get("query") or "").strip()
        seeds = [
            str(k).strip()
            for k in (
                *(sec.get("item_keys") or []),
                *(sec.get("seed_keys") or []),
                *(sec.get("keys") or []),
            )
            if _KEY_RE.match(str(k).strip()) and str(k).strip() in valid_pool
        ]
        sec_keys: list[str] = list(dict.fromkeys(seeds))
        loc_map: dict[str, list[str]] = {}
        for loc in sec.get("locators") or []:
            if isinstance(loc, dict):
                lk = str(loc.get("item_key") or "").strip()
                lp = str(loc.get("pages") or loc.get("page") or "abstract").strip()
                if lk in valid_pool:
                    loc_map.setdefault(lk, []).append(lp)
                    if lk not in sec_keys:
                        sec_keys.append(lk)
        if retrieve_fn is not None and valid_listed and len(sec_keys) < per_section:
            q = " ".join(part for part in (heading, job, focus, prompt[:120]) if part)
            fetch_cap = (
                max(per_section * 3, 18) if hub_cap_active else max(per_section * 2, 8)
            )
            hits = cover_passages(
                retrieve_fn,
                q,
                section_pool,
                cap=fetch_cap,
                per_key=1,
                cap_keys=fetch_cap,
                recency_year=recency,
            )
            if hub_cap_active and not is_front:
                tier0 = [
                    h
                    for h in hits
                    if key_section_counts[str(h.get("item_key") or "").strip()] == 0
                ]
                tier1 = [
                    h
                    for h in hits
                    if key_section_counts[str(h.get("item_key") or "").strip()] == 1
                ]
                tier2 = [
                    h
                    for h in hits
                    if key_section_counts[str(h.get("item_key") or "").strip()] >= 2
                ]
                ordered_hits = [*tier0, *tier1]
                for hit in ordered_hits:
                    hk = str(hit.get("item_key") or "").strip()
                    hp = str(hit.get("pages") or "abstract").strip()
                    if hk in valid_pool:
                        loc_map.setdefault(hk, []).append(hp)
                        if hk not in sec_keys:
                            sec_keys.append(hk)
                        if len(sec_keys) >= per_section:
                            break
                if len(sec_keys) < min(3, per_section):
                    for hit in tier2:
                        hk = str(hit.get("item_key") or "").strip()
                        hp = str(hit.get("pages") or "abstract").strip()
                        if hk in valid_pool:
                            loc_map.setdefault(hk, []).append(hp)
                            if hk not in sec_keys:
                                sec_keys.append(hk)
                            if len(sec_keys) >= min(3, per_section):
                                break
            else:
                for hit in hits:
                    hk = str(hit.get("item_key") or "").strip()
                    hp = str(hit.get("pages") or "abstract").strip()
                    if hk in valid_pool:
                        loc_map.setdefault(hk, []).append(hp)
                        if hk not in sec_keys:
                            sec_keys.append(hk)
                        if len(sec_keys) >= per_section:
                            break
        if not sec_keys and valid_listed:
            sec_keys = valid_listed[: min(3, len(valid_listed))]
        if not is_front:
            for k in sec_keys:
                key_section_counts[k] += 1
        all_used.update(sec_keys)
        bound_sections.append(
            {
                "heading": heading,
                "job": job,
                "_focus": focus,
                "_keys": sec_keys,
                "_loc_map": loc_map,
            }
        )

    def _thematic_placed() -> set[str]:
        placed: set[str] = set()
        for sec in bound_sections:
            if str(sec.get("heading") or "").casefold() in {"abstract", "methods"}:
                continue
            placed.update(sec["_keys"])
        return placed

    # Deterministically top up unused listed_keys on review/policy options to satisfy key floor,
    # routing each leftover to its highest lexical-affinity thematic section and hydrating real locators.
    if len(_thematic_placed()) < floor and valid_listed and bound_sections:
        leftovers = [
            k
            for k in valid_listed
            if k not in all_used and (not strict_subtopic or k not in off_anchor_keys)
        ]
        target_idxs = [
            idx
            for idx, s in enumerate(bound_sections)
            if s["heading"].casefold() not in {"abstract", "methods"}
        ] or list(range(len(bound_sections)))
        sec_toks = {
            idx: _affinity_tokens(
                " ".join(
                    part
                    for part in (
                        bound_sections[idx]["heading"],
                        bound_sections[idx]["job"],
                        bound_sections[idx].get("_focus", ""),
                    )
                    if part
                )
            )
            for idx in target_idxs
        }
        cards = key_cards or {}
        snips_map = cover_snippets or {}
        if recency is not None:

            def _leftover_recency_rank(k: str) -> int:
                if any(
                    (_hit_year(s) or 0) >= recency for s in (snips_map.get(k) or [])
                ):
                    return 0
                ym = re.search(r"\b((?:19|20)\d{2})\b", cards.get(k, ""))
                return 0 if (ym is not None and int(ym.group(1)) >= recency) else 1

            leftovers = sorted(leftovers, key=_leftover_recency_rank)
        for extra_key in leftovers:
            if len(_thematic_placed()) >= floor:
                break
            snips = snips_map.get(extra_key) or []
            key_blob = " ".join(
                [
                    cards.get(extra_key, ""),
                    *(str(s.get("text") or s.get("passage") or "") for s in snips[:2]),
                ]
            )
            ktoks = _affinity_tokens(key_blob)
            mean_load = sum(len(bound_sections[i]["_keys"]) for i in target_idxs) / max(
                1, len(target_idxs)
            )
            best_idx = target_idxs[0]
            best_score = -1e9
            for rank, idx in enumerate(target_idxs):
                stoks = sec_toks[idx]
                overlap = (
                    len(ktoks & stoks) / max(1.0, math.sqrt(len(stoks)))
                    if ktoks and stoks
                    else 0.0
                )
                overload = max(0.0, len(bound_sections[idx]["_keys"]) - mean_load)
                score = (
                    overlap
                    - 0.25 * overload
                    - 0.01 * len(bound_sections[idx]["_keys"])
                    - 1e-4 * rank
                )
                if score > best_score:
                    best_score = score
                    best_idx = idx
            dest_overlap = (
                len(ktoks & sec_toks[best_idx]) / max(1.0, math.sqrt(len(sec_toks[best_idx])))
                if ktoks and sec_toks[best_idx]
                else 0.0
            )
            if ktoks and dest_overlap <= 0:
                continue
            dest_sec = bound_sections[best_idx]
            if extra_key not in dest_sec["_keys"]:
                dest_sec["_keys"].append(extra_key)
                all_used.add(extra_key)
            if extra_key not in dest_sec["_loc_map"] and snips:
                real_pages = [
                    str(s.get("pages") or "").strip()
                    for s in snips
                    if str(s.get("pages") or "").strip()
                ]
                if real_pages:
                    dest_sec["_loc_map"][extra_key] = real_pages[:2]

    # Also hydrate real locators from cover_snippets for any seed_key missing a locator.
    if cover_snippets:
        for sec in bound_sections:
            for k in sec["_keys"]:
                if k not in sec["_loc_map"]:
                    snips = cover_snippets.get(k) or []
                    real_pages = [
                        str(s.get("pages") or "").strip()
                        for s in snips
                        if str(s.get("pages") or "").strip()
                    ]
                    if real_pages:
                        sec["_loc_map"][k] = real_pages[:2]

    final_sections: list[dict[str, Any]] = []
    for sec in bound_sections:
        keys_out = list(dict.fromkeys(sec["_keys"]))
        if not keys_out:
            continue
        locs_out: list[dict[str, str]] = []
        seen_pairs: set[tuple[str, str]] = set()
        for k in keys_out:
            pages_list = sec["_loc_map"].get(k) or ["abstract"]
            for p in pages_list[:2]:
                pair = (k, p)
                if pair not in seen_pairs:
                    seen_pairs.add(pair)
                    locs_out.append({"item_key": k, "pages": p})
        final_sections.append(
            {
                "heading": sec["heading"],
                "job": sec["job"],
                "item_keys": keys_out,
                "locators": locs_out,
            }
        )

    out = dict(raw_option)
    out["sections"] = final_sections
    out["_bindable_n"] = bindable
    return out


def default_proposer(
    cfg: Config,
    *,
    prompt: str,
    retrieve_fn: RetrieveFn,
    retrieved_keys: set[str],
    records: dict[str, Any] | None = None,
    on_log: OptionsLogFn | None = None,
    factory_id: str = "",
) -> ProposeFn:
    def _log(msg: str) -> None:
        if on_log is not None:
            on_log(msg)

    def propose(corpus: dict[str, Any]) -> list[dict[str, Any]]:
        from ..llm import get_client
        from ..llm.client import ChatRequest, ctx_tokens_for
        from ..mirror import load_record
        from ..peer_review_llm import chat_with_json_retry, parse_llm_json

        unread = set(corpus.get("held_no_file") or [])
        held = [k for k in sorted(retrieved_keys) if k not in unread]
        pool = held or sorted(retrieved_keys)
        core_query, queries = _load_run_queries(
            cfg, factory_id=factory_id, prompt=prompt
        )
        key_cap = cover_key_cap(len(pool), cfg)
        covered, all_passages = cover_library(
            retrieve_fn,
            prompt,
            pool,
            cap=max(36, key_cap),
            cap_keys=key_cap,
            queries=queries,
            recency_year=recency_year_for(prompt),
        )
        passages = all_passages[:36]
        snippet_keys = {
            str(h.get("item_key") or "") for h in all_passages if h.get("item_key")
        }
        listed_keys = list(dict.fromkeys([*covered, *sorted(snippet_keys)]))
        rec_map = dict(records or {})
        snippets_by_key: dict[str, str] = {}
        years_by_key: dict[str, str] = {}
        cover_snippets_by_key: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for hit in all_passages:
            k = str(hit.get("item_key") or "")
            if k:
                cover_snippets_by_key[k].append(hit)
            if k and k not in snippets_by_key:
                snippets_by_key[k] = str(hit.get("text") or hit.get("passage") or "")[
                    :90
                ]
            if k and not years_by_key.get(k) and hit.get("year"):
                years_by_key[k] = str(hit.get("year"))
        key_cards_by_key: dict[str, str] = {}
        combined_for_anchor: dict[str, str] = {}
        for key in listed_keys:
            rec = rec_map.get(key)
            if not isinstance(rec, dict):
                try:
                    rec = load_record(cfg.out_dir, key)
                except Exception:
                    rec = None
            card = format_key_card(
                key,
                rec=rec if isinstance(rec, dict) else None,
                fallback_year=years_by_key.get(key, ""),
                fallback_snippet=snippets_by_key.get(key, ""),
            )
            key_cards_by_key[key] = card
            combined_for_anchor[key] = f"{card} {snippets_by_key.get(key, '')}".strip()
        if len(pool) >= 30:
            listed_keys, _ = select_subtopic_keys(
                listed_keys,
                combined_for_anchor,
                prompt=prompt,
                core_query=core_query,
                pool_len=len(pool),
            )
        filtered_listed = filter_listed_keys_for_prompt(
            listed_keys,
            prompt=prompt,
            core_query=core_query,
            queries=queries,
            key_cards=key_cards_by_key,
            cover_snippets=cover_snippets_by_key,
            records=rec_map,
        )
        if filtered_listed:
            listed_keys = filtered_listed
        key_lines = [
            key_cards_by_key[key] for key in listed_keys if key in key_cards_by_key
        ]
        lines = []
        for hit in passages:
            yr = f" ({hit.get('year')})" if hit.get("year") else ""
            lines.append(
                f"- {hit.get('item_key')}{yr} {hit.get('pages') or 'abstract'}: "
                f"{str(hit.get('text') or hit.get('passage') or '')[:360]}"
            )
        named = prompt_required_headings(prompt)
        named_displays = [display_heading_for(label) for label in named]
        soft_facets = extract_prompt_facets(prompt, queries=queries)
        genre = prompt_genre(prompt)
        methods_passages = bool(corpus.get("methods_passages"))
        approaches_hint = (
            "review|argument|methods|policy"
            if methods_passages
            else "review|argument|policy"
        )
        if genre == "briefing":
            shape_note = (
                "Propose 2-3 concise briefing options with 3-5 sections named for "
                "specific techniques, interventions, or approaches. "
                "Do not use Abstract, Methods, or Policy implications as headings "
                "unless the operator asked for a journal article."
            )
            skeleton_line = ""
        elif len(listed_keys) >= 25 or len(pool) >= 25:
            shape_note = (
                "Propose 2-3 distinct framings fitted to the prompt and domain "
                "(e.g., thematic review, analytical argument, methodological critique, "
                "or policy synthesis when relevant). "
                "Write complete, descriptive section headings rather than bare fragments. "
                "Keep JSON compact: list only 2-4 representative seed_keys per section "
                "(Paperful binds the remaining bibliography keys automatically)."
            )
            skeleton_line = (
                " For review options, include Abstract, Methods, an Introduction, "
                "thematic body sections, and a closing Synthesis or Policy implications section."
            )
            if prompt_wants_inventory(prompt):
                skeleton_line += (
                    " When the prompt asks for inventories or policy maps, include "
                    "an Inventory of policy proposals section with theme-level "
                    "headings or a table, not two undifferentiated body sections."
                )
        else:
            shape_note = (
                "Propose 2-4 distinct options across 3 or more descriptive sections, "
                "citing 2-4 listed seed_keys per section."
            )
            skeleton_line = ""
        named_line = ""
        if named_displays:
            named_line = (
                " Use full, untruncated section headings covering each required theme: "
                + "; ".join(named_displays)
                + "."
            )
        elif len(soft_facets) >= 2:
            named_line = (
                " Ensure thematic sections address each distinct facet of the prompt: "
                + "; ".join(display_heading_for(f) for f in soft_facets)
                + "."
            )
        user_base = (
            "Propose working-paper framing options as compact JSON "
            '{"options":[{"option_id":1,"title":"...","approach":"'
            f'{approaches_hint}","question":"...","sections":[{{"heading":"...",'
            '"job":"...","focus_query":"...","seed_keys":["KEY8CHR"]}}],'
            '"will_not_claim":["..."]}]}. '
            "Use only 8-character keys from Listed keys. "
            f"{shape_note}{named_line}{skeleton_line} "
            "No absence claims (never claim a gap means nobody studied it).\n\nPrompt:\n"
            f"{prompt}\n\nListed keys ({len(listed_keys)}):\n"
            + "\n".join(key_lines)
            + "\n\nSample passages:\n"
            + "\n".join(lines)
        )
        unread_set = set(corpus.get("held_no_file") or []) | set(
            corpus.get("public_metadata_keys") or []
        )
        held_pdfs = {
            str(k).strip() for k in (corpus.get("held_pdfs") or []) if str(k).strip()
        }

        def _bind_and_survey(
            rows: list[dict[str, Any]],
        ) -> tuple[list[dict[str, Any]], int, list[str]]:
            bound_rows: list[dict[str, Any]] = []
            ok = 0
            drops: list[str] = []
            for i, raw in enumerate(rows, start=1):
                if not isinstance(raw, dict):
                    drops.append(f"{i}:not_object")
                    continue
                bound = bind_option_passages(
                    raw,
                    prompt=prompt,
                    retrieve_fn=retrieve_fn,
                    listed_keys=listed_keys,
                    retrieved_keys=retrieved_keys,
                    unread=unread_set,
                    pool_len=len(pool),
                    cfg=cfg,
                    cover_snippets=cover_snippets_by_key,
                    key_cards=key_cards_by_key,
                    core_query=core_query,
                    queries=queries,
                )
                bound_rows.append(bound)
                reason = validate_option(
                    bound,
                    retrieved_keys=retrieved_keys,
                    methods_passages=methods_passages,
                    held_pdfs=held_pdfs or None,
                    unread=unread_set,
                    prompt=prompt,
                    covered_keys=set(listed_keys),
                )
                if reason:
                    drops.append(f"{i}:{reason}")
                else:
                    ok += 1
            return bound_rows, ok, drops

        client = get_client(cfg)
        max_attempts = max(1, int(cfg.factory_options_attempts))
        feedback = ""
        combined_raw: list[dict[str, Any]] = []
        bound_final: list[dict[str, Any]] = []
        for attempt in range(max_attempts):
            _log(f"options · propose attempt {attempt + 1}/{max_attempts}")
            user = user_base + feedback
            blob = json.dumps(corpus.get("counts") or {}, ensure_ascii=False) + user
            request = ChatRequest(
                model=cfg.llm_model,
                messages=({"role": "user", "content": user},),
                timeout_seconds=float(getattr(cfg, "llm_timeout_s", 120) or 120),
                temperature=0.2,
                json_mode=True,
                think=False,
                num_ctx=ctx_tokens_for(
                    blob, max_num_ctx=int(cfg.llm_max_num_ctx or 32768)
                ),
            )
            raw = chat_with_json_retry(
                client, request, label=f"factory options ({attempt + 1})"
            )
            data = parse_llm_json(raw) or {}
            batch = data.get("options") or data.get("choices") or []
            combined_raw.extend(row for row in batch if isinstance(row, dict))
            bound_final, ok, drops = _bind_and_survey(combined_raw)
            if ok >= 2:
                break
            if attempt + 1 < max_attempts and drops:
                thin = [d for d in drops if str(d).endswith("thin_keyset")]
                if thin:
                    floor_n = review_key_floor(
                        pool_len=len(pool),
                        covered_len=len(listed_keys),
                        approach="review",
                        prompt=prompt,
                    )
                    feedback = (
                        "\n\nPrior options missed the key floor. "
                        f"A review on this shelf needs about {floor_n} distinct "
                        "held keys in the thematic sections. Abstract and Methods "
                        "do not count. Return 2-3 review options with the required "
                        "headings. Do not answer with a shorter argument.\n"
                        + "\n".join(f"- {d}" for d in drops[-12:])
                    )
                else:
                    feedback = (
                        "\n\nPrior options failed validation. Fix these and return "
                        "2-3 compact options as JSON only:\n"
                        + "\n".join(f"- {d}" for d in drops[-12:])
                    )
        return bound_final

    return propose


def _renumber_survivors(survivors: list[dict[str, Any]], dest: Path) -> None:
    """Write survivors as ``1..n`` unless every survivor is a scaffold fallback."""
    if not survivors:
        return
    scaffold_only = all(
        bool(opt.get("scaffold")) or int(opt.get("option_id") or 0) in {901, 902}
        for opt in survivors
    )
    if scaffold_only:
        return
    kept: set[int] = set()
    for index, opt in enumerate(survivors, start=1):
        opt["option_id"] = index
        atomic_write_json(dest / f"{index}.json", opt)
        atomic_write_text(dest / f"{index}.md", render_option_md(opt))
        kept.add(index)
    for path in dest.iterdir():
        if path.suffix not in {".json", ".md"}:
            continue
        if path.stem.isdigit() and int(path.stem) not in kept:
            path.unlink()


def propose_options(
    cfg: Config,
    *,
    factory_id: str,
    corpus: dict[str, Any],
    retrieved_keys: set[str],
    methods_passages: bool = False,
    propose: ProposeFn | None = None,
    retrieve_fn: RetrieveFn | None = None,
    prompt: str = "",
    locator_index: dict[str, set[str]] | None = None,
    records: dict[str, Any] | None = None,
    on_log: OptionsLogFn | None = None,
) -> OptionResult:
    n = max(2, int(cfg.factory_options))
    if not retrieved_keys:
        raise FactoryOptionsError("empty index; refuse options", code=1)
    if propose is None:
        if retrieve_fn is None:
            raise FactoryOptionsError(
                "factory options need a proposer (LLM or fixture)"
            )
        propose = default_proposer(
            cfg,
            prompt=prompt or str(corpus.get("collection") or ""),
            retrieve_fn=retrieve_fn,
            retrieved_keys=retrieved_keys,
            records=records,
            on_log=on_log,
            factory_id=factory_id,
        )
    covered_list: list[str] = []
    if retrieve_fn is not None:
        try:
            covered_list = listed_cover_keys(
                cfg,
                prompt=prompt or str(corpus.get("collection") or ""),
                retrieve_fn=retrieve_fn,
                retrieved_keys=retrieved_keys,
                corpus=corpus,
                factory_id=factory_id,
            )
        except Exception:
            covered_list = []
    covered_set = set(covered_list)
    if on_log is not None and covered_list:
        on_log(f"options · cover keys listed ({len(covered_list)})")
    raw_list = list(propose(corpus) or [])
    if on_log is not None:
        on_log(f"options · {len(raw_list)} candidates to validate")
    held_pdfs = {
        str(k).strip() for k in (corpus.get("held_pdfs") or []) if str(k).strip()
    }
    unread_base = set(corpus.get("held_no_file") or []) | set(
        corpus.get("public_metadata_keys") or []
    )
    pool_len = len(held_pdfs or retrieved_keys)
    genre = prompt_genre(prompt)
    pre_valid = sum(
        1
        for raw in raw_list
        if isinstance(raw, dict)
        and validate_option(
            raw,
            retrieved_keys=retrieved_keys,
            methods_passages=methods_passages,
            locator_index=locator_index,
            held_pdfs=held_pdfs or None,
            unread=unread_base,
            prompt=prompt,
            covered_keys=covered_set if covered_set else None,
        )
        is None
    )
    if pool_len >= 100 and genre in {"review", "briefing"} and pre_valid < 2:
        if not covered_list:
            unread = set(corpus.get("held_no_file") or [])
            pool_keys = sorted(
                k
                for k in (held_pdfs or retrieved_keys)
                if k in retrieved_keys and k not in unread
            )
            cap = cover_key_cap(len(pool_keys), cfg)
            covered_list = pool_keys[:cap]
            covered_set = set(covered_list)
        if covered_list and genre == "review":
            second_approach = (
                "policy" if _wants_policy_section(prompt, "review") else "argument"
            )
            raw_list.append(
                scaffold_review_option(
                    prompt=prompt,
                    covered_keys=covered_list,
                    approach="review",
                    option_id=901,
                )
            )
            raw_list.append(
                scaffold_review_option(
                    prompt=prompt,
                    covered_keys=covered_list,
                    approach=second_approach,
                    option_id=902,
                )
            )
            if on_log is not None:
                on_log(
                    f"options · added scaffold review/{second_approach} "
                    f"({len(covered_list)} cover keys)"
                )
        elif covered_list and genre == "briefing":
            raw_list.append(
                scaffold_briefing_option(
                    prompt=prompt,
                    covered_keys=covered_list,
                    retrieve_fn=retrieve_fn,
                    option_id=901,
                )
            )
            alt_brief = scaffold_briefing_option(
                prompt=prompt,
                covered_keys=covered_list,
                retrieve_fn=retrieve_fn,
                option_id=902,
            )
            alt_brief["approach"] = "argument"
            alt_brief["title"] = alt_brief["title"].replace(
                "Briefing:", "Comparative Synthesis:", 1
            )
            raw_list.append(alt_brief)
            if on_log is not None:
                on_log(
                    "options · added scaffold briefing/argument "
                    f"({len(covered_list)} cover keys)"
                )
    survivors: list[dict[str, Any]] = []
    dropped: list[str] = []
    drop_records: list[dict[str, Any]] = []
    dest = factory_dir(cfg, factory_id) / "options"
    dest.mkdir(parents=True, exist_ok=True)
    for i, raw in enumerate(raw_list, start=1):
        if not isinstance(raw, dict):
            dropped.append(f"{i}:not_object")
            continue
        unread = set(corpus.get("held_no_file") or []) | set(
            corpus.get("public_metadata_keys") or []
        )
        held_pdfs = {
            str(k).strip() for k in (corpus.get("held_pdfs") or []) if str(k).strip()
        }
        reason = validate_option(
            raw,
            retrieved_keys=retrieved_keys,
            methods_passages=methods_passages,
            locator_index=locator_index,
            held_pdfs=held_pdfs or None,
            unread=unread,
            prompt=prompt,
            covered_keys=covered_set if covered_set else None,
        )
        if reason:
            dropped.append(f"{i}:{reason}")
            drop_records.append(
                {
                    "index": i,
                    "reason": reason,
                    "title": str(raw.get("title") or "")[:120],
                    "approach": str(raw.get("approach") or ""),
                }
            )
            continue
        option = _normalize(raw, i, unread=unread, prompt=prompt)
        option_id = option["option_id"]
        atomic_write_json(dest / f"{option_id}.json", option)
        atomic_write_text(dest / f"{option_id}.md", render_option_md(option))
        survivors.append(option)
        if len(survivors) >= n:
            break
    _renumber_survivors(survivors, dest)
    if drop_records:
        dropped_path = dest / "dropped.jsonl"
        lines = [json.dumps(row, ensure_ascii=False) for row in drop_records]
        atomic_write_text(dropped_path, "\n".join(lines) + "\n")
    if on_log is not None:
        on_log(
            f"options · validation done — {len(survivors)} survivors, "
            f"{len(dropped)} dropped"
        )
    return OptionResult(
        survivors=survivors,
        dropped=dropped,
        needs_human=True,
    )


def render_option_md(option: dict[str, Any]) -> str:
    lines = [
        f"# {option.get('title')}",
        "",
        f"Approach: {option.get('approach')}",
        "",
        str(option.get("question") or ""),
        "",
        "## Sections",
        "",
    ]
    for section in option.get("sections") or []:
        lines.append(f"### {section.get('heading')}")
        lines.append(str(section.get("job") or ""))
        keys = ", ".join(section.get("item_keys") or [])
        lines.append(f"Keys: {keys}")
        lines.append("")
    will_not = option.get("will_not_claim") or []
    if will_not:
        lines.append("## Will not claim")
        lines.extend(f"- {row}" for row in will_not)
        lines.append("")
    return "\n".join(lines)


def write_selection(
    cfg: Config,
    *,
    factory_id: str,
    option: dict[str, Any],
    fingerprint: str,
    public_metadata_dois: list[str] | None = None,
    public_metadata_keys: list[str] | None = None,
) -> Path:
    dest = factory_dir(cfg, factory_id)
    payload: dict[str, Any] = {
        "schema": SELECTION_SCHEMA,
        "created_at": utc_now(),
        "option_id": option["option_id"],
        "file_hash": _file_hash(dest / "options" / f"{option['option_id']}.json"),
        "allowed_keys": list(option.get("allowed_keys") or []),
        "public_metadata_dois": list(public_metadata_dois or []),
        "authorizes_prose": True,
        "fingerprint": fingerprint,
        "question": option.get("question"),
        "approach": option.get("approach"),
        "outline_revised": False,
    }
    if public_metadata_keys:
        payload["public_metadata_keys"] = list(dict.fromkeys(public_metadata_keys))
    path = dest / "selection.json"
    atomic_write_json(path, payload)
    return path


def load_option(cfg: Config, factory_id: str, option_id: int) -> dict[str, Any]:
    path = factory_dir(cfg, factory_id) / "options" / f"{option_id}.json"
    if not path.is_file():
        raise FactoryOptionsError(f"no option {option_id}")
    return json.loads(path.read_text(encoding="utf-8"))


def _file_hash(path: Path) -> str:
    import hashlib

    if not path.is_file():
        return ""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]
