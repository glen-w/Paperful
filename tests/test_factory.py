"""Offline tests for paperful factory."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from paperful import cli
from paperful.config import Config, load_config
from paperful.config_check import check_config
from paperful.factory.cite_render import cited_keys, refs_from_records, render_styled
from paperful.factory.collect import (
    CollectHooks,
    FactoryCollectError,
    FactoryCollectInterrupt,
    collect,
)
from paperful.factory.cursor import CURSOR_KEYS, create_run, load_cursor, write_cursor
from paperful.factory.finish import (
    PLAIN_SIDECAR_PROMPT,
    TELL_LOOP_PROMPT,
    apply_claim_check,
    comment_retracted,
    grounded_stuff_insert,
    assemble_plain_sidecar,
    sidecar_keep,
    tell_loop_keep,
    write_plain_sidecar,
)
from paperful.factory.options import propose_options, validate_option, write_selection
from paperful.factory.preflight import FactoryPreflightError, preflight
from paperful.factory.schemas import (
    BANNER,
    PLAIN_SIDECAR_NOTE,
    CURSOR_SCHEMA,
    AdmitError,
    empty_cursor,
    parse_admit,
    parse_gates,
    sources_for_admit,
)
from paperful.factory.strengthen import strengthen_outline
from tests.textutil import plain_text

from paperful.factory.write import (
    FactoryWriteError,
    filter_sentence,
    split_draft_sentences,
    write_draft,
)

FIX = Path(__file__).parent / "fixtures" / "factory_cursor_v1" / "cursor.json"
runner = CliRunner()


def _cfg(tmp_path: Path, **kwargs) -> Config:
    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.out_dir.mkdir(parents=True, exist_ok=True)
    cfg.state_dir.mkdir(parents=True, exist_ok=True)
    for key, value in kwargs.items():
        setattr(cfg, key, value)
    return cfg


def _enable(cfg: Config) -> Config:
    cfg.factory_enabled = True
    cfg.snowball_enabled = True
    cfg.rag_enabled = True
    cfg.llm_enabled = True
    return cfg


def test_parse_gates_tokens():
    assert parse_gates("none") == frozenset()
    assert parse_gates("all") >= {"corpus", "option", "outline", "claims"}
    assert parse_gates("corpus,claims") == {"corpus", "claims"}


def test_parse_admit_tokens():
    assert parse_admit(None) == frozenset({"oa"})
    assert parse_admit("oa") == frozenset({"oa"})
    assert "scihub" in parse_admit("all")
    assert parse_admit("auto") == parse_admit("all")
    assert parse_admit("oa,campus,author_site") == {
        "oa",
        "campus",
        "author_site",
    }
    with pytest.raises(AdmitError):
        parse_admit("libgen")
    names, enable_scihub = sources_for_admit(parse_admit("all"))
    assert "ezproxy" in names
    assert "scholar" in names
    assert enable_scihub is True
    names_oa, sci_oa = sources_for_admit(parse_admit("oa"))
    assert "ezproxy" not in names_oa
    assert sci_oa is False
    names_campus, sci_campus = sources_for_admit(parse_admit("campus"))
    assert "ezproxy" in names_campus
    assert sci_campus is False
    names_scholar, sci_scholar = sources_for_admit(parse_admit("oa,scholar"))
    assert "scholar" in names_scholar
    assert "ezproxy" not in names_scholar
    assert sci_scholar is False


def test_golden_cursor_keys():
    payload = json.loads(FIX.read_text(encoding="utf-8"))
    assert payload["schema"] == CURSOR_SCHEMA
    assert CURSOR_KEYS <= payload.keys()
    empty = empty_cursor(factory_id="x", prompt="p", collection="c")
    assert CURSOR_KEYS <= empty.keys()


def test_load_config_write_qa_keys(tmp_path: Path):
    path = tmp_path / "config.toml"
    path.write_text(
        'email = "t@example.org"\n[factory]\nwrite_qa = false\nwrite_qa_max = 2\n'
    )
    cfg = load_config(path)
    assert cfg.factory_write_qa is False
    assert cfg.factory_write_qa_max == 2


def test_config_check_unknown_factory_key(tmp_path: Path):
    path = tmp_path / "config.toml"
    path.write_text('email = "t@example.org"\n[factory]\nplots_please = true\n')
    issues = check_config(path)
    assert any("[factory] unknown key" in i for i in issues)


def test_config_check_plots_and_cap(tmp_path: Path):
    path = tmp_path / "config.toml"
    path.write_text('email = "t@example.org"\n[factory]\nplots = true\ncap = 0\n')
    issues = check_config(path)
    assert any("plots true" in i for i in issues)
    assert any("cap 0" in i for i in issues)


def test_config_check_negative_cap_and_eoi_preset(tmp_path: Path):
    path = tmp_path / "config.toml"
    path.write_text('email = "t@example.org"\n[factory]\ncap = -1\npreset = "eoi"\n')
    issues = check_config(path)
    assert any("cap 0" in i for i in issues)
    assert any("preset eoi" in i for i in issues)
    path.write_text(
        'email = "t@example.org"\n[factory]\npreset = "eoi"\nadmit = "all"\n'
    )
    issues = check_config(path)
    assert not any("preset eoi" in i for i in issues)


def test_load_config_rejects_plots(tmp_path: Path):
    path = tmp_path / "config.toml"
    path.write_text('email = "t@example.org"\n[factory]\nplots = true\n')
    with pytest.raises(ValueError, match="plots"):
        load_config(path)


def test_preflight_enabled_false(tmp_path: Path):
    cfg = _cfg(tmp_path)
    with pytest.raises(FactoryPreflightError, match="enabled is false"):
        preflight(cfg, collection="Demo", prompt="hello")


def test_preflight_missing_collection(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    with pytest.raises(FactoryPreflightError, match="-C"):
        preflight(cfg, collection="", prompt="hello")


def test_preflight_style_url(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    with pytest.raises(FactoryPreflightError, match="URL"):
        preflight(
            cfg,
            collection="Demo",
            prompt="hello",
            csl="https://example.com/apa.csl",
        )


def test_cli_factory_disabled(tmp_path: Path):
    cfg_file = tmp_path / "config.toml"
    cfg_file.write_text(
        f'email = "t@example.org"\nout_dir = "{tmp_path / "out"}"\n'
        f'state_dir = "{tmp_path / "state"}"\n'
    )
    res = runner.invoke(
        cli.app,
        [
            "factory",
            "--prompt",
            "a prompt",
            "--collection",
            "Demo",
            "-c",
            str(cfg_file),
        ],
    )
    assert res.exit_code == 1, res.stdout
    assert "enabled is false" in (res.stdout or "")


def test_cli_factory_positional_prompt(tmp_path: Path):
    cfg_file = tmp_path / "config.toml"
    cfg_file.write_text(
        f'email = "t@example.org"\nout_dir = "{tmp_path / "out"}"\n'
        f'state_dir = "{tmp_path / "state"}"\n'
    )
    res = runner.invoke(
        cli.app,
        ["factory", "ocean", "governance", "--collection", "Demo", "-c", str(cfg_file)],
    )
    assert res.exit_code == 1, res.stdout
    assert "enabled is false" in (res.stdout or "")


def test_cli_factory_unknown_flag_rejected(tmp_path: Path):
    cfg_file = tmp_path / "config.toml"
    cfg_file.write_text(
        f'email = "t@example.org"\nout_dir = "{tmp_path / "out"}"\n'
        f'state_dir = "{tmp_path / "state"}"\n'
    )
    res = runner.invoke(
        cli.app,
        [
            "factory",
            "--prompt",
            "a prompt",
            "--collection",
            "Demo",
            "--dry-run",
            "-c",
            str(cfg_file),
        ],
    )
    assert res.exit_code == 2, res.stdout


def test_collect_cap_and_grey_skip(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path, factory_cap=2))
    rows = [
        {"status": "exists", "item_key": "AAAAAAAA", "has_pdf": True, "year": 2020},
        {"status": "new", "created_key": "BBBBBBBB", "year": 2021},
        {"status": "new", "created_key": "CCCCCCCC", "year": 2022},
        {"status": "new", "created_key": "DDDDDDDD", "year": 2023},
    ]
    hooks = CollectHooks(
        snowball=lambda *_a, **_k: {"rows": rows},
        grey=lambda *_a, **_k: {
            "status": "skipped",
            "reason": "grey_search_skipped",
            "rows": [],
        },
        run_pdfs=lambda *_a, **_k: {"ok": True},
        gaps=lambda *_a, **_k: ["EEEEEEEE"],
        rag_ingest=lambda *_a, **_k: None,
    )
    result = collect(cfg, prompt="q", collection="Demo", factory_id="run1", hooks=hooks)
    assert result.held == ["AAAAAAAA"]
    assert result.new_parents == ["BBBBBBBB", "CCCCCCCC"]
    assert "DDDDDDDD" not in result.new_parents
    assert result.grey_reason == "grey_search_skipped"
    assert (tmp_path / "state" / "factory" / "run1" / "corpus.json").is_file()


def test_preflight_admit_all_allows_campus_preset(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path, factory_preset="eoi", factory_admit="all"))
    preflight(cfg, collection="Demo", prompt="hello", admit="all")


def test_preflight_eoi_without_campus_refused(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path, factory_preset="eoi"))
    with pytest.raises(FactoryPreflightError, match="campus admit"):
        preflight(cfg, collection="Demo", prompt="hello")


def test_preflight_admit_scihub_allowed(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    preflight(cfg, collection="Demo", prompt="hello", admit="scihub")


def test_cli_factory_help_lists_admit():
    res = runner.invoke(cli.app, ["factory", "run", "--help"])
    if res.exit_code != 0:
        res = runner.invoke(cli.app, ["factory", "--help"])
    assert res.exit_code == 0, res.stdout
    help_text = plain_text(res.stdout or "")
    assert "--admit" in help_text
    assert "--skip-collect" in help_text


def test_collect_admit_all_records_fetch_sources(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path, factory_cap=2, factory_admit="all"))
    rows = [
        {"status": "exists", "item_key": "AAAAAAAA", "has_pdf": True, "year": 2020},
        {"status": "new", "created_key": "BBBBBBBB", "year": 2021},
    ]
    hooks = CollectHooks(
        snowball=lambda *_a, **_k: {"rows": rows},
        grey=lambda *_a, **_k: {
            "status": "skipped",
            "reason": "grey_search_skipped",
            "rows": [],
        },
        run_pdfs=lambda *_a, **_k: {"ok": True},
        gaps=lambda *_a, **_k: [],
        rag_ingest=lambda *_a, **_k: None,
    )
    result = collect(cfg, prompt="q", collection="Demo", factory_id="run-admit", hooks=hooks)
    assert result.admit == "all"
    assert "scholar" in result.fetch_sources
    assert "scihub" in result.fetch_sources
    card = json.loads(
        (tmp_path / "state" / "factory" / "run-admit" / "corpus.json").read_text(
            encoding="utf-8"
        )
    )
    assert card["admit"] == "all"
    assert card["fetch_sources"] == result.fetch_sources
    assert "held_by_label" in card["counts"]


def test_collect_held_by_label_from_wins(tmp_path: Path):
    from paperful.fetch_wins import record_win

    cfg = _enable(_cfg(tmp_path, factory_cap=2))
    record_win(
        cfg,
        item_key="AAAAAAAA",
        source="unpaywall",
        start_url="https://example.org/a.pdf",
        final_url="https://example.org/a.pdf",
        win="oa",
    )
    record_win(
        cfg,
        item_key="BBBBBBBB",
        source="scihub",
        start_url="https://example.org/b.pdf",
        final_url="https://example.org/b.pdf",
        win="pirate",
    )
    rows = [
        {"status": "exists", "item_key": "AAAAAAAA", "has_pdf": True, "year": 2020},
        {"status": "new", "created_key": "BBBBBBBB", "year": 2021},
    ]
    hooks = CollectHooks(
        snowball=lambda *_a, **_k: {"rows": rows},
        grey=lambda *_a, **_k: {
            "status": "skipped",
            "reason": "grey_search_skipped",
            "rows": [],
        },
        run_pdfs=lambda *_a, **_k: {"ok": True},
        gaps=lambda *_a, **_k: [],
        rag_ingest=lambda *_a, **_k: None,
    )
    result = collect(cfg, prompt="q", collection="Demo", factory_id="run-wins", hooks=hooks)
    assert result.held_by_label.get("oa") == 1
    assert result.held_by_label.get("pirate") == 1


def test_collect_eoi_refused(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path, factory_preset="eoi"))
    with pytest.raises(Exception, match="eoi"):
        collect(
            cfg,
            prompt="q",
            collection="Demo",
            factory_id="run1",
            hooks=CollectHooks(
                snowball=lambda *_a, **_k: {"rows": []},
                grey=lambda *_a, **_k: {"status": "skipped", "reason": "x", "rows": []},
            ),
        )


def test_collect_biblio_year_and_exists_match(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path, factory_cap=5))
    rows = [
        {
            "status": "exists",
            "exists_match": {"item_key": "AAAAAAAA"},
            "biblio": {"year": 2019},
            "has_pdf": True,
        },
        {"status": "new", "created_key": "BBBBBBBB", "biblio": {"year": 2021}},
    ]
    hooks = CollectHooks(
        snowball=lambda *_a, **_k: {"rows": rows},
        grey=lambda *_a, **_k: {
            "status": "skipped",
            "reason": "grey_search_skipped",
            "rows": [],
        },
        run_pdfs=lambda *_a, **_k: {"ok": True},
        gaps=lambda *_a, **_k: [],
        rag_ingest=lambda *_a, **_k: None,
    )
    result = collect(
        cfg, prompt="q", collection="Demo", factory_id="run-y", hooks=hooks
    )
    assert result.held == ["AAAAAAAA"]
    assert result.new_parents == ["BBBBBBBB"]
    assert result.year_min == 2019
    assert result.year_max == 2021


def test_collect_snowball_error_empty_collection(tmp_path: Path):
    from paperful.snowball.command import SnowballError

    cfg = _enable(_cfg(tmp_path))

    def boom(*_a, **_k):
        raise SnowballError("openalex budget")

    with pytest.raises(FactoryCollectError, match="budget"):
        collect(
            cfg,
            prompt="q",
            collection="Demo",
            factory_id="run-empty",
            hooks=CollectHooks(
                snowball=boom,
                grey=lambda *_a, **_k: {
                    "status": "skipped",
                    "reason": "grey_search_skipped",
                    "rows": [],
                },
                run_pdfs=lambda *_a, **_k: {"ok": True},
                gaps=lambda *_a, **_k: [],
                rag_ingest=lambda *_a, **_k: None,
            ),
        )


def test_collect_snowball_error_with_held_proceeds(tmp_path: Path, monkeypatch):
    from paperful.snowball.command import SnowballError

    import paperful.factory.collect as collect_mod

    cfg = _enable(_cfg(tmp_path))
    monkeypatch.setattr(collect_mod, "_scope_keys", lambda *_a, **_k: {"AAAAAAAA"})

    def boom(*_a, **_k):
        raise SnowballError("openalex budget")

    result = collect(
        cfg,
        prompt="q",
        collection="Demo",
        factory_id="run-held",
        hooks=CollectHooks(
            snowball=boom,
            grey=lambda *_a, **_k: {
                "status": "skipped",
                "reason": "grey_search_skipped",
                "rows": [],
            },
            run_pdfs=lambda *_a, **_k: {"ok": True},
            gaps=lambda *_a, **_k: [],
            rag_ingest=lambda *_a, **_k: None,
        ),
    )
    assert "snowball_partial_or_skipped" in result.notes


def test_collect_interrupt_records_cursor(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    payload = empty_cursor(factory_id="run-int", prompt="q", collection="Demo")
    write_cursor(cfg, payload)

    def boom(*_a, **_k):
        raise KeyboardInterrupt

    with pytest.raises(FactoryCollectInterrupt):
        collect(
            cfg,
            prompt="q",
            collection="Demo",
            factory_id="run-int",
            hooks=CollectHooks(
                snowball=lambda *_a, **_k: {"rows": []},
                grey=lambda *_a, **_k: {
                    "status": "skipped",
                    "reason": "grey_search_skipped",
                    "rows": [],
                },
                run_pdfs=boom,
                gaps=lambda *_a, **_k: [],
                rag_ingest=lambda *_a, **_k: None,
            ),
        )
    saved = load_cursor(cfg, "run-int")
    assert saved["stage"] == "collect_run"
    assert saved["status"] == "interrupted"


def test_collect_grey_ran_merges_keys(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path, factory_cap=5))
    result = collect(
        cfg,
        prompt="q",
        collection="Demo",
        factory_id="run-grey",
        hooks=CollectHooks(
            snowball=lambda *_a, **_k: {
                "rows": [
                    {
                        "status": "exists",
                        "item_key": "AAAAAAAA",
                        "has_pdf": True,
                        "year": 2020,
                    }
                ]
            },
            grey=lambda *_a, **_k: {
                "status": "ran",
                "reason": "",
                "rows": [{"status": "new", "created_key": "GREYKEY1", "year": 2021}],
                "keys": ["GREYKEY1", "GREYKEY2"],
            },
            run_pdfs=lambda *_a, **_k: {"ok": True},
            gaps=lambda *_a, **_k: [],
            rag_ingest=lambda *_a, **_k: None,
        ),
    )
    assert "GREYKEY1" in result.new_parents
    assert "GREYKEY2" in result.new_parents
    assert result.grey == "ran"


def test_cursor_corrupt_and_missing(tmp_path: Path):
    from paperful.factory.cursor import FactoryCursorError

    cfg = _cfg(tmp_path)
    with pytest.raises(FactoryCursorError, match="missing factory_id"):
        write_cursor(cfg, {"schema": "paperful.factory.cursor.v1"})
    with pytest.raises(FactoryCursorError, match="no factory run"):
        load_cursor(cfg, "missing")
    dest = tmp_path / "state" / "factory" / "bad" / "cursor.json"
    dest.parent.mkdir(parents=True)
    dest.write_text("{not json", encoding="utf-8")
    with pytest.raises(FactoryCursorError, match="corrupt"):
        load_cursor(cfg, "bad")
    dest.write_text("[]", encoding="utf-8")
    with pytest.raises(FactoryCursorError, match="corrupt"):
        load_cursor(cfg, "bad")
    dest.write_text(json.dumps({"factory_id": "bad", "schema": "x"}), encoding="utf-8")
    with pytest.raises(FactoryCursorError, match="missing keys"):
        load_cursor(cfg, "bad")


def test_option_validator_drops_free_text_and_absence(tmp_path: Path):
    retrieved = {"AAAAAAAA"}
    bad_key = {
        "approach": "review",
        "sections": [{"heading": "A", "item_keys": ["NotAKey"]}],
    }
    assert validate_option(bad_key, retrieved_keys=retrieved, methods_passages=False)
    absence = {
        "approach": "review",
        "question": "nobody has done this",
        "sections": [{"heading": "A", "item_keys": ["AAAAAAAA"]}],
    }
    assert validate_option(absence, retrieved_keys=retrieved, methods_passages=False)
    methods = {
        "approach": "methods",
        "sections": [{"heading": "A", "item_keys": ["AAAAAAAA"]}],
    }
    assert (
        validate_option(methods, retrieved_keys=retrieved, methods_passages=False)
        == "methods_without_passages"
    )
    skinny = {
        "approach": "review",
        "sections": [{"item_keys": ["AAAAAAAA"], "locators": []}],
    }
    fat = {"AAAAAAAA", "BBBBBBBB", "CCCCCCCC", "DDDDDDDD"}
    assert (
        validate_option(
            skinny,
            retrieved_keys=fat,
            methods_passages=False,
            held_pdfs=fat,
        )
        == "thin_keyset"
    )
    assert (
        validate_option(bad_key, retrieved_keys=retrieved, methods_passages=False)
        == "free_text_key"
    )
    pool = {f"{i:08X}"[-8:] for i in range(100)}
    first = sorted(pool)[0]
    thin_review = {
        "approach": "review",
        "sections": [
            {
                "heading": "Abstract",
                "item_keys": [first],
            },
            {"heading": "Methods", "item_keys": [first]},
            {"heading": "Policy implications", "item_keys": [first]},
        ],
    }
    assert (
        validate_option(
            thin_review,
            retrieved_keys=pool,
            methods_passages=False,
            held_pdfs=pool,
        )
        == "thin_keyset"
    )
    missing_named = {
        "approach": "review",
        "sections": [{"heading": "Background", "item_keys": [first]}],
    }
    assert (
        validate_option(
            missing_named,
            retrieved_keys=pool,
            methods_passages=False,
            held_pdfs=pool,
            prompt="institutional arrangements and cross-cutting themes",
        )
        == "missing_prompt_section"
    )


def test_propose_options_refuses_empty_index(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    with pytest.raises(Exception, match="empty index"):
        propose_options(
            cfg,
            factory_id="run1",
            corpus={"collection": "Demo"},
            retrieved_keys=set(),
            propose=lambda _c: [],
        )


def test_default_proposer_parses_json_options(tmp_path: Path, monkeypatch):
    from paperful.factory.options import default_proposer

    cfg = _enable(_cfg(tmp_path))
    monkeypatch.setattr(
        "paperful.llm.get_client",
        lambda _cfg: object(),
    )
    monkeypatch.setattr(
        "paperful.peer_review_llm.chat_with_json_retry",
        lambda *_a, **_k: json.dumps(
            {
                "options": [
                    {
                        "option_id": 1,
                        "title": "Review",
                        "approach": "review",
                        "question": "What is known?",
                        "sections": [
                            {
                                "heading": "Background",
                                "item_keys": ["AAAAAAAA"],
                                "locators": [{"item_key": "AAAAAAAA", "pages": "p. 1"}],
                            }
                        ],
                    }
                ]
            }
        ),
    )

    def retrieve(_q, keys):
        return [{"item_key": "AAAAAAAA", "pages": "p. 1", "text": "held claim"}]

    propose = default_proposer(
        cfg, prompt="q", retrieve_fn=retrieve, retrieved_keys={"AAAAAAAA"}
    )
    rows = propose({"counts": {"held_pdfs": 1}})
    assert rows and rows[0]["title"] == "Review"


def test_continue_without_option_exits_2(tmp_path: Path, monkeypatch):
    import typer
    from rich.console import Console

    from paperful.factory_cmd import run_factory_continue

    cfg = _enable(_cfg(tmp_path))
    payload = empty_cursor(factory_id="run-opt", prompt="q", collection="Demo")
    write_cursor(cfg, payload)
    monkeypatch.setattr("paperful.cli_runtime._cfg", lambda _p: cfg)
    with pytest.raises(typer.Exit) as exc:
        run_factory_continue(
            Console(),
            factory_id="run-opt",
            option=None,
            config=None,
            fmt="text",
        )
    assert exc.value.exit_code == 2


def test_continue_missing_factory_id(tmp_path: Path, monkeypatch):
    import typer
    from rich.console import Console

    from paperful.factory_cmd import run_factory_continue

    cfg = _enable(_cfg(tmp_path))
    monkeypatch.setattr("paperful.cli_runtime._cfg", lambda _p: cfg)
    with pytest.raises(typer.Exit) as exc:
        run_factory_continue(
            Console(),
            factory_id="missing-run",
            option=1,
            config=None,
            fmt="text",
        )
    assert exc.value.exit_code == 1


def test_run_factory_fewer_than_two_options(tmp_path: Path, monkeypatch):
    import typer
    from rich.console import Console

    from paperful.factory_cmd import run_factory

    cfg = _enable(_cfg(tmp_path))
    monkeypatch.setattr("paperful.cli_runtime._cfg", lambda _p: cfg)

    def propose(_corpus):
        return [_two_options()[0]]

    with pytest.raises(typer.Exit) as exc:
        run_factory(
            Console(),
            prompt=["ocean"],
            collection=["Demo"],
            config=None,
            fmt="text",
            gates="option",
            hooks=_collect_hooks(),
            propose=propose,
            retrieved_keys={"AAAAAAAA"},
            methods_passages=True,
        )
    assert exc.value.exit_code == 0
    factory_id = next((tmp_path / "state" / "factory").iterdir()).name
    cursor = load_cursor(cfg, factory_id)
    assert cursor["status"] == "needs_human"
    assert not (
        tmp_path / "state" / "factory" / factory_id / "paper" / "draft.md"
    ).is_file()


def test_continue_refuses_stale_live_fingerprint(tmp_path: Path):
    import typer
    from rich.console import Console

    from paperful.factory_cmd import _continue_body

    cfg = _enable(_cfg(tmp_path))
    payload = empty_cursor(factory_id="run-stale", prompt="q", collection="Demo")
    payload["fingerprint"] = "oldhash"
    payload["stage"] = "needs_human"
    write_cursor(cfg, payload)
    with pytest.raises(typer.Exit) as exc:
        _continue_body(
            Console(),
            cfg,
            factory_id="run-stale",
            option_id=1,
            fmt="text",
            style=None,
            csl=None,
            retrieve=None,
            complete=None,
            finish_steps=None,
            records=None,
            cite_runner=None,
            unread=None,
            public_dois=None,
            fingerprint="oldhash",
            json_out=False,
            check_live=True,
            live_fingerprint="newhash",
        )
    assert exc.value.exit_code == 1


def test_continue_adopts_live_fingerprint_after_unflushed_write(tmp_path: Path):
    import typer
    from rich.console import Console

    from paperful.factory_cmd import _continue_body

    cfg = _enable(_cfg(tmp_path))
    payload = empty_cursor(factory_id="run-adopt", prompt="q", collection="Demo")
    payload["fingerprint"] = "oldhash"
    payload["stage"] = "write"
    payload["status"] = "running"
    write_cursor(cfg, payload)
    with pytest.raises(typer.Exit):
        _continue_body(
            Console(),
            cfg,
            factory_id="run-adopt",
            option_id=1,
            fmt="text",
            style=None,
            csl=None,
            retrieve=None,
            complete=None,
            finish_steps=None,
            records=None,
            cite_runner=None,
            unread=None,
            public_dois=None,
            fingerprint="oldhash",
            json_out=False,
            check_live=True,
            live_fingerprint="newhash",
        )
    assert load_cursor(cfg, "run-adopt")["fingerprint"] == "newhash"


def test_propose_options_needs_two_survivors(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    good = {
        "title": "Review",
        "approach": "review",
        "question": "What is known?",
        "sections": [
            {
                "heading": "Background",
                "job": "Survey held work",
                "item_keys": ["AAAAAAAA"],
                "locators": [{"item_key": "AAAAAAAA", "pages": "1"}],
            }
        ],
    }

    def propose(_corpus):
        return [good, dict(good, title="Argument", approach="argument")]

    result = propose_options(
        cfg,
        factory_id="run1",
        corpus={},
        retrieved_keys={"AAAAAAAA"},
        propose=propose,
    )
    assert len(result.survivors) == 2


def test_strengthen_nested_stuff_hits(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    option = {
        "option_id": 1,
        "title": "Review",
        "approach": "review",
        "question": "Q",
        "allowed_keys": ["AAAAAAAA"],
        "sections": [
            {
                "heading": "Background",
                "job": "j",
                "item_keys": ["AAAAAAAA"],
                "locators": [{"item_key": "AAAAAAAA", "pages": "1"}],
            }
        ],
    }
    dest = tmp_path / "state" / "factory" / "run-n" / "options"
    dest.mkdir(parents=True)
    (dest / "1.json").write_text(json.dumps(option), encoding="utf-8")
    (dest / "1.md").write_text("# t\n", encoding="utf-8")
    write_selection(cfg, factory_id="run-n", option=option, fingerprint="abc")

    def stuff(_cfg, _path, _lane):
        return {
            "rows": [
                {
                    "heading": "Background",
                    "hits": [
                        {
                            "item_key": "AAAAAAAA",
                            "passage": "held quote",
                            "pages": "p. 2",
                        }
                    ],
                }
            ]
        }

    out = strengthen_outline(
        cfg,
        factory_id="run-n",
        option=option,
        fingerprint="abc",
        stuff=stuff,
        review=lambda *_a, **_k: {"findings": []},
    )
    locs = out["sections"][0]["locators"]
    assert any(str(row.get("pages")) == "p. 2" for row in locs)


def test_strengthen_gap_without_passage_notes_only(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    option = {
        "option_id": 1,
        "title": "Review",
        "approach": "review",
        "question": "Q",
        "allowed_keys": ["AAAAAAAA"],
        "sections": [
            {
                "heading": "Background",
                "job": "j",
                "item_keys": ["AAAAAAAA"],
                "locators": [{"item_key": "AAAAAAAA", "pages": "1"}],
            }
        ],
    }
    dest = tmp_path / "state" / "factory" / "run1" / "options"
    dest.mkdir(parents=True)
    (dest / "1.json").write_text(json.dumps(option), encoding="utf-8")
    (dest / "1.md").write_text("# t\n", encoding="utf-8")
    write_selection(cfg, factory_id="run1", option=option, fingerprint="abc")

    def review(_cfg, _path):
        return {
            "findings": [
                {"code": "outline_gap", "heading": "Empty gap", "locators": []}
            ]
        }

    out = strengthen_outline(
        cfg,
        factory_id="run1",
        option=option,
        fingerprint="abc",
        review=review,
    )
    headings = [s["heading"] for s in out["sections"]]
    assert "Empty gap" not in headings
    notes = (tmp_path / "state" / "factory" / "run1" / "paper" / "notes.md").read_text(
        encoding="utf-8"
    )
    assert "outline_gap without a passage" in notes
    assert out["question"] == "Q"


def test_filter_sentence_honesty():
    allowed = {"AAAAAAAA": {"1", "abstract"}}
    ok, reason = filter_sentence(
        "A claim [@AAAAAAAA, p. 1]",
        allowed=allowed,
        public_dois=set(),
        unread=set(),
        retrieved_keys={"AAAAAAAA"},
    )
    assert ok and reason is None
    dropped, reason = filter_sentence(
        "conclude that MGRs are shared [@AAAAAAAA, p. 1]",
        allowed=allowed,
        public_dois=set(),
        unread=set(),
        retrieved_keys={"AAAAAAAA"},
    )
    assert dropped is None and reason == "fragment"
    dropped, reason = filter_sentence(
        "Humphries et al. [@AAAAAAAA, p. 1]",
        allowed=allowed,
        public_dois=set(),
        unread=set(),
        retrieved_keys={"AAAAAAAA"},
    )
    assert dropped is None and reason == "fragment"
    dropped, reason = filter_sentence(
        "Smooth prose with no cite.",
        allowed=allowed,
        public_dois=set(),
        unread=set(),
        retrieved_keys={"AAAAAAAA"},
    )
    assert dropped is None and reason == "no_marker"
    dropped, reason = filter_sentence(
        "Wrong key [@BBBBBBBB, p. 1]",
        allowed=allowed,
        public_dois=set(),
        unread=set(),
        retrieved_keys={"AAAAAAAA"},
    )
    assert reason == "marker_not_retrieved"
    dropped, reason = filter_sentence(
        "Unread page [@CCCCCCCC, p. 2]",
        allowed={"CCCCCCCC": {"2"}},
        public_dois=set(),
        unread={"CCCCCCCC"},
        retrieved_keys={"CCCCCCCC"},
    )
    assert reason == "unread_page_cite"
    dropped, reason = filter_sentence(
        "Smuggle [@AAAAAAAA, p. 1] and [@FAKEKEY1, p. 2].",
        allowed=allowed,
        public_dois=set(),
        unread=set(),
        retrieved_keys={"AAAAAAAA"},
    )
    assert reason == "marker_not_retrieved"
    kept_span, reason = filter_sentence(
        "Span [@AAAAAAAA, pp. 1-2].",
        allowed={"AAAAAAAA": {"1-2", "pp. 1-2", "1"}},
        public_dois=set(),
        unread=set(),
        retrieved_keys={"AAAAAAAA"},
    )
    assert kept_span and reason is None
    dropped, reason = filter_sentence(
        r"LaTeX \cite{AAAAAAAA} leftover.",
        allowed=allowed,
        public_dois=set(),
        unread=set(),
        retrieved_keys={"AAAAAAAA"},
    )
    assert reason == "latex_cite"
    dropped, reason = filter_sentence(
        "There were 999 victims [@AAAAAAAA, p. 1]",
        allowed=allowed,
        public_dois=set(),
        unread=set(),
        retrieved_keys={"AAAAAAAA"},
        hay="held passage 2020",
    )
    assert reason == "invented_number"
    remapped, reason = filter_sentence(
        "A claim [@HGIS4W4Y, p. 2]",
        allowed={"HQIS4W4Y": {"p. 2", "2"}},
        public_dois=set(),
        unread=set(),
        retrieved_keys={"HQIS4W4Y"},
    )
    assert reason is None
    assert remapped is not None and "[@HQIS4W4Y, p. 2]" in remapped
    dropped, reason = filter_sentence(
        "Wrong paper [@BBBBBBBB, p. 1]",
        allowed={"AAAAAAAA": {"1"}},
        public_dois=set(),
        unread=set(),
        retrieved_keys={"AAAAAAAA"},
    )
    assert reason == "marker_not_retrieved"
    abstract_ok, reason = filter_sentence(
        "Abstract only [@NOFILE01, abstract]",
        allowed={"NOFILE01": {"abstract"}},
        public_dois=set(),
        unread={"NOFILE01"},
        retrieved_keys={"NOFILE01"},
    )
    assert abstract_ok and reason is None


def test_split_draft_sentences_keeps_pp_markers():
    parts = split_draft_sentences(
        "Saturation [@JWMX464V, pp. 2-3]. Next sentence [@HQIS4W4Y, p. 2]."
    )
    assert parts == [
        "Saturation [@JWMX464V, pp. 2-3].",
        "Next sentence [@HQIS4W4Y, p. 2].",
    ]


def test_split_draft_sentences_keeps_quoted_internal_periods():
    from paperful.factory.contract import body_sentence_problems

    quote = (
        '"Nothing under this Agreement shall be interpreted as requiring '
        'a Party to disclose information. Access may be subject to conditions." '
        "[@GOLDHOLD, p. 9]."
    )
    parts = split_draft_sentences("Lead claim [@GOLDHOLD, p. 8]. " + quote)
    assert parts == [
        "Lead claim [@GOLDHOLD, p. 8].",
        quote,
    ]
    assert body_sentence_problems(
        "## Equity\n\nLead claim [@GOLDHOLD, p. 8]. " + quote + "\n",
        allowed={"GOLDHOLD"},
    ) == []


def test_write_draft_injects_operator_prompt(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    option = {
        "title": "Briefing",
        "option_id": 1,
        "question": "concise briefing on proven technique/approaches for managing bipolar II",
        "sections": [
            {
                "heading": "Named techniques and approaches",
                "job": "Name the techniques.",
                "item_keys": ["AAAAAAAA"],
                "locators": [{"item_key": "AAAAAAAA", "pages": "1"}],
            }
        ],
        "allowed_keys": ["AAAAAAAA"],
    }
    selection = {
        "allowed_keys": ["AAAAAAAA"],
        "public_metadata_dois": [],
        "question": option["question"],
    }
    seen: list[str] = []

    def retrieve(query, _keys):
        seen.append(query)
        return [{"item_key": "AAAAAAAA", "pages": "1", "text": "IPSRT weekly sessions"}]

    def complete(prompt):
        seen.append(prompt)
        return "Interpersonal social rhythm therapy is used [@AAAAAAAA, p. 1]."

    write_draft(
        cfg,
        factory_id="run-brief",
        option=option,
        selection=selection,
        retrieve=retrieve,
        complete=complete,
    )
    assert any("bipolar II" in row for row in seen)
    assert any("Operator prompt:" in row for row in seen)


def test_write_draft_qa_keeps_new_locator(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    option = {
        "title": "Review",
        "option_id": 1,
        "sections": [
            {
                "heading": "Background",
                "job": "Name the techniques.",
                "item_keys": ["AAAAAAAA", "BBBBBBBB"],
                "locators": [
                    {"item_key": "AAAAAAAA", "pages": "1"},
                    {"item_key": "BBBBBBBB", "pages": "2"},
                ],
            }
        ],
        "allowed_keys": ["AAAAAAAA", "BBBBBBBB"],
    }
    selection = {
        "allowed_keys": ["AAAAAAAA", "BBBBBBBB"],
        "public_metadata_dois": [],
    }

    def retrieve(query, _keys):
        if "dose" in (query or "").lower():
            return [
                {"item_key": "BBBBBBBB", "pages": "2", "text": "held trials used 20 mg"}
            ]
        return [{"item_key": "AAAAAAAA", "pages": "1", "text": "IPSRT weekly sessions"}]

    def complete(prompt):
        if "Return JSON only" in prompt:
            return (
                '{"questions": ["Has anyone studied this?", "What dose is reported?"]}'
            )
        if "BBBBBBBB" in prompt.split("Allowed keys:", 1)[-1].split("\n", 1)[0]:
            return "Held trials used 20 mg [@BBBBBBBB, p. 2]."
        return "Interpersonal social rhythm therapy is used [@AAAAAAAA, p. 1]."

    result = write_draft(
        cfg,
        factory_id="run-qa",
        option=option,
        selection=selection,
        retrieve=retrieve,
        complete=complete,
    )
    draft = result.draft_path.read_text(encoding="utf-8")
    assert "[@AAAAAAAA, p. 1]" in draft
    assert "[@BBBBBBBB, p. 2]" in draft
    notes = (tmp_path / "state" / "factory" / "run-qa" / "paper" / "notes.md").read_text(
        encoding="utf-8"
    )
    assert "qa_dropped_absence" in notes
    assert "nobody has done this" not in draft.lower()
    meta = json.loads(
        (
            tmp_path / "state" / "factory" / "run-qa" / "paper" / "write_meta.json"
        ).read_text(encoding="utf-8")
    )
    assert meta["sections"][0]["qa_kept"] >= 1
    assert meta["sections"][0]["qa_dropped_absence"]


def test_write_draft_qa_empty_hits_skips_complete(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    option = {
        "title": "Review",
        "option_id": 1,
        "sections": [
            {
                "heading": "Background",
                "job": "job",
                "item_keys": ["AAAAAAAA"],
                "locators": [{"item_key": "AAAAAAAA", "pages": "1"}],
            }
        ],
        "allowed_keys": ["AAAAAAAA"],
    }
    calls = {"complete": 0}

    def retrieve(_q, _keys):
        return [{"item_key": "AAAAAAAA", "pages": "1", "text": "held passage"}]

    def complete(prompt):
        calls["complete"] += 1
        if "Return JSON only" in prompt:
            return '{"questions": ["What mechanisms remain?"]}'
        return "Supported fact [@AAAAAAAA, p. 1]."

    result = write_draft(
        cfg,
        factory_id="run-qa-empty",
        option=option,
        selection={"allowed_keys": ["AAAAAAAA"], "public_metadata_dois": []},
        retrieve=retrieve,
        complete=complete,
    )
    draft = result.draft_path.read_text(encoding="utf-8")
    assert calls["complete"] == 2
    assert "nobody has done this" not in draft.lower()
    notes = (
        tmp_path / "state" / "factory" / "run-qa-empty" / "paper" / "notes.md"
    ).read_text(encoding="utf-8")
    assert "qa_no_hits" in notes
    meta = json.loads(
        (
            tmp_path
            / "state"
            / "factory"
            / "run-qa-empty"
            / "paper"
            / "write_meta.json"
        ).read_text(encoding="utf-8")
    )
    assert meta["sections"][0]["qa_kept"] == 0
    assert meta["sections"][0]["qa_no_hits"]


def test_write_draft_drops_unmarked(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    option = {
        "title": "Review",
        "option_id": 1,
        "sections": [
            {
                "heading": "Background",
                "job": "job",
                "item_keys": ["AAAAAAAA"],
                "locators": [{"item_key": "AAAAAAAA", "pages": "1"}],
            }
        ],
        "allowed_keys": ["AAAAAAAA"],
    }
    selection = {"allowed_keys": ["AAAAAAAA"], "public_metadata_dois": []}

    def retrieve(_q, _keys):
        return [{"item_key": "AAAAAAAA", "pages": "1", "text": "held passage"}]

    def complete(_prompt):
        return "Supported fact [@AAAAAAAA, p. 1]. Unmarked hallucination."

    result = write_draft(
        cfg,
        factory_id="run1",
        option=option,
        selection=selection,
        retrieve=retrieve,
        complete=complete,
    )
    draft = result.draft_path.read_text(encoding="utf-8")
    dropped = result.dropped_path.read_text(encoding="utf-8")
    assert BANNER in draft
    assert "[@AAAAAAAA, p. 1]" in draft
    assert "Unmarked hallucination" in dropped
    assert "Unmarked hallucination" not in draft


def test_write_draft_keeps_paragraph_breaks(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    option = {
        "title": "Review",
        "option_id": 1,
        "sections": [
            {
                "heading": "Background",
                "job": "job",
                "item_keys": ["AAAAAAAA"],
                "locators": [{"item_key": "AAAAAAAA", "pages": "1"}],
            }
        ],
        "allowed_keys": ["AAAAAAAA"],
    }

    def retrieve(_q, _keys):
        return [{"item_key": "AAAAAAAA", "pages": "1", "text": "held passage"}]

    def complete(_prompt):
        return (
            "First kept sentence [@AAAAAAAA, p. 1]. Second kept [@AAAAAAAA, p. 1].\n\n"
            "Next paragraph [@AAAAAAAA, p. 1]."
        )

    result = write_draft(
        cfg,
        factory_id="run-para",
        option=option,
        selection={"allowed_keys": ["AAAAAAAA"], "public_metadata_dois": []},
        retrieve=retrieve,
        complete=complete,
    )
    draft = result.draft_path.read_text(encoding="utf-8")
    assert "\n\n" in draft.split("## Background", 1)[1]
    assert draft.count("[@AAAAAAAA, p. 1]") == 3


def test_write_draft_remaps_typo_citekey(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    option = {
        "title": "Review",
        "option_id": 1,
        "sections": [
            {
                "heading": "Background",
                "job": "job",
                "item_keys": ["HQIS4W4Y"],
                "locators": [{"item_key": "HQIS4W4Y", "pages": "p. 2"}],
            }
        ],
        "allowed_keys": ["HQIS4W4Y"],
    }

    def retrieve(_q, _keys):
        return [{"item_key": "HQIS4W4Y", "pages": "p. 2", "text": "held passage"}]

    def complete(_prompt):
        return "Methods differ [@HGIS4W4Y, p. 2]."

    result = write_draft(
        cfg,
        factory_id="run-typo",
        option=option,
        selection={"allowed_keys": ["HQIS4W4Y"], "public_metadata_dois": []},
        retrieve=retrieve,
        complete=complete,
    )
    draft = result.draft_path.read_text(encoding="utf-8")
    assert "[@HQIS4W4Y, p. 2]" in draft
    assert "HGIS4W4Y" not in draft


def test_write_draft_drops_invented_doi(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    option = {
        "title": "Review",
        "option_id": 1,
        "sections": [
            {
                "heading": "Background",
                "job": "job",
                "item_keys": ["AAAAAAAA"],
                "locators": [{"item_key": "AAAAAAAA", "pages": "1"}],
            }
        ],
        "allowed_keys": ["AAAAAAAA"],
    }
    selection = {"allowed_keys": ["AAAAAAAA"], "public_metadata_dois": []}

    def retrieve(_q, _keys):
        return [
            {
                "item_key": "AAAAAAAA",
                "pages": "1",
                "text": "held passage 10.9999 corpus",
            }
        ]

    def complete(_prompt):
        return (
            "Held fact [@AAAAAAAA, p. 1]. See also 10.9999/invented [@AAAAAAAA, p. 1]."
        )

    result = write_draft(
        cfg,
        factory_id="run-doi",
        option=option,
        selection=selection,
        retrieve=retrieve,
        complete=complete,
    )
    draft = result.draft_path.read_text(encoding="utf-8")
    dropped = result.dropped_path.read_text(encoding="utf-8")
    assert "Held fact" in draft
    assert "10.9999/invented" not in draft
    assert "invented_doi" in dropped


def test_write_draft_lists_unread(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    option = {
        "title": "Review",
        "option_id": 1,
        "sections": [
            {
                "heading": "Background",
                "job": "job",
                "item_keys": ["AAAAAAAA"],
                "locators": [{"item_key": "AAAAAAAA", "pages": "1"}],
            }
        ],
        "allowed_keys": ["AAAAAAAA"],
    }

    def retrieve(_q, _keys):
        return [{"item_key": "AAAAAAAA", "pages": "1", "text": "held passage"}]

    def complete(_prompt):
        return "Supported fact [@AAAAAAAA, p. 1]."

    result = write_draft(
        cfg,
        factory_id="run-unread",
        option=option,
        selection={"allowed_keys": ["AAAAAAAA"], "public_metadata_dois": []},
        retrieve=retrieve,
        complete=complete,
        unread={"UNREADKY"},
    )
    draft = result.draft_path.read_text(encoding="utf-8")
    notes = result.draft_path.parent.joinpath("notes.md").read_text(encoding="utf-8")
    assert "## Not read" not in draft
    assert "UNREADKY" in notes


def test_empty_retrieve_omits_section(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    option = {
        "title": "Review",
        "option_id": 1,
        "sections": [
            {
                "heading": "Thin",
                "job": "job",
                "item_keys": ["AAAAAAAA"],
                "locators": [{"item_key": "AAAAAAAA", "pages": "abstract"}],
            }
        ],
        "allowed_keys": ["AAAAAAAA"],
    }
    with pytest.raises(FactoryWriteError, match="empty draft"):
        write_draft(
            cfg,
            factory_id="run1",
            option=option,
            selection={"allowed_keys": ["AAAAAAAA"], "public_metadata_dois": []},
            retrieve=lambda *_a, **_k: [],
            complete=lambda _p: "Invented [@AAAAAAAA, abstract]",
        )
    dropped = (
        tmp_path / "state" / "factory" / "run1" / "paper" / "dropped.md"
    ).read_text(encoding="utf-8")
    assert "no retrieved passage" in dropped


def test_stuff_multi_sentence_quote_keeps_contract():
    from paperful.factory.contract import body_sentence_problems

    quote = (
        "Nothing under this Agreement shall be interpreted as requiring "
        "a Party to disclose information. Access may be subject to conditions."
    )
    text = "## Equity\n\nLead claim [@GOLDHOLD, p. 8].\n"
    out = grounded_stuff_insert(
        text,
        [{"item_key": "GOLDHOLD", "passage": quote, "pages": "p. 9"}],
        allowed_keys={"GOLDHOLD"},
    )
    assert quote in out
    assert body_sentence_problems(out, allowed={"GOLDHOLD"}) == []


def test_stuff_similarity_without_quote_not_inserted():
    text = "Body [@AAAAAAAA, abstract]."
    out = grounded_stuff_insert(
        text,
        [{"item_key": "AAAAAAAA", "passage": "", "score": 0.9}],
        allowed_keys={"AAAAAAAA"},
    )
    assert out == text
    out = grounded_stuff_insert(
        text,
        [
            {
                "item_key": "AAAAAAAA",
                "passage": "Quoted span that is long enough to count as a usable sentence.",
                "pages": "2",
            }
        ],
        allowed_keys={"AAAAAAAA"},
    )
    assert "Quoted span that is long enough" in out
    assert "[@AAAAAAAA, p. 2]" in out
    dumped = grounded_stuff_insert(
        text,
        [
            {
                "item_key": "AAAAAAAA",
                "passage": "CJ is partly funded by NIHR …",
                "pages": "12-13",
            }
        ],
        allowed_keys={"AAAAAAAA"},
    )
    assert dumped == text
    unread_hit = grounded_stuff_insert(
        text,
        [
            {
                "item_key": "NOFILE01",
                "passage": "A complete unread sentence that would otherwise look citable.",
                "pages": "2",
            }
        ],
        allowed_keys={"NOFILE01"},
        unread={"NOFILE01"},
    )
    assert unread_hit == text


def test_claim_check_moves_unsupported(tmp_path: Path):
    dropped = tmp_path / "dropped.md"
    notes = tmp_path / "notes.md"
    text = "Keep this [@AAAAAAAA, abstract].\nBad claim [@AAAAAAAA, abstract]."
    out = apply_claim_check(
        text,
        [
            {"quote": "Bad claim [@AAAAAAAA, abstract].", "status": "unsupported"},
            {"quote": "Keep this [@AAAAAAAA, abstract].", "status": "mixed"},
        ],
        dropped,
        notes,
    )
    assert "Bad claim" not in out
    assert "Keep this" in out
    assert "unsupported" in dropped.read_text(encoding="utf-8")
    assert "mixed" in notes.read_text(encoding="utf-8")


def test_tell_loop_reverts_broken_markers():
    original = "A claim [@AAAAAAAA, p. 1]"
    edited = "A claim without a marker."
    assert not tell_loop_keep(
        original,
        edited,
        binoculars_before=0.2,
        binoculars_after=0.1,
        new_unsupported=False,
    )
    kept = "A claim [@AAAAAAAA, p. 1] cleaned."
    assert tell_loop_keep(
        original,
        kept,
        binoculars_before=0.4,
        binoculars_after=0.3,
        new_unsupported=False,
    )
    assert not tell_loop_keep(
        original,
        kept,
        binoculars_before=0.2,
        binoculars_after=0.9,
        new_unsupported=False,
    )
    two = "A claim [@AAAAAAAA, p. 1]. Next claim [@BBBBBBBB, p. 2]."
    merged = "A claim and next claim [@AAAAAAAA, p. 1] [@BBBBBBBB, p. 2]."
    assert not tell_loop_keep(
        two,
        merged,
        binoculars_before=None,
        binoculars_after=None,
        new_unsupported=False,
    )


def test_tell_and_sidecar_prompts_forbid_merge():
    for prompt in (TELL_LOOP_PROMPT, PLAIN_SIDECAR_PROMPT):
        assert "placeholder" in prompt
        assert "Do not merge" in prompt
    assert "ELI5" in TELL_LOOP_PROMPT
    assert "readability" in PLAIN_SIDECAR_PROMPT.lower()


def test_plain_sidecar_writes_keep_safe_copy(tmp_path: Path):
    original = (
        f"<!-- {BANNER} -->\n\n# T\n\n"
        "A claim [@AAAAAAAA, p. 1]. Next claim [@BBBBBBBB, p. 2].\n"
    )
    edited = (
        f"<!-- {BANNER} -->\n\n# T\n\n"
        "The claim holds [@AAAAAAAA, p. 1]. The next holds [@BBBBBBBB, p. 2].\n"
    )
    dest = tmp_path / "draft.plain.md"
    allowed = {"AAAAAAAA", "BBBBBBBB"}
    assert sidecar_keep(original, edited, allowed=allowed)
    assert write_plain_sidecar(dest, original, edited, allowed=allowed)
    text = dest.read_text(encoding="utf-8")
    assert PLAIN_SIDECAR_NOTE in text
    assert BANNER in text
    assert not write_plain_sidecar(dest, original, "no markers.\n", allowed=allowed)
    assert not dest.is_file()


def test_sidecar_keep_rejects_marker_drift():
    original = "A claim [@AAAAAAAA, p. 1]. Next [@BBBBBBBB, p. 2].\n"
    allowed = {"AAAAAAAA", "BBBBBBBB"}
    assert not sidecar_keep(original, "", allowed=allowed)
    assert not sidecar_keep(
        original, "A claim [@BBBBBBBB, p. 2]. Next [@AAAAAAAA, p. 1].\n", allowed=allowed
    )
    assert not sidecar_keep(
        original, "A claim [@AAAAAAAA, p. 1]. Next [@CCCCCCCC, p. 2].\n", allowed=allowed
    )
    assert not sidecar_keep(original, "Only one [@AAAAAAAA, p. 1].\n", allowed=allowed)


def test_assemble_plain_sidecar_inserts_note_once():
    edited = f"<!-- {BANNER} -->\n\n# T\n\nA claim [@AAAAAAAA, p. 1].\n"
    text = assemble_plain_sidecar("canonical unused", edited)
    assert text.count(PLAIN_SIDECAR_NOTE) == 1
    assert text.startswith(f"<!-- {BANNER} -->")
    assert text.endswith("\n")
    again = assemble_plain_sidecar("x", text)
    assert again.count(PLAIN_SIDECAR_NOTE) == 1


def test_finish_plain_sidecar_step_writes_file(tmp_path: Path, monkeypatch):
    from paperful.factory.finish import FINISH_STEP_ORDER, default_finish_steps, finish_draft

    paper = tmp_path / "state" / "factory" / "run-plain" / "paper"
    paper.mkdir(parents=True)
    (paper / "draft.md").write_text(
        f"<!-- {BANNER} -->\n\n# T\n\nKeep [@AAAAAAAA, abstract].\n",
        encoding="utf-8",
    )
    cfg = _enable(_cfg(tmp_path))
    monkeypatch.setattr(
        "paperful.factory.finish._factory_llm_client", lambda _cfg: object()
    )

    def fake_chat(_client, request):
        content = request.messages[0]["content"]
        return content.split("\n\n", 1)[-1]

    monkeypatch.setattr("paperful.llm.client.chat", fake_chat)
    steps = {name: lambda *_a, **_k: {} for name in FINISH_STEP_ORDER}
    steps["plain_sidecar"] = default_finish_steps(cfg)["plain_sidecar"]
    finish_draft(
        cfg,
        factory_id="run-plain",
        option={"option_id": 1, "allowed_keys": ["AAAAAAAA"]},
        selection={"allowed_keys": ["AAAAAAAA"]},
        steps=steps,
    )
    sidecar = paper / "draft.plain.md"
    assert sidecar.is_file()
    text = sidecar.read_text(encoding="utf-8")
    assert PLAIN_SIDECAR_NOTE in text
    assert "[@AAAAAAAA, abstract]" in text


def test_retracted_is_comment_not_delete():
    text = "A claim [@AAAAAAAA, p. 1]\n"
    out = comment_retracted(text, ["AAAAAAAA"])
    assert "[@AAAAAAAA, p. 1]" in out
    assert "cited_retracted" in out


def test_cite_render_cited_keys_only_and_skip_pandoc(tmp_path: Path, monkeypatch):
    cfg = _enable(_cfg(tmp_path))
    paper = tmp_path / "state" / "factory" / "run1" / "paper"
    paper.mkdir(parents=True)
    (paper / "draft.md").write_text(
        f"<!-- {BANNER} -->\n\nHello [@AAAAAAAA, p. 1]\n", encoding="utf-8"
    )
    records = {
        "AAAAAAAA": {"title": "Held", "year": 2020, "doi": "10.1/a"},
        "BBBBBBBB": {"title": "Uncited", "year": 2019},
    }
    refs = refs_from_records(records, cited_keys((paper / "draft.md").read_text()))
    ids = [r["id"] for r in refs]
    assert ids == ["AAAAAAAA"]
    monkeypatch.setattr("paperful.factory.cite_render.shutil.which", lambda _n: None)
    result = render_styled(cfg, factory_id="run1", records=records, style="apa")
    assert result.skipped in {"style_unresolved", "pandoc_missing", "no_style"}
    notes = (paper / "notes.md").read_text(encoding="utf-8")
    assert "citeproc_skipped" in notes


def test_cite_render_refuses_url_style(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    paper = tmp_path / "state" / "factory" / "run1" / "paper"
    paper.mkdir(parents=True)
    (paper / "draft.md").write_text("Hello [@AAAAAAAA, abstract]\n", encoding="utf-8")
    result = render_styled(
        cfg,
        factory_id="run1",
        records={"AAAAAAAA": {"title": "T"}},
        csl="https://zotero.org/styles/apa",
    )
    assert result.skipped == "style_url_refused"


def test_cite_render_no_style_and_bad_year(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    cfg.factory_style = ""
    paper = tmp_path / "state" / "factory" / "run-csl" / "paper"
    paper.mkdir(parents=True)
    (paper / "draft.md").write_text("Hello [@AAAAAAAA, abstract]\n", encoding="utf-8")
    records = {
        "AAAAAAAA": {"title": "Held", "year": "nope"},
        "BBBBBBBB": {"title": "Uncited", "year": 2019},
    }
    refs = refs_from_records(records, ["AAAAAAAA"])
    assert refs[0]["issued"] == {}
    result = render_styled(cfg, factory_id="run-csl", records=records, style=None)
    assert result.skipped == "no_style"


def test_cursor_roundtrip(tmp_path: Path):
    cfg = _cfg(tmp_path)
    payload = create_run(cfg, prompt="p", collection="c")
    loaded = load_cursor(cfg, payload["factory_id"])
    assert loaded["prompt"] == "p"
    loaded["stage"] = "collect"
    write_cursor(cfg, loaded)
    again = load_cursor(cfg, payload["factory_id"])
    assert again["stage"] == "collect"


def test_factory_continue_help():
    res = runner.invoke(cli.app, ["factory", "continue", "--help"])
    assert res.exit_code == 0
    assert "--option" in plain_text(res.stdout)
    help_out = plain_text(runner.invoke(cli.app, ["factory", "--help"]).stdout)
    assert "submission" in help_out
    assert "revise" in help_out


def _collect_hooks():
    return CollectHooks(
        snowball=lambda *_a, **_k: {
            "rows": [
                {
                    "status": "exists",
                    "item_key": "AAAAAAAA",
                    "has_pdf": True,
                    "year": 2020,
                }
            ]
        },
        grey=lambda *_a, **_k: {
            "status": "skipped",
            "reason": "grey_search_skipped",
            "rows": [],
        },
        run_pdfs=lambda *_a, **_k: {"ok": True},
        gaps=lambda *_a, **_k: [],
        rag_ingest=lambda *_a, **_k: None,
    )


def _two_options():
    section = {
        "heading": "Background",
        "job": "Survey held work",
        "item_keys": ["AAAAAAAA"],
        "locators": [{"item_key": "AAAAAAAA", "pages": "p. 1"}],
    }
    base = {
        "option_id": 1,
        "title": "Review",
        "approach": "review",
        "question": "What is known?",
        "sections": [section],
        "will_not_claim": [],
        "thin": False,
        "allowed_keys": ["AAAAAAAA"],
    }
    return [dict(base), dict(base, option_id=2, title="Argument", approach="argument")]


def test_gates_option_json_envelope(tmp_path: Path, monkeypatch):
    import typer
    from rich.console import Console

    from paperful.factory_cmd import run_factory

    cfg = _enable(_cfg(tmp_path))
    monkeypatch.setattr("paperful.cli_runtime._cfg", lambda _p: cfg)
    with pytest.raises(typer.Exit) as exc:
        run_factory(
            Console(),
            prompt=["ocean"],
            collection=["Demo"],
            config=None,
            fmt="json",
            gates="option",
            hooks=_collect_hooks(),
            propose=lambda _c: _two_options(),
            retrieved_keys={"AAAAAAAA"},
            methods_passages=True,
        )
    assert exc.value.exit_code == 0


def test_gates_corpus_pauses(tmp_path: Path, monkeypatch):
    import typer
    from rich.console import Console

    from paperful.factory_cmd import run_factory

    cfg = _enable(_cfg(tmp_path))
    monkeypatch.setattr("paperful.cli_runtime._cfg", lambda _p: cfg)
    with pytest.raises(typer.Exit) as exc:
        run_factory(
            Console(),
            prompt=["ocean"],
            collection=["Demo"],
            config=None,
            fmt="text",
            gates="corpus",
            hooks=_collect_hooks(),
            retrieved_keys={"AAAAAAAA"},
        )
    assert exc.value.exit_code == 0
    factory_id = next((tmp_path / "state" / "factory").iterdir()).name
    cursor = load_cursor(cfg, factory_id)
    assert cursor.get("resume_after") == "corpus"
    assert cursor["status"] == "needs_human"


def test_gates_none_auto_picks_and_writes(tmp_path: Path, monkeypatch):
    from rich.console import Console

    from paperful.factory_cmd import run_factory

    cfg = _enable(_cfg(tmp_path))
    monkeypatch.setattr("paperful.cli_runtime._cfg", lambda _p: cfg)

    def retrieve(_q, _keys):
        return [{"item_key": "AAAAAAAA", "pages": "p. 1", "text": "held 12 interviews"}]

    def complete(_prompt):
        return "Twelve interviews were coded [@AAAAAAAA, p. 1]."

    run_factory(
        Console(),
        prompt=["ocean"],
        collection=["Demo"],
        config=None,
        fmt="text",
        gates="none",
        hooks=_collect_hooks(),
        propose=lambda _c: _two_options(),
        retrieve=retrieve,
        complete=complete,
        finish_steps={},
        records={"AAAAAAAA": {"title": "Held", "year": 2020, "doi": "10.1/a"}},
        cite_runner=lambda *_a, **_k: type("R", (), {"returncode": 1})(),
        retrieved_keys={"AAAAAAAA"},
        methods_passages=True,
    )
    factory_id = next((tmp_path / "state" / "factory").iterdir()).name
    draft = tmp_path / "state" / "factory" / factory_id / "paper" / "draft.md"
    assert draft.is_file()
    assert "[@AAAAAAAA" in draft.read_text(encoding="utf-8")
    telem = json.loads(
        (
            tmp_path / "state" / "factory" / factory_id / "paper" / "telemetry.json"
        ).read_text(encoding="utf-8")
    )
    assert {
        "queries_s",
        "rag_ingest_s",
        "collect_s",
        "options_s",
        "strengthen_s",
        "write_s",
        "hygiene_s",
        "cite_s",
    } <= set(telem["stage_timings"])
    assert isinstance(telem.get("total_elapsed_s"), (int, float))


def test_gates_none_refuses_argument_for_narrative_review(tmp_path: Path, monkeypatch):
    import typer
    from rich.console import Console

    from paperful.factory_cmd import run_factory

    cfg = _enable(_cfg(tmp_path))
    monkeypatch.setattr("paperful.cli_runtime._cfg", lambda _p: cfg)
    argument = dict(_two_options()[1])
    with pytest.raises(typer.Exit) as exc:
        run_factory(
            Console(),
            prompt=["Narrative review of coastal governance mechanisms."],
            collection=["Demo"],
            config=None,
            fmt="text",
            gates="none",
            hooks=_collect_hooks(),
            propose=lambda _c: [argument],
            retrieved_keys={"AAAAAAAA"},
            methods_passages=True,
        )
    assert exc.value.exit_code == 0
    factory_id = next((tmp_path / "state" / "factory").iterdir()).name
    cursor = load_cursor(cfg, factory_id)
    assert cursor.get("resume_after") == "options_genre"
    assert cursor["status"] == "needs_human"
    assert not (
        tmp_path / "state" / "factory" / factory_id / "paper" / "draft.md"
    ).is_file()


def test_duplicate_option_ids_renumber_on_disk(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    section = {
        "heading": "Background",
        "job": "Survey held work",
        "item_keys": ["AAAAAAAA"],
        "locators": [{"item_key": "AAAAAAAA", "pages": "p. 1"}],
    }
    raw = {
        "option_id": 2,
        "title": "First framing",
        "approach": "argument",
        "question": "What is known?",
        "sections": [section],
        "will_not_claim": [],
    }
    other = dict(raw, title="Second framing")
    result = propose_options(
        cfg,
        factory_id="dup-ids",
        corpus={"collection": "Demo", "held_pdfs": ["AAAAAAAA"]},
        retrieved_keys={"AAAAAAAA"},
        methods_passages=True,
        propose=lambda _c: [raw, other],
        prompt="How do institutions interact?",
    )
    assert [opt["option_id"] for opt in result.survivors] == [1, 2]
    root = tmp_path / "state" / "factory" / "dup-ids" / "options"
    assert json.loads((root / "1.json").read_text(encoding="utf-8"))["title"] == (
        "First framing"
    )
    assert json.loads((root / "2.json").read_text(encoding="utf-8"))["title"] == (
        "Second framing"
    )
    assert not (root / "3.json").is_file()


def test_finish_stop_after_claim_check(tmp_path: Path):
    from paperful.factory.finish import finish_draft
    from paperful.factory.schemas import BANNER

    paper = tmp_path / "state" / "factory" / "run-f" / "paper"
    paper.mkdir(parents=True)
    (paper / "draft.md").write_text(
        f"<!-- {BANNER} -->\n\n# T\n\nKeep [@AAAAAAAA, abstract].\n",
        encoding="utf-8",
    )
    cfg = _enable(_cfg(tmp_path))

    def claim_check(_cfg, working, ctx):
        return {"text": working.read_text(encoding="utf-8") + "\n<!-- claims -->\n"}

    def screen(_cfg, _w, _c):
        raise AssertionError("screen should not run")

    result = finish_draft(
        cfg,
        factory_id="run-f",
        option={"option_id": 1, "allowed_keys": ["AAAAAAAA"]},
        selection={"allowed_keys": ["AAAAAAAA"]},
        steps={"claim_check": claim_check, "screen": screen},
        stop_after="claim_check",
    )
    work = paper / "draft.work.md"
    assert work.is_file()
    assert "claims" in work.read_text(encoding="utf-8")
    assert "claims" not in (paper / "draft.md").read_text(encoding="utf-8")
    assert result.draft_path == work


def test_finish_skip_until_screen(tmp_path: Path):
    from paperful.factory.finish import finish_draft
    from paperful.factory.schemas import BANNER

    paper = tmp_path / "state" / "factory" / "run-skip" / "paper"
    paper.mkdir(parents=True)
    (paper / "draft.md").write_text(
        f"<!-- {BANNER} -->\n\n# T\n\nKeep [@AAAAAAAA, abstract].\n",
        encoding="utf-8",
    )
    cfg = _enable(_cfg(tmp_path))

    def claim_check(_cfg, _working, _ctx):
        raise AssertionError("claim_check should be skipped")

    def screen(_cfg, working, _ctx):
        return {"text": working.read_text(encoding="utf-8") + "\n<!-- screened -->\n"}

    result = finish_draft(
        cfg,
        factory_id="run-skip",
        option={"option_id": 1, "allowed_keys": ["AAAAAAAA"]},
        selection={"allowed_keys": ["AAAAAAAA"]},
        steps={"claim_check": claim_check, "screen": screen},
        skip_until="screen",
    )
    assert "screened" in result.draft_path.read_text(encoding="utf-8")


def test_finish_applies_text_when_optional_extra_skipped(tmp_path: Path):
    from paperful.factory.finish import finish_draft
    from paperful.factory.schemas import BANNER

    paper = tmp_path / "state" / "factory" / "run-opt-skip" / "paper"
    paper.mkdir(parents=True)
    (paper / "draft.md").write_text(
        f"<!-- {BANNER} -->\n\n# T\n\nKeep [@AAAAAAAA, abstract].\n",
        encoding="utf-8",
    )
    cfg = _enable(_cfg(tmp_path))

    def critique(_cfg, working, _ctx):
        body = working.read_text(encoding="utf-8")
        return {
            "text": body.replace("Keep", "Keep still"),
            "skipped": "ai_model_unavailable",
        }

    result = finish_draft(
        cfg,
        factory_id="run-opt-skip",
        option={"option_id": 1, "allowed_keys": ["AAAAAAAA"]},
        selection={"allowed_keys": ["AAAAAAAA"]},
        steps={"critique_revise": critique},
    )
    text = result.draft_path.read_text(encoding="utf-8")
    assert "Keep still" in text
    notes = (paper / "notes.md").read_text(encoding="utf-8")
    assert "hygiene review note: critique_revise" in notes


def test_default_finish_steps_run_offline(tmp_path: Path, monkeypatch):
    from paperful.factory.finish import default_finish_steps, finish_draft
    from paperful.factory.schemas import BANNER

    monkeypatch.setattr(
        "paperful.factory.finish._factory_llm_client", lambda _cfg: None
    )
    paper = tmp_path / "state" / "factory" / "run-d" / "paper"
    paper.mkdir(parents=True)
    (paper / "draft.md").write_text(
        f"<!-- {BANNER} -->\n\n# T\n\nKeep [@AAAAAAAA, abstract].\n\n"
        "## References\n\nA.\n",
        encoding="utf-8",
    )
    cfg = _enable(_cfg(tmp_path))
    result = finish_draft(
        cfg,
        factory_id="run-d",
        option={"option_id": 1, "allowed_keys": ["AAAAAAAA"]},
        selection={"allowed_keys": ["AAAAAAAA"]},
    )
    assert result.draft_path.is_file()
    names = set(default_finish_steps(cfg))
    assert "evidence" in names and "tell_loop" in names
    assert "publish_clean" in names
    assert "plain_sidecar" in names
    assert "critique_revise" in names
    assert "compress" in names
    assert "peer_review" not in names


def test_continue_outline_and_claims_gates(tmp_path: Path, monkeypatch):
    import typer
    from rich.console import Console

    from paperful.factory_cmd import run_factory_continue

    cfg = _enable(_cfg(tmp_path))
    monkeypatch.setattr("paperful.cli_runtime._cfg", lambda _p: cfg)
    factory_id = "run-g"
    dest = tmp_path / "state" / "factory" / factory_id
    dest.mkdir(parents=True)
    option = {
        "option_id": 1,
        "title": "Review",
        "approach": "review",
        "question": "Q",
        "allowed_keys": ["AAAAAAAA"],
        "sections": [
            {
                "heading": "Background",
                "job": "j",
                "item_keys": ["AAAAAAAA"],
                "locators": [{"item_key": "AAAAAAAA", "pages": "p. 1"}],
            }
        ],
    }
    (dest / "options").mkdir()
    (dest / "options" / "1.json").write_text(json.dumps(option), encoding="utf-8")
    (dest / "options" / "1.md").write_text("# t\n", encoding="utf-8")
    write_selection(cfg, factory_id=factory_id, option=option, fingerprint="fp")
    payload = empty_cursor(factory_id=factory_id, prompt="q", collection="Demo")
    payload["fingerprint"] = "fp"
    payload["gates"] = ["outline", "claims"]
    payload["resume_after"] = "outline"
    payload["stage"] = "needs_human"
    write_cursor(cfg, payload)

    def retrieve(_q, _keys):
        return [{"item_key": "AAAAAAAA", "pages": "p. 1", "text": "held 12"}]

    def complete(_prompt):
        return "Twelve interviews were coded [@AAAAAAAA, p. 1]."

    with pytest.raises(typer.Exit) as exc:
        run_factory_continue(
            Console(),
            factory_id=factory_id,
            option=1,
            config=None,
            fmt="text",
            retrieve=retrieve,
            complete=complete,
            finish_steps={},
            records={"AAAAAAAA": {"title": "Held", "year": 2020}},
            live_fingerprint="fp",
        )
    # claims gate after write
    assert exc.value.exit_code == 0
    cursor = load_cursor(cfg, factory_id)
    assert cursor.get("resume_after") in {"claims", "outline"} or cursor.get(
        "status"
    ) in {
        "needs_human",
        "done",
    }


def test_write_draft_batches_passages(tmp_path: Path):
    from dataclasses import replace

    cfg = replace(
        _enable(_cfg(tmp_path)),
        factory_write_batch=1,
        factory_write_cover_cap=8,
        factory_write_per_key=2,
    )
    option = {
        "title": "Review",
        "option_id": 1,
        "approach": "argument",
        "question": "How do institutions interact?",
        "sections": [
            {
                "heading": "Background",
                "job": "Develop the mechanism.",
                "item_keys": ["AAAAAAAA", "BBBBBBBB"],
                "locators": [
                    {"item_key": "AAAAAAAA", "pages": "1"},
                    {"item_key": "BBBBBBBB", "pages": "1"},
                ],
            }
        ],
        "allowed_keys": ["AAAAAAAA", "BBBBBBBB"],
    }
    prompts: list[str] = []

    def retrieve(_q, keys):
        rows = [
            {"item_key": "AAAAAAAA", "pages": "1", "text": "first held passage"},
            {"item_key": "BBBBBBBB", "pages": "1", "text": "second held passage"},
        ]
        want = set(keys or [])
        return [row for row in rows if row["item_key"] in want]

    def complete(prompt):
        prompts.append(prompt)
        if "BBBBBBBB" in prompt.split("Allowed keys:", 1)[-1].split("\n", 1)[0]:
            return "Second paper disagrees [@BBBBBBBB, p. 1]."
        return "First paper states a mechanism [@AAAAAAAA, p. 1]."

    result = write_draft(
        cfg,
        factory_id="run-batch",
        option=option,
        selection={"allowed_keys": ["AAAAAAAA", "BBBBBBBB"], "public_metadata_dois": []},
        retrieve=retrieve,
        complete=complete,
    )
    draft = result.draft_path.read_text(encoding="utf-8")
    assert len(prompts) >= 2
    assert "[@AAAAAAAA, p. 1]" in draft
    assert "[@BBBBBBBB, p. 1]" in draft
    assert "Already covered in this section" in prompts[1]
    meta = json.loads(
        (tmp_path / "state" / "factory" / "run-batch" / "paper" / "write_meta.json").read_text(
            encoding="utf-8"
        )
    )
    assert meta["schema"] == "paperful.factory.write_meta.v1"


def test_write_draft_allows_outline_locator_not_in_retrieve_pages(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    option = {
        "title": "Review",
        "option_id": 1,
        "sections": [
            {
                "heading": "Background",
                "job": "job",
                "item_keys": ["AAAAAAAA"],
                "locators": [{"item_key": "AAAAAAAA", "pages": "p. 10"}],
            }
        ],
        "allowed_keys": ["AAAAAAAA"],
    }

    def retrieve(_q, _keys):
        return [{"item_key": "AAAAAAAA", "pages": "p. 10", "text": "held on ten"}]

    def complete(_prompt):
        return "Locator from the outline is kept [@AAAAAAAA, p. 10]."

    result = write_draft(
        cfg,
        factory_id="run-loc",
        option=option,
        selection={"allowed_keys": ["AAAAAAAA"], "public_metadata_dois": []},
        retrieve=retrieve,
        complete=complete,
    )
    assert "[@AAAAAAAA, p. 10]" in result.draft_path.read_text(encoding="utf-8")


def test_strengthen_unique_locators_and_subsection(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    option = {
        "option_id": 1,
        "title": "Review",
        "approach": "review",
        "question": "Q",
        "allowed_keys": ["AAAAAAAA", "BBBBBBBB"],
        "sections": [
            {
                "heading": "Background",
                "job": "j",
                "item_keys": ["AAAAAAAA"],
                "locators": [
                    {"item_key": "AAAAAAAA", "pages": "p. 1"},
                    {"item_key": "AAAAAAAA", "pages": "p. 1"},
                ],
            }
        ],
    }
    dest = tmp_path / "state" / "factory" / "run-sub" / "options"
    dest.mkdir(parents=True)
    (dest / "1.json").write_text(json.dumps(option), encoding="utf-8")
    (dest / "1.md").write_text("# t\n", encoding="utf-8")
    write_selection(cfg, factory_id="run-sub", option=option, fingerprint="abc")

    def stuff(_cfg, _path, _lane):
        return {
            "rows": [
                {
                    "heading": "Background",
                    "hits": [
                        {
                            "item_key": "AAAAAAAA",
                            "passage": "held quote",
                            "pages": "p. 1",
                        }
                    ],
                }
            ]
        }

    def review(_cfg, _path):
        return {
            "findings": [
                {
                    "code": "outline_gap",
                    "heading": "Warrant",
                    "parent": "Background",
                    "job": "Add the warrant.",
                    "locators": [{"item_key": "BBBBBBBB", "pages": "abstract"}],
                }
            ]
        }

    out = strengthen_outline(
        cfg,
        factory_id="run-sub",
        option=option,
        fingerprint="abc",
        stuff=stuff,
        review=review,
    )
    locs = out["sections"][0]["locators"]
    assert len(locs) == 1
    subs = out["sections"][0]["subsections"]
    assert subs[0]["heading"] == "Warrant"
    assert "BBBBBBBB" in subs[0]["item_keys"]


def test_stuff_inserts_into_citing_section_not_before_refs():
    text = (
        "## Background\n\nBody [@AAAAAAAA, abstract].\n\n"
        "## Other\n\nUnrelated [@CCCCCCCC, abstract].\n\n"
        "## References\n\n- A\n"
    )
    out = grounded_stuff_insert(
        text,
        [
            {
                "item_key": "AAAAAAAA",
                "passage": "Quoted span that is long enough to count as a usable sentence.",
                "pages": "2",
            }
        ],
        allowed_keys={"AAAAAAAA"},
    )
    bg, rest = out.split("## Other", 1)
    assert "Quoted span that is long enough" in bg
    assert "Quoted span that is long enough" not in rest
    skipped = grounded_stuff_insert(
        text,
        [
            {
                "item_key": "BBBBBBBB",
                "passage": "Quoted span that is long enough to count as a usable sentence.",
                "pages": "2",
            }
        ],
        allowed_keys={"BBBBBBBB"},
    )
    assert skipped == text
