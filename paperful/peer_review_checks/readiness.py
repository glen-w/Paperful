"""Placeholder, glyph, and token-hygiene checkers for peer-review."""

from __future__ import annotations

import re

from ..config import Config
from ..peer_review import Finding, make_finding
from ..peer_review_direct_quotes import offset_in_direct_quote
from ..peer_review_extract import ExtractedDoc, loc_of_span
from ..zot import Item
from ._common import _quote

CHECK_CAP = 8
PLACEHOLDER_CAP = 12
SURFACE_CAP = 8

_CHECK_SPAN = re.compile(r"\[CHECK(?::[^\]]{0,400})?\]")
_PLACEHOLDERS: tuple[re.Pattern[str], ...] = (
    _CHECK_SPAN,
    re.compile(r"\[PLACEHOLDER(?::[^\]]{0,400})?\]", re.I),
    re.compile(r"\[Figure to be drawn\.?\]", re.I),
    re.compile(r"\[Author name and affiliation\]", re.I),
    re.compile(r"Author['\u2019]s checklist", re.I),
    re.compile(r"Acknowledgements?:\s*\[[^\]]{0,200}\]", re.I),
)
_CAMEL_JOIN = re.compile(r"([A-Za-z]+[a-z])([A-Z][a-z]{2,})")
_URL = re.compile(r"https?://[^\s)>\]]+", re.I)
_FILEISH = re.compile(r"[A-Za-z]{8,}")
_FILE_EXT = re.compile(r"\.(?:pdf|html?|xml|json|txt|docx?|md)$", re.I)
_MARKER = re.compile(
    r"\[(?:see\s+)?@(?P<key>[A-Za-z0-9]+)(?:,\s*(?:p\.\s*|pp\.\s*)?(?P<loc>\d+(?:\s*[-–]\s*\d+)?|abstract|body))?\]",
    re.I,
)
_AUTHOR_YEAR = re.compile(
    r"\(([A-Z][A-Za-z'-]+(?:\s+(?:and|&)\s+[A-Z][A-Za-z'-]+)?(?:\s+et\s+al\.?)?),\s*(\d{4})"
)
_NARRATIVE_CITE = re.compile(
    r"\b((?:[A-Z]{2,12})|(?:[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,4}))\s+\((\d{4}[a-z]?)"
)


def in_square_brackets(text: str, start: int, end: int) -> bool:
    """True when ``[start, end)`` sits inside one ``[...]`` span."""
    if start < 0 or end <= start:
        return False
    open_i = text.rfind("[", 0, start)
    if open_i == -1:
        return False
    close = text.find("]", open_i)
    return close != -1 and close >= end - 1


def strip_bracket_spans(text: str) -> str:
    """Replace ``[...]`` spans with spaces so placeholders cannot satisfy mentions."""
    out: list[str] = []
    i = 0
    n = len(text or "")
    while i < n:
        if text[i] == "[":
            close = text.find("]", i + 1)
            if close == -1:
                out.append(text[i:])
                break
            out.append(" " * (close - i + 1))
            i = close + 1
            continue
        out.append(text[i])
        i += 1
    return "".join(out)


def scan_placeholders(doc: ExtractedDoc) -> list[Finding]:
    text = doc.text or ""
    out: list[Finding] = []
    seen: set[tuple[int, int]] = set()
    for rx in _PLACEHOLDERS:
        for m in rx.finditer(text):
            span = (m.start(), m.end())
            if span in seen:
                continue
            seen.add(span)
            snippet = m.group(0)
            out.append(
                make_finding(
                    code="submission_placeholder",
                    severity="warn",
                    loc=loc_of_span(doc, snippet),
                    quote=_quote(snippet),
                    detail="Draft placeholder still present; resolve or delete before submission.",
                    source="rule",
                )
            )
            if len(out) >= PLACEHOLDER_CAP:
                return out
    return out


def scan_glyphs_and_tokens(doc: ExtractedDoc) -> list[Finding]:
    text = doc.text or ""
    out: list[Finding] = []
    pos = 0
    while True:
        idx = text.find("\ufffd", pos)
        if idx == -1:
            break
        if not offset_in_direct_quote(text, idx):
            snippet = text[max(0, idx - 24) : idx + 24]
            out.append(
                make_finding(
                    code="replacement_glyph",
                    severity="warn",
                    loc=loc_of_span(doc, snippet),
                    quote=_quote(snippet),
                    detail="Replacement character U+FFFD; restore the original glyph.",
                    source="rule",
                )
            )
            if len(out) >= SURFACE_CAP:
                return out
        pos = idx + 1
    for m in _CAMEL_JOIN.finditer(text):
        if offset_in_direct_quote(text, m.start()):
            continue
        line_start = text.rfind("\n", 0, m.start()) + 1
        line_end = text.find("\n", m.end())
        line = text[line_start : line_end if line_end != -1 else None]
        right = m.group(2)
        prefix = line[: m.start() - line_start]
        if not re.search(rf"\b{re.escape(right)}\b", prefix, re.I):
            continue
        snippet = m.group(0)
        out.append(
            make_finding(
                code="doubled_token",
                severity="info",
                loc=loc_of_span(doc, snippet),
                quote=_quote(snippet),
                detail=f"Joined token {snippet!r}; insert a space or comma.",
                source="rule",
            )
        )
        if len(out) >= SURFACE_CAP * 2:
            break
    return out


