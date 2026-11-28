"""Extra offline coverage for factory helpers."""

from __future__ import annotations

from pathlib import Path

import pytest

from paperful.factory.collect import (
    _item_has_pdf,
    _row_exists_key,
    _row_year,
    _scope_keys,
    result_from_card,
)
from paperful.factory.enrich import (
    detect_methods_passages,
    indexed_keys,
    live_collection_fingerprint,
)
from paperful.factory.finish import (
    comment_retracted,
    default_finish_steps,
    tell_loop_keep,
)
from paperful.factory.options import (
    FactoryOptionsError,
    load_option,
    propose_options,
    validate_option,
)
from paperful.factory.preflight import FactoryPreflightError, preflight
from paperful.factory.schemas import factory_search_window, parse_gates
from tests.test_factory import _cfg, _enable


def test_collect_row_helpers():
    assert _row_year({"biblio": {"year": "2019"}}) == 2019
    assert _row_year({"year": "nope"}) is None
    assert _row_exists_key({"exists_match": {"item_key": "AAAAAAAA"}}) == "AAAAAAAA"
    assert _row_exists_key({"item_key": "BBBBBBBB"}) == "BBBBBBBB"
    assert _scope_keys(None, "Demo") == set()
    card = result_from_card(
        {"collection": "Demo", "year_span": [2020], "held_pdfs": ["A"]}
    )
    assert card.collection == "Demo"
    assert _item_has_pdf(_cfg(Path("/tmp")), None, "", {}) is False


def test_parse_gates_and_window(tmp_path: Path):
    assert parse_gates("on") == parse_gates("all")
    assert parse_gates("off") == frozenset()
    assert parse_gates("corpus,all") == parse_gates("all")
    assert parse_gates("option,none") == {"option"}
    cfg = _cfg(tmp_path)
    cfg.factory_cap = 3
    assert factory_search_window(cfg) >= 200
    cfg.factory_max_candidates = 12
    assert factory_search_window(cfg) == 12


