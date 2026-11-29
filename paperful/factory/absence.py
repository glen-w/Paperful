"""Absence-claim and absence-question guards for factory write/review."""

from __future__ import annotations

from typing import Any

from .schemas import ABSENCE_FORBIDDEN

ABSENCE_QUESTION_PROBES = (
    "has anyone",
    "has anybody",
    "does the literature",
    "does the corpus",
    "the corpus does not",
    "the literature does not",
    "no studies",
    "no research",
    "nobody has",
    "whether anyone",
    "is there any literature",
    "are there no",
)


def has_absence_claim(text: str) -> bool:
    """True when prose asserts empty precedent as a finding."""
    low = (text or "").lower()
    return any(phrase in low for phrase in ABSENCE_FORBIDDEN)


def is_absence_question(text: str) -> bool:
    """True when a probe asks whether the literature or corpus lacks work."""
    low = (text or "").lower()
    if has_absence_claim(low):
        return True
    return any(phrase in low for phrase in ABSENCE_QUESTION_PROBES)


def drop_absence_findings(findings: list[Any]) -> list[Any]:
    """Drop pack findings whose quote/detail is an absence claim or question."""
    out: list[Any] = []
    for row in findings or []:
        if not isinstance(row, dict):
            out.append(row)
            continue
        blob = " ".join(
            str(row.get(key) or "") for key in ("detail", "quote", "code")
        )
        if has_absence_claim(blob) or is_absence_question(blob):
            continue
        out.append(row)
    return out