def scan_truncated_urls(doc: ExtractedDoc) -> list[Finding]:
    text = doc.text or ""
    out: list[Finding] = []
    for m in _URL.finditer(text):
        if offset_in_direct_quote(text, m.start()):
            continue
        url = m.group(0).rstrip(".,;:")
        last = url.split("?", 1)[0].rstrip("/").rsplit("/", 1)[-1]
        if "." in last or _FILE_EXT.search(last):
            continue
        if not _FILEISH.search(last) or len(last) < 20:
            continue
        out.append(
            make_finding(
                code="truncated_url",
                severity="warn",
                loc=loc_of_span(doc, url),
                quote=url,
                detail="URL last segment looks like a filename without an extension.",
                source="rule",
            )
        )
        if len(out) >= SURFACE_CAP:
            break
    return out


def sentence_around(text: str, start: int, end: int) -> str:
    left = text.rfind("\n", 0, start) + 1
    right = text.find("\n", end)
    if right == -1:
        right = len(text)
    chunk = text[left:right].strip()
    return chunk or text[max(0, start - 80) : end + 80]


def nearest_cite(
    sentence: str,
) -> tuple[str, str]:
    """Return ``(item_key_or_surname, loc)`` from a pandoc marker or author-year."""
    found = list(_MARKER.finditer(sentence or ""))
    if found:
        m = found[-1]
        return (m.group("key") or "").upper(), (m.group("loc") or "").strip()
    m = _AUTHOR_YEAR.search(sentence or "")
    if m:
        return m.group(1).split()[0], ""
    m = _NARRATIVE_CITE.search(sentence or "")
    if m:
        return m.group(1).strip(), ""
    return "", ""


def resolve_check_item(
    token: str,
    *,
    year: int | None,
    scope_items: list[Item],
) -> Item | None:
    if not token:
        return None
    key = token.strip().upper()
    by_key = {str(it.key).upper(): it for it in scope_items if getattr(it, "key", None)}
    if key in by_key:
        return by_key[key]
    want = token.split()[0].lower()
    for it in scope_items:
        names = [s.lower() for s in (getattr(it, "creator_surnames", None) or []) if s]
        first = str(getattr(it, "first_author", "") or "")
        if first:
            names.append(first.split()[-1].lower())
        if want not in names:
            continue
        if year and getattr(it, "year", None) and int(it.year) != int(year):
            continue
        return it
    return None


def check_year_from_sentence(sentence: str) -> int | None:
    m = _AUTHOR_YEAR.search(sentence or "")
    if m:
        try:
            return int(m.group(2)[:4])
        except ValueError:
            return None
    m = _NARRATIVE_CITE.search(sentence or "")
    if m:
        try:
            return int(m.group(2)[:4])
        except ValueError:
            return None
    return None


def iter_check_spans(text: str) -> list[re.Match[str]]:
    return list(_CHECK_SPAN.finditer(text or ""))[:CHECK_CAP]


def scan_check_no_held_text(
    cfg: Config,
    doc: ExtractedDoc,
    scope_items: list[Item],
) -> list[Finding]:
    """Flag a ``[CHECK]`` whose cited work is in scope but has no held text."""
    if not scope_items:
        return []
    text = doc.text or ""
    out: list[Finding] = []
    from ..cite_support import load_held_work, select_window

    for m in iter_check_spans(text):
        sentence = sentence_around(text, m.start(), m.end())
        token, loc = nearest_cite(sentence)
        item = resolve_check_item(
            token, year=check_year_from_sentence(sentence), scope_items=scope_items
        )
        if item is None:
            continue
        work = load_held_work(cfg, item.key)
        window, _label, kind = select_window(work, loc)
        if window.strip() and kind != "none":
            continue
        out.append(
            make_finding(
                code="check_no_held_text",
                severity="info",
                loc=loc_of_span(doc, m.group(0)),
                quote=_quote(sentence),
                detail=(
                    f"[CHECK] cites {item.key} but no held page or abstract text "
                    "is indexed; the tag was not resolved."
                ),
                source="rule",
                extra={"item_key": item.key},
            )
        )
    return out


def scan_readiness(
    cfg: Config,
    doc: ExtractedDoc,
    *,
    scope_items: list[Item] | None = None,
) -> list[Finding]:
    out: list[Finding] = []
    out.extend(scan_placeholders(doc))
    out.extend(scan_glyphs_and_tokens(doc))
    out.extend(scan_truncated_urls(doc))
    out.extend(scan_check_no_held_text(cfg, doc, list(scope_items or [])))
    return out
