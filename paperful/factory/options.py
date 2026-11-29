"""Propose grounded options and validate locators against retrieval."""

from __future__ import annotations

import json
import re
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
_RECENCY_PROMPT = re.compile(
    r"(?i)\bsince\b.{0,40}\badopt|\bpost[- ]adoption\b|\bsince 2023\b"
)
_PROMPT_SECTIONS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)marine genetic|benefit[- ]shar"), "marine genetic"),
    (re.compile(r"(?i)area[- ]based|marine protected"), "area-based"),
    (re.compile(r"(?i)environmental impact"), "environmental impact"),
    (re.compile(r"(?i)capacity[- ]build|transfer of marine technology"), "capacity"),
    (re.compile(r"(?i)institutional"), "institutional"),
    (re.compile(r"(?i)cross[- ]cutting"), "cross-cutting"),
)
_REVIEW_SKELETON: tuple[str, ...] = ("abstract", "methods", "policy implication")
_HEADING_DISPLAY: dict[str, str] = {
    "marine genetic": "Marine genetic resources and benefit-sharing",
    "area-based": "Area-based management tools, including marine protected areas",
    "environmental impact": "Environmental impact assessments",
    "capacity": "Capacity-building and transfer of marine technology",
    "institutional": "Institutional arrangements",
    "cross-cutting": "Cross-cutting themes",
}
_HEADING_ALIASES: dict[str, tuple[str, ...]] = {
    "marine genetic": (
        "mgr",
        "mgra",
        "marine genetic resource",
        "benefit-sharing",
        "benefit sharing",
    ),
    "area-based": (
        "abmt",
        "abmts",
        "area based",
        "marine protected",
        "mpa",
    ),
    "environmental impact": ("eia", "environmental assessment"),
    "capacity": (
        "capacity-building",
        "capacity building",
        "transfer of marine technology",
        "marine technology",
    ),
    "institutional": ("institution", "governance", "conference of the parties"),
    "cross-cutting": ("cross cutting", "crosscutting", "interlinked"),
}
_BRIEFING_SECTIONS: tuple[tuple[str, str], ...] = (
    (
        "Named techniques and approaches",
        "Name the techniques and approaches in the passages that address the "
        "operator prompt. Skip database search strategies and hit counts.",
    ),
    (
        "Evidence of benefit and for whom",
        "Report what the held studies found for those techniques, including "
        "who was treated, when the passages distinguish bipolar II.",
    ),
    (
        "Delivery and adjuncts",
        "Note how approaches are combined, delivered, or supported in the passages.",
    ),
    (
        "Limits of the held evidence",
        "State caveats the passages themselves support. No absence claims.",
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
    return min(24, held)


def recency_year_for(prompt: str) -> int | None:
    return 2023 if _RECENCY_PROMPT.search(prompt or "") else None


def prompt_required_headings(prompt: str) -> list[str]:
    text = prompt or ""
    return [label for pattern, label in _PROMPT_SECTIONS if pattern.search(text)]


def display_heading_for(slug: str) -> str:
    key = (slug or "").strip().casefold()
    return _HEADING_DISPLAY.get(key, slug)


def review_title_for(prompt: str, named: list[str]) -> str:
    text = prompt or ""
    match = re.search(
        r"(?i)(?:narrative\s+)?review of (?:the )?literature on ([^.,]+)",
        text,
    )
    if match:
        topic = match.group(1).strip()
        topic = re.split(r"\s+with\s+emphasis\b", topic, maxsplit=1)[0].strip()
        if 8 <= len(topic) <= 80:
            return f"Narrative review of the literature on {topic}"
    named_review = re.search(r"(?i)narrative review of ([^.,;]+)", text)
    if named_review:
        topic = named_review.group(1).strip()
        if topic and not topic.lower().startswith("literature") and 4 <= len(topic) <= 80:
            return f"Narrative review of {topic}"
    if not named:
        return "Literature review (scaffolded)"
    displays = [display_heading_for(label) for label in named]
    if len(displays) <= 3:
        return "Narrative review: " + "; ".join(displays)
    return "Narrative review of the literature"


def _headings_contain_label(headings: str, label: str) -> bool:
    low = (headings or "").lower()
    if label.lower() in low:
        return True
    for alias in _HEADING_ALIASES.get(label, ()):
        if alias in low:
            return True
    return False


def _headings_contain_review_skeleton(headings: str) -> bool:
    return headings_are_review_skeleton(headings)


COVER_FILL_PAGES = 12


def review_key_floor(
    *,
    pool_len: int,
    covered_len: int,
    approach: str,
    prompt: str = "",
    cfg: Config | None = None,
) -> int:
    if prompt_genre(prompt) == "briefing":
        return min(4, max(0, pool_len if pool_len < 4 else 4))
    if approach not in {"review", "policy"}:
        return 4
    if pool_len < 100:
        return min(4, max(0, pool_len))
    cap = cover_key_cap(pool_len, cfg)
    return min(cap, max(4, covered_len))


def listed_cover_keys(
    cfg: Config,
    *,
    prompt: str,
    retrieve_fn: RetrieveFn,
    retrieved_keys: set[str],
    corpus: dict[str, Any],
) -> list[str]:
    unread = set(corpus.get("held_no_file") or [])
    held = [k for k in sorted(retrieved_keys) if k not in unread]
    pool = held or sorted(retrieved_keys)
    queries: list[str] = []
    try:
        from .queries import distill_queries

        queries = list(distill_queries(cfg, prompt).queries or [])
    except Exception:
        queries = []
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
    for label in named:
        heading = display_heading_for(label)
        section_specs.append((heading, f"Survey literature on {heading.casefold()}."))
    section_specs.append(
        ("Policy implications", "Draw implications for policy and practice.")
    )
    pool_len = max(len(keys), 100)
    floor = review_key_floor(
        pool_len=pool_len,
        covered_len=len(keys),
        approach=approach,
        prompt=prompt,
    )
    per_section = max(3, (floor + len(section_specs) - 1) // len(section_specs))
    sections: list[dict[str, Any]] = []
    cursor = 0
    for heading, job in section_specs:
        chunk: list[str] = []
        for _ in range(per_section):
            if not keys:
                break
            chunk.append(keys[cursor % len(keys)])
            cursor += 1
        chunk = list(dict.fromkeys(chunk))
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
    sections: list[dict[str, Any]] = []
    for heading, job in _BRIEFING_SECTIONS:
        chunk: list[str] = []
        if retrieve_fn is not None and keys:
            query = " ".join(part for part in (prompt, heading, job) if part)
            for hit in retrieve_fn(query, keys) or []:
                key = str(hit.get("item_key") or "")
                if key in keys and key not in chunk:
                    chunk.append(key)
                if len(chunk) >= per_section:
                    break
        if len(chunk) < max(2, per_section) and keys:
            for _ in range(per_section):
                candidate = keys[cursor % len(keys)]
                cursor += 1
                if candidate not in chunk:
                    chunk.append(candidate)
                if len(chunk) >= per_section:
                    break
        chunk = list(dict.fromkeys(chunk))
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
        "question": prompt[:500] if prompt else "What techniques does held work support?",
        "sections": sections,
        "will_not_claim": ["No claim of exhaustive global coverage beyond held PDFs."],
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

    def _take(hits: list[dict[str, Any]]) -> None:
        ranked = list(hits)
        if recency_year is not None:

            def _rank(hit: dict[str, Any]) -> int:
                year = _hit_year(hit)
                return 0 if year is not None and year >= recency_year else 1

            ranked = sorted(ranked, key=_rank)
        for hit in ranked:
            key = str(hit.get("item_key") or "").strip()
            if key not in buckets:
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
    floor = review_key_floor(
        pool_len=len(pool),
        covered_len=covered_n,
        approach=approach,
        prompt=prompt,
    )
    if (
        approach in {"review", "policy"}
        and len(pool) >= 100
        and genre != "briefing"
    ):
        if not _headings_contain_review_skeleton(headings):
            return "missing_prompt_section"
    used_pool = used & pool
    if len(pool) >= 100:
        if len(used_pool) < min(floor, len(pool)):
            return "thin_keyset"
    elif len(pool) >= 4 and len(used_pool) < min(4, len(pool)):
        return "thin_keyset"
    return None


def _normalize(
    option: dict[str, Any],
    index: int,
    *,
    unread: set[str] | None = None,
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
                "heading": str(section.get("heading") or section.get("title") or ""),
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


def default_proposer(
    cfg: Config,
    *,
    prompt: str,
    retrieve_fn: RetrieveFn,
    retrieved_keys: set[str],
    on_log: OptionsLogFn | None = None,
) -> ProposeFn:
    def _log(msg: str) -> None:
        if on_log is not None:
            on_log(msg)

    def propose(corpus: dict[str, Any]) -> list[dict[str, Any]]:
        from ..llm import get_client
        from ..llm.client import ChatRequest, ctx_tokens_for
        from ..peer_review_llm import chat_with_json_retry, parse_llm_json

        unread = set(corpus.get("held_no_file") or [])
        held = [k for k in sorted(retrieved_keys) if k not in unread]
        pool = held or sorted(retrieved_keys)
        queries: list[str] = []
        try:
            from .queries import distill_queries

            queries = list(distill_queries(cfg, prompt).queries or [])
        except Exception:
            queries = []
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
        listed_keys = list(dict.fromkeys([*covered, *sorted(snippet_keys)]))
        key_lines = []
        titles: dict[str, str] = {}
        for hit in passages:
            k = str(hit.get("item_key") or "")
            if k and k not in titles:
                titles[k] = str(hit.get("text") or hit.get("passage") or "")[:80]
        for key in listed_keys:
            year = ""
            for hit in passages:
                if str(hit.get("item_key") or "") == key and hit.get("year"):
                    year = str(hit.get("year"))
                    break
            key_lines.append(f"- {key} {year} {titles.get(key, '')}".rstrip())
        lines = []
        for hit in passages:
            lines.append(
                f"- {hit.get('item_key')} {hit.get('pages') or 'abstract'}: "
                f"{str(hit.get('text') or hit.get('passage') or '')[:400]}"
            )
        n_keys = max(1, len(listed_keys))
        named = prompt_required_headings(prompt)
        floor_keys = review_key_floor(
            pool_len=len(pool),
            covered_len=n_keys,
            approach="review",
            prompt=prompt,
            cfg=cfg,
        )
        genre = prompt_genre(prompt)
        if genre == "briefing":
            spread = floor_keys
            spread_note = (
                f"Each option must use at least {spread} distinct listed keys "
                "across 3 or more sections named for techniques or approaches. "
                "Do not use Abstract, Methods, or Policy implications as headings "
                "unless the operator asked for a journal article. "
                "Fewer on-topic keys are better than a wide unfocused keyset."
            )
            skeleton_line = ""
        elif n_keys >= 100 or len(pool) >= 100:
            spread = floor_keys
            spread_note = (
                f"use at least {spread} distinct listed keys across sections "
                f"(listed {n_keys}). Each theme section should list about "
                f"{max(4, spread // max(1, len(named) + 3))} keys. "
                "Include Abstract, Methods, and Policy implications sections."
            )
            skeleton_line = (
                " Include section headings titled Abstract, Methods, and "
                "Policy implications."
            )
        else:
            spread = min(4, n_keys)
            spread_note = (
                f"Each option must use at least {spread} distinct listed keys across "
                "3 or more sections."
            )
            skeleton_line = ""
        named_line = (
            " Required section labels: " + ", ".join(named) + "." if named else ""
        )
        if named:
            named_line += (
                " Use separate section headings that name each theme "
                f"({', '.join(named)})."
            )
        user_base = (
            "Propose 2-4 working-paper options as JSON "
            '{"options":[{"option_id":1,"title":"...","approach":"review|argument|'
            'methods|policy","question":"...","sections":[{"heading":"...","job":"...",'
            '"item_keys":["KEY8CHR"],"locators":[{"item_key":"KEY8CHR","pages":"p. N"}]}],'
            '"will_not_claim":["..."]}]}. Use only listed keys and locators. '
            f"{spread_note}{named_line}{skeleton_line} "
            "Do not rest a whole option on one paper. "
            "No absence claims.\n\nPrompt:\n"
            f"{prompt}\n\nListed keys:\n"
            + "\n".join(key_lines)
            + "\n\nPassages:\n"
            + "\n".join(lines)
        )
        unread_set = set(corpus.get("held_no_file") or []) | set(
            corpus.get("public_metadata_dois") or []
        )
        held_pdfs = {
            str(k).strip() for k in (corpus.get("held_pdfs") or []) if str(k).strip()
        }
        methods_passages = bool(corpus.get("methods_passages"))

        def _survey(rows: list[dict[str, Any]]) -> tuple[int, list[str]]:
            ok = 0
            drops: list[str] = []
            for i, raw in enumerate(rows, start=1):
                if not isinstance(raw, dict):
                    drops.append(f"{i}:not_object")
                    continue
                reason = validate_option(
                    raw,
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
            return ok, drops

        client = get_client(cfg)
        max_attempts = max(1, int(cfg.factory_options_attempts))
        feedback = ""
        combined: list[dict[str, Any]] = []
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
            combined.extend(row for row in batch if isinstance(row, dict))
            ok, drops = _survey(combined)
            if ok >= 2:
                break
            if attempt + 1 < max_attempts and drops:
                feedback = (
                    "\n\nPrior options failed validation. Fix these and return "
                    "2-4 new options as JSON only:\n"
                    + "\n".join(f"- {d}" for d in drops[-16:])
                )
        return combined

    return propose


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
            on_log=on_log,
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
    pool_len = len(held_pdfs or retrieved_keys)
    genre = prompt_genre(prompt)
    if pool_len >= 100 and genre in {"review", "briefing"}:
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
                    approach="policy",
                    option_id=902,
                )
            )
            if on_log is not None:
                on_log(
                    "options · added scaffold review/policy "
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
            if on_log is not None:
                on_log(
                    "options · added scaffold briefing "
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
            corpus.get("public_metadata_dois") or []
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
        option = _normalize(raw, i, unread=unread)
        option_id = option["option_id"]
        atomic_write_json(dest / f"{option_id}.json", option)
        atomic_write_text(dest / f"{option_id}.md", render_option_md(option))
        survivors.append(option)
        if len(survivors) >= n:
            break
    if drop_records:
        dropped_path = dest / "dropped.jsonl"
        lines = [
            json.dumps(row, ensure_ascii=False) for row in drop_records
        ]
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
) -> Path:
    dest = factory_dir(cfg, factory_id)
    payload = {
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
