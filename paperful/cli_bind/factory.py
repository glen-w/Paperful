"""Signatures: factory and factory continue."""

from __future__ import annotations

from pathlib import Path

import typer

from paperful.cli import factory_app, console
from paperful.cli_bind._shared import AgentFormatOpt, ConfigOpt


@factory_app.callback(
    invoke_without_command=True,
    context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
)
def factory(
    ctx: typer.Context,
    prompt: str | None = typer.Option(
        None,
        "--prompt",
        help="Plain-language prompt. Extra words after factory also count.",
    ),
    collection: list[str] = typer.Option(
        [],
        "--collection",
        "-C",
        help="Target collection. Created if missing. Required.",
    ),
    gates: str | None = typer.Option(
        None,
        "--gates",
        help="option (default), all, none, or a comma list.",
    ),
    style: str | None = typer.Option(
        None,
        "--style",
        help="Zotero CSL slug. Not a URL.",
    ),
    csl: Path | None = typer.Option(
        None,
        "--csl",
        help="Local .csl path. Not a URL.",
        exists=False,
        dir_okay=False,
    ),
    config: Path | None = ConfigOpt,
    fmt: str = AgentFormatOpt,
) -> None:
    """Draft a working paper from held passages. Not a submission."""
    if ctx.resilient_parsing or ctx.invoked_subcommand:
        return
    from paperful.factory_cmd import run_factory

    words = []
    if prompt:
        words.append(prompt)
    words.extend(str(a) for a in (ctx.args or []) if str(a).strip())
    run_factory(
        console,
        prompt=words,
        collection=collection,
        config=config,
        fmt=fmt,
        gates=gates,
        style=style,
        csl=str(csl) if csl else None,
    )


@factory_app.command("continue")
def factory_continue(
    factory_id: str = typer.Argument(..., help="Factory run id from cursor.json."),
    option: int = typer.Option(
        ...,
        "--option",
        help="Option number from the menu.",
    ),
    style: str | None = typer.Option(None, "--style", help="Zotero CSL slug."),
    csl: Path | None = typer.Option(
        None,
        "--csl",
        help="Local .csl path.",
        exists=False,
        dir_okay=False,
    ),
    config: Path | None = ConfigOpt,
    fmt: str = AgentFormatOpt,
) -> None:
    """Write the draft after picking an option."""
    from paperful.factory_cmd import run_factory_continue

    run_factory_continue(
        console,
        factory_id=factory_id,
        option=option,
        config=config,
        fmt=fmt,
        style=style,
        csl=str(csl) if csl else None,
    )
