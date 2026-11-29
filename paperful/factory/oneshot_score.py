"""Deterministic prompt-fit rubric for factory one-shot drafts."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .genre import headings_are_review_skeleton, prompt_genre, prompt_fit_tokens

INTERVENTIONS = (
    "lithium",
    "lamotrigine",
    "quetiapine",
    "olanzapine",
    "lurasidone",
    "valproate",
    "carbamazepine",
    "ipsrt",
    "fft",
    "cbt",
    "psychoeducation",
    "ips ",
    "sleep",
    "light therapy",
    "family-focused",
    "interpersonal",
    "cognitive behavioral",
    "psychoeducat",
)

_GENERIC = (
    "scoping review involved querying",
    "pubmed/medline",
    "yielded a total of",
    "cult med psychiatry",
    "initial search identified",
    "network meta-analysis began with an initial search",
)

_HEADING = re.compile(r"^##\s+(.+)$", re.M)


def score_draft(
    text: str,
    *,
    prompt: str,
    title: str = "",
    passage_hay: str = "",
) -> dict[str, Any]:
    """Return a rubric dict. ``ok`` is the gate used by the bench script."""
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
    have = prompt_fit_tokens(body)
    noun_hits = sorted(nouns & have)
    interventions = [term for term in INTERVENTIONS if term in low]
    generic = [g for g in _GENERIC if g in low]
    bipolar = "bipolar" in low
    technique = bool(
        re.search(r"technique|approach|psychotherap|pharmac|psychoeducat", low)
    )
    passage_low = (passage_hay or "").casefold()
    grounded_interventions = [
        term for term in interventions if not passage_hay or term in passage_low
    ]

    problems: list[str] = []
    if genre == "briefing" and skeleton:
        problems.append("journal_skeleton_on_briefing")
    if genre == "briefing" and not technique:
        problems.append("no_technique_language")
    if "bipolar" in nouns and not bipolar:
        problems.append("missing_bipolar")
    if generic:
        problems.append("generic_search_trivia")

    score = 0.0
    score += 0.25 if bipolar else 0.0
    score += 0.25 if technique else 0.0
    score += min(0.25, 0.05 * len(grounded_interventions))
    score += min(0.15, 0.03 * len(noun_hits))
    if genre == "briefing" and not skeleton:
        score += 0.2
    score -= 0.15 * len(generic)
    if "journal_skeleton_on_briefing" in problems:
        score -= 0.4
    score = round(max(0.0, min(1.0, score)), 3)

    return {
        "schema": "paperful.factory.oneshot_score.v1",
        "genre": genre,
        "ok": not problems,
        "score": score,
        "title": title or _h1(body),
        "headings": headings,
        "noun_hits": noun_hits,
        "interventions": interventions,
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
