"""Signatures: ``paperful wiki``."""

from __future__ import annotations

from pathlib import Path

import typer

from paperful.cli import console, wiki_app
from paperful.cli_bind._shared import AgentFormatOpt, ConfigOpt


@wiki_app.command("ingest")
def wiki_ingest(
    collection: list[str] = typer.Option(
        [],
        "--collection",
        "-C",
        help="Collection path (wiki slug). Required.",
    ),
    item: list[str] = typer.Option([], "--item", help="Item key (repeatable)."),
    force: bool = typer.Option(False, "--force", help="Rewrite unlocked pages."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Count items; write nothing."),
    stale: bool = typer.Option(
        False, "--stale", help="Only items whose fingerprint no longer matches the PDF text."
    ),
    limit: int | None = typer.Option(None, "--limit", "-n", help="At most this many items."),
    config: Path | None = ConfigOpt,
) -> None:
    """Compile held PDFs into ``state/wiki/<slug>/`` markdown."""
    from paperful.wiki_cmd import run_wiki_ingest

    run_wiki_ingest(
        console,
        collection=collection,
        item=item,
        force=force,
        dry_run=dry_run,
        stale=stale,
        limit=limit,
        config=config,
    )


@wiki_app.command("status")
def wiki_status(
    collection: list[str] = typer.Option([], "--collection", "-C"),
    config: Path | None = ConfigOpt,
) -> None:
    """List pages in the collection wiki."""
    from paperful.wiki_cmd import run_wiki_status

    run_wiki_status(console, collection=collection, config=config)


@wiki_app.command("show")
def wiki_show(
    page: str = typer.Argument(..., help="Page path under the wiki"),
    collection: list[str] = typer.Option([], "--collection", "-C"),
    config: Path | None = ConfigOpt,
) -> None:
    """Print one page body."""
    from paperful.wiki_cmd import run_wiki_show

    run_wiki_show(console, collection=collection, page=page, config=config)


@wiki_app.command("grep")
def wiki_grep(
    pattern: str = typer.Argument(..., help="Python regular expression"),
    collection: list[str] = typer.Option([], "--collection", "-C"),
    config: Path | None = ConfigOpt,
) -> None:
    """Search wiki markdown. No LLM."""
    from paperful.wiki_cmd import run_wiki_grep

    run_wiki_grep(console, collection=collection, pattern=pattern, config=config)


@wiki_app.command("history")
def wiki_history(
    page: str = typer.Argument(..., help="Page path under the wiki"),
    collection: list[str] = typer.Option([], "--collection", "-C"),
    config: Path | None = ConfigOpt,
) -> None:
    """List .history copies for a page."""
    from paperful.wiki_cmd import run_wiki_history

    run_wiki_history(console, collection=collection, page=page, config=config)


@wiki_app.command("lock")
def wiki_lock(
    page: str = typer.Argument(..., help="Page path under the wiki, e.g. sources/KEY.md"),
    collection: list[str] = typer.Option([], "--collection", "-C"),
    config: Path | None = ConfigOpt,
) -> None:
    """Stop ingest from overwriting this page."""
    from paperful.wiki_cmd import run_wiki_lock

    run_wiki_lock(
        console, collection=collection, page=page, unlock=False, config=config
    )


@wiki_app.command("unlock")
def wiki_unlock(
    page: str = typer.Argument(..., help="Page path under the wiki"),
    collection: list[str] = typer.Option([], "--collection", "-C"),
    config: Path | None = ConfigOpt,
) -> None:
    """Allow ingest to rewrite this page."""
    from paperful.wiki_cmd import run_wiki_lock

    run_wiki_lock(
        console, collection=collection, page=page, unlock=True, config=config
    )


@wiki_app.command("health")
def wiki_health(
    collection: list[str] = typer.Option([], "--collection", "-C"),
    config: Path | None = ConfigOpt,
    fmt: str = AgentFormatOpt,
) -> None:
    """Write a dry-run health pack (orphans, missing links). No rewrite."""
    from paperful.wiki_cmd import run_wiki_health

    run_wiki_health(console, collection=collection, config=config, fmt=fmt)
