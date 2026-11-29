"""``paperful factory`` implementation (CLI parses flags only)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import typer
from rich.console import Console
from rich.markup import escape

from .config import Config
from .factory.cite_render import render_styled
from .factory.collect import (
    CollectHooks,
    CollectResult,
    FactoryCollectError,
    FactoryCollectInterrupt,
    collect,
    result_from_card,
)
from .factory.cursor import (
    FactoryCursorError,
    create_run,
    load_cursor,
    set_stage,
    write_cursor,
)
from .factory.finish import (
    HYGIENE_STAGES,
    finish_draft,
    finish_step_order,
    next_finish_step,
)
from .factory.genre import auto_pick_option
from .factory.options import (
    FactoryOptionsError,
    load_option,
    propose_options,
    write_selection,
)
from .factory.preflight import FactoryPreflightError, preflight
from .factory.schemas import factory_dir, parse_gates
from .factory.strengthen import strengthen_outline
from .factory.write import FactoryWriteError, WriteResult, write_draft
from .runreport import write_command_report


def run_factory(
    console: Console,
    *,
    prompt: list[str],
    collection: list[str],
    config: Path | None,
    fmt: str,
    gates: str | None = None,
    admit: str | None = None,
    style: str | None = None,
    csl: str | None = None,
    option: int | None = None,
    resume: str | None = None,
    library_only: bool = False,
    hooks: CollectHooks | None = None,
    propose: Any = None,
    retrieve: Any = None,
    complete: Any = None,
    finish_steps: dict | None = None,
    records: dict | None = None,
    cite_runner: Any = None,
    retrieved_keys: set[str] | None = None,
    methods_passages: bool = False,
    unread: set[str] | None = None,
    public_dois: list[str] | None = None,
    backend: Any = None,
) -> None:
    from . import cli_runtime as cli_mod

    text = " ".join(p for p in prompt if p and str(p).strip()).strip()
    coll = (collection[0] if collection else "").strip()
    cfg = cli_mod._cfg(config)
    json_out = cli_mod._agent_json(fmt)
    cursor: dict[str, Any] | None = None
    if resume:
        try:
            cursor = load_cursor(cfg, resume)
        except FactoryCursorError as exc:
            console.print(f"[red]{escape(str(exc))}[/]")
            raise typer.Exit(1) from exc
        text = text or str(cursor.get("prompt") or "")
        coll = coll or str(cursor.get("collection") or "")
    try:
        if admit is not None:
            cfg.factory_admit = admit
        preflight(
            cfg,
            collection=coll,
            prompt=text,
            gates=gates,
            admit=admit,
            style=style,
            csl=csl,
        )
    except FactoryPreflightError as exc:
        console.print(f"[red]{escape(str(exc))}[/]")
        raise typer.Exit(exc.code) from exc

    skip_collect = False
    result: CollectResult | None = None
    if resume:
        assert cursor is not None
        factory_id = str(cursor.get("factory_id") or resume)
        card_path = factory_dir(cfg, factory_id) / "corpus.json"
        skip_collect = bool(
            cfg.factory_resume
            and card_path.is_file()
            and str(cursor.get("stage") or "")
            not in {"preflight", "collect", "collect_run"}
            and str(cursor.get("status") or "") != "interrupted"
        )
        if library_only and card_path.is_file():
            skip_collect = True
        if skip_collect:
            result = result_from_card(_load_json(card_path))
            console.print(
                f"factory {factory_id}: resume · skipped collect "
                f"(stage {cursor.get('stage') or '?'})"
            )
        if gates is None and cursor.get("gates"):
            gate_set = _gates_of(cursor)
        else:
            gate_set = parse_gates(gates if gates is not None else cfg.factory_gates)
    else:
        cursor = create_run(cfg, prompt=text, collection=coll)
        factory_id = str(cursor["factory_id"])
        gate_set = parse_gates(gates if gates is not None else cfg.factory_gates)
    try:
        if not skip_collect:
            if library_only:
                from .factory.collect import collect_library

                cursor = set_stage(cfg, cursor, stage="collect", status="running")
                console.print(f"factory {factory_id}: library-only corpus {coll}")
                result = collect_library(
                    cfg,
                    prompt=text,
                    collection=coll,
                    factory_id=factory_id,
                    backend=backend,
                    hooks=hooks or CollectHooks(),
                )
            else:
                cursor = set_stage(cfg, cursor, stage="collect")
                console.print(f"factory {factory_id}: collect {coll}")
                result = collect(
                    cfg,
                    prompt=text,
                    collection=coll,
                    factory_id=factory_id,
                    backend=backend,
                    hooks=hooks or CollectHooks(),
                )
        assert result is not None
        console.print(
            f"factory {factory_id}: corpus · {len(result.held)} PDFs, "
            f"{len(result.held_no_file)} metadata-only, "
            f"{len(result.indexed_keys)} indexed"
        )
        if result.grey and str(result.grey) != "skipped":
            console.print(f"factory {factory_id}: collect · grey {result.grey}")
        if result.grey_reason:
            console.print(
                f"[dim]factory {factory_id}: collect · {escape(result.grey_reason)}[/]"
            )
        for note in result.notes or []:
            if str(note).startswith(("queries:", "snowball", "fingerprint")):
                console.print(f"[dim]factory {factory_id}: collect · {note}[/]")
        cursor = set_stage(
            cfg,
            cursor,
            stage="options",
            fingerprint=result.fingerprint,
            paths={
                "corpus": str(factory_dir(cfg, factory_id) / "corpus.json"),
                "queries": str(factory_dir(cfg, factory_id) / "queries.json"),
            },
            skipped=result.grey_reason or None,
        )
        cursor["gates"] = sorted(gate_set)
        write_cursor(cfg, cursor)
        if "corpus" in gate_set and not skip_collect:
            cursor = set_stage(
                cfg,
                cursor,
                stage="needs_human",
                status="needs_human",
                note="resume_after:corpus",
            )
            cursor["resume_after"] = "corpus"
            cursor["gates"] = sorted(gate_set)
            write_cursor(cfg, cursor)
            _report(cfg, factory_id, coll, cursor, result)
            console.print(
                f"factory {factory_id}: corpus ready; "
                f"`paperful factory continue {factory_id}`"
            )
            raise typer.Exit(0)
        keys = retrieved_keys
        if keys is None:
            from .factory.enrich import indexed_keys

            try:
                keys = indexed_keys(cfg, coll)
            except Exception:
                keys = set()
            held = set(result.held or [])
            unread = set(result.held_no_file or [])
            if held:
                keys = (keys & held) or held
            elif not keys:
                keys = set(result.new_parents) | set(result.indexed_keys or [])
            keys -= unread
        methods = methods_passages or bool(result.methods_passages)
        corpus = result.as_card()
        console.print(
            f"factory {factory_id}: options · validating against "
            f"{len(keys)} retrieved keys"
        )

        def _options_log(msg: str) -> None:
            console.print(f"factory {factory_id}: {msg}")

        with cli_mod._spinner("Thinking…"):
            proposed = propose_options(
                cfg,
                factory_id=factory_id,
                corpus=corpus,
                retrieved_keys=keys,
                methods_passages=methods,
                propose=propose,
                retrieve_fn=retrieve or _live_retrieve(cfg),
                prompt=text,
                on_log=_options_log,
            )
        console.print(
            f"factory {factory_id}: options · {len(proposed.survivors)} survivors, "
            f"{len(proposed.dropped)} dropped"
        )
        for opt in proposed.survivors:
            nkeys = len(opt.get("allowed_keys") or [])
            console.print(
                f"  [{opt.get('option_id')}] {opt.get('title')} "
                f"({opt.get('approach')}, {nkeys} keys)"
            )
        dropped_audit = factory_dir(cfg, factory_id) / "options" / "dropped.jsonl"
        if dropped_audit.is_file():
            console.print(f"[dim]Options audit: {dropped_audit}[/]")
    except FactoryCollectInterrupt as exc:
        console.print(f"[yellow]{escape(str(exc))}[/]")
        raise typer.Exit(exc.code) from exc
    except FactoryCollectError as exc:
        console.print(f"[red]{escape(str(exc))}[/]")
        raise typer.Exit(exc.code) from exc
    except FactoryOptionsError as exc:
        console.print(f"[red]{escape(str(exc))}[/]")
        raise typer.Exit(exc.code) from exc

    min_options = 2 if "option" in gate_set else 1
    if len(proposed.survivors) < min_options:
        cursor = set_stage(
            cfg,
            cursor,
            stage="needs_human",
            status="needs_human",
            note="fewer than two options survived the validator",
        )
        _report(cfg, factory_id, coll, cursor, result, extra={"options": 0})
        console.print(f"factory {factory_id}: needs_human (corpus card only; no draft)")
        if proposed.dropped:
            console.print("[dim]Options dropped:[/]")
            for row in proposed.dropped[:20]:
                console.print(f"  [dim]{escape(row)}[/]")
        raise typer.Exit(0)

    if "option" in gate_set and option is None:
        cursor = set_stage(
            cfg,
            cursor,
            stage="needs_human",
            status="needs_human",
            paths={"options": str(factory_dir(cfg, factory_id) / "options")},
        )
        _report(
            cfg,
            factory_id,
            coll,
            cursor,
            result,
            extra={"options": len(proposed.survivors)},
        )
        console.print(
            f"factory {factory_id}: pick an option, then "
            f"`paperful factory continue {factory_id} --option N`"
        )
        for opt in proposed.survivors:
            console.print(
                f"  {opt['option_id']}. {opt.get('title')} ({opt.get('approach')})"
            )
        if json_out:
            from .agent_json import envelope

            payload = envelope(
                command="factory",
                summary={"status": "needs_human", "options": len(proposed.survivors)},
                items=proposed.survivors,
                paths={"factory": str(factory_dir(cfg, factory_id))},
                flags={"gates": sorted(gate_set)},
                exit_code=0,
            )
            cli_mod._emit_agent(payload, json_out=True, human=lambda: None)
        raise typer.Exit(0)

    pick = option
    if pick is None:
        chosen = auto_pick_option(proposed.survivors, text)
        pick = int(chosen["option_id"])
        console.print(f"factory {factory_id}: options · auto-pick {pick}")
    _continue_body(
        console,
        cfg,
        factory_id=factory_id,
        option_id=pick,
        fmt=fmt,
        style=style,
        csl=csl,
        retrieve=retrieve,
        complete=complete,
        finish_steps=finish_steps,
        records=records,
        cite_runner=cite_runner,
        unread=unread,
        public_dois=public_dois,
        fingerprint=result.fingerprint,
        json_out=json_out,
    )


def run_factory_continue(
    console: Console,
    *,
    factory_id: str,
    option: int | None,
    config: Path | None,
    fmt: str,
    style: str | None = None,
    csl: str | None = None,
    retrieve: Any = None,
    complete: Any = None,
    finish_steps: dict | None = None,
    records: dict | None = None,
    cite_runner: Any = None,
    unread: set[str] | None = None,
    public_dois: list[str] | None = None,
    live_fingerprint: str | None = None,
) -> None:
    from . import cli_runtime as cli_mod

    cfg = cli_mod._cfg(config)
    json_out = cli_mod._agent_json(fmt)
    try:
        cursor = load_cursor(cfg, factory_id)
    except FactoryCursorError as exc:
        console.print(f"[red]{escape(str(exc))}[/]")
        raise typer.Exit(1) from exc
    resume_after = str(cursor.get("resume_after") or "")
    if resume_after == "corpus":
        run_factory(
            console,
            prompt=[],
            collection=[],
            config=config,
            fmt=fmt,
            gates=",".join(str(g) for g in (cursor.get("gates") or [])),
            style=style,
            csl=csl,
            resume=factory_id,
            retrieve=retrieve,
            complete=complete,
            finish_steps=finish_steps,
            records=records,
            cite_runner=cite_runner,
            unread=unread,
            public_dois=public_dois,
        )
        return
    pick = option
    sel_path = factory_dir(cfg, factory_id) / "selection.json"
    if pick is None and sel_path.is_file():
        pick = int(_load_json(sel_path).get("option_id") or 0) or None
    if pick is None:
        console.print("[red]factory continue needs --option N[/]")
        raise typer.Exit(2)
    _continue_body(
        console,
        cfg,
        factory_id=factory_id,
        option_id=int(pick),
        fmt=fmt,
        style=style,
        csl=csl,
        retrieve=retrieve,
        complete=complete,
        finish_steps=finish_steps,
        records=records,
        cite_runner=cite_runner,
        unread=unread,
        public_dois=public_dois,
        fingerprint=str(cursor.get("fingerprint") or ""),
        json_out=json_out,
        check_live=True,
        live_fingerprint=live_fingerprint,
    )


def _continue_body(
    console: Console,
    cfg: Config,
    *,
    factory_id: str,
    option_id: int,
    fmt: str,
    style: str | None,
    csl: str | None,
    retrieve: Any,
    complete: Any,
    finish_steps: dict | None,
    records: dict | None,
    cite_runner: Any,
    unread: set[str] | None,
    public_dois: list[str] | None,
    fingerprint: str,
    json_out: bool,
    check_live: bool = False,
    live_fingerprint: str | None = None,
) -> None:
    from . import cli_runtime as cli_mod

    try:
        cursor = load_cursor(cfg, factory_id)
        stored = str(cursor.get("fingerprint") or "")
        if fingerprint and stored and stored != fingerprint:
            console.print("[red]stale library fingerprint; refuse continue[/]")
            raise typer.Exit(1)
        if check_live:
            from .factory.enrich import indexed_keys, live_collection_fingerprint

            coll = str(cursor.get("collection") or "")
            live = live_fingerprint
            if live is None:
                observed = indexed_keys(cfg, coll)
                live = live_collection_fingerprint(cfg, coll) if observed else stored
            if stored and live and stored != live:
                draft_path = factory_dir(cfg, factory_id) / "paper" / "draft.md"
                interrupted_write = (
                    str(cursor.get("stage") or "") == "write"
                    and not draft_path.is_file()
                )
                if interrupted_write:
                    console.print(
                        f"factory {factory_id}: fingerprint moved; "
                        "write had not flushed a draft — adopting live"
                    )
                    cursor["fingerprint"] = live
                    write_cursor(cfg, cursor)
                    fingerprint = str(live)
                else:
                    console.print(
                        "[red]stale library fingerprint; refuse continue[/]"
                    )
                    raise typer.Exit(1)
        option = load_option(cfg, factory_id, option_id)
        console.print(
            f"factory {factory_id}: continue · option {option_id} — "
            f"{escape(str(option.get('title') or 'untitled'))} "
            f"({option.get('approach')})"
        )
        sel_path = factory_dir(cfg, factory_id) / "selection.json"
        resume_after = str(cursor.get("resume_after") or "")
        if not sel_path.is_file() or resume_after not in {"outline", "claims"}:
            write_selection(
                cfg,
                factory_id=factory_id,
                option=option,
                fingerprint=str(cursor.get("fingerprint") or fingerprint),
                public_metadata_dois=public_dois,
            )
        gate_set = _gates_of(cursor) or parse_gates(cfg.factory_gates)
        draft_path = factory_dir(cfg, factory_id) / "paper" / "draft.md"
        stage_name = str(cursor.get("stage") or "")
        interrupted_finish = stage_name in HYGIENE_STAGES and draft_path.is_file()
        finish_progress = str(cursor.get("finish_step") or "")
        legacy_skip_all_finish = interrupted_finish and not finish_progress
        if interrupted_finish:
            work_path = draft_path.parent / "draft.work.md"
            if work_path.is_file():
                import shutil

                shutil.copyfile(work_path, draft_path)
            if finish_progress:
                console.print(
                    f"factory {factory_id}: resume · hygiene from {finish_progress}"
                )
            elif legacy_skip_all_finish:
                console.print(
                    f"[yellow]factory {factory_id}: write · reusing draft; "
                    f"hygiene skipped (no finish_step on cursor)[/]"
                )
        skip_strengthen = (
            resume_after in {"outline", "claims"} or interrupted_finish
        )
        if not skip_strengthen:
            cursor = set_stage(cfg, cursor, stage="strengthen", status="running")
            console.print(f"factory {factory_id}: strengthen")
            option = strengthen_outline(
                cfg,
                factory_id=factory_id,
                option=option,
                fingerprint=str(cursor.get("fingerprint") or fingerprint),
            )
            nkeys = len(option.get("allowed_keys") or [])
            console.print(
                f"factory {factory_id}: strengthen · "
                f"{len(option.get('sections') or [])} sections, {nkeys} allowed keys"
            )
            if "outline" in gate_set:
                cursor = set_stage(
                    cfg,
                    cursor,
                    stage="needs_human",
                    status="needs_human",
                    note="resume_after:outline",
                )
                cursor["resume_after"] = "outline"
                cursor["gates"] = sorted(gate_set)
                write_cursor(cfg, cursor)
                console.print(
                    f"factory {factory_id}: outline ready; "
                    f"`paperful factory continue {factory_id}`"
                )
                raise typer.Exit(0)
        if not cfg.factory_write:
            cursor = set_stage(cfg, cursor, stage="done", status="done")
            raise typer.Exit(0)
        skip_write = (
            resume_after == "claims" and draft_path.is_file()
        ) or interrupted_finish
        if not skip_write and (retrieve is None or complete is None):
            complete = complete or _live_complete(cfg)
            retrieve = retrieve or _live_retrieve(cfg)

        if skip_write:
            if not interrupted_finish:
                console.print(
                    f"factory {factory_id}: write · skipped (claims gate); "
                    f"reusing {draft_path}"
                )
            written = WriteResult(
                draft_path=draft_path,
                dropped_path=draft_path.parent / "dropped.md",
                cites_path=draft_path.parent / "cites.jsonl",
            )
        else:
            cursor = set_stage(cfg, cursor, stage="write")
            nsections = len(option.get("sections") or [])
            console.print(
                f"factory {factory_id}: write · sections (0/{nsections})"
            )

            def _write_section(
                heading: str, index: int, total: int, stats: dict[str, int]
            ) -> None:
                if stats.get("phase") == "start":
                    console.print(
                        f"factory {factory_id}: write · section {index}/{total} "
                        f"· {heading} — drafting "
                        f"({stats.get('keys', 0)} keys)"
                    )
                    return
                if stats.get("phase") == "qa":
                    console.print(
                        f"factory {factory_id}: write · section {index}/{total} "
                        f"· {heading} — QA retrieve"
                    )
                    return
                if stats.get("omitted"):
                    console.print(
                        f"factory {factory_id}: write · section {index}/{total} "
                        f"· {heading} — omitted (no passages)"
                    )
                else:
                    console.print(
                        f"factory {factory_id}: write · section {index}/{total} "
                        f"· {heading} — {stats.get('kept', 0)} kept, "
                        f"{stats.get('dropped', 0)} dropped, "
                        f"{stats.get('passages', 0)} passages"
                    )

            if unread is None:
                card_path = factory_dir(cfg, factory_id) / "corpus.json"
                if card_path.is_file():
                    unread = set(_load_json(card_path).get("held_no_file") or [])
            written = write_draft(
                cfg,
                factory_id=factory_id,
                option=option,
                selection=_load_json(factory_dir(cfg, factory_id) / "selection.json"),
                retrieve=retrieve,
                complete=complete,
                unread=unread,
                records=records,
                on_section=_write_section,
            )
            console.print(
                f"factory {factory_id}: write · draft — {written.kept} sentences kept, "
                f"{written.dropped} dropped, {len(written.cites)} cites"
            )
            cursor = set_stage(
                cfg, cursor, stage="write", paths={"draft": str(written.draft_path)}
            )
        if cfg.factory_hygiene and not legacy_skip_all_finish:
            stop = (
                "claim_check"
                if "claims" in gate_set and resume_after != "claims"
                else None
            )
            skip = "cite_support" if resume_after == "claims" else None
            if finish_progress and not skip:
                skip = next_finish_step(
                    finish_progress, order=finish_step_order(cfg)
                )
            profile = str(cfg.factory_finish_profile or "full").strip().lower()
            order = finish_step_order(cfg)
            console.print(
                f"factory {factory_id}: hygiene · {len(order)} steps "
                f"(profile {profile})"
            )
            if finish_progress and skip:
                console.print(
                    f"factory {factory_id}: hygiene · resume after {finish_progress}"
                )
            last_pipeline: dict[str, str | None] = {"phase": None}

            def _hygiene_step(
                step: str, phase: str, event: str, detail: str = ""
            ) -> None:
                if event == "start":
                    if last_pipeline.get("phase") != phase:
                        console.print(f"factory {factory_id}: —— {phase} ——")
                    console.print(f"factory {factory_id}: {phase} · {step}")
                    if last_pipeline.get("phase") != phase:
                        cur = load_cursor(cfg, factory_id)
                        cur = set_stage(cfg, cur, stage=phase, status="running")
                        write_cursor(cfg, cur)
                        last_pipeline["phase"] = phase
                elif event == "done":
                    line = f"factory {factory_id}: {phase} · {step} — done"
                    if detail:
                        line += f" ({detail})"
                    console.print(f"[dim]{line}[/]")
                elif event == "skipped":
                    line = f"factory {factory_id}: {phase} · {step} — skipped"
                    if detail:
                        line += f" ({escape(detail[:120])})"
                    console.print(f"[yellow]{line}[/]")
                if event in {"done", "skipped"}:
                    cur = load_cursor(cfg, factory_id)
                    cur["finish_step"] = step
                    write_cursor(cfg, cur)

            finished = finish_draft(
                cfg,
                factory_id=factory_id,
                option=option,
                selection=_load_json(factory_dir(cfg, factory_id) / "selection.json"),
                steps=finish_steps,
                stop_after=stop,
                skip_until=skip,
                style=style,
                prompt=str(cursor.get("prompt") or ""),
                retrieve=retrieve,
                complete=complete,
                records=records,
                on_step=_hygiene_step,
            )
            if stop == "claim_check":
                cursor = set_stage(
                    cfg,
                    cursor,
                    stage="needs_human",
                    status="needs_human",
                    note="resume_after:claims",
                )
                cursor["resume_after"] = "claims"
                cursor["gates"] = sorted(gate_set)
                write_cursor(cfg, cursor)
                console.print(
                    f"factory {factory_id}: claims checked; "
                    f"`paperful factory continue {factory_id}`"
                )
                raise typer.Exit(0)
            del finished
        elif not cfg.factory_hygiene:
            console.print(f"factory {factory_id}: hygiene · disabled (config)")
        cursor = load_cursor(cfg, factory_id)
        cursor.pop("finish_step", None)
        cursor = set_stage(cfg, cursor, stage="cite")
        style_label = style or cfg.factory_style or "default"
        console.print(f"factory {factory_id}: cite · style {style_label}")
        cited = render_styled(
            cfg,
            factory_id=factory_id,
            records=records,
            csl=csl or (str(cfg.factory_csl) if cfg.factory_csl else None),
            style=style,
            runner=cite_runner,
        )
        if cited.styled_path:
            console.print(f"factory {factory_id}: cite · done — {cited.styled_path}")
        elif cited.skipped:
            console.print(
                f"[yellow]factory {factory_id}: cite · skipped "
                f"({escape(cited.skipped)})[/]"
            )
        cursor = set_stage(cfg, cursor, stage="done", status="done")
        _report(
            cfg,
            factory_id,
            str(cursor.get("collection") or ""),
            cursor,
            None,
            extra={"kept": written.kept, "dropped": written.dropped},
        )
        paper = factory_dir(cfg, factory_id) / "paper"
        console.print(f"factory {factory_id}: done · {paper / 'draft.md'}")
        if (paper / "draft.styled.md").is_file():
            console.print(f"factory {factory_id}: done · {paper / 'draft.styled.md'}")
        if (paper / "draft.plain.md").is_file():
            console.print(f"factory {factory_id}: done · {paper / 'draft.plain.md'}")
        if json_out:
            from .agent_json import envelope

            payload = envelope(
                command="factory",
                summary={"status": "done", "factory_id": factory_id},
                items=[],
                paths={"factory": str(factory_dir(cfg, factory_id))},
                flags={},
                exit_code=0,
            )
            cli_mod._emit_agent(payload, json_out=True, human=lambda: None)
    except FactoryOptionsError as exc:
        console.print(f"[red]{escape(str(exc))}[/]")
        raise typer.Exit(exc.code) from exc
    except FactoryCursorError as exc:
        console.print(f"[red]{escape(str(exc))}[/]")
        raise typer.Exit(1) from exc
    except FactoryWriteError as exc:
        console.print(f"[red]{escape(str(exc))}[/]")
        raise typer.Exit(exc.code) from exc


def _live_complete(cfg: Config) -> Any:  # pragma: no cover
    from .llm import get_client
    from .llm.client import ChatRequest, chat, ctx_tokens_for
    from .peer_review_llm import strip_fences

    client = get_client(cfg)

    def complete(prompt: str, _client=client) -> str:
        import re

        request = ChatRequest(
            model=cfg.llm_model,
            messages=({"role": "user", "content": prompt},),
            timeout_seconds=float(cfg.llm_timeout_s or 120),
            temperature=0.2,
            json_mode=False,
            think=False,
            num_ctx=ctx_tokens_for(
                prompt, max_num_ctx=int(cfg.llm_max_num_ctx or 32768)
            ),
        )
        from .cli_runtime import _spinner

        with _spinner("Thinking…"):
            raw = chat(_client, request)
        raw = re.sub(r"<think>.*?</think>", "", raw or "", flags=re.S)
        return strip_fences(raw)

    return complete


def _live_retrieve(cfg: Config) -> Any:  # pragma: no cover
    from .factory.options import cover_key_cap
    from .rag.retrieve import search

    def _retrieve(query: str, keys: list[str]) -> list[dict[str, Any]]:
        n = len(keys or [])
        want = cover_key_cap(n, cfg) if n else int(cfg.rag_top_k or 10)
        k = max(int(cfg.rag_top_k or 10), want)
        hits = search(cfg, query, k=k, keys=set(keys) if keys else None)
        rows: list[dict[str, Any]] = []
        for h in hits:
            source = str(getattr(h, "source", "") or "")
            pages = str(getattr(h, "pages", "") or "").strip()
            if not pages:
                pages = "abstract" if source == "abstract" else "body"
            rows.append(
                {
                    "item_key": getattr(h, "item_key", ""),
                    "pages": pages,
                    "source": source,
                    "text": getattr(h, "text", "") or "",
                    "year": getattr(h, "year", None),
                }
            )
        return rows

    return _retrieve


def _gates_of(cursor: dict[str, Any]) -> frozenset[str]:
    stored = cursor.get("gates")
    if isinstance(stored, list) and stored:
        return parse_gates(",".join(str(x) for x in stored))
    if isinstance(stored, str) and stored.strip():
        return parse_gates(stored)
    return frozenset()


def _load_json(path: Path) -> dict[str, Any]:
    import json

    return json.loads(path.read_text(encoding="utf-8"))


def _report(
    cfg: Config,
    factory_id: str,
    collection: str,
    cursor: dict[str, Any],
    result: CollectResult | None,
    extra: dict[str, Any] | None = None,
) -> None:
    summary = {
        "factory_id": factory_id,
        "status": cursor.get("status"),
        "stage": cursor.get("stage"),
    }
    if extra:
        summary.update(extra)
    if result is not None:
        summary.update(result.as_card()["counts"])
    write_command_report(
        cfg,
        command="factory",
        scope=collection or factory_id,
        summary=summary,
        items=[],
        flags={"enabled": cfg.factory_enabled},
        extra_paths={"factory": str(factory_dir(cfg, factory_id))},
    )
