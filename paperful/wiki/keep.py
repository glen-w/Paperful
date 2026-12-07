"""Keep-or-drop for wiki markdown using factory markers."""

from __future__ import annotations

from typing import Any

from ..factory.write import filter_sentence, split_draft_sentences
from ..peer_review_claims import quote_in_text

_HEADING = ("#",)


def keep_markdown(
    text: str,
    *,
    allowed: dict[str, set[str]],
    retrieved_keys: set[str],
    passages: list[dict[str, Any]] | None = None,
    hay: str = "",
    public_dois: set[str] | None = None,
    unread: set[str] | None = None,
) -> tuple[str, list[tuple[str, str]]]:
    """Return kept markdown and ``(sentence, reason)`` drops."""
    kept: list[str] = []
    dropped: list[tuple[str, str]] = []
    hay_text = hay or " ".join(str(p.get("text") or "") for p in (passages or []))
    for block in (text or "").split("\n"):
        stripped = block.strip()
        if not stripped:
            kept.append("")
            continue
        if stripped.startswith("#") or stripped.startswith("[["):
            kept.append(stripped)
            continue
        if stripped.startswith("- [[") or stripped.startswith("* [["):
            kept.append(stripped)
            continue
        if stripped.startswith("- ") and "@" not in stripped:
            # Digest metadata bullets (title · DOI) — no invented claims.
            kept.append(stripped)
            continue
        for sent in split_draft_sentences(stripped):
            body, reason = filter_sentence(
                sent,
                allowed=allowed,
                public_dois=public_dois or set(),
                unread=unread or set(),
                retrieved_keys=retrieved_keys,
                hay=hay_text,
                passages=passages,
            )
            if not body:
                dropped.append((sent, reason or "no_marker"))
                continue
            if not _quotes_ok(body, hay_text):
                dropped.append((sent, "quote_not_in_text"))
                continue
            kept.append(body)
    body = "\n".join(kept).strip() + ("\n" if kept else "")
    return body, dropped


def _quotes_ok(sentence: str, hay: str) -> bool:
    quoted = ("“" in sentence and "”" in sentence) or sentence.count('"') >= 2
    if not (hay or "").strip():
        # Empty hay cannot verify a quote. Marker-only sentences still pass.
        return not quoted
    # Marker-only sentences still need the locator to have been allowed.
    # Optional quoted span must occur in held text when present.
    if "“" in sentence and "”" in sentence:
        inner = sentence.split("“", 1)[1].split("”", 1)[0]
        if inner and not quote_in_text(inner, hay):
            return False
    if '"' in sentence:
        parts = sentence.split('"')
        if len(parts) >= 3:
            inner = parts[1]
            if inner and not quote_in_text(inner, hay):
                return False
    return True


def allowed_from_pages(key: str, pages: list[tuple[int, str]]) -> dict[str, set[str]]:
    locs = {"abstract", "body"}
    for n, _text in pages:
        locs.add(str(n))
        locs.add(f"p.{n}")
    return {key: locs}


def passages_from_pages(key: str, pages: list[tuple[int, str]]) -> list[dict[str, Any]]:
    return [
        {"item_key": key, "text": text, "pages": str(n)}
        for n, text in pages
        if (text or "").strip()
    ]
