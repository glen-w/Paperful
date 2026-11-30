"""Domain-agnostic prompt-fit rubric for factory one-shot drafts."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .genre import (
    headings_are_review_skeleton,
    prompt_fit_tokens,
    prompt_genre,
    prompt_subject_tokens,
)
from .write import MARKER_RE

_GENERIC = (
    "scoping review involved querying",
    "pubmed/medline",
    "yielded a total of",
    "initial search identified",
    "network meta-analysis began with an initial search",
    "databases were searched from inception",
)

_HEADING = re.compile(r"^##\s+(.+)$", re.M)
_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9'-]{3,}")


def score_draft(
    text: str,
    *,
    prompt: str,
    title: str = "",
    passage_hay: str = "",
) -> dict[str, Any]:
    """Return a domain-agnostic rubric dict. ``ok`` is the gate used by bench scripts."""
    body = text or ""
    genre = prompt_genre(prompt)
    headings = [h.strip() for h in _HEADING.findall(body)]
    heads_blob = " ".join(headings)
    low = body.casefold()
    title_l = (title or _h1(body)).casefold()

    skeleton = headings_are_review_skeleton(heads_blob) or (
        "literature review (scaffolded)" in title_l
    )
    nouns = prompt_fit_tokens(prompt)
    subject_tokens = prompt_subject_tokens(prompt)
    have = prompt_fit_tokens(body)
    noun_hits = sorted(nouns & have)
    subject_hits = sorted(subject_tokens & have)
    generic = [g for g in _GENERIC if g in low]
    cite_count = len(MARKER_RE.findall(body))

    body_words = {
        w.casefold()
        for w in _WORD_RE.findall(MARKER_RE.sub("", body))
        if w.casefold() not in nouns
    }
    if passage_hay:
        hay_words = {w.casefold() for w in _WORD_RE.findall(passage_hay)}
        grounded_terms = sorted(body_words & hay_words)[:25]
    else:
        grounded_terms = sorted(body_words)[:25]

    problems: list[str] = []
    if genre == "briefing" and skeleton:
        problems.append("journal_skeleton_on_briefing")
    if subject_tokens and not subject_hits:
        problems.append("missing_prompt_topic")
    if cite_count == 0 and len(body_words) < 6:
        problems.append("ungrounded_or_empty")
    if generic:
        problems.append("generic_search_trivia")

    topic_recall = (
        len(subject_hits) / max(1, min(len(subject_tokens), 6))
        if subject_tokens
        else 1.0
    )
    score = 0.0
    score += 0.35 * min(1.0, topic_recall)
    score += 0.25 if cite_count >= 1 else 0.0
    score += min(0.20, 0.02 * len(grounded_terms))
    if genre == "briefing" and not skeleton and headings:
        score += 0.20
    elif genre != "briefing" and headings:
        score += 0.20
    score -= 0.15 * len(generic)
    if "journal_skeleton_on_briefing" in problems:
        score -= 0.40
    score = round(max(0.0, min(1.0, score)), 3)

    return {
        "schema": "paperful.factory.oneshot_score.v1",
        "genre": genre,
        "ok": not problems,
        "score": score,
        "title": title or _h1(body),
        "headings": headings,
        "noun_hits": noun_hits,
        "subject_hits": subject_hits,
        "grounded_terms": grounded_terms,
        "cite_count": cite_count,
        "generic_hits": generic,
        "problems": problems,
    }


def score_draft_path(path: Path, *, prompt: str) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    payload = score_draft(text, prompt=prompt)
    payload["path"] = str(path)
    return payload


def _h1(text: str) -> str:
    for line in (text or "").splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return ""
