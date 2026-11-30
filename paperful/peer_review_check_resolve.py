"""Resolve ``[CHECK]`` tags against held cited text. Suggested extra, no fetch."""

from __future__ import annotations

import json
from collections.abc import Callable
from hashlib import sha256
from typing import Any

from .cite_support import load_held_work, select_window, trace_numeric_mismatch
from .config import Config
from .peer_review import Finding, make_finding
from .peer_review_checks.readiness import (
    CHECK_CAP,
    check_year_from_sentence,
    iter_check_spans,
    nearest_cite,
    resolve_check_item,
    sentence_around,
)
from .peer_review_extract import ExtractedDoc, loc_of_span
from .peer_review_llm import parse_llm_json, utc_date_header
from .zot import Item

_CHECK_SYSTEM = """You compare manuscript CHECK sentences to held source windows.
Return JSON only:
{"comments": [{"code": "check_mismatch", "quote": "span from the manuscript sentence", "detail": "how the held window differs", "held_quote": "span from the held window"}]}
Rules:
- quote MUST be a substring of that item's manuscript sentence.
- held_quote MUST be a substring of that item's held window.
- If the held window supports the sentence, omit it.
- Do not invent papers, titles, or numbers. No score.
- At most 8 comments.
"""

WINDOW_CAP = 4000


def _held_candidates(
    cfg: Config,
    doc: ExtractedDoc,
    scope_items: list[Item],
) -> list[dict[str, Any]]:
    text = doc.text or ""
    rows: list[dict[str, Any]] = []
    for m in iter_check_spans(text):
        sentence = sentence_around(text, m.start(), m.end())
        token, loc = nearest_cite(sentence)
        item = resolve_check_item(
            token, year=check_year_from_sentence(sentence), scope_items=scope_items
        )
        if item is None:
            continue
        work = load_held_work(cfg, item.key)
        window, loc_label, kind = select_window(work, loc)
        if not window.strip() or kind == "none":
            continue
        rows.append(
            {
                "item_key": item.key,
                "loc": loc_label or loc,
                "sentence": sentence,
                "window": window[:WINDOW_CAP],
                "span": m.group(0),
            }
        )
        if len(rows) >= CHECK_CAP:
            break
    return rows


def suggested_from_checks(
    cfg: Config,
    doc: ExtractedDoc,
    *,
    client: Any | None,
    scope_items: list[Item],
    on_status: Callable[[str], None] | None = None,
) -> tuple[list[Finding], dict[str, Any]]:
    say = on_status or (lambda _msg: None)
    meta: dict[str, Any] = {"calls": 0, "candidates": 0}
    rows = _held_candidates(cfg, doc, list(scope_items or []))
    meta["candidates"] = len(rows)
    if not rows:
        return [], meta
    out: list[Finding] = []
    pending: list[dict[str, Any]] = []
    for row in rows:
        sentence = str(row["sentence"])
        window = str(row["window"])
        if trace_numeric_mismatch(sentence, window):
            out.append(
                make_finding(
                    code="check_mismatch",
                    severity="info",
                    lane="suggested",
                    loc=loc_of_span(doc, sentence),
                    quote=sentence[:240],
                    detail=(
                        f"A number in the [CHECK] sentence is not in held text of "
                        f"{row['item_key']}."
                    ),
                    source="llm",
                    extra={"item_key": row["item_key"], "trace": "numeric_mismatch"},
                )
            )
            continue
        pending.append(row)
    if not pending or client is None:
        meta["skipped"] = "no_llm" if pending and client is None else ""
        return out, meta
    say(f"CHECK vs held text ({len(pending)} item(s))…")
    payload = [
        {
            "item_key": r["item_key"],
            "loc": r["loc"],
            "sentence": r["sentence"],
            "held_window": r["window"][:2500],
        }
        for r in pending
    ]
    from .peer_review_verify import _chat

    model = cfg.llm_model
    system = _CHECK_SYSTEM
    meta["prompt_sha"] = sha256(system.encode("utf-8")).hexdigest()[:12]
    meta["model"] = model
    user = (
        f"{utc_date_header()}Compare each CHECK sentence to its held window.\n"
        + json.dumps(payload, ensure_ascii=False)[:14_000]
    )
    try:
        raw = _chat(
            client,
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            timeout=float(cfg.llm_timeout_s or 90),
        )
    except Exception as exc:
        meta["skipped"] = "llm_error"
        meta["error"] = str(exc)
        return out, meta
    meta["calls"] = 1
    data = parse_llm_json(raw) or {}
    for comment in data.get("comments") or []:
        if not isinstance(comment, dict):
            continue
        if str(comment.get("code") or "") != "check_mismatch":
            continue
        quote = str(comment.get("quote") or "").strip()
        detail = str(comment.get("detail") or "").strip()
        held_quote = str(comment.get("held_quote") or "").strip()
        if not detail:
            continue
        matched = None
        for row in pending:
            sent = str(row["sentence"])
            win = str(row["window"])
            if quote and quote not in sent:
                continue
            if held_quote and held_quote not in win:
                continue
            if quote or held_quote:
                matched = row
                break
        if matched is None:
            continue
        out.append(
            make_finding(
                code="check_mismatch",
                severity="info",
                lane="suggested",
                loc=loc_of_span(doc, str(matched["sentence"])),
                quote=(quote or str(matched["sentence"]))[:240],
                detail=detail[:500],
                source="llm",
                extra={
                    "item_key": matched["item_key"],
                    "held_quote": held_quote[:240],
                },
            )
        )
        if len(out) >= CHECK_CAP:
            break
    meta["reviewers"] = [
        {
            "id": "check-resolve",
            "model": model,
            "prompt_sha": meta.get("prompt_sha") or "",
        }
    ]
    return out, meta
