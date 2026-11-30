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

    stuff_pack: dict[str, Any] = {}
    if stuff is not None:
        stuff_pack = stuff(cfg, str(md_path), "outline") or {}
    else:
        try:
            stuff_pack = _default_stuff(cfg, str(md_path), "outline", allowed)
        except Exception:
            stuff_pack = {}
    for row in stuff_pack.get("rows") or []:
        heading = str(row.get("heading") or row.get("quote") or "")
        for hit in _stuff_hits(row):
            key = str(hit.get("item_key") or "")
            if key and key not in allowed:
                continue
            quote = str(hit.get("passage") or hit.get("quote") or "").strip()
            if not quote:
                continue
            for section in option.get("sections") or []:
                if heading and heading not in str(section.get("heading") or ""):
                    continue
                locators = list(section.get("locators") or [])
                locators.append(
                    {
                        "item_key": key,
                        "pages": str(hit.get("pages") or "abstract"),
                    }
                )
                section["locators"] = unique_locators(locators)
                keys = list(section.get("item_keys") or [])
                if key not in keys:
                    keys.append(key)
                section["item_keys"] = keys
                break

    review_pack: dict[str, Any] = {}
    if review is not None:
        review_pack = review(cfg, str(md_path)) or {}
    else:
        try:
            review_pack = _default_review(cfg, str(md_path), "")
        except Exception:
            review_pack = {}
    findings = list(review_pack.get("findings") or [])
    sections = list(option.get("sections") or [])
    for finding in findings:
        code = str(finding.get("code") or "")
        if code in {"outline_gap", "outline_balance"}:
            locators = list(finding.get("locators") or [])
            if not locators:
                locators = _gap_locators(
                    cfg,
                    str(finding.get("detail") or finding.get("quote") or ""),
                    allowed,
                )
            passage_keys = [
                str(loc.get("item_key") or "")
                for loc in locators
                if str(loc.get("item_key") or "") in allowed
            ]
            if not passage_keys:
                if code == "outline_gap":
                    notes.append(
                        f"outline_gap without a passage: {finding.get('quote') or finding.get('message') or 'unnamed'}"
                    )
                continue
            heading = (
                str(finding.get("heading") or finding.get("quote") or "Added section")
                .lstrip("#")
                .strip()
            )
            parent = _parent_heading(finding, sections)
            sub = {
                "heading": heading,
                "job": str(finding.get("job") or "Fill the named gap."),
                "item_keys": passage_keys,
                "locators": unique_locators(
                    [{"item_key": k, "pages": "abstract"} for k in passage_keys]
                ),
                "thin": False,
            }
            if parent and _attach_subsection(sections, parent, sub):
                continue
            if any(s.get("heading") == heading for s in sections):
                continue
            if code == "outline_balance" and not parent:
                notes.append(f"outline_balance: {heading}")
                continue
            sections.append(sub)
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
    for section in sections:
        sec_locs = section.get("locators")
        section["locators"] = unique_locators(
            list(sec_locs) if isinstance(sec_locs, list) else []
        )
        subs_raw = section.get("subsections")
        for sub in subs_raw if isinstance(subs_raw, list) else []:
            if isinstance(sub, dict):
                sub_locs = sub.get("locators")
                sub["locators"] = unique_locators(
                    list(sub_locs) if isinstance(sub_locs, list) else []
                )
    option["sections"] = sections
    option["question"] = question
    option["approach"] = approach
    option["allowed_keys"] = sorted(allowed)
    dest.mkdir(parents=True, exist_ok=True)
    atomic_write_json(dest / "options" / f"{option_id}.json", option)
    atomic_write_text(dest / "options" / f"{option_id}.md", render_option_md(option))
    existing: dict[str, Any] = {}
    sel_path = dest / "selection.json"
    if sel_path.is_file():
        existing = load_selection(sel_path)
    path = write_selection(
        cfg,
        factory_id=factory_id,
        option=option,
        fingerprint=fingerprint,
        public_metadata_dois=list(existing.get("public_metadata_dois") or []),
        public_metadata_keys=list(existing.get("public_metadata_keys") or []),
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
        prior_notes = npath.read_text(encoding="utf-8") if npath.is_file() else ""
        atomic_write_text(npath, prior_notes + "\n".join(notes) + "\n")
    return option


def unique_locators(locators: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, Any]] = []
    for loc in locators:
        if not isinstance(loc, dict):
            continue
        key = str(loc.get("item_key") or "").strip()
        pages = str(loc.get("pages") or "abstract").strip().lower()
        ident = (key, pages)
        if not key or ident in seen:
            continue
        seen.add(ident)
        out.append({"item_key": key, "pages": str(loc.get("pages") or "abstract")})
    return out


