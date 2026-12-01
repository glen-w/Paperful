"""Operator-prompt genre for factory options, queries, and write."""

from __future__ import annotations

import re
from typing import Any

_NARRATIVE_REVIEW = re.compile(
    r"(?i)\b(?:narrative|literature|critical|scoping|systematic|integrative|analytical)\s+review\b|"
    r"\borganis(e|z)e\b.{0,40}\bpaper\b"
)
_BRIEFING = re.compile(
    r"(?i)\bbriefings?\b|\bsynthes[ei]s\b|"
    r"\b(proven\s+)?techniques?\b|\bapproaches?\s+for\b"
)
_STOP = frozenset(
    {
        "a",
        "an",
        "the",
        "on",
        "of",
        "for",
        "about",
        "regarding",
        "and",
        "or",
        "to",
        "in",
        "with",
        "concise",
        "short",
        "brief",
        "briefing",
        "briefings",
        "literature",
        "narrative",
        "systematic",
        "scoping",
        "working",
        "paper",
        "review",
        "proven",
    }
)
_TOKEN = re.compile(r"[A-Za-z0-9]+(?:[-/][A-Za-z0-9]+)*")


def narrative_review_prompt(prompt: str) -> bool:
    return bool(_NARRATIVE_REVIEW.search(prompt or ""))


def briefing_prompt(prompt: str) -> bool:
    if narrative_review_prompt(prompt):
        return False
    return bool(_BRIEFING.search(prompt or ""))


_INVENTORY = re.compile(
    r"(?i)\binventor(?:y|ies)\b|\bpolicy proposals?\b|\bsystematic mapping\b|"
    r"\bthematic (?:clusters?|synthesis)\b|\bpolicy agenda\b"
)


def prompt_genre(prompt: str) -> str:
    if narrative_review_prompt(prompt):
        return "review"
    if briefing_prompt(prompt):
        return "briefing"
    return "other"


def prompt_wants_inventory(prompt: str) -> bool:
    return bool(_INVENTORY.search(prompt or ""))


_LEAD_REQUEST_PREFIX_RE = re.compile(
    r"(?i)^(?:please\s+)?(?:write|draft|produce|prepare|create|compile|provide|give(?:\s+me)?)\s+"
)
_LEAD_GENRE_PREFIX_RE = re.compile(
    r"(?i)^(?:a|an|the)?\s*(?:comprehensive|concise|short|brief|critical|open[- ]ended|"
    r"systematic|scoping|narrative|analytical|in[- ]depth)?\s*(?:literature\s+)?"
    r"(?:review|briefing|synthesis|working\s+paper|paper|overview|summary|survey|essay|analysis)\s+"
    r"(?:of\s+(?:the\s+literature\s+on\s+)?|"
    r"on\s+(?:proven\s+(?:techniques?(?:/approaches?)?|approaches?)\s+for\s+)?|"
    r"about\s+|covering\s+|examining\s+|for\s+)?"
)


def prompt_topic_core(text: str, *, max_tokens: int = 8) -> str:
    blob = " ".join((text or "").split()).strip()
    if not blob:
        return ""
    quoted = re.search(r'"([^"]{2,80})"', blob)
    if quoted:
        return quoted.group(1).strip()
    lead_sentence = re.split(r"[.!?;]", blob, maxsplit=1)[0].strip()
    if ":" in lead_sentence:
        before_colon = lead_sentence.split(":", 1)[0].strip()
        if len(before_colon.split()) >= 2:
            lead_sentence = before_colon
    lead_clause = lead_sentence.split(",", 1)[0].strip() or lead_sentence
    stripped = _LEAD_REQUEST_PREFIX_RE.sub("", lead_clause).strip()
    stripped = _LEAD_GENRE_PREFIX_RE.sub("", stripped).strip()
    stripped = re.sub(r"(?i)^(?:the|a|an)\s+", "", stripped).strip()
    candidate = stripped or lead_clause
    tokens = candidate.split()
    kept = [tok for tok in tokens if tok.strip(".,;:").casefold() not in _STOP]
    if not kept:
        kept = [
            tok for tok in blob.split() if tok.strip(".,;:").casefold() not in _STOP
        ] or blob.split()
    if len(kept) > max_tokens:
        kept = kept[:max_tokens]
    return " ".join(kept).rstrip(".,;:")


