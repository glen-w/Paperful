"""Parse ``[factory].lanes`` for the manuscript critique-revise loop."""

from __future__ import annotations

from typing import Any

from ..peer_review_lanes import ordered_lanes, parse_peer_review_lanes

FACTORY_FULL_LANES: tuple[str, ...] = (
    "reviewers",
    "marg",
    "adversary",
    "claims",
    "verify",
    "context",
)
FACTORY_WORKING_LANES: tuple[str, ...] = ("reviewers", "claims")
_OFF = frozenset({"off", "none", "false", "0"})


def resolve_factory_lanes(
    cfg: Any | None = None, *, raw: Any = None
) -> tuple[str, ...]:
    """``full`` → critique lanes; ``off`` → checkers only; else comma-separated ids.

    ``outline`` is not in ``full`` (strengthen already ran it). ``context``
    is local RAG only. ``context-web`` stays opt-in so it cannot grow the
    bibliography by default.
    """
    if raw is None:
        raw = getattr(cfg, "factory_lanes", "working") if cfg is not None else "working"
    if isinstance(raw, (list, tuple)):
        text = ",".join(str(item) for item in raw if str(item).strip())
    else:
        text = str(raw or "").strip()
    if not text:
        text = "working"
    low = text.casefold()
    if low in _OFF:
        return ()
    if low == "full":
        return FACTORY_FULL_LANES
    if low == "working":
        return FACTORY_WORKING_LANES
    return ordered_lanes(parse_peer_review_lanes(text))
