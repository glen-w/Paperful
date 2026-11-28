"""``paperful.ask.trace.v1``: how an Ask answer was built.

Production lineage, not a truth verdict. Default rows carry no passage text.
"""

from __future__ import annotations

from typing import Any

from .prompt import Source
from .retrieve import Hit

SCHEMA = "paperful.ask.trace.v1"
HONESTY_BANNER = (
    "This trace records retrieved passages, which entered the prompt, and "
    "which markers the answer cited. It is not a truth verdict."
)

TRACE_KEYS = frozenset(
    {
        "schema",
        "ask_mode",
        "retrieve_as",
        "retrieved",
        "context",
        "cited",
        "unused",
        "dropped",
    }
)
TRACE_HIT_KEYS = frozenset({"item_key", "chunk_index", "score", "pages", "source"})
TRACE_CONTEXT_KEYS = frozenset({"marker", "item_key", "pages"})


def _hit_row(hit: Hit) -> dict[str, Any]:
    return {
        "item_key": hit.item_key,
        "chunk_index": hit.chunk_index,
        "score": hit.score,
        "pages": hit.pages,
        "source": hit.source,
    }


def _context_row(source: Source) -> dict[str, Any]:
    return {
        "marker": source.marker,
        "item_key": source.item_key,
        "pages": list(source.pages),
    }


def _hit_id(hit: Hit) -> tuple[str, int]:
    return (hit.item_key, hit.chunk_index)


def build_trace(
    *,
    retrieve_as: str,
    ask_mode: str,
    retrieved: list[Hit],
    context_hits: list[Hit],
    sources: list[Source],
    cited: list[Source],
    evidence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compact retrieve → context → cited/unused/dropped record."""
    used_ids = {_hit_id(hit) for hit in context_hits}
    cited_markers = [source.marker for source in cited]
    cited_set = set(cited_markers)
    unused = [
        _context_row(source) for source in sources if source.marker not in cited_set
    ]
    dropped = [_hit_row(hit) for hit in retrieved if _hit_id(hit) not in used_ids]
    payload: dict[str, Any] = {
        "schema": SCHEMA,
        "ask_mode": ask_mode or "simple",
        "retrieve_as": retrieve_as or "",
        "retrieved": [_hit_row(hit) for hit in retrieved],
        "context": [_context_row(source) for source in sources],
        "cited": cited_markers,
        "unused": unused,
        "dropped": dropped,
    }
    extra = evidence or {}
    for key in ("candidates", "kept", "cite_hops_skipped", "retried"):
        if extra.get(key) not in (None, ""):
            payload[key] = extra[key]
    return payload


def format_trace_line(trace: dict[str, Any]) -> str:
    cited = " ".join(str(m) for m in (trace.get("cited") or [])) or "—"
    unused = (
        " ".join(
            str(row.get("marker") or "")
            for row in (trace.get("unused") or [])
            if row.get("marker")
        )
        or "—"
    )
    return (
        f"Trace: retrieved {len(trace.get('retrieved') or [])}, "
        f"in context {len(trace.get('context') or [])}, "
        f"cited {cited}, unused {unused}, dropped {len(trace.get('dropped') or [])}"
    )


def format_trace_detail(trace: dict[str, Any]) -> list[str]:
    """Human rows for ``--show-trace``. No passage text."""
    lines: list[str] = []
    retrieved = list(trace.get("retrieved") or [])
    if retrieved:
        lines.append("Retrieved")
        for row in retrieved:
            lines.append(_hit_line(row))
    context = list(trace.get("context") or [])
    if context:
        lines.append("In context")
        for row in context:
            pages = _pages_text(row.get("pages"))
            extra = f", {pages}" if pages else ""
            lines.append(f"  [{row.get('marker')}] {row.get('item_key')}{extra}")
    unused = list(trace.get("unused") or [])
    if unused:
        lines.append("Unused (in context, not cited)")
        for row in unused:
            pages = _pages_text(row.get("pages"))
            extra = f", {pages}" if pages else ""
            lines.append(f"  [{row.get('marker')}] {row.get('item_key')}{extra}")
    dropped = list(trace.get("dropped") or [])
    if dropped:
        lines.append("Dropped (not in context)")
        for row in dropped:
            lines.append(_hit_line(row))
    return lines


def _pages_text(pages: Any) -> str:
    if isinstance(pages, list):
        return ", ".join(str(p) for p in pages if p)
    return str(pages or "")


def _hit_line(row: dict[str, Any]) -> str:
    pages = _pages_text(row.get("pages"))
    extra = f", {pages}" if pages else ""
    try:
        score = float(row.get("score") or 0)
        scored = f"{score:.3f}"
    except (TypeError, ValueError):
        scored = "0.000"
    return f"  {scored}  {row.get('item_key')}{extra} #{row.get('chunk_index')}"
