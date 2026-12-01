"""CLI progress for ``paperful search`` (optional; quiet for tests and --format json)."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Iterator

from rich.console import Console
from rich.markup import escape

from ..progress import Track, tracker


def _row_label(row: Any) -> str:
    host = str(row.get("host") or "")[:24]
    title = str(row.get("title") or row.get("url") or "")[:40]
    if host and title:
        return f"{host} · {title}"
    return host or title


@dataclass
class SearchPhase:
    quiet: bool = True
    progress: Any = field(default=None, repr=False)
    searx_task: Any = field(default=None, repr=False)
    probe_track: Track | None = field(default=None, repr=False)

    def searx_update(self, idx: int, total: int, query: str) -> None:
        if self.quiet or self.progress is None or self.searx_task is None:
            return
        q = query if len(query) <= 48 else query[:45] + "…"
        self.progress.update(
            self.searx_task,
            description=f"SearXNG · {idx}/{total} · {escape(q)}",
            completed=max(0, idx - 1),
        )

    def searx_done(self, raw: int, *, total_queries: int) -> None:
        if self.quiet or self.progress is None or self.searx_task is None:
            return
        self.progress.update(
            self.searx_task,
            completed=total_queries,
            description=f"SearXNG · {raw} raw URL(s)",
        )

    def ranking(self, raw: int) -> None:
        if self.quiet or self.progress is None or self.searx_task is None or raw <= 500:
            return
        self.progress.update(
            self.searx_task, description=f"Ranking {raw} hit(s)…", completed=None
        )


@contextmanager
def search_progress(
    console: Console, *, json_out: bool, query_count: int
) -> Iterator[SearchPhase]:
    if json_out:
        yield SearchPhase(quiet=True)
        return
    from .. import cli_runtime as cli_mod

    nq = max(1, int(query_count))
    with cli_mod._item_progress(json_out=json_out) as progress:
        searx_id = progress.add_task("SearXNG", total=nq)
        probe_track = tracker(progress, "Probing URLs", label=_row_label)
        yield SearchPhase(
            quiet=False,
            progress=progress,
            searx_task=searx_id,
            probe_track=probe_track,
        )


def search_preamble(
    console: Console,
    *,
    terms: list[str],
    filetype: str,
    max_hits: int,
    probe_on: bool,
    hosts: list[str],
    query_count: int,
    apply: bool,
    collection: str,
) -> None:
    q = " ".join(terms)
    if len(q) > 72:
        q = q[:69] + "…"
    host_note = ", ".join(hosts[:3]) + ("…" if len(hosts) > 3 else "") if hosts else "any"
    apply_note = f" · apply → {collection}" if apply and collection.strip() else ""
    console.print(
        f"Query: [bold]{escape(q)}[/] · filetype {filetype} · max {max_hits} · "
        f"probe {'on' if probe_on else 'off'} · hosts {escape(host_note)} · "
        f"{query_count} SearXNG quer{'y' if query_count == 1 else 'ies'}{apply_note}"
    )