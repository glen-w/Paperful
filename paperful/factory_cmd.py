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
    list_factory_runs,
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
from .factory.genre import auto_pick_option, prompt_genre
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
    declaration_simple: bool = False,
    declaration_complete: bool = False,
    declaration_generative: bool = False,
    declaration_all: bool = False,
) -> None:
    from . import cli_runtime as cli_mod
    from .factory.declaration import DeclarationFlagError, resolve_declaration_mode

    text = " ".join(p for p in prompt if p and str(p).strip()).strip()
    coll = (collection[0] if collection else "").strip()
    try:
        resolve_declaration_mode(
            simple=declaration_simple,
            complete=declaration_complete,
            generative=declaration_generative,
            all_llm=declaration_all,
        )
    except DeclarationFlagError as exc:
        console.print(f"[red]{escape(str(exc))}[/]")
        raise typer.Exit(2) from exc
    cfg = cli_mod._cfg(config)
    flipped = [
        str(row.get("factory_id") or "")
        for row in list_factory_runs(cfg, reconcile=True, limit=50)
        if row.get("stale_reconciled")
    ]
    if flipped:
        console.print(
            f"factory: reconciled {len(flipped)} stale running "
            f"cursor{'s' if len(flipped) != 1 else ''} to aborted"
        )
    json_out = cli_mod._agent_json(fmt)

    try:
        decl_detail, decl_scope = resolve_declaration_mode(
            simple=declaration_simple,
            complete=declaration_complete,
            generative=declaration_generative,
            all_llm=declaration_all,
            default_detail=str(getattr(cfg, "factory_declaration_detail", "simple")),
            default_scope=str(getattr(cfg, "factory_declaration_scope", "") or ""),
        )
    except DeclarationFlagError as exc:
        console.print(f"[red]{escape(str(exc))}[/]")
        raise typer.Exit(2) from exc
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
            library_only=library_only,
            backend=backend,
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
    assert cursor is not None
    cursor["declaration_detail"] = decl_detail
    cursor["declaration_scope"] = decl_scope
    write_cursor(cfg, cursor)
    import time as _time

    from .factory.schemas import utc_now as _utc_now

    front_timings: dict[str, float] = dict((cursor or {}).get("stage_timings") or {})
    try:
        if not skip_collect:
            t_col = _time.monotonic()
            if library_only:
                from .factory.collect import collect_library

                cursor = set_stage(cfg, cursor, stage="collect", status="running")
                console.print(
                    f"factory {factory_id}: library-only corpus {coll} "
                    f"[dim]@ {_utc_now()}[/]"
                )
                result = collect_library(
                    cfg,
                    prompt=text,
                    collection=coll,
                    factory_id=factory_id,
                    backend=backend,
                    hooks=hooks or CollectHooks(),
                )
            else:
                cursor = set_stage(cfg, cursor, stage="collect", status="running")
                console.print(
                    f"factory {factory_id}: collect {coll} [dim]@ {_utc_now()}[/]"
                )
                result = collect(
                    cfg,
                    prompt=text,
                    collection=coll,
                    factory_id=factory_id,
                    backend=backend,
                    hooks=hooks or CollectHooks(),
                )
            front_timings.update(result.stage_timings or {})
            front_timings["collect_s"] = round(_time.monotonic() - t_col, 3)
        assert result is not None
        if result.collection:
            coll = result.collection
            cursor["collection"] = coll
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
        cursor["stage_timings"] = dict(front_timings)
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
            keys -= set(result.excluded_synthetic_keys or [])
            if not result.deduplicated_keys and keys:
                from .factory.enrich import deduplicate_corpus_records
                from .fsio import atomic_write_json

                dedup_map, _dedup_warns = deduplicate_corpus_records(
                    cfg, sorted(keys), records=records
                )
                if dedup_map:
                    dup_set = set(dedup_map)
                    result.deduplicated_keys = dict(sorted(dedup_map.items()))
                    result.held = [k for k in result.held if k not in dup_set]
                    result.held_no_file = [
                        k for k in result.held_no_file if k not in dup_set
                    ]
                    result.new_parents = [
                        k for k in result.new_parents if k not in dup_set
                    ]
                    atomic_write_json(
                        factory_dir(cfg, factory_id) / "corpus.json",
                        result.as_card(),
                    )
            keys -= set(result.deduplicated_keys or {})
        if result.deduplicated_keys:
            from .fsio import atomic_write_text

            paper_dir = factory_dir(cfg, factory_id) / "paper"
            paper_dir.mkdir(parents=True, exist_ok=True)
            notes_p = paper_dir / "notes.md"
            prev_n = notes_p.read_text(encoding="utf-8") if notes_p.is_file() else ""
            dedup_lines = [
                f"deduplicated:{dk}->{ck}"
                for dk, ck in sorted(result.deduplicated_keys.items())
                if f"deduplicated:{dk}->{ck}" not in prev_n
            ]
            if dedup_lines:
                atomic_write_text(notes_p, prev_n + "\n".join(dedup_lines) + "\n")
        methods = methods_passages or bool(result.methods_passages)
        corpus = result.as_card()
        console.print(
            f"factory {factory_id}: options · validating against "
            f"{len(keys)} retrieved keys [dim]@ {_utc_now()}[/]"
        )

        def _options_log(msg: str) -> None:
            console.print(f"factory {factory_id}: {msg}")

        if records is None and propose is None and retrieve is None and keys:
            from .factory.cite_render import hydrate_missing_metadata

            records = hydrate_missing_metadata(
                cfg,
                sorted(keys)[:80],
                run_root=factory_dir(cfg, factory_id),
                allow_network=True,
            )

        t_opt = _time.monotonic()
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
                records=records,
                on_log=_options_log,
            )
        front_timings["options_s"] = round(_time.monotonic() - t_opt, 3)
        cursor["stage_timings"] = dict(front_timings)
        write_cursor(cfg, cursor)
        console.print(
            f"factory {factory_id}: options · {len(proposed.survivors)} survivors, "
            f"{len(proposed.dropped)} dropped "
            f"[dim](+{front_timings['options_s']:.1f}s)[/]"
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
        pool = list(proposed.survivors)
        if prompt_genre(text) == "review":
            preferred = [
                opt
                for opt in pool
                if str(opt.get("approach") or "").strip().lower()
                in {"review", "policy"}
            ]
            if not preferred:
                cursor = set_stage(
                    cfg,
                    cursor,
                    stage="needs_human",
                    status="needs_human",
                    note="resume_after: options_genre",
                )
                cursor["resume_after"] = "options_genre"
                cursor["gates"] = sorted(gate_set)
                write_cursor(cfg, cursor)
                _report(
                    cfg,
                    factory_id,
                    coll,
                    cursor,
                    result,
                    extra={"options": len(proposed.survivors)},
                )
                console.print(
                    f"factory {factory_id}: needs_human "
                    "(no review outline survived; no draft)"
                )
                if proposed.dropped:
                    console.print("[dim]Options dropped:[/]")
                    for row in proposed.dropped[:20]:
                        console.print(f"  [dim]{escape(row)}[/]")
                raise typer.Exit(0)
            pool = preferred
        chosen = auto_pick_option(pool, text)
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
        declaration_detail=decl_detail,
        declaration_scope=decl_scope,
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
    declaration_simple: bool = False,
    declaration_complete: bool = False,
    declaration_generative: bool = False,
    declaration_all: bool = False,
) -> None:
    from . import cli_runtime as cli_mod
    from .factory.declaration import DeclarationFlagError, resolve_declaration_mode

    try:
        resolve_declaration_mode(
            simple=declaration_simple,
            complete=declaration_complete,
            generative=declaration_generative,
            all_llm=declaration_all,
        )
    except DeclarationFlagError as exc:
        console.print(f"[red]{escape(str(exc))}[/]")
        raise typer.Exit(2) from exc
    cfg = cli_mod._cfg(config)
    json_out = cli_mod._agent_json(fmt)
    try:
        cursor = load_cursor(cfg, factory_id)
    except FactoryCursorError as exc:
        console.print(f"[red]{escape(str(exc))}[/]")
        raise typer.Exit(1) from exc
    try:
        decl_detail, decl_scope = resolve_declaration_mode(
            simple=declaration_simple,
            complete=declaration_complete,
            generative=declaration_generative,
            all_llm=declaration_all,
            default_detail=str(
                cursor.get("declaration_detail")
                or getattr(cfg, "factory_declaration_detail", "simple")
            ),
            default_scope=str(
                cursor.get("declaration_scope")
                if "declaration_scope" in cursor
                else getattr(cfg, "factory_declaration_scope", "") or ""
            ),
        )
    except DeclarationFlagError as exc:
        console.print(f"[red]{escape(str(exc))}[/]")
        raise typer.Exit(2) from exc
    cursor["declaration_detail"] = decl_detail
    cursor["declaration_scope"] = decl_scope
    write_cursor(cfg, cursor)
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
            declaration_simple=declaration_simple,
            declaration_complete=declaration_complete,
            declaration_generative=declaration_generative,
            declaration_all=declaration_all,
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
        declaration_detail=decl_detail,
        declaration_scope=decl_scope,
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
    declaration_detail: str | None = None,
    declaration_scope: str | None = None,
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
                    console.print("[red]stale library fingerprint; refuse continue[/]")
                    raise typer.Exit(1)
        import time

        from .factory.schemas import utc_now as _utc_now

        body_t0 = time.monotonic()
        stage_timings: dict[str, float] = dict(cursor.get("stage_timings") or {})
        option = load_option(cfg, factory_id, option_id)
        console.print(
            f"factory {factory_id}: continue · option {option_id} — "
            f"{escape(str(option.get('title') or 'untitled'))} "
            f"({option.get('approach')})"
        )
        run_root = factory_dir(cfg, factory_id)
        card_blob: dict[str, Any] = {}
        if (run_root / "corpus.json").is_file():
            try:
                card_blob = _load_json(run_root / "corpus.json")
            except Exception:
                card_blob = {}
        eff_pub_dois = (
            list(public_dois)
            if public_dois is not None
            else list(card_blob.get("public_metadata_dois") or [])
        )
        eff_pub_keys = list(card_blob.get("public_metadata_keys") or [])
        sel_path = run_root / "selection.json"
        resume_after = str(cursor.get("resume_after") or "")
        if not sel_path.is_file() or resume_after not in {"outline", "claims"}:
            write_selection(
                cfg,
                factory_id=factory_id,
                option=option,
                fingerprint=str(cursor.get("fingerprint") or fingerprint),
                public_metadata_dois=eff_pub_dois,
                public_metadata_keys=eff_pub_keys or None,
            )
        gate_set = _gates_of(cursor) or parse_gates(cfg.factory_gates)
        draft_path = run_root / "paper" / "draft.md"
        stage_name = str(cursor.get("stage") or "")
        interrupted_finish = stage_name in HYGIENE_STAGES and draft_path.is_file()
        finish_progress = str(cursor.get("finish_step") or "")
        if interrupted_finish:
            work_path = draft_path.parent / "draft.work.md"
            if work_path.is_file():
                import shutil

                shutil.copyfile(work_path, draft_path)
            if finish_progress and finish_progress != "__entered__":
                console.print(
                    f"factory {factory_id}: resume · hygiene from {finish_progress}"
                )
            else:
                console.print(f"factory {factory_id}: resume · hygiene from start")
        skip_strengthen = resume_after in {"outline", "claims"} or interrupted_finish
        if not skip_strengthen:
            t_str = time.monotonic()
            cursor = set_stage(cfg, cursor, stage="strengthen", status="running")
            console.print(f"factory {factory_id}: strengthen [dim]@ {_utc_now()}[/]")
            option = strengthen_outline(
                cfg,
                factory_id=factory_id,
                option=option,
                fingerprint=str(cursor.get("fingerprint") or fingerprint),
            )
            stage_timings["strengthen_s"] = round(time.monotonic() - t_str, 3)
            nkeys = len(option.get("allowed_keys") or [])
            console.print(
                f"factory {factory_id}: strengthen · "
                f"{len(option.get('sections') or [])} sections, {nkeys} allowed keys "
                f"[dim](+{stage_timings['strengthen_s']:.1f}s)[/]"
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
        is_live_continue = records is None and retrieve is None and complete is None
        if records is None:
            from .factory.cite_render import hydrate_missing_metadata

            allowed_for_meta = list(option.get("allowed_keys") or [])
            if allowed_for_meta:
                records = hydrate_missing_metadata(
                    cfg,
                    allowed_for_meta,
                    run_root=run_root,
                    allow_network=is_live_continue,
                )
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
            t_wrt = time.monotonic()
            cursor = set_stage(cfg, cursor, stage="write")
            nsections = len(option.get("sections") or [])
            console.print(f"factory {factory_id}: write · sections (0/{nsections})")

            def _write_section(
                heading: str, index: int, total: int, stats: dict[str, Any]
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

            if unread is None and card_blob:
                unread = set(card_blob.get("held_no_file") or [])
            written = write_draft(
                cfg,
                factory_id=factory_id,
                option=option,
                selection=_load_json(run_root / "selection.json"),
                retrieve=retrieve,
                complete=complete,
                unread=unread,
                records=records,
                on_section=_write_section,
            )
            stage_timings["write_s"] = round(time.monotonic() - t_wrt, 3)
            console.print(
                f"factory {factory_id}: write · draft — {written.kept} sentences kept, "
                f"{written.dropped} dropped, {len(written.cites)} cites "
                f"[dim](+{stage_timings['write_s']:.1f}s)[/]"
            )
            cursor = set_stage(
                cfg, cursor, stage="write", paths={"draft": str(written.draft_path)}
            )
        hygiene_timings: list[dict[str, Any]] = []
        hygiene_skipped: list[str] = []
        hygiene_degraded: list[str] = []
        if cfg.factory_hygiene:
            t_hyg = time.monotonic()
            stop = (
                "claim_check"
                if "claims" in gate_set and resume_after != "claims"
                else None
            )
            skip = "cite_support" if resume_after == "claims" else None
            if finish_progress and finish_progress != "__entered__" and not skip:
                skip = next_finish_step(finish_progress, order=finish_step_order(cfg))
            if not finish_progress:
                cur_enter = load_cursor(cfg, factory_id)
                cur_enter["finish_step"] = "__entered__"
                write_cursor(cfg, cur_enter)
            profile = str(cfg.factory_finish_profile or "full").strip().lower()
            order = finish_step_order(cfg)
            console.print(
                f"factory {factory_id}: hygiene · {len(order)} steps "
                f"(profile {profile})"
            )
            if finish_progress and finish_progress != "__entered__" and skip:
                console.print(
                    f"factory {factory_id}: hygiene · resume after {finish_progress}"
                )
            last_pipeline: dict[str, str | None] = {"phase": None}

            def _hygiene_step(
                step: str, phase: str, event: str, detail: str = ""
            ) -> None:
                from .factory.schemas import utc_now

                if event == "start":
                    if last_pipeline.get("phase") != phase:
                        console.print(f"factory {factory_id}: —— {phase} ——")
                    console.print(
                        f"factory {factory_id}: {phase} · {step} [dim]@ {utc_now()}[/]"
                    )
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
                selection=_load_json(run_root / "selection.json"),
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
            stage_timings["hygiene_s"] = round(time.monotonic() - t_hyg, 3)
            hygiene_timings = list(finished.step_timings)
            hygiene_skipped = list(finished.skipped)
            hygiene_degraded = list(finished.degraded)
            if hygiene_degraded:
                console.print(
                    f"[bold yellow]factory {factory_id}: core honesty step degraded — "
                    f"{escape('; '.join(hygiene_degraded[:3]))}[/]"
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
        else:
            console.print(f"factory {factory_id}: hygiene · disabled (config)")
        if (
            (run_root / "corpus.json").is_file()
            and (run_root / "selection.json").is_file()
            and (run_root / "paper" / "draft.md").is_file()
        ):
            from .factory.contract import verify_factory_output
            from .fsio import atomic_write_text

            contract_problems = verify_factory_output(
                run_root,
                unread_keys=unread,
                public_dois=eff_pub_dois,
                public_keys=eff_pub_keys,
            )
            sentence_issues = [
                p
                for p in contract_problems
                if p.startswith(
                    (
                        "body sentence ",
                        "marker key outside allowed",
                        "page locator on unread",
                        "page locator on public-metadata",
                        "draft.md absence claim",
                        "draft.md contains \\cite",
                    )
                )
            ]
            ckpt = run_root / "paper" / "draft.checkpoint.md"
            if sentence_issues:
                if ckpt.is_file():
                    import shutil

                    shutil.copyfile(ckpt, run_root / "paper" / "draft.md")
                    notes_file = run_root / "paper" / "notes.md"
                    prev = (
                        notes_file.read_text(encoding="utf-8")
                        if notes_file.is_file()
                        else ""
                    )
                    atomic_write_text(
                        notes_file,
                        prev
                        + f"contract_gate: restored draft.checkpoint.md ({sentence_issues[0][:100]})\n",
                    )
                    recheck = verify_factory_output(
                        run_root,
                        unread_keys=unread,
                        public_dois=eff_pub_dois,
                        public_keys=eff_pub_keys,
                    )
                    still_broken = [
                        p
                        for p in recheck
                        if p.startswith(
                            (
                                "body sentence ",
                                "marker key outside allowed",
                                "page locator on unread",
                                "page locator on public-metadata",
                                "draft.md absence claim",
                                "draft.md contains \\cite",
                            )
                        )
                    ]
                    if still_broken:
                        raise FactoryWriteError(
                            f"contract verification failed even after checkpoint rollback: {still_broken[0]}"
                        )
                else:
                    raise FactoryWriteError(
                        f"contract verification failed on draft.md: {sentence_issues[0]}"
                    )
        cursor = load_cursor(cfg, factory_id)
        cursor.pop("finish_step", None)
        cursor = set_stage(cfg, cursor, stage="cite")
        style_label = style or cfg.factory_style or "default"
        console.print(
            f"factory {factory_id}: cite · style {style_label} [dim]@ {_utc_now()}[/]"
        )
        t_cite = time.monotonic()
        cited = render_styled(
            cfg,
            factory_id=factory_id,
            records=records,
            csl=csl or (str(cfg.factory_csl) if cfg.factory_csl else None),
            style=style,
            runner=cite_runner,
        )
        stage_timings["cite_s"] = round(time.monotonic() - t_cite, 3)
        if (
            cited.styled_path
            and cited.styled_path.is_file()
            and (run_root / "corpus.json").is_file()
            and (run_root / "selection.json").is_file()
            and (run_root / "paper" / "draft.md").is_file()
        ):
            from .factory.cite_render import CiteRenderResult
            from .factory.contract import verify_factory_output
            from .fsio import atomic_write_text

            post_cite_issues = [
                p
                for p in verify_factory_output(
                    run_root,
                    unread_keys=unread,
                    public_dois=eff_pub_dois,
                    public_keys=eff_pub_keys,
                )
                if p.startswith(("draft.styled.md ", "refs.json "))
            ]
            if post_cite_issues:
                cited.styled_path.unlink(missing_ok=True)
                notes_file = run_root / "paper" / "notes.md"
                prev = (
                    notes_file.read_text(encoding="utf-8")
                    if notes_file.is_file()
                    else ""
                )
                atomic_write_text(
                    notes_file,
                    prev + f"citeproc_contract_failed: {post_cite_issues[0][:100]}\n",
                )
                hygiene_skipped.append("citeproc_contract_failed")
                hygiene_degraded.append("citeproc_contract_failed")
                cited = CiteRenderResult(
                    styled_path=None,
                    skipped="citeproc_contract_failed",
                    style_id=cited.style_id,
                )
        if cited.styled_path:
            console.print(f"factory {factory_id}: cite · done — {cited.styled_path}")
        elif cited.skipped:
            console.print(
                f"[yellow]factory {factory_id}: cite · skipped "
                f"({escape(cited.skipped)})[/]"
            )
        from .factory.schemas import TELEMETRY_SCHEMA, utc_now
        from .fsio import atomic_write_json

        paper = run_root / "paper"
        paper.mkdir(parents=True, exist_ok=True)
        telemetry_path = paper / "telemetry.json"
        continue_elapsed = round(time.monotonic() - body_t0, 3)
        top_stage_keys = (
            "collect_s",
            "options_s",
            "strengthen_s",
            "write_s",
            "hygiene_s",
            "cite_s",
        )
        total_elapsed = round(
            sum(float(stage_timings.get(k) or 0.0) for k in top_stage_keys), 3
        )
        if total_elapsed < continue_elapsed:
            total_elapsed = continue_elapsed
        cursor["stage_timings"] = dict(stage_timings)
        telemetry_payload = {
            "schema": TELEMETRY_SCHEMA,
            "factory_id": factory_id,
            "collection": str(cursor.get("collection") or ""),
            "finished_at": utc_now(),
            "continue_elapsed_s": continue_elapsed,
            "total_elapsed_s": total_elapsed,
            "stage_timings": stage_timings,
            "hygiene_steps": hygiene_timings,
            "counts": {
                "kept": written.kept,
                "dropped": written.dropped,
                "cites": len(written.cites),
                "hygiene_skipped": len(hygiene_skipped),
                "hygiene_degraded": len(hygiene_degraded),
            },
            "skipped": hygiene_skipped,
            "degraded": hygiene_degraded,
        }
        atomic_write_json(telemetry_path, telemetry_payload)
        from .factory.declaration import write_declaration_artifacts

        decl_detail_eff = str(
            declaration_detail
            if declaration_detail is not None
            else cursor.get("declaration_detail")
            or getattr(cfg, "factory_declaration_detail", "simple")
            or "simple"
        )
        decl_scope_eff = str(
            declaration_scope
            if declaration_scope is not None
            else cursor.get("declaration_scope")
            if "declaration_scope" in cursor
            else getattr(cfg, "factory_declaration_scope", "") or ""
        )
        cursor["declaration_detail"] = decl_detail_eff
        cursor["declaration_scope"] = decl_scope_eff
        ledger_path, decl_path = write_declaration_artifacts(
            cfg,
            factory_id,
            detail=decl_detail_eff,
            scope=decl_scope_eff,
            telemetry=telemetry_payload,
            cursor=cursor,
        )
        cursor = set_stage(
            cfg,
            cursor,
            stage="done",
            status="done",
            note="degraded_core_hygiene" if hygiene_degraded else "",
            paths={
                "telemetry": str(telemetry_path),
                "declaration": str(decl_path),
                "llm_ledger": str(ledger_path),
            },
        )
        _report(
            cfg,
            factory_id,
            str(cursor.get("collection") or ""),
            cursor,
            None,
            extra={"kept": written.kept, "dropped": written.dropped},
        )
        paper = factory_dir(cfg, factory_id) / "paper"
        console.print(
            f"factory {factory_id}: done · {paper / 'draft.md'} [dim]@ {_utc_now()}[/]"
        )
        if (paper / "draft.styled.md").is_file():
            console.print(f"factory {factory_id}: done · {paper / 'draft.styled.md'}")
        if (paper / "draft.plain.md").is_file():
            console.print(f"factory {factory_id}: done · {paper / 'draft.plain.md'}")
        if (paper / "declaration.md").is_file():
            console.print(f"factory {factory_id}: done · {paper / 'declaration.md'}")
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
    from .mirror import load_record
    from .rag.retrieve import search

    rec_cache: dict[str, dict[str, Any]] = {}

    def _retrieve(query: str, keys: list[str]) -> list[dict[str, Any]]:
        n = len(keys or [])
        want = cover_key_cap(n, cfg) if n else int(cfg.rag_top_k or 10)
        k = max(int(cfg.rag_top_k or 10), want)
        hits = search(cfg, query, k=k, keys=set(keys) if keys else None)
        rows: list[dict[str, Any]] = []
        for h in hits:
            ikey = str(getattr(h, "item_key", "") or "")
            rec = rec_cache.get(ikey)
            if rec is None and ikey:
                try:
                    rec = load_record(cfg.out_dir, ikey) or {}
                except Exception:
                    rec = {}
                rec_cache[ikey] = rec
            rec = rec or {}
            source = str(getattr(h, "source", "") or "")
            pages = str(getattr(h, "pages", "") or "").strip()
            if not pages:
                pages = "abstract" if source == "abstract" else "body"
            rows.append(
                {
                    "item_key": ikey,
                    "pages": pages,
                    "source": source,
                    "text": getattr(h, "text", "") or "",
                    "year": getattr(h, "year", None) or rec.get("year"),
                    "author": rec.get("first_author") or "",
                    "item_type": rec.get("item_type") or "",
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


def run_factory_list(
    console: Console,
    *,
    config: Path | None,
    fmt: str,
    limit: int = 20,
) -> None:
    from . import cli_runtime as cli_mod
    from .factory.cursor import list_factory_runs

    cfg = cli_mod._cfg(config)
    json_out = cli_mod._agent_json(fmt)
    rows = list_factory_runs(cfg, reconcile=True, limit=max(1, int(limit or 20)))
    if json_out:
        from .agent_json import envelope

        payload = envelope(
            command="factory list",
            summary={"count": len(rows)},
            items=rows,
            paths={"factory_root": str(Path(cfg.state_dir) / "factory")},
            flags={"limit": limit},
            exit_code=0,
        )
        cli_mod._emit_agent(payload, json_out=True, human=lambda: None)
        return
    if not rows:
        console.print("[dim]No factory runs recorded.[/]")
        return
    for row in rows:
        el = f" · {row['elapsed_s']:.0f}s" if row.get("elapsed_s") is not None else ""
        wd = f" · {row['words']}w" if row.get("words") else ""
        console.print(
            f"{row['factory_id']}  [{row['status']}/{row['stage']}]  "
            f"{escape(row['collection'])}{wd}{el}  "
            f"[dim]{escape(row['updated_at'])}[/]"
        )


def run_factory_status(
    console: Console,
    *,
    factory_id: str,
    config: Path | None,
    fmt: str,
) -> None:
    from . import cli_runtime as cli_mod
    from .factory.contract import verify_factory_output
    from .factory.cursor import reconcile_stale_cursor

    cfg = cli_mod._cfg(config)
    json_out = cli_mod._agent_json(fmt)
    try:
        cursor = reconcile_stale_cursor(cfg, load_cursor(cfg, factory_id))
    except FactoryCursorError as exc:
        console.print(f"[red]{escape(str(exc))}[/]")
        raise typer.Exit(1) from exc
    run_root = factory_dir(cfg, factory_id)
    paper = run_root / "paper"
    deliverables = {
        name: str(paper / name)
        for name in (
            "draft.md",
            "draft.plain.md",
            "draft.styled.md",
            "telemetry.json",
            "declaration.md",
            "llm_ledger.json",
        )
        if (paper / name).is_file()
    }
    telemetry: dict[str, Any] = {}
    if (paper / "telemetry.json").is_file():
        try:
            telemetry = _load_json(paper / "telemetry.json")
        except Exception:
            telemetry = {}
    contract_issues: list[str] = []
    if (
        (run_root / "corpus.json").is_file()
        and (run_root / "selection.json").is_file()
        and (paper / "draft.md").is_file()
    ):
        card = _load_json(run_root / "corpus.json")
        contract_issues = verify_factory_output(
            run_root,
            unread_keys=set(card.get("held_no_file") or []),
            public_dois=list(card.get("public_metadata_dois") or []),
            public_keys=list(card.get("public_metadata_keys") or []),
        )
    raw_timings = telemetry.get("stage_timings") or cursor.get("stage_timings") or {}
    timings_map: dict[str, Any] = raw_timings if isinstance(raw_timings, dict) else {}
    summary: dict[str, Any] = {
        "factory_id": factory_id,
        "status": cursor.get("status"),
        "stage": cursor.get("stage"),
        "collection": cursor.get("collection"),
        "updated_at": cursor.get("updated_at"),
        "deliverables": deliverables,
        "stage_timings": timings_map,
        "total_elapsed_s": telemetry.get("total_elapsed_s"),
        "contract_ok": (
            len(contract_issues) == 0 if deliverables.get("draft.md") else None
        ),
        "contract_issues": contract_issues,
    }
    if json_out:
        from .agent_json import envelope

        payload = envelope(
            command="factory status",
            summary=summary,
            items=[{"issue": s} for s in contract_issues],
            paths={"factory": str(run_root), **deliverables},
            flags={},
            exit_code=0,
        )
        cli_mod._emit_agent(payload, json_out=True, human=lambda: None)
        return
    console.print(
        f"factory {factory_id}: status={cursor.get('status')} · "
        f"stage={cursor.get('stage')} · collection={escape(str(cursor.get('collection') or ''))}"
    )
    if timings_map:
        bits = ", ".join(
            f"{k}={v:.1f}s"
            for k, v in timings_map.items()
            if isinstance(v, (int, float))
        )
        console.print(f"  timings: {bits}")
    for label, path_str in deliverables.items():
        console.print(f"  {label}: {path_str}")
    if summary["contract_ok"] is True:
        console.print("  contract: ok (0 violations)")
    elif contract_issues:
        console.print(f"  [yellow]contract: {len(contract_issues)} issue(s)[/]")
