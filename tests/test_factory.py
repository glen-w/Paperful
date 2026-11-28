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
    apply_claim_check,
    comment_retracted,
    grounded_stuff_insert,
    tell_loop_keep,
)
from paperful.factory.options import propose_options, validate_option, write_selection
from paperful.factory.preflight import FactoryPreflightError, preflight
from paperful.factory.schemas import BANNER, CURSOR_SCHEMA, empty_cursor
from paperful.factory.strengthen import strengthen_outline
from paperful.factory.write import FactoryWriteError, filter_sentence, write_draft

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


def test_golden_cursor_keys():
    payload = json.loads(FIX.read_text(encoding="utf-8"))
    assert payload["schema"] == CURSOR_SCHEMA
    assert CURSOR_KEYS <= payload.keys()
    empty = empty_cursor(factory_id="x", prompt="p", collection="c")
    assert CURSOR_KEYS <= empty.keys()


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
    assert validate_option(
        bad_key, retrieved_keys=retrieved, methods_passages=False
    ) == ("free_text_key")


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
        [{"item_key": "AAAAAAAA", "passage": "quoted span", "pages": "2"}],
        allowed_keys={"AAAAAAAA"},
    )
    assert "quoted span" in out
    assert "[@AAAAAAAA, 2]" in out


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
    assert "--option" in res.stdout
    help_out = runner.invoke(cli.app, ["factory", "--help"]).stdout
    assert "submission" in help_out
    assert "revise" in help_out
