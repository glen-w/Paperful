"""Direct-quotation accuracy vs held cited PDFs."""

from __future__ import annotations

from typing import Any

from ..config import Config
from ..peer_review import Finding, make_finding
from ..peer_review_claims import (
    cites_in_window,
    numbered_bibliography,
    quote_in_text,
    resolve_cite,
)
from ..peer_review_direct_quotes import (
    direct_quote_ranges,
    ellipsis_chunks,
    quote_interior,
)
from ..peer_review_extract import ExtractedDoc, loc_of_span
from ..peer_review_overlap import load_library_pages
from ..zot import Item
from ._common import _quote
from .readiness import (
    check_year_from_sentence,
    nearest_cite,
    resolve_check_item,
    sentence_around,
)

QUOTE_CAP = 20
MIN_CHUNK_WORDS = 6
CITE_AFTER_CHARS = 120


def _cite_window(text: str, start: int, end: int) -> str:
    sent = sentence_around(text, start, end)
    after = text[end : min(len(text), end + CITE_AFTER_CHARS)]
    if after and after not in sent:
        return f"{sent}\n{after}"
    return sent


def _has_cite_signal(window: str) -> bool:
    from ._common import _AUTHOR_YEAR, _NUM_CITE
    from .readiness import _MARKER, _NARRATIVE_CITE

    return bool(
        _MARKER.search(window or "")
        or _AUTHOR_YEAR.search(window or "")
        or _NARRATIVE_CITE.search(window or "")
        or _NUM_CITE.search(window or "")
    )


def _resolve_item_key(
    window: str,
    scope_items: list[Item],
    *,
    by_num: dict[int, dict[str, Any]],
    entries: list[dict[str, Any]],
    fingerprint: Any,
) -> tuple[str, str]:
    """Return ``(item_key, page_loc)`` or ``("", "")`` when unresolved."""
    token, loc = nearest_cite(window)
    year = check_year_from_sentence(window)
    if token:
        item = resolve_check_item(token, year=year, scope_items=scope_items)
        if item is not None and getattr(item, "key", None):
            return str(item.key), loc

    by_key = {str(it.key): it for it in scope_items if getattr(it, "key", None)}
    for cite in cites_in_window(window):
        entry = resolve_cite(cite, by_num, entries)
        if entry is None:
            continue
        hit = fingerprint.find(
            entry.get("doi") or None,
            entry.get("title") or None,
            entry.get("year"),
        )
        if hit is None:
            continue
        key = str(getattr(hit, "item_key", "") or "")
        if key and key in by_key:
            return key, ""
    return "", ""


def _held_blob(
    cfg: Config,
    item_key: str,
    loc: str,
    pages_by_key: dict[str, list[tuple[int, str]]],
) -> tuple[str, str]:
    """Return ``(held_text, skip_reason)``. Empty held_text means no pages."""
    from ..cite_support import HeldWork, select_window

    pages = pages_by_key.get(item_key) or []
    if not pages:
        return "", "no_text"
    if loc:
        work = HeldWork(item_key=item_key, pages=pages)
        window, _label, kind = select_window(work, loc)
        if window.strip() and kind != "none":
            return window, ""
    return "\n".join(chunk for _n, chunk in pages), ""


def scan_quote_source(
    cfg: Config,
    doc: ExtractedDoc,
    *,
    scope_items: list[Item] | None = None,
) -> list[Finding]:
    """Verify attributed direct quotations against held cited PDF text.

    Skips scare quotes and other spans with no nearby cite. Needs ``-C`` /
    ``--library`` scope items and ``state/rag/text/``. Ellipsis markers are
    stripped; each remaining chunk (≥ ``MIN_CHUNK_WORDS`` words) must occur in
    the cited work (whitespace/case normalized). Not a plagiarism verdict.
    """
    items = list(scope_items or [])
    if not items:
        return []
    text = doc.text or ""
    if not text.strip():
        return []

    from ..identity import LibraryFingerprint
    from ..snowball.bibliography import parse_bibliography_entries

    fingerprint = LibraryFingerprint.from_items(items)
    entries = parse_bibliography_entries(text)
    by_num = numbered_bibliography(text)
    scope_keys = [it.key for it in items if getattr(it, "key", None)]
    pages_by_key = load_library_pages(cfg, keys=scope_keys)

    out: list[Finding] = []
    for qs, qe in direct_quote_ranges(text):
        if len(out) >= QUOTE_CAP:
            break
        interior = quote_interior(text, qs, qe)
        chunks = ellipsis_chunks(interior, min_words=MIN_CHUNK_WORDS)
        if not chunks:
            continue
        window = _cite_window(text, qs, qe)
        if not _has_cite_signal(window):
            continue
        key, loc = _resolve_item_key(
            window,
            items,
            by_num=by_num,
            entries=entries,
            fingerprint=fingerprint,
        )
        snippet = _quote(interior)
        if not key:
            out.append(
                make_finding(
                    code="quote_cite_unresolved",
                    severity="info",
                    loc=loc_of_span(doc, snippet or interior),
                    quote=snippet,
                    detail=(
                        "Quoted span has a nearby cite that did not resolve to a "
                        "scoped library item; attribution accuracy was not checked."
                    ),
                    source="rule",
                )
            )
            continue
        held, skip = _held_blob(cfg, key, loc, pages_by_key)
        if skip or not held.strip():
            out.append(
                make_finding(
                    code="quote_no_held_text",
                    severity="info",
                    loc=loc_of_span(doc, snippet or interior),
                    quote=snippet,
                    detail=(
                        f"Quoted span cites {key} but no held page text is indexed "
                        "(state/rag/text/); attribution accuracy was not checked."
                    ),
                    source="rule",
                    extra={"item_key": key},
                )
            )
            continue
        missing = [c for c in chunks if not quote_in_text(c, held)]
        if not missing:
            continue
        sample = missing[0]
        out.append(
            make_finding(
                code="quote_not_in_source",
                severity="warn",
                loc=loc_of_span(doc, snippet or interior),
                quote=_quote(sample),
                detail=(
                    f"Quoted span does not occur in held text of {key}. "
                    "Check the wording against the cited work (flags to review)."
                ),
                source="rule",
                extra={"item_key": key, "missing_chunks": len(missing)},
            )
        )
    return out
