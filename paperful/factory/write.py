"""Draft one section at a time from retrieved passages."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..config import Config
from ..fsio import atomic_write_text
from .schemas import BANNER, factory_dir

RetrieveFn = Callable[[str, list[str]], list[dict[str, Any]]]
CompleteFn = Callable[[str], str]

MARKER_RE = re.compile(
    r"\[@(?P<key>[^,\]]+)(?:,\s*(?:p\.\s*)?(?P<loc>\d+|abstract))?\]",
    re.I,
)
SENTENCE_MARKER_RE = re.compile(
    r"\[@(?P<key>[^,\]]+)(?:,\s*(?:p\.\s*)?(?P<loc>\d+|abstract))?\]\s*[.?!]?\s*$",
    re.I,
)
DOI_RE = re.compile(r"10\.\d{4,}/[^\s]+")
def split_draft_sentences(text: str) -> list[str]:
    """Split sentences without treating ``p. 12`` as a boundary."""
    protected = re.sub(r"\bp\.\s+", "p·", text or "")
    parts = re.split(r"(?<=[.?!])\s+", protected)
    return [p.replace("p·", "p. ").strip() for p in parts if p.strip()]


@dataclass
class WriteResult:
    draft_path: Path
    dropped_path: Path
    cites_path: Path
    kept: int = 0
    dropped: int = 0
    cites: list[dict[str, str]] = field(default_factory=list)


def allowed_locators(option: dict[str, Any]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for section in option.get("sections") or []:
        for loc in section.get("locators") or []:
            key = str(loc.get("item_key") or "").strip()
            pages = str(loc.get("pages") or "abstract").strip().lower()
            if not key:
                continue
            out.setdefault(key, set()).add(pages)
        for key in section.get("item_keys") or []:
            out.setdefault(str(key), set()).add("abstract")
    return out


def locator_ok(
    key: str,
    loc: str,
    *,
    allowed: dict[str, set[str]],
    public_dois: set[str],
    unread: set[str],
) -> bool:
    key = key.strip()
    loc = (loc or "abstract").strip().lower()
    if key in unread:
        return False
    if key in public_dois:
        return False
    pages = allowed.get(key)
    if not pages:
        return False
    if loc == "abstract":
        return "abstract" in pages or loc in pages
    return loc in pages or any(loc == p.replace("p.", "").strip() for p in pages)


def filter_sentence(
    sentence: str,
    *,
    allowed: dict[str, set[str]],
    public_dois: set[str],
    unread: set[str],
    retrieved_keys: set[str],
) -> tuple[str | None, str | None]:
    text = (sentence or "").strip()
    if not text:
        return None, None
    match = SENTENCE_MARKER_RE.search(text)
    if not match:
        return None, "no_marker"
    key = match.group("key").strip()
    loc = (match.group("loc") or "abstract").strip().lower()
    if key not in retrieved_keys:
        return None, "marker_not_retrieved"
    if not locator_ok(
        key, loc, allowed=allowed, public_dois=public_dois, unread=unread
    ):
        if loc != "abstract" and key in unread:
            return None, "unread_page_cite"
        if key in public_dois:
            return None, "public_metadata_page_cite"
        return None, "marker_outside_allowed"
    return text, None


def write_draft(
    cfg: Config,
    *,
    factory_id: str,
    option: dict[str, Any],
    selection: dict[str, Any],
    retrieve: RetrieveFn,
    complete: CompleteFn,
    unread: set[str] | None = None,
) -> WriteResult:
    dest = factory_dir(cfg, factory_id) / "paper"
    dest.mkdir(parents=True, exist_ok=True)
    allowed = allowed_locators(option)
    public = set(selection.get("public_metadata_dois") or [])
    unread_keys = set(unread or [])
    prior: list[str] = []
    kept_lines: list[str] = []
    dropped_lines: list[str] = []
    cites: list[dict[str, str]] = []
    kept_n = 0
    drop_n = 0

    kept_lines.append(f"<!-- {BANNER} -->")
    kept_lines.append("")
    kept_lines.append(f"# {option.get('title') or 'Draft'}")
    kept_lines.append("")

    for section in option.get("sections") or []:
        heading = str(section.get("heading") or "Section")
        keys = [str(k) for k in section.get("item_keys") or []]
        passages = retrieve(str(section.get("job") or heading), keys)
        retrieved_keys = {str(p.get("item_key") or "") for p in passages if p.get("item_key")}
        if not retrieved_keys:
            dropped_lines.append(f"## {heading}")
            dropped_lines.append("omitted: no retrieved passage")
            dropped_lines.append("")
            continue
        prompt = _section_prompt(heading, section, passages, prior)
        body = complete(prompt)
        kept_lines.append(f"## {heading}")
        kept_lines.append("")
        section_kept = False
        for sentence in split_draft_sentences(body):
            kept, reason = filter_sentence(
                sentence,
                allowed=allowed,
                public_dois=public,
                unread=unread_keys,
                retrieved_keys=retrieved_keys,
            )
            if kept is None:
                drop_n += 1
                dropped_lines.append(sentence.strip())
                dropped_lines.append(f"reason: {reason}")
                dropped_lines.append("")
                continue
            if DOI_RE.search(MARKER_RE.sub("", kept)) and not _doi_in_passages(
                kept, passages
            ):
                drop_n += 1
                dropped_lines.append(kept)
                dropped_lines.append("reason: invented_doi")
                dropped_lines.append("")
                continue
            kept_lines.append(kept)
            kept_n += 1
            section_kept = True
            match = MARKER_RE.search(kept)
            if match:
                cites.append(
                    {
                        "item_key": match.group("key").strip(),
                        "citekey": match.group("key").strip(),
                        "pages": (match.group("loc") or "abstract").strip().lower(),
                    }
                )
        if not section_kept:
            kept_lines.append("")
            kept_lines.pop()  # heading already added; leave heading?
            # Keep the heading only if we had sentences; if all dropped, still show heading
            # with nothing is misleading — omit heading by rolling back last two lines.
            # We already appended heading; if no sentences kept, drop heading from draft.
            if kept_lines and kept_lines[-1] == "":
                kept_lines.pop()
            if kept_lines and kept_lines[-1] == f"## {heading}":
                kept_lines.pop()
            dropped_lines.append(f"## {heading} omitted (all sentences dropped)")
        else:
            kept_lines.append("")
            prior.append(heading)

    not_read = sorted(public | unread_keys)
    kept_lines.append("## References")
    kept_lines.append("")
    for cite in _unique_cites(cites):
        kept_lines.append(f"- {cite['citekey']} ({cite['item_key']}, {cite['pages']})")
    if not_read:
        kept_lines.append("")
        kept_lines.append("## Not read")
        kept_lines.append("")
        for key in not_read:
            kept_lines.append(f"- {key}")
        kept_lines.append("")

    draft_path = dest / "draft.md"
    dropped_path = dest / "dropped.md"
    cites_path = dest / "cites.jsonl"
    atomic_write_text(draft_path, "\n".join(kept_lines).rstrip() + "\n")
    atomic_write_text(
        dropped_path,
        ("\n".join(dropped_lines).rstrip() + "\n") if dropped_lines else "",
    )
    atomic_write_text(
        cites_path,
        "".join(json.dumps(row) + "\n" for row in _unique_cites(cites)),
    )
    notes = dest / "notes.md"
    if not notes.is_file():
        atomic_write_text(notes, "")
    return WriteResult(
        draft_path=draft_path,
        dropped_path=dropped_path,
        cites_path=cites_path,
        kept=kept_n,
        dropped=drop_n,
        cites=_unique_cites(cites),
    )


def _unique_cites(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, str]] = []
    for row in rows:
        key = (row.get("item_key") or "", row.get("pages") or "")
        if key in seen:
            continue
        seen.add(key)
        out.append(row)
    return out


def _doi_in_passages(sentence: str, passages: list[dict[str, Any]]) -> bool:
    blob = " ".join(str(p.get("text") or "") for p in passages)
    for match in DOI_RE.findall(sentence):
        if match not in blob:
            return False
    return True


def _section_prompt(
    heading: str,
    section: dict[str, Any],
    passages: list[dict[str, Any]],
    prior: list[str],
) -> str:
    lines = [
        "Write this section from the passages only.",
        "Every sentence must end with a marker [@KEY] or [@KEY, p. N] or [@KEY, abstract].",
        "Do not invent numbers, DOIs, or keys.",
        f"Heading: {heading}",
        f"Job: {section.get('job') or ''}",
    ]
    if prior:
        lines.append("Already written: " + ", ".join(prior))
    lines.append("Passages:")
    for row in passages:
        key = row.get("item_key")
        pages = row.get("pages") or "abstract"
        lines.append(f"- {key} {pages}: {row.get('text') or ''}")
    return "\n".join(lines)
