"""Claim-discipline suggested lane. No scores. No invented priors.

Takes the paper's own design as given and asks whether each sentence is
licensed by it. Inspired by AI-research-feedback ``review-paper-checks``
Agent C; Paperful does not vendor that skill pack.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from hashlib import sha256
from typing import Any

from .config import Config
from .peer_review import Finding, make_finding
from .peer_review_extract import ExtractedDoc
from .peer_review_llm import findings_from_comments, grounded, parse_llm_json
from .grounding import budget_slice
from .zot import Item

_SYSTEM = """You enforce claim discipline on a manuscript.
Take the paper's design as given. Do not re-litigate identification.
Use ONLY the title, excerpt, and checked findings.
Return JSON only:
{
  "summary": "one paragraph of what the design actually identifies",
  "comments": [
    {"code": "discipline_causal|discipline_mechanism|discipline_scope|discipline_priority|discipline_hedge", "quote": "exact span from the excerpt", "detail": "why the sentence is not licensed, and a weaker wording the evidence supports"}
  ],
  "questions": [
    "contribution question the authors should answer from the excerpt (no score)"
  ]
}
Cover, as far as the excerpt allows:
- discipline_causal: causal language ("causes", "leads to", "the effect of") where the design only shows association
- discipline_mechanism: a why-it-holds story stated as fact rather than a hypothesis
- discipline_scope: generalization past the sample without a caveat
- discipline_priority: "we are the first" / "no prior study" — flag for the authors to verify; never invent a citation
- discipline_hedge: statistical significance treated as importance, or a strong result buried in hedges
Optional questions (at most 5) may ask what is new, for whom, by what mechanism, relative to which baseline, and what would change the conclusion. Those are questions, not grades.
Rules:
- Quotes MUST be substrings of the excerpt (same words; whitespace may collapse).
- At most 8 comments. Recurring problems once, with a count.
- No score, grade, or accept/reject. No journal persona.
- Do not claim plagiarism or misconduct.
- Do not search the web or assert that prior work exists unless it is named in the excerpt.
"""


def suggested_from_discipline(
    cfg: Config,
    doc: ExtractedDoc,
    findings: list[Finding],
    *,
    item: Item | None,
    client: Any,
    hay: str,
    on_status: Callable[[str], None] | None = None,
) -> tuple[list[Finding], dict[str, Any]]:
    """One JSON claim-discipline turn. Suggested lane only."""
    say = on_status or (lambda _msg: None)
    model = cfg.llm_model
    excerpt = budget_slice(doc.text, cfg.peer_review_max_context_chars)
    cap = max(1, int(getattr(cfg, "peer_review_discipline_max_comments", 12) or 12))
    timeout_s = float(cfg.llm_timeout_s or 120)
    meta: dict[str, Any] = {
        "id": "discipline",
        "model": model,
        "calls": 0,
    }
    if not excerpt.strip():
        meta["skipped"] = "empty_extract"
        meta["reviewers"] = [
            {"id": "discipline", "model": model, "skipped": "empty_extract"}
        ]
        return [], meta

    title = (item.title if item is not None else "") or ""
    checked = [
        {
            "code": f.code,
            "severity": f.severity,
            "loc": f.loc,
            "quote": f.quote,
            "detail": f.detail,
        }
        for f in findings
        if f.lane == "checked" and not f.dismissed
    ][:40]
    from .peer_review_llm import (
        chat_with_json_retry,
        peer_review_chat_request,
        utc_date_header,
    )

    user = (
        f"{utc_date_header()}Title: {title}\n\nExcerpt:\n{excerpt}\n\nChecked findings:\n"
        + json.dumps(checked, ensure_ascii=False)
    )
    prompt_sha = sha256((_SYSTEM + user[:2000]).encode("utf-8")).hexdigest()[:12]
    meta["prompt_sha"] = prompt_sha
    say("Discipline lane…")

    request = peer_review_chat_request(
        model=model,
        messages=(
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": user},
        ),
        timeout_seconds=timeout_s,
        temperature=0.2,
        json_mode=True,
    )
    t0 = time.perf_counter()
    try:
        raw = chat_with_json_retry(client, request, on_status=say, label="Discipline")
    except Exception as exc:
        meta["skipped"] = "llm_error"
        meta["error"] = str(exc)
        meta["reviewers"] = [
            {
                "id": "discipline",
                "model": model,
                "prompt_sha": prompt_sha,
                "skipped": "llm_error",
                "error": str(exc),
            }
        ]
        return [
            make_finding(
                code="llm_failed",
                severity="info",
                lane="suggested",
                detail=f"Discipline lane failed: {exc}",
                source="llm",
                extra={"reviewer": "discipline"},
            )
        ], meta
    meta["calls"] = 1
    data = parse_llm_json(raw) or {}
    extra = findings_from_comments(
        data.get("comments"),
        hay=hay,
        reviewer_id="discipline",
        source="llm",
        limit=cap,
    )
    summary = str(data.get("summary") or "").strip()
    narrative = ""
    if summary and grounded(summary, hay):
        narrative = summary[:4000]
        extra.insert(
            0,
            make_finding(
                code="llm_summary",
                severity="info",
                lane="suggested",
                detail=summary[:500],
                quote=summary[:200],
                source="llm",
                extra={"reviewer": "discipline"},
            ),
        )
        extra = extra[:cap]
    for q in data.get("questions") or []:
        text = str(q).strip()
        if not text:
            continue
        extra.append(
            make_finding(
                code="author_question",
                severity="info",
                lane="suggested",
                detail=text[:400],
                source="llm",
                extra={"reviewer": "discipline"},
            )
        )
        if sum(1 for f in extra if f.code == "author_question") >= 5:
            break
    dt = time.perf_counter() - t0
    bits = [f"{dt:.0f}s"]
    if extra:
        bits.append(f"{len(extra)} comment(s)")
    if narrative:
        bits.append("note")
    say(f"Discipline lane done ({', '.join(bits)})")
    reviewer_row: dict[str, Any] = {
        "id": "discipline",
        "model": model,
        "prompt_sha": prompt_sha,
    }
    if narrative:
        meta["narrative"] = narrative
        reviewer_row["narrative"] = narrative
    if not extra and not narrative:
        meta["skipped"] = "empty_reply"
        reviewer_row["skipped"] = "empty_reply"
    meta["reviewers"] = [reviewer_row]
    return extra, meta