def test_preflight_dependencies(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    cfg.snowball_enabled = False
    with pytest.raises(FactoryPreflightError, match="snowball"):
        preflight(cfg, collection="Demo", prompt="p")
    cfg = _enable(_cfg(tmp_path))
    cfg.rag_enabled = False
    with pytest.raises(FactoryPreflightError, match="rag"):
        preflight(cfg, collection="Demo", prompt="p")
    cfg = _enable(_cfg(tmp_path))
    cfg.llm_enabled = False
    with pytest.raises(FactoryPreflightError, match="llm"):
        preflight(cfg, collection="Demo", prompt="p")
    with pytest.raises(FactoryPreflightError, match="prompt"):
        preflight(_enable(_cfg(tmp_path)), collection="Demo", prompt="  ")


def test_validate_option_drop_reasons():
    keys = {"AAAAAAAA"}
    assert validate_option(
        {"approach": "nope"}, retrieved_keys=keys, methods_passages=True
    )
    assert validate_option(
        {"approach": "methods", "sections": [{"item_keys": ["AAAAAAAA"]}]},
        retrieved_keys=keys,
        methods_passages=False,
    )
    assert validate_option(
        {"approach": "review", "sections": []},
        retrieved_keys=keys,
        methods_passages=True,
    )
    assert validate_option(
        {
            "approach": "review",
            "question": "nobody has done this",
            "sections": [{"item_keys": ["AAAAAAAA"]}],
        },
        retrieved_keys=keys,
        methods_passages=True,
    )
    assert validate_option(
        {"approach": "review", "sections": [{"item_keys": ["bad"]}]},
        retrieved_keys=keys,
        methods_passages=True,
    )
    assert (
        validate_option(
            {
                "approach": "review",
                "sections": [
                    {
                        "item_keys": ["AAAAAAAA"],
                        "locators": [{"item_key": "AAAAAAAA", "pages": "p. 9"}],
                    }
                ],
            },
            retrieved_keys=keys,
            methods_passages=True,
            locator_index={"AAAAAAAA": {"p. 1"}},
        )
        == "section_without_passage"
    )


def test_cover_passages_round_robins_keys():
    from paperful.factory.options import cover_passages

    def retrieve(_q, keys):
        rows = []
        for key in keys:
            rows.extend(
                [
                    {"item_key": key, "pages": "p. 1", "text": f"{key}-a"},
                    {"item_key": key, "pages": "p. 2", "text": f"{key}-b"},
                    {"item_key": key, "pages": "p. 3", "text": f"{key}-c"},
                ]
            )
        return rows

    hits = cover_passages(
        retrieve, "q", ["AAAAAAAA", "BBBBBBBB", "CCCCCCCC"], cap=6, per_key=2
    )
    keys = [h["item_key"] for h in hits]
    assert keys.count("AAAAAAAA") == 2
    assert set(keys) == {"AAAAAAAA", "BBBBBBBB", "CCCCCCCC"}


def test_propose_options_coerces_unread_page_locators(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    result = propose_options(
        cfg,
        factory_id="run-unread-loc",
        corpus={"held_no_file": ["NOFILE01"], "held_pdfs": ["AAAAAAAA"]},
        retrieved_keys={"AAAAAAAA", "NOFILE01"},
        propose=lambda _c: [
            {
                "approach": "review",
                "sections": [
                    {
                        "item_keys": ["NOFILE01"],
                        "locators": [{"item_key": "NOFILE01", "pages": "p. 9"}],
                    }
                ],
            }
        ],
    )
    assert result.survivors
    assert result.survivors[0]["sections"][0]["locators"][0]["pages"] == "abstract"


def test_load_option_missing(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    with pytest.raises(FactoryOptionsError):
        load_option(cfg, "missing", 1)


def test_enrich_without_ledger(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    assert indexed_keys(cfg, "Demo") == set()
    assert live_collection_fingerprint(cfg, "Demo")
    (tmp_path / "state" / "sections").mkdir(parents=True)
    (tmp_path / "state" / "sections" / "AAAAAAAA.json").write_text(
        '{"heading": "Methodology"}', encoding="utf-8"
    )
    assert detect_methods_passages(cfg, ["AAAAAAAA"]) is True
    assert detect_methods_passages(cfg, ["BBBBBBBB"]) is False


def test_finish_helpers_and_steps(tmp_path: Path):
    from paperful.factory.schemas import BANNER

    cfg = _enable(_cfg(tmp_path))
    paper = tmp_path / "state" / "factory" / "h" / "paper"
    paper.mkdir(parents=True)
    working = paper / "draft.work.md"
    working.write_text(
        f"<!-- {BANNER} -->\n\nKeep [@AAAAAAAA, abstract].\nIn conclusion, leftover.\n",
        encoding="utf-8",
    )
    ctx = {
        "option": {"option_id": 1, "allowed_keys": ["AAAAAAAA"]},
        "selection": {"allowed_keys": ["AAAAAAAA"]},
        "allowed_keys": {"AAAAAAAA"},
        "notes_path": paper / "notes.md",
        "dropped_path": paper / "dropped.md",
    }
    steps = default_finish_steps(cfg)
    assert not steps["rewrite"](cfg, working, ctx).get("text")
    steps["scrub"](cfg, working, ctx)
    steps["discourse"](cfg, working, ctx)
    steps["evidence"](cfg, working, ctx)
    assert comment_retracted("x", []) == "x"
    assert not tell_loop_keep(
        "a", "a", binoculars_before=1, binoculars_after=1, new_unsupported=True
    )


def test_run_factory_resume_skip_collect(tmp_path: Path, monkeypatch):
    import json

    import typer
    from rich.console import Console

    from paperful.factory.collect import CollectHooks
    from paperful.factory.cursor import write_cursor
    from paperful.factory.schemas import empty_cursor
    from paperful.factory_cmd import run_factory
    from tests.test_factory import _collect_hooks, _two_options

    cfg = _enable(_cfg(tmp_path))
    cfg.factory_resume = True
    monkeypatch.setattr("paperful.cli_runtime._cfg", lambda _p: cfg)
    factory_id = "resume1"
    dest = tmp_path / "state" / "factory" / factory_id
    dest.mkdir(parents=True)
    payload = empty_cursor(factory_id=factory_id, prompt="ocean", collection="Demo")
    payload["stage"] = "options"
    payload["status"] = "running"
    payload["fingerprint"] = "fp"
    payload["gates"] = ["option"]
    write_cursor(cfg, payload)
    (dest / "corpus.json").write_text(
        json.dumps(
            {
                "schema": "paperful.factory.corpus.v1",
                "created_at": payload["created_at"],
                "collection": "Demo",
                "held_pdfs": ["AAAAAAAA"],
                "held_no_file": [],
                "new_parents": [],
                "missing_pdfs": [],
                "year_span": [2020, 2020],
                "grey": "skipped",
                "grey_reason": "x",
                "fingerprint": "fp",
                "notes": [],
                "counts": {},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(typer.Exit) as exc:
        run_factory(
            Console(),
            prompt=["ocean"],
            collection=["Demo"],
            config=None,
            fmt="text",
            gates="option",
            resume=factory_id,
            hooks=_collect_hooks(),
            propose=lambda _c: _two_options(),
            retrieved_keys={"AAAAAAAA"},
            methods_passages=True,
        )
    assert exc.value.exit_code == 0
    del CollectHooks


def test_collect_split_and_defaults(tmp_path: Path):
    from paperful.factory.collect import (
        CollectHooks,
        _copy_held_pdfs,
        _default_gaps,
        _file_exists_into_collection,
        _needs_library,
        _split_rows,
    )

    cfg = _enable(_cfg(tmp_path))
    held, missing, created, years = _split_rows(
        cfg,
        [
            {"status": "exists", "item_key": "AAAAAAAA", "has_pdf": True, "year": 2020},
            {
                "status": "exists",
                "item_key": "BBBBBBBB",
                "has_pdf": False,
                "year": 2021,
            },
            {"status": "new", "created_key": "CCCCCCCC", "year": 2022},
            {"status": "new", "created_key": "DDDDDDDD", "year": 2023},
        ],
        cap=1,
    )
    assert held == ["AAAAAAAA"]
    assert missing == ["BBBBBBBB"]
    assert created == ["CCCCCCCC"]
    assert 2020 in years
    assert _default_gaps(cfg, "Demo", None) == []
    _file_exists_into_collection(None, "Demo", ["AAAAAAAA"])
    _copy_held_pdfs(cfg, None, ["AAAAAAAA"])
    assert _needs_library(CollectHooks(), None) is True
    assert (
        _needs_library(CollectHooks(snowball=lambda *_a, **_k: {}), object()) is False
    )
