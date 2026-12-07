"""``paperful wiki`` implementation."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.markup import escape

from .runreport import write_command_report


def _need_collection(console: Console, collection: list[str]) -> str:
    if not collection:
        console.print("[red]Give --collection / -C.[/]")
        raise typer.Exit(1)
    return collection[0]


def run_wiki_ingest(
    console: Console,
    *,
    collection: list[str],
    item: list[str],
    force: bool,
    dry_run: bool,
    stale: bool,
    limit: int | None,
    config: Path | None,
) -> None:
    from . import cli_runtime as cli_mod
    from .wiki.ingest import ingest_collection, wiki_items

    coll = _need_collection(console, collection)
    cfg = cli_mod._cfg(config)
    console.print(
        f"Wiki ingest [bold]{escape(coll)}[/] — compiling held PDFs into markdown"
    )
    with cli_mod._spinner("Reading the mirror…"):
        items = wiki_items(
            cfg,
            coll,
            keys=list(item) or None,
            limit=limit,
            stale=stale,
        )
    if dry_run:
        result = ingest_collection(
            cfg, coll, items=items, dry_run=True, force=force
        )
    else:
        with cli_mod._item_progress() as progress:
            result = ingest_collection(
                cfg,
                coll,
                items=items,
                force=force,
                track=cli_mod._track(progress, "Wiki ingest"),
            )
    console.print(
        f"Wiki ingest {escape(coll)}: wrote {result.wrote}, "
        f"skipped {result.skipped}, failed {result.failed}"
    )
    for reason in result.reasons[:20]:
        console.print(f"  {escape(reason)}")
    write_command_report(
        cfg,
        command="wiki",
        scope=coll,
        summary={
            "wrote": result.wrote,
            "skipped": result.skipped,
            "failed": result.failed,
        },
        items=[],
        flags={"dry_run": dry_run, "force": force, "limit": limit, "stale": stale},
    )
    if result.failed and not result.wrote:
        raise typer.Exit(1)


def run_wiki_status(
    console: Console,
    *,
    collection: list[str],
    config: Path | None,
) -> None:
    from . import cli_runtime as cli_mod
    from .wiki.pages import list_pages, wiki_root

    coll = _need_collection(console, collection)
    cfg = cli_mod._cfg(config)
    root = wiki_root(cfg, coll)
    if not root.is_dir():
        console.print(f"No wiki at {root}")
        raise typer.Exit(1)
    pages = list_pages(root)
    console.print(f"{root} · {len(pages)} pages")
    for rel in pages[:40]:
        console.print(f"  {rel}")


def run_wiki_show(
    console: Console,
    *,
    collection: list[str],
    page: str,
    config: Path | None,
) -> None:
    from . import cli_runtime as cli_mod
    from .wiki.pages import read_page, wiki_root

    coll = _need_collection(console, collection)
    cfg = cli_mod._cfg(config)
    found = read_page(wiki_root(cfg, coll), page)
    if found is None:
        console.print(f"[red]No page {escape(page)}[/]")
        raise typer.Exit(1)
    console.print(found.body.rstrip())


def run_wiki_grep(
    console: Console,
    *,
    collection: list[str],
    pattern: str,
    config: Path | None,
) -> None:
    import re

    from . import cli_runtime as cli_mod
    from .wiki.pages import list_pages, read_page, wiki_root

    coll = _need_collection(console, collection)
    cfg = cli_mod._cfg(config)
    root = wiki_root(cfg, coll)
    try:
        rx = re.compile(pattern)
    except re.error as exc:
        console.print(f"[red]Bad pattern: {escape(str(exc))}[/]")
        raise typer.Exit(1) from exc
    hits = 0
    for rel in list_pages(root):
        page = read_page(root, rel)
        if page is None:
            continue
        for i, line in enumerate(page.body.splitlines(), start=1):
            if rx.search(line):
                console.print(f"{rel}:{i}:{line}")
                hits += 1
    if hits == 0:
        raise typer.Exit(1)


def run_wiki_history(
    console: Console,
    *,
    collection: list[str],
    page: str,
    config: Path | None,
) -> None:
    from . import cli_runtime as cli_mod
    from .wiki.pages import normalize_rel, wiki_root

    coll = _need_collection(console, collection)
    cfg = cli_mod._cfg(config)
    rel = normalize_rel(page)
    hist = wiki_root(cfg, coll) / ".history"
    stem = Path(rel).stem
    parent = Path(rel).parent
    folder = hist / parent
    if not folder.is_dir():
        console.print("No history.")
        return
    rows = sorted(p.name for p in folder.iterdir() if p.is_file() and p.stem.startswith(stem))
    if not rows:
        console.print("No history.")
        return
    for name in rows[-40:]:
        console.print(str((parent / name).as_posix() if str(parent) != "." else name))


def run_wiki_lock(
    console: Console,
    *,
    collection: list[str],
    page: str,
    unlock: bool,
    config: Path | None,
) -> None:
    from . import cli_runtime as cli_mod
    from .wiki.pages import lock_page, wiki_root
    from .wiki.paths import append_log

    coll = _need_collection(console, collection)
    cfg = cli_mod._cfg(config)
    root = wiki_root(cfg, coll)
    ok = lock_page(root, page, locked=not unlock)
    if not ok:
        console.print(f"[red]No page {escape(page)}[/]")
        raise typer.Exit(1)
    append_log(root, f"{'unlock' if unlock else 'lock'} | {page}")
    console.print(f"{'Unlocked' if unlock else 'Locked'} {page}")


def run_wiki_health(
    console: Console,
    *,
    collection: list[str],
    config: Path | None,
    fmt: str = "text",
) -> None:
    from . import cli_runtime as cli_mod
    from .agent_json import envelope
    from .wiki.health import health_pack

    coll = _need_collection(console, collection)
    cfg = cli_mod._cfg(config)
    json_out = cli_mod._agent_json(fmt)
    pack = health_pack(cfg, coll)
    findings = list(pack.get("findings") or [])
    n = int((pack.get("counts") or {}).get("findings") or 0)
    payload = envelope(
        command="wiki health",
        summary={"findings": n, "pages": (pack.get("counts") or {}).get("pages")},
        items=findings,
        flags={"collection": coll},
    )
    if json_out:
        cli_mod._emit_agent(payload, json_out=True, human=lambda: None)
        return
    console.print(f"Wiki health: {n} findings")
    for row in findings:
        console.print(f"  {row.get('kind')} · {row.get('page')} {row.get('target') or ''}")
