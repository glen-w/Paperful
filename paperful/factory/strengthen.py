"""Stuff + outline-lane review applied to the plan, not the draft."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..config import Config
from ..fsio import atomic_write_json, atomic_write_text
from .options import render_option_md, write_selection
from .schemas import factory_dir

StuffFn = Callable[[Config, str, str], dict[str, Any]]
ReviewFn = Callable[[Config, str], dict[str, Any]]


def strengthen_outline(
    cfg: Config,
    *,
    factory_id: str,
    option: dict[str, Any],
    fingerprint: str,
    stuff: StuffFn | None = None,
    review: ReviewFn | None = None,
    notes_path: Any = None,
) -> dict[str, Any]:
    dest = factory_dir(cfg, factory_id)
    option_id = int(option["option_id"])
    md_path = dest / "options" / f"{option_id}.md"
    allowed = set(option.get("allowed_keys") or [])
    question = option.get("question")
    approach = option.get("approach")
    notes: list[str] = []

    stuff_pack = {}
    if stuff is not None:
        stuff_pack = stuff(cfg, str(md_path), "outline") or {}
        for row in stuff_pack.get("rows") or []:
            key = str(row.get("item_key") or "")
            if key and key not in allowed:
                continue
            quote = str(row.get("passage") or row.get("quote") or "").strip()
            if not quote:
                continue
            heading = str(row.get("heading") or row.get("quote") or "")
            for section in option.get("sections") or []:
                if heading and heading not in str(section.get("heading") or ""):
                    continue
                locators = list(section.get("locators") or [])
                locators.append(
                    {
                        "item_key": key,
                        "pages": str(row.get("pages") or "abstract"),
                    }
                )
                section["locators"] = locators
                keys = list(section.get("item_keys") or [])
                if key not in keys:
                    keys.append(key)
                section["item_keys"] = keys
                break

    review_pack = {}
    if review is not None:
        review_pack = review(cfg, str(md_path)) or {}
    findings = list(review_pack.get("findings") or [])
    sections = list(option.get("sections") or [])
    for finding in findings:
        code = str(finding.get("code") or "")
        if code == "outline_gap":
            locators = list(finding.get("locators") or [])
            passage_keys = [
                str(loc.get("item_key") or "")
                for loc in locators
                if str(loc.get("item_key") or "") in allowed
            ]
            if not passage_keys:
                notes.append(
                    f"outline_gap without a passage: {finding.get('quote') or finding.get('message') or 'unnamed'}"
                )
                continue
            heading = str(finding.get("heading") or finding.get("quote") or "Added section")
            if any(s.get("heading") == heading for s in sections):
                continue
            sections.append(
                {
                    "heading": heading,
                    "job": str(finding.get("job") or "Fill the named gap."),
                    "item_keys": passage_keys,
                    "locators": [
                        {"item_key": k, "pages": "abstract"} for k in passage_keys
                    ],
                    "thin": False,
                }
            )
        elif code == "outline_sequence":
            order = list(finding.get("order") or [])
            if order:
                by_head = {str(s.get("heading")): s for s in sections}
                reordered = [by_head[h] for h in order if h in by_head]
                rest = [s for s in sections if str(s.get("heading")) not in order]
                sections = reordered + rest
        elif code in {"outline_scope", "outline_claim"}:
            notes.append(f"{code} may narrow the question; the selection stays frozen")

    option = dict(option)
    option["sections"] = sections
    option["question"] = question
    option["approach"] = approach
    option["allowed_keys"] = sorted(allowed)
    dest.mkdir(parents=True, exist_ok=True)
    atomic_write_json(dest / "options" / f"{option_id}.json", option)
    atomic_write_text(dest / "options" / f"{option_id}.md", render_option_md(option))
    path = write_selection(
        cfg, factory_id=factory_id, option=option, fingerprint=fingerprint
    )
    selection = load_selection(path)
    selection["outline_revised"] = True
    selection["question"] = question
    selection["approach"] = approach
    atomic_write_json(path, selection)
    if notes:
        from pathlib import Path

        npath = Path(notes_path) if notes_path else dest / "paper" / "notes.md"
        npath.parent.mkdir(parents=True, exist_ok=True)
        existing = npath.read_text(encoding="utf-8") if npath.is_file() else ""
        atomic_write_text(npath, existing + "\n".join(notes) + "\n")
    return option


def load_selection(path: Any) -> dict[str, Any]:
    import json
    from pathlib import Path

    return json.loads(Path(path).read_text(encoding="utf-8"))
