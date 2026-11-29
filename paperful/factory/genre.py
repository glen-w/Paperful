"""Operator-prompt genre for factory options, queries, and write."""

from __future__ import annotations

import re
from typing import Any

_NARRATIVE_REVIEW = re.compile(
    r"(?i)\bnarrative\s+review\b|\borganis(e|z)e\b.{0,40}\bpaper\b|"
    r"\bliterature\s+review\b"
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


def prompt_genre(prompt: str) -> str:
    if narrative_review_prompt(prompt):
        return "review"
    if briefing_prompt(prompt):
        return "briefing"
    return "other"


def prompt_topic_core(text: str, *, max_tokens: int = 8) -> str:
    blob = text or ""
    quoted = re.search(r'"([^"]{2,80})"', blob)
    if quoted:
        return quoted.group(1).strip()
    tokens = blob.replace("\n", " ").split()
    kept = [tok for tok in tokens if tok.strip(".,;:").casefold() not in _STOP]
    if not kept:
        kept = tokens
    if len(kept) > max_tokens:
        kept = kept[-max_tokens:]
    return " ".join(kept).rstrip(".,;:")


def prompt_fit_tokens(text: str) -> set[str]:
    return {
        tok.casefold()
        for tok in _TOKEN.findall(text or "")
        if tok.casefold() not in _STOP and len(tok) > 1
    }


def headings_are_review_skeleton(headings: str) -> bool:
    low = (headings or "").lower()
    return "abstract" in low and "method" in low and "policy implication" in low


def option_prompt_fit(option: dict[str, Any], prompt: str) -> float:
    """Higher is a better --gates none auto-pick for this operator prompt."""
    genre = prompt_genre(prompt)
    want = prompt_fit_tokens(prompt)
    title = str(option.get("title") or "")
    sections = option.get("sections") or []
    heads = " ".join(
        str(s.get("heading") or "") for s in sections if isinstance(s, dict)
    )
    jobs = " ".join(str(s.get("job") or "") for s in sections if isinstance(s, dict))
    have = prompt_fit_tokens(f"{title} {heads} {jobs} {option.get('question') or ''}")
    overlap = len(want & have) / max(1, len(want))
    score = overlap
    option_id = int(option.get("option_id") or 0)
    if genre == "briefing" and option_id in {901, 902}:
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
    score += 0.001 * min(n_keys, 20)
    return score


def auto_pick_option(survivors: list[dict[str, Any]], prompt: str) -> dict[str, Any]:
    if not survivors:
        raise ValueError("no surviving options")
    return max(survivors, key=lambda opt: option_prompt_fit(opt, prompt))