_TASK_WORDS = frozenset(
    {
        "write",
        "draft",
        "produce",
        "prepare",
        "create",
        "organise",
        "organize",
        "organized",
        "organised",
        "around",
        "section",
        "sections",
        "dedicated",
        "including",
        "covering",
        "managing",
        "using",
        "approach",
        "approaches",
        "technique",
        "techniques",
        "method",
        "methods",
        "overview",
        "summary",
        "synthesis",
        "analysis",
        "study",
        "studies",
        "research",
        "recent",
        "current",
        "key",
        "main",
        "effective",
        "emphasis",
        "element",
        "elements",
        "facet",
        "facets",
        "two",
        "three",
        "four",
        "five",
        "six",
    }
)


def prompt_fit_tokens(text: str) -> set[str]:
    return {
        tok.casefold()
        for tok in _TOKEN.findall(text or "")
        if tok.casefold() not in _STOP and len(tok) > 1
    }


def prompt_subject_tokens(text: str) -> set[str]:
    """Substantive domain/topic tokens from a prompt, excluding generic task verbs."""
    base = prompt_fit_tokens(text)
    subj = {tok for tok in base if tok not in _TASK_WORDS}
    return subj or base


def headings_are_review_skeleton(headings: str) -> bool:
    low = (headings or "").lower()
    return "abstract" in low and "method" in low


def option_prompt_fit(option: dict[str, Any], prompt: str) -> float:
    """Higher is a better --gates none auto-pick for this operator prompt."""
    genre = prompt_genre(prompt)
    want = prompt_fit_tokens(prompt)
    subj = prompt_subject_tokens(prompt)
    title = str(option.get("title") or "")
    sections = option.get("sections") or []
    heads = " ".join(
        str(s.get("heading") or "") for s in sections if isinstance(s, dict)
    )
    jobs = " ".join(str(s.get("job") or "") for s in sections if isinstance(s, dict))
    have = prompt_fit_tokens(f"{title} {heads} {jobs} {option.get('question') or ''}")
    overlap = len(want & have) / max(1, len(want))
    subj_overlap = len(subj & have) / max(1, len(subj)) if subj else overlap
    score = 0.55 * overlap + 0.45 * subj_overlap
    option_id = int(option.get("option_id") or 0)
    approach = str(option.get("approach") or "").strip().lower()
    if approach and approach == genre:
        score += 0.25
    if genre == "briefing" and (option.get("scaffold") or option_id in {901, 902}):
        score -= 0.15
    if genre == "briefing" and headings_are_review_skeleton(heads):
        score -= 0.5
    if genre == "briefing" and "literature review (scaffolded)" in title.casefold():
        score -= 0.4
    keys = option.get("allowed_keys")
    n_keys = len(keys) if isinstance(keys, list) else 0
    if n_keys == 0:
        for section in sections:
            if isinstance(section, dict):
                n_keys += len(section.get("item_keys") or [])
    score += 0.002 * min(n_keys, 40)
    from contextlib import suppress

    with suppress(Exception):
        from .options import _facet_tokens, extract_prompt_facets

        facets = extract_prompt_facets(prompt)
        if len(facets) >= 2:
            sec_blob = f"{heads} {jobs}".casefold()
            covered_f = sum(
                1 for f in facets if any(tok in sec_blob for tok in _facet_tokens(f))
            )
            score += 0.20 * (covered_f / len(facets))
    return score


def auto_pick_option(survivors: list[dict[str, Any]], prompt: str) -> dict[str, Any]:
    if not survivors:
        raise ValueError("no surviving options")
    pool = list(survivors)
    if prompt_genre(prompt) == "review":
        preferred = [
            opt
            for opt in pool
            if str(opt.get("approach") or "").strip().lower() in {"review", "policy"}
        ]
        if not preferred:
            raise ValueError("no review option")
        pool = preferred
    return max(pool, key=lambda opt: option_prompt_fit(opt, prompt))
