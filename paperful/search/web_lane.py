"""SearXNG web lane shared by factory collect and snowball --web."""

from __future__ import annotations

from typing import Any

from rich.console import Console
from rich.table import Table

from ..config import Config
from .apply import apply_candidates, mark_exists
from .run import merge_search_bundles, run_search
from .store import SearchError
from .watch import append_inbox, save_watch


def web_enabled(cfg: Config, flag: bool | None) -> bool:
    if flag is not None:
        return bool(flag)
    return bool(getattr(cfg, "snowball_web", False))


def run_web_queries(
    cfg: Config,
    queries: list[str],
    *,
    getter: Any = None,
    probe_getter: Any = None,
) -> dict[str, Any]:
    terms = [str(q).strip() for q in queries if str(q).strip()]
    if not terms:
        return {
            "candidates": [],
            "summary": {"engine_suspended": False, "kept": 0, "new": 0, "review": 0},
        }
    bundles: list[dict[str, Any]] = []
    for query in terms:
        bundles.append(
            run_search(
                cfg,
                [query],
                hosts="",
                filetype=getattr(cfg, "factory_grey_filetype", None) or "both",
                max_hits=cfg.search_max,
                probe=cfg.search_probe,
                getter=getter,
                probe_getter=probe_getter,
            )
        )
    return merge_search_bundles(bundles)


def attach_web_hits(
    cfg: Config,
    queries: list[str],
    *,
    gate: str,
    collection: str,
    console: Console | None = None,
    backend: Any = None,
    watch_name: str = "",
    getter: Any = None,
) -> dict[str, Any]:
    """Run per-query web search. Create auto-host parents only when gate is auto."""
    empty = {
        "created": 0,
        "review": [],
        "candidates": [],
        "skipped": True,
        "reason": "",
    }
    try:
        bundle = run_web_queries(cfg, queries, getter=getter)
    except SearchError as exc:
        empty["reason"] = str(exc)
        return empty
    summary = bundle.get("summary") or {}
    if summary.get("engine_suspended"):
        empty["reason"] = "engine_suspended"
        return empty
    rows = list(bundle.get("candidates") or [])
    if backend is not None:
        mark_exists(cfg, rows, backend=backend)
    review = [row for row in rows if str(row.get("status") or "") == "review"]
    created = 0
    keys: list[str] = []
    if (gate or "").strip().lower() == "auto" and (collection or "").strip():
        applied = apply_candidates(cfg, rows, collection, backend=backend)
        created = int(applied.get("created") or 0)
        keys = list(applied.get("keys") or [])
    name = (watch_name or "").strip()
    if review and name:
        save_watch(cfg, name, terms=queries[:1], filetype="both", interval_days=0)
        append_inbox(cfg, name, review)
    if console is not None:
        _print_web_table(console, rows, created=created, review=len(review), gate=gate)
    return {
        "created": created,
        "keys": keys,
        "review": [str(r.get("url") or "") for r in review if r.get("url")],
        "candidates": rows,
        "skipped": False,
        "reason": "",
        "summary": summary,
    }


def _print_web_table(
    console: Console,
    rows: list[dict[str, Any]],
    *,
    created: int,
    review: int,
    gate: str,
) -> None:
    table = Table(title="Web grey")
    table.add_column("status")
    table.add_column("type")
    table.add_column("host")
    table.add_column("title")
    for row in rows[:40]:
        table.add_row(
            str(row.get("status") or ""),
            str(row.get("item_type") or ""),
            str(row.get("host") or ""),
            str(row.get("title") or "")[:70],
        )
    console.print(table)
    console.print(
        f"web: {len(rows)} hits · created {created} · review {review} · gate {gate}"
    )