def _parent_heading(finding: dict[str, Any], sections: list[dict[str, Any]]) -> str:
    parent = str(finding.get("parent") or "").strip()
    heads = {str(s.get("heading") or "") for s in sections}
    if parent in heads:
        return parent
    if str(finding.get("heading") or "").strip().startswith("###"):
        quote = str(finding.get("quote") or "")
        for heading in heads:
            if heading and heading in quote:
                return heading
    return ""


def _attach_subsection(
    sections: list[dict[str, Any]], parent: str, sub: dict[str, Any]
) -> bool:
    for section in sections:
        if str(section.get("heading") or "") != parent:
            continue
        rows = list(section.get("subsections") or [])
        if any(str(row.get("heading") or "") == sub.get("heading") for row in rows):
            return True
        rows.append(sub)
        section["subsections"] = rows
        return True
    return False


def _stuff_hits(row: dict[str, Any]) -> list[dict[str, Any]]:
    hits = row.get("hits")
    if isinstance(hits, list) and hits:
        out: list[dict[str, Any]] = []
        for hit in hits:
            if isinstance(hit, dict):
                out.append(hit)
        return out
    return [row]


def _gap_locators(  # pragma: no cover
    cfg: Config, query: str, allowed: set[str]
) -> list[dict[str, str]]:
    if not query.strip() or not allowed:
        return []
    from ..rag.retrieve import search

    hits = search(cfg, query, keys=allowed)
    locators: list[dict[str, str]] = []
    for hit in hits:
        text = str(getattr(hit, "text", "") or "")
        key = str(getattr(hit, "item_key", "") or "")
        if not text or key not in allowed:
            continue
        locators.append(
            {
                "item_key": key,
                "pages": str(getattr(hit, "pages", "") or "abstract"),
            }
        )
    return locators


def _default_stuff(  # pragma: no cover
    cfg: Config, md_path: str, lane: str, allowed: set[str]
) -> dict[str, Any]:
    from dataclasses import asdict
    from pathlib import Path

    from ..peer_review_extract import ExtractedDoc
    from ..stuff import collect_pack, resolve_k

    text = Path(md_path).read_text(encoding="utf-8")
    doc = ExtractedDoc(
        text=text,
        format="md",
        paragraphs=[p for p in text.split("\n\n") if p.strip()],
    )
    rows, _skips, _ledger = collect_pack(
        cfg, doc, lane=lane, k=resolve_k(cfg, None), keys=allowed or None
    )
    return {"rows": [asdict(row) for row in rows]}


def _default_review(  # pragma: no cover
    cfg: Config, md_path: str, collection: str
) -> dict[str, Any]:
    from pathlib import Path

    from ..cli_runtime import _spinner
    from ..peer_review import build_peer_review

    with _spinner("Peer review") as spin:
        return build_peer_review(
            cfg,
            file_path=Path(md_path),
            collections=[collection] if collection else None,
            lanes=("outline",),
            use_llm=False,
            use_ai_model=False,
            on_status=spin,
        )


def load_selection(path: Any) -> dict[str, Any]:
    import json
    from pathlib import Path

    return json.loads(Path(path).read_text(encoding="utf-8"))
