"""Structural honesty audit for a factory run directory."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .schemas import (
    ABSENCE_FORBIDDEN,
    BANNER,
    PLAIN_SIDECAR_NOTE,
    CORPUS_KEYS,
    CURSOR_KEYS,
    OPTION_KEYS,
    SELECTION_KEYS,
)
from .write import (
    DOI_RE,
    LATEX_CITE_RE,
    MARKER_RE,
    SENTENCE_MARKER_RE,
    split_draft_sentences,
)


def verify_factory_output(
    factory_run_dir: Path,
    *,
    ledger_keys: set[str] | None = None,
    unread_keys: set[str] | None = None,
    public_dois: set[str] | list[str] | None = None,
    hay: str = "",
) -> list[str]:
    """Return problem strings. Empty list means the run is structurally honest."""
    root = Path(factory_run_dir)
    problems: list[str] = []
    unread = set(unread_keys or [])
    pub = {str(x).lower() for x in (public_dois or [])}
    ledger = set(ledger_keys or [])

    cursor = _load_obj(root / "cursor.json")
    if cursor is None:
        problems.append("missing cursor.json")
    else:
        problems.extend(_missing_keys("cursor", CURSOR_KEYS, cursor))

    corpus = _load_obj(root / "corpus.json")
    if corpus is None:
        problems.append("missing corpus.json")
    else:
        problems.extend(_missing_keys("corpus", CORPUS_KEYS, corpus))

    selection = _load_obj(root / "selection.json")
    if selection is None:
        problems.append("missing selection.json")
        allowed: set[str] = set()
    else:
        problems.extend(_missing_keys("selection", SELECTION_KEYS, selection))
        allowed = {str(k) for k in (selection.get("allowed_keys") or [])}

    opt_dir = root / "options"
    if opt_dir.is_dir():
        for path in sorted(opt_dir.glob("*.json")):
            payload = _load_obj(path)
            if payload is None:
                problems.append(f"unreadable {path.name}")
                continue
            problems.extend(_missing_keys(path.name, OPTION_KEYS, payload))
        for path in sorted(opt_dir.glob("*.md")):
            text = path.read_text(encoding="utf-8")
            problems.extend(_absence(path.name, text))

    draft_path = root / "paper" / "draft.md"
    if not draft_path.is_file():
        problems.append("missing paper/draft.md")
        return problems
    draft = draft_path.read_text(encoding="utf-8")
    if BANNER not in draft:
        problems.append("draft.md missing BANNER")
    if not re.search(r"^#+ ", draft, re.M):
        problems.append("draft.md missing heading")
    problems.extend(_absence("draft.md", draft))
    if LATEX_CITE_RE.search(draft):
        problems.append("draft.md contains \\cite")

    cites_path = root / "paper" / "cites.jsonl"
    cited_from_log: set[str] = set()
    if cites_path.is_file():
        for line in cites_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                problems.append("cites.jsonl unreadable line")
                continue
            key = str(row.get("item_key") or row.get("key") or "")
            cited_from_log.add(key)
            if key and key not in allowed:
                problems.append(f"cites.jsonl key outside allowed: {key}")
            if ledger and key and key not in ledger:
                problems.append(f"cites.jsonl key outside ledger: {key}")

    body = _body_lines(draft)
    for line in body:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("<!--"):
            continue
        for part in split_draft_sentences(stripped) or [stripped]:
            if not part.strip():
                continue
            if LATEX_CITE_RE.search(part):
                problems.append("body sentence has latex cite")
            markers = list(MARKER_RE.finditer(part))
            if not SENTENCE_MARKER_RE.search(part.strip()):
                problems.append(f"body sentence missing terminal marker: {part[:80]}")
            for match in markers:
                key = match.group("key")
                loc = (match.group("loc") or "").strip()
                if key not in allowed:
                    problems.append(f"marker key outside allowed: {key}")
                if ledger and key not in ledger:
                    problems.append(f"marker key outside ledger: {key}")
                loc_l = loc.lower()
                if key in unread and loc_l not in {"", "abstract", "body"}:
                    problems.append(f"page locator on unread key: {key}")
                if loc_l.startswith("p") or (loc and loc[0:1].isdigit()):
                    if any(d and d in part.lower() for d in pub):
                        problems.append("page locator near public-metadata DOI")
            if hay:
                from ..rewrite_grounding import numbers_ok as _nok

                if not _nok(MARKER_RE.sub("", part), hay):
                    problems.append(f"invented number: {part[:80]}")
            for doi in DOI_RE.findall(part):
                if hay and doi not in hay and doi.lower() not in pub:
                    problems.append(f"unverified DOI: {doi}")

    styled = root / "paper" / "draft.styled.md"
    if styled.is_file():
        painted = styled.read_text(encoding="utf-8")
        if BANNER not in painted:
            problems.append("draft.styled.md missing BANNER")
        refs = _load(root / "paper" / "refs.json")  # list or dict
        if isinstance(refs, list):
            ids = {str(r.get("id")) for r in refs if isinstance(r, dict)}
            body_keys = {m.group("key") for m in MARKER_RE.finditer(draft)}
            extra = ids - body_keys
            if extra:
                problems.append(f"refs.json uncited keys: {sorted(extra)}")
        if MARKER_RE.search(painted) and "[@" in painted:
            # Pandoc may leave uncited markers; flag leftover raw cites in body.
            body_styled = _body_lines(painted)
            if any("[@" in line and "References" not in line for line in body_styled):
                problems.append("draft.styled.md still has raw [@KEY] in body")
    plain = root / "paper" / "draft.plain.md"
    if plain.is_file():
        sidecar = plain.read_text(encoding="utf-8")
        if BANNER not in sidecar:
            problems.append("draft.plain.md missing BANNER")
        if PLAIN_SIDECAR_NOTE not in sidecar:
            problems.append("draft.plain.md missing sidecar note")
        draft_marks = [m.group(0).strip() for m in MARKER_RE.finditer(draft)]
        plain_marks = [m.group(0).strip() for m in MARKER_RE.finditer(sidecar)]
        if draft_marks != plain_marks:
            problems.append("draft.plain.md marker sequence drifted")
    return problems


def _body_lines(draft: str) -> list[str]:
    lines: list[str] = []
    skip = False
    for line in draft.splitlines():
        if line.startswith("## References") or line.startswith("## Not read"):
            skip = True
        if skip:
            continue
        lines.append(line)
    return lines


def _absence(where: str, text: str) -> list[str]:
    low = text.lower()
    return [f"{where} absence claim: {p}" for p in ABSENCE_FORBIDDEN if p in low]


def _missing_keys(
    where: str, required: frozenset[str], payload: dict[str, Any]
) -> list[str]:
    missing = required - payload.keys()
    if missing:
        return [f"{where} missing keys: {', '.join(sorted(missing))}"]
    return []


def _load(path: Path) -> dict[str, Any] | list[Any] | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def _load_obj(path: Path) -> dict[str, Any] | None:
    payload = _load(path)
    return payload if isinstance(payload, dict) else None
