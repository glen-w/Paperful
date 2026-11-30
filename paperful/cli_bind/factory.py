"""Signatures: factory run and factory continue."""

from __future__ import annotations

from pathlib import Path

import typer

from paperful.cli import console, factory_app
from paperful.cli_bind._shared import AgentFormatOpt, ConfigOpt


@factory_app.command("run")
def factory(
    prompt_words: list[str] | None = typer.Argument(
        None,
        help="Working-paper prompt words. Quote phrases. Optional when --prompt is set.",
    ),
    prompt: str | None = typer.Option(
        None,
        "--prompt",
        help="Plain-language prompt.",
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
    admit: str | None = typer.Option(
        None,
        "--admit",
        help="oa (default), all, auto, or oa,campus,author_site,scholar,scihub.",
    ),
    resume: str | None = typer.Option(
        None,
        "--resume",
        help="Resume an interrupted factory id without re-crawling finished stages.",
    ),
    skip_collect: bool = typer.Option(
        False,
        "--skip-collect",
        help="Build corpus from the collection as-is (no snowball, grey search, or PDF fetch).",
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
    simple: bool = typer.Option(
        False,
        "--simple",
        help="AI declaration: short Paperful sentence (default detail).",
    ),
    complete: bool = typer.Option(
        False,
        "--complete",
        help="AI declaration: list features and models (implies --generative if no scope).",
    ),
    generative: bool = typer.Option(
        False,
        "--generative",
        help="AI declaration scope: generative/depends features only.",
    ),
    all_llm: bool = typer.Option(
        False,
        "--all",
        help="AI declaration scope: every LLM-involved feature that ran.",
    ),
    config: Path | None = ConfigOpt,
    fmt: str = AgentFormatOpt,
) -> None:
    """Draft a working paper from held passages. Not a submission."""
    from paperful.factory_cmd import run_factory

    words: list[str] = []
    if prompt:
        words.append(prompt)
    words.extend(str(a) for a in (prompt_words or []) if str(a).strip())
    run_factory(
        console,
        prompt=words,
        collection=collection,
        config=config,
        fmt=fmt,
        gates=gates,
        admit=admit,
        style=style,
        csl=str(csl) if csl else None,
        resume=resume,
        library_only=skip_collect,
        declaration_simple=simple,
        declaration_complete=complete,
        declaration_generative=generative,
        declaration_all=all_llm,
    )


@factory_app.command("continue")
def factory_continue(
    factory_id: str = typer.Argument(..., help="Factory run id from cursor.json."),
    option: int | None = typer.Option(
        None,
        "--option",
        help="Option number from the menu. Optional when resuming a corpus/outline/claims gate.",
    ),
    style: str | None = typer.Option(None, "--style", help="Zotero CSL slug."),
    csl: Path | None = typer.Option(
        None,
        "--csl",
        help="Local .csl path.",
        exists=False,
        dir_okay=False,
    ),
    simple: bool = typer.Option(
        False,
        "--simple",
        help="AI declaration: short Paperful sentence.",
    ),
    complete: bool = typer.Option(
        False,
        "--complete",
        help="AI declaration: list features and models.",
    ),
    generative: bool = typer.Option(
        False,
        "--generative",
        help="AI declaration scope: generative/depends features only.",
    ),
    all_llm: bool = typer.Option(
        False,
        "--all",
        help="AI declaration scope: every LLM-involved feature that ran.",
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
        declaration_simple=simple,
        declaration_complete=complete,
        declaration_generative=generative,
        declaration_all=all_llm,
    )


@factory_app.command("list")
def factory_list(
    limit: int = typer.Option(20, "--limit", "-n", help="Max runs to display."),
    config: Path | None = ConfigOpt,
    fmt: str = AgentFormatOpt,
) -> None:
    """List recent factory runs and reconcile stale running cursors."""
    from paperful.factory_cmd import run_factory_list

    run_factory_list(console, config=config, fmt=fmt, limit=limit)


@factory_app.command("status")
def factory_status(
    factory_id: str = typer.Argument(..., help="Factory run id under state/factory/."),
    config: Path | None = ConfigOpt,
    fmt: str = AgentFormatOpt,
) -> None:
    """Show stage, deliverables, contract check, and timings for one factory run."""
    from paperful.factory_cmd import run_factory_status

    run_factory_status(console, factory_id=factory_id, config=config, fmt=fmt)
