"""Extra offline coverage for factory helpers."""

from __future__ import annotations

import json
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
from paperful.factory.assess import assess_draft, should_deepen
from paperful.factory.finish import (
    FINISH_LIGHT_SKIP,
    FINISH_STEP_ORDER,
    apply_marker_safe_edits,
    comment_retracted,
    compose_manuscript,
    compress_manuscript,
    default_finish_steps,
    finish_draft,
    finish_step_order,
    mixed_date_notes,
    revise_keeps,
    tell_loop_keep,
)
from paperful.factory.genre import (
    auto_pick_option,
    briefing_prompt,
    narrative_review_prompt,
    prompt_genre,
    prompt_topic_core,
)
from paperful.factory.lanes import FACTORY_FULL_LANES, resolve_factory_lanes
from paperful.factory.options import (
    FactoryOptionsError,
    display_heading_for,
    load_option,
    propose_options,
    review_key_floor,
    review_title_for,
    scaffold_briefing_option,
    scaffold_review_option,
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


def test_retrieve_section_passages_skips_missing_lance_fragment(cfg):
    from paperful.factory.write import retrieve_section_passages

    def retrieve(_q, _keys):
        raise RuntimeError("lance error: Not found: chunks.lance/data/abc.lance")

    assert retrieve_section_passages(cfg, retrieve, "q", ["AAAAAAAA"]) == []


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


def test_cover_library_does_not_walk_every_key():
    from paperful.factory.options import cover_library, cover_key_cap

    calls: list[tuple[str, int]] = []

    def retrieve(query, keys):
        calls.append((query, len(keys)))
        return [
            {"item_key": keys[0], "pages": "p. 1", "text": "a", "year": 2024}
        ]

    pool = [f"{i:08X}"[-8:] for i in range(200)]
    covered, snippets = cover_library(
        retrieve,
        "q",
        pool,
        cap=24,
        cap_keys=100,
        queries=["mgr", "eia"],
    )
    assert len(calls) <= 20
    assert calls[0][1] == 200
    assert cover_key_cap(1709) == 100
    assert cover_key_cap(6) == 6
    assert len(snippets) <= 24
    assert len(covered) <= 100
    assert len(covered) >= 1


def test_cover_library_stratifies_queries_and_recency():
    from paperful.factory.options import cover_library

    seen: list[str] = []

    def retrieve(query, keys):
        seen.append(query)
        if query == "eia":
            return [
                {
                    "item_key": "EEEEEEEE",
                    "pages": "p. 1",
                    "text": "eia",
                    "year": 2024,
                }
            ]
        return [
            {
                "item_key": "AAAAAAAA",
                "pages": "p. 1",
                "text": "old",
                "year": 2012,
            },
            {
                "item_key": "BBBBBBBB",
                "pages": "p. 1",
                "text": "new",
                "year": 2024,
            },
        ]

    keys, snippets = cover_library(
        retrieve,
        "q",
        ["AAAAAAAA", "BBBBBBBB", "EEEEEEEE"],
        cap=3,
        cap_keys=3,
        queries=["eia"],
        recency_year=2023,
    )
    assert "eia" in seen
    assert "BBBBBBBB" in keys or snippets[0]["item_key"] == "BBBBBBBB"
    assert "EEEEEEEE" in keys


def test_prompt_required_headings_package_deal():
    from paperful.factory.options import prompt_required_headings, validate_option

    prompt = (
        "four package-deal elements: marine genetic resources; area-based "
        "management tools; environmental impact assessments; capacity-building. "
        "Add dedicated sections on institutional arrangements and cross-cutting themes."
    )
    labels = prompt_required_headings(prompt)
    assert "institutional" in labels
    assert "cross-cutting" in labels
    skinny = {
        "approach": "review",
        "sections": [{"heading": "MGR", "item_keys": ["AAAAAAAA"]}],
    }
    assert (
        validate_option(
            skinny,
            retrieved_keys={"AAAAAAAA"},
            methods_passages=True,
            prompt=prompt,
        )
        == "missing_prompt_section"
    )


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


def test_resolve_factory_lanes():
    assert resolve_factory_lanes(raw="full") == FACTORY_FULL_LANES
    assert "outline" not in FACTORY_FULL_LANES
    assert "context" in FACTORY_FULL_LANES
    assert "context-web" not in FACTORY_FULL_LANES
    assert resolve_factory_lanes(raw="off") == ()
    assert resolve_factory_lanes(raw="none") == ()
    assert resolve_factory_lanes(raw="reviewers, claims") == ("reviewers", "claims")
    assert resolve_factory_lanes(raw=["marg", "adversary", "context"]) == (
        "marg",
        "adversary",
        "context",
    )
    cfg = _cfg(Path("/tmp"))
    cfg.factory_lanes = "verify"
    assert resolve_factory_lanes(cfg) == ("verify",)
    with pytest.raises(ValueError, match="unknown peer-review lane"):
        resolve_factory_lanes(raw="not-a-lane")


def test_revise_keeps_and_marker_safe_edits():
    orig = "Held [@AAAAAAAA, abstract]."
    good = "Held firmly [@AAAAAAAA, abstract]."
    bad = "Held firmly."
    assert revise_keeps(orig, good, {"AAAAAAAA"})
    assert not revise_keeps(orig, bad, {"AAAAAAAA"})
    assert not revise_keeps(orig, "Held [@BBBBBBBB, abstract].", {"AAAAAAAA"})
    kept, applied = apply_marker_safe_edits(
        orig,
        [
            {
                "kind": "replace",
                "quote": orig,
                "replacement": good,
                "finding_ids": ["1"],
                "area": "cites",
            }
        ],
        allowed={"AAAAAAAA"},
    )
    assert applied and kept == good
    dropped, applied2 = apply_marker_safe_edits(
        orig,
        [
            {
                "kind": "replace",
                "quote": orig,
                "replacement": bad,
                "finding_ids": ["1"],
                "area": "cites",
            }
        ],
        allowed={"AAAAAAAA"},
    )
    assert not applied2 and dropped == orig


def test_critique_revise_loops_then_stops(tmp_path: Path, monkeypatch):
    from paperful.factory.schemas import BANNER

    paper = tmp_path / "state" / "factory" / "loop" / "paper"
    paper.mkdir(parents=True)
    working = paper / "draft.work.md"
    working.write_text(
        f"<!-- {BANNER} -->\n\nKeep [@AAAAAAAA, abstract].\n",
        encoding="utf-8",
    )
    calls = {"review": 0, "rewrite": 0}

    def fake_review(*_a, **_k):
        calls["review"] += 1
        return {
            "findings": [
                {
                    "lane": "suggested",
                    "code": "thin_cite",
                    "detail": "need more support",
                }
            ]
        }

    def fake_rewrite(*_a, **kwargs):
        calls["rewrite"] += 1
        if calls["rewrite"] == 1:
            return {
                "plan": {
                    "edits": [
                        {
                            "kind": "replace",
                            "quote": "Keep [@AAAAAAAA, abstract].",
                            "replacement": "Keep still [@AAAAAAAA, abstract].",
                            "finding_ids": ["a"],
                            "area": "cites",
                        }
                    ]
                }
            }
        return {"plan": {"edits": []}}

    monkeypatch.setattr("paperful.peer_review.build_peer_review", fake_review)
    monkeypatch.setattr("paperful.rewrite.build_rewrite", fake_rewrite)
    monkeypatch.setattr(
        "paperful.peer_review_ai_model.extra_available", lambda: False
    )
    cfg = _enable(_cfg(tmp_path))
    ctx = {
        "option": {"option_id": 1, "allowed_keys": ["AAAAAAAA"]},
        "selection": {"allowed_keys": ["AAAAAAAA"]},
        "allowed_keys": {"AAAAAAAA"},
        "notes_path": paper / "notes.md",
        "dropped_path": paper / "dropped.md",
        "llm_client": object(),
        "style": "",
    }
    result = default_finish_steps(cfg)["critique_revise"](cfg, working, ctx)
    assert calls["review"] == 2
    assert calls["rewrite"] == 2
    assert "skipped" not in result
    assert "Keep still [@AAAAAAAA, abstract]." in result.get("text", "")
    notes = (paper / "notes.md").read_text(encoding="utf-8")
    assert "critique: thin_cite" in notes
    assert "optional extra: ai_model_unavailable" in notes


def test_critique_revise_drops_marker_breaking_edit(tmp_path: Path, monkeypatch):
    from paperful.factory.schemas import BANNER

    paper = tmp_path / "state" / "factory" / "drop" / "paper"
    paper.mkdir(parents=True)
    working = paper / "draft.work.md"
    src = f"<!-- {BANNER} -->\n\nKeep [@AAAAAAAA, abstract].\n"
    working.write_text(src, encoding="utf-8")
    calls = {"review": 0}

    def fake_review(*_a, **_k):
        calls["review"] += 1
        return {"findings": []}

    def fake_rewrite(*_a, **_k):
        return {
            "plan": {
                "edits": [
                    {
                        "kind": "replace",
                        "quote": "Keep [@AAAAAAAA, abstract].",
                        "replacement": "Keep going.",
                        "finding_ids": ["a"],
                        "area": "cites",
                    }
                ]
            }
        }

    monkeypatch.setattr("paperful.peer_review.build_peer_review", fake_review)
    monkeypatch.setattr("paperful.rewrite.build_rewrite", fake_rewrite)
    cfg = _enable(_cfg(tmp_path))
    ctx = {
        "option": {"option_id": 1},
        "selection": {},
        "allowed_keys": {"AAAAAAAA"},
        "notes_path": paper / "notes.md",
        "dropped_path": paper / "dropped.md",
        "llm_client": object(),
        "style": "",
    }
    result = default_finish_steps(cfg)["critique_revise"](cfg, working, ctx)
    assert calls["review"] == 1
    assert "text" not in result
    assert working.read_text(encoding="utf-8") == src


def test_critique_revise_off_lanes_strips_web_and_overlays_critic(
    tmp_path: Path, monkeypatch
):
    from paperful.factory.schemas import BANNER

    paper = tmp_path / "state" / "factory" / "off" / "paper"
    paper.mkdir(parents=True)
    working = paper / "draft.work.md"
    working.write_text(
        f"<!-- {BANNER} -->\n\nKeep [@AAAAAAAA, abstract].\n",
        encoding="utf-8",
    )
    seen: dict[str, object] = {}

    def fake_review(*_a, **kwargs):
        seen["lanes"] = kwargs.get("lanes")
        return {
            "findings": [
                {"lane": "context-web", "code": "web_hit", "detail": "online"},
                {"lane": "suggested", "code": "thin_cite", "detail": "need more"},
            ]
        }

    def fake_rewrite(cfg, **kwargs):
        seen["areas"] = kwargs.get("areas")
        seen["critic"] = cfg.rewrite_critic
        seen["client"] = kwargs.get("llm_client")
        return {"plan": {"edits": []}}

    monkeypatch.setattr("paperful.peer_review.build_peer_review", fake_review)
    monkeypatch.setattr("paperful.rewrite.build_rewrite", fake_rewrite)
    cfg = _enable(_cfg(tmp_path))
    cfg.factory_lanes = "off"
    cfg.factory_critic = True
    cfg.rewrite_critic = False
    notes_path = paper / "notes.md"
    ctx = {
        "option": {"option_id": 1},
        "selection": {},
        "allowed_keys": {"AAAAAAAA"},
        "notes_path": notes_path,
        "dropped_path": paper / "dropped.md",
        "llm_client": object(),
        "style": "",
    }
    default_finish_steps(cfg)["critique_revise"](cfg, working, ctx)
    assert seen["lanes"] == ()
    assert seen["areas"] == ("cites", "structure", "comments")
    assert seen["critic"] is True
    notes = notes_path.read_text(encoding="utf-8") if notes_path.is_file() else ""
    assert "critique: thin_cite" in notes
    assert "web_hit" not in notes
    pack = ctx["peer_review_pack"]
    assert all(str(f.get("lane")) != "context-web" for f in pack["findings"])


def test_critique_revise_drops_absence_and_scopes(tmp_path: Path, monkeypatch):
    from paperful.factory.absence import has_absence_claim, is_absence_question
    from paperful.factory.schemas import BANNER

    assert has_absence_claim("Nobody has done this in the field.")
    assert is_absence_question("Has anyone studied MGR sharing?")
    assert not is_absence_question("What dose did the held trials report?")

    paper = tmp_path / "state" / "factory" / "abs" / "paper"
    paper.mkdir(parents=True)
    working = paper / "draft.work.md"
    working.write_text(
        f"<!-- {BANNER} -->\n\nKeep [@AAAAAAAA, abstract].\n",
        encoding="utf-8",
    )
    seen: dict[str, object] = {}

    def fake_review(*_a, **kwargs):
        seen["collections"] = kwargs.get("collections")
        seen["scope_keys"] = {
            getattr(it, "key", "") for it in (kwargs.get("scope_items") or [])
        }
        return {
            "findings": [
                {"lane": "context-web", "code": "web_hit", "detail": "online"},
                {
                    "lane": "context",
                    "code": "gap",
                    "detail": "nobody has done this",
                },
                {"lane": "suggested", "code": "thin_cite", "detail": "need more"},
            ]
        }

    def fake_rewrite(*_a, **kwargs):
        seen["pack"] = kwargs.get("pack")
        return {"plan": {"edits": []}}

    monkeypatch.setattr("paperful.peer_review.build_peer_review", fake_review)
    monkeypatch.setattr("paperful.rewrite.build_rewrite", fake_rewrite)
    cfg = _enable(_cfg(tmp_path))
    notes_path = paper / "notes.md"
    ctx = {
        "option": {"option_id": 1, "collection": "Demo"},
        "selection": {},
        "allowed_keys": {"AAAAAAAA"},
        "collection": "Demo",
        "notes_path": notes_path,
        "dropped_path": paper / "dropped.md",
        "llm_client": object(),
        "style": "",
    }
    default_finish_steps(cfg)["critique_revise"](cfg, working, ctx)
    assert seen["collections"] == ["Demo"]
    assert seen["scope_keys"] == {"AAAAAAAA"}
    pack = seen["pack"]
    assert isinstance(pack, dict)
    findings = pack.get("findings") or []
    assert all(str(f.get("lane")) != "context-web" for f in findings)
    assert all("nobody has done this" not in str(f.get("detail")) for f in findings)
    notes = notes_path.read_text(encoding="utf-8") if notes_path.is_file() else ""
    assert "critique: thin_cite" in notes
    assert "web_hit" not in notes
    assert "nobody has done this" not in notes


def test_style_rewrite_area_has_no_llm_client(tmp_path: Path, monkeypatch):
    from paperful.factory.schemas import BANNER

    paper = tmp_path / "state" / "factory" / "style" / "paper"
    paper.mkdir(parents=True)
    working = paper / "draft.work.md"
    working.write_text(
        f"<!-- {BANNER} -->\n\nKeep [@AAAAAAAA, abstract].\n",
        encoding="utf-8",
    )
    seen: dict[str, object] = {}

    def fake_rewrite(*_a, **kwargs):
        seen["areas"] = kwargs.get("areas")
        seen["client"] = kwargs.get("llm_client")
        return {"plan": {"edits": []}}

    monkeypatch.setattr("paperful.rewrite.build_rewrite", fake_rewrite)
    cfg = _enable(_cfg(tmp_path))
    ctx = {
        "option": {"option_id": 1},
        "selection": {},
        "allowed_keys": {"AAAAAAAA"},
        "notes_path": paper / "notes.md",
        "dropped_path": paper / "dropped.md",
        "peer_review_pack": {"findings": []},
    }
    default_finish_steps(cfg)["rewrite"](cfg, working, ctx)
    assert seen["areas"] == ("style",)
    assert seen["client"] is None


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


def test_finish_screen_calls_screen_items(tmp_path: Path, monkeypatch):
    from paperful.factory.schemas import BANNER
    from paperful.screen import ScreenFinding

    cfg = _enable(_cfg(tmp_path))
    paper = tmp_path / "state" / "factory" / "scr" / "paper"
    paper.mkdir(parents=True)
    working = paper / "draft.work.md"
    working.write_text(
        f"<!-- {BANNER} -->\n\nCite [@RETRACT1, abstract].\n",
        encoding="utf-8",
    )
    ctx = {
        "option": {"option_id": 1, "allowed_keys": ["RETRACT1"]},
        "selection": {"allowed_keys": ["RETRACT1"]},
        "allowed_keys": {"RETRACT1"},
        "notes_path": paper / "notes.md",
        "dropped_path": paper / "dropped.md",
    }
    calls: list[tuple] = []

    class _Item:
        key = "RETRACT1"

    class _Backend:
        def get_item(self, key: str):
            return _Item() if key == "RETRACT1" else None

    def fake_screen_items(client, config, items, **kwargs):
        calls.append((client, config, items, kwargs))
        return [
            ScreenFinding(
                itemKey="RETRACT1",
                code="retracted",
                title="T",
                detail="retracted",
            )
        ]

    monkeypatch.setattr(
        "paperful.catalogue.open_library", lambda _cfg: _Backend()
    )
    monkeypatch.setattr("paperful.library.mirrored", lambda _cfg, b: b)
    class _Client:
        def close(self) -> None:
            pass

    monkeypatch.setattr("paperful.pipeline.make_client", lambda _cfg: _Client())
    monkeypatch.setattr("paperful.screen.screen_items", fake_screen_items)
    out = default_finish_steps(cfg)["screen"](cfg, working, ctx)
    assert len(calls) == 1
    assert [it.key for it in calls[0][2]] == ["RETRACT1"]
    assert "RETRACT1" in out.get("text", "")


def test_collect_library_cards_scope(tmp_path: Path, monkeypatch):
    import json

    from paperful.factory.collect import CollectHooks, collect_library
    from paperful.factory.schemas import factory_dir
    from tests.test_factory import _enable, _cfg

    cfg = _enable(_cfg(tmp_path))
    monkeypatch.setattr("paperful.cli_runtime._cfg", lambda _p: cfg)
    factory_id = "libonly1"
    dest = factory_dir(cfg, factory_id)
    dest.mkdir(parents=True)
    hooks = CollectHooks(
        gaps=lambda *_a: ["MISSING"],
        rag_ingest=lambda *_a: None,
    )

    class _Item:
        def __init__(self, key: str, year: int, has_pdf: bool):
            self.key = key
            self.year = year
            self.has_pdf = has_pdf

    class _Scope:
        items = [_Item("HELDPDF", 2020, True), _Item("META", 2019, False)]

    class _Backend:
        def get_item(self, key: str):
            for it in _Scope.items:
                if it.key == key:
                    return it
            return None

    monkeypatch.setattr(
        "paperful.scope.load_scope", lambda *_a, **_k: _Scope()
    )
    result = collect_library(
        cfg,
        prompt="ocean",
        collection="ocean/BBNJ",
        factory_id=factory_id,
        backend=_Backend(),
        hooks=hooks,
    )
    assert result.held == ["HELDPDF"]
    assert result.held_no_file == ["META"]
    assert result.grey_reason == "library_only"
    card = json.loads((dest / "corpus.json").read_text(encoding="utf-8"))
    assert card["held_pdfs"] == ["HELDPDF"]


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


def test_marine_policy_vale_ini_and_manuscript_strip(tmp_path: Path):
    from paperful.factory.finish import _vale_manuscript
    from paperful.factory.schemas import BANNER
    from paperful.peer_review_vale import marine_policy_vale_ini

    ini = marine_policy_vale_ini(tmp_path)
    assert ini is not None and ini.is_file()
    text = ini.read_text(encoding="utf-8")
    assert "MarinePolicy" in text
    raw = (
        f"<!-- {BANNER} -->\n\n# Title\n\nBody [@AAAAAAAA, p. 1].\n\n"
        "## Not read\n- SKIPPED1\n"
    )
    out = _vale_manuscript(raw)
    assert BANNER not in out
    assert "Not read" not in out
    assert "Body" in out


def test_narrative_review_prompt_excludes_briefing():
    assert not narrative_review_prompt("concise briefing on bipolar II management")
    assert briefing_prompt("concise briefing on bipolar II management")
    assert prompt_genre("concise briefing on proven technique/approaches for managing bipolar II") == "briefing"
    assert narrative_review_prompt(
        "Narrative review of the BBNJ Agreement. Organise the paper around MGR."
    )
    assert prompt_genre(
        "Narrative review of the BBNJ Agreement. Organise the paper around MGR."
    ) == "review"
    assert not narrative_review_prompt("random essay topic")


def test_prompt_topic_core_keeps_bipolar_ii():
    core = prompt_topic_core(
        "concise briefing on proven technique/approaches for managing bipolar II"
    )
    assert "bipolar" in core.casefold()
    assert "briefing" not in core.casefold()


def test_briefing_review_survives_thin_keyset_on_large_shelf():
    pool = {f"K{i:07d}" for i in range(150)}
    keys = sorted(pool)[:8]
    prompt = "concise briefing on proven technique/approaches for managing bipolar II"
    chunks = [keys[:3], keys[3:6], keys[5:8]]
    headings = [
        "Acute pharmacotherapy",
        "Psychological approaches",
        "Maintenance strategies",
    ]
    sections = [
        {
            "heading": h,
            "item_keys": c,
            "locators": [{"item_key": k, "pages": "abstract"} for k in c],
        }
        for h, c in zip(headings, chunks, strict=True)
    ]
    opt = {
        "approach": "review",
        "title": "Evidence-Based Pharmacological Management of Bipolar II",
        "sections": sections,
    }
    assert (
        validate_option(
            opt,
            retrieved_keys=pool,
            methods_passages=True,
            held_pdfs=pool,
            prompt=prompt,
            covered_keys=set(sorted(pool)[:100]),
        )
        is None
    )


def test_auto_pick_prefers_on_topic_briefing_over_scaffold():
    prompt = "concise briefing on proven technique/approaches for managing bipolar II"
    pharma = {
        "option_id": 1,
        "title": "Evidence-Based Pharmacological Management of Bipolar II",
        "approach": "review",
        "sections": [
            {
                "heading": "Acute pharmacotherapy",
                "job": "Name proven pharmacological techniques.",
                "item_keys": ["AAAAAAAA", "BBBBBBBB"],
            }
        ],
        "allowed_keys": ["AAAAAAAA", "BBBBBBBB"],
    }
    scaffold = scaffold_review_option(
        prompt=prompt,
        covered_keys=[f"K{i:07d}" for i in range(40)],
        option_id=901,
    )
    scaffold["allowed_keys"] = [k for s in scaffold["sections"] for k in s["item_keys"]]
    chosen = auto_pick_option([scaffold, pharma], prompt)
    assert chosen["option_id"] == 1


def test_scaffold_briefing_option_survives_validator():
    pool = {f"K{i:07d}" for i in range(150)}
    covered = sorted(pool)[:40]
    prompt = "concise briefing on proven technique/approaches for managing bipolar II"
    opt = scaffold_briefing_option(prompt=prompt, covered_keys=covered, option_id=901)
    assert opt["title"].startswith("Briefing:")
    assert "Literature review" not in opt["title"]
    headings = " ".join(s["heading"] for s in opt["sections"])
    assert "Abstract" not in headings
    assert (
        validate_option(
            opt,
            retrieved_keys=pool,
            methods_passages=True,
            held_pdfs=pool,
            prompt=prompt,
            covered_keys=set(covered),
        )
        is None
    )


def test_oneshot_score_flags_journal_skeleton_briefing():
    from paperful.factory.oneshot_score import score_draft

    prompt = "concise briefing on proven technique/approaches for managing bipolar II"
    bad = score_draft(
        "# Literature review (scaffolded)\n\n## Abstract\n\nWork functioning [@AAAAAAAA].\n\n"
        "## Methods\n\nThe search strategy queried PubMed/Medline [@BBBBBBBB].\n\n"
        "## Policy implications\n\nPolicy [@CCCCCCCC].\n",
        prompt=prompt,
        title="Literature review (scaffolded)",
    )
    assert not bad["ok"]
    assert "journal_skeleton_on_briefing" in bad["problems"]
    good = score_draft(
        "# Briefing: managing bipolar II\n\n## Named techniques and approaches\n\n"
        "IPSRT and lamotrigine are used in bipolar II [@AAAAAAAA].\n",
        prompt=prompt,
    )
    assert good["ok"]
    assert "lamotrigine" in good["interventions"]


def test_cover_library_fills_unique_keys_from_remaining():
    from paperful.factory.options import cover_library

    def retrieve(_query, keys):
        return [
            {"item_key": k, "pages": "abstract", "text": "t"} for k in keys[:10]
        ]

    pool = [f"{i:08X}"[-8:] for i in range(200)]
    covered, snippets = cover_library(
        retrieve,
        "narrative review",
        pool,
        cap=24,
        cap_keys=100,
    )
    assert len(covered) == 100
    assert len(snippets) <= 24


def test_review_key_floor_uses_covered_not_full_pool():
    assert review_key_floor(pool_len=1709, covered_len=100, approach="review") == 100
    assert review_key_floor(pool_len=1709, covered_len=30, approach="review") == 30
    assert review_key_floor(pool_len=12, covered_len=12, approach="review") == 4
    assert (
        review_key_floor(
            pool_len=1709,
            covered_len=100,
            approach="review",
            prompt="concise briefing on proven technique/approaches for managing bipolar II",
        )
        == 4
    )


def test_validate_heading_aliases_bbnj(tmp_path: Path):
    pool = {f"K{i:07d}" for i in range(120)}
    keys = sorted(pool)
    floor = review_key_floor(pool_len=120, covered_len=80, approach="review")
    section_keys = keys[: max(floor, 80)]
    per = max(3, (len(section_keys) + 8) // 9)
    cursor = 0
    chunks: list[list[str]] = []
    for _ in range(9):
        chunk: list[str] = []
        for _ in range(per):
            chunk.append(section_keys[cursor % len(section_keys)])
            cursor += 1
        chunks.append(list(dict.fromkeys(chunk)))
    headings = [
        "Abstract",
        "Methods",
        "Marine genetic resources and benefit-sharing",
        "Area-based management tools",
        "Environmental impact assessments",
        "Capacity-building and marine technology",
        "Institutional arrangements",
        "Cross-cutting themes",
        "Policy implications",
    ]
    sections = [
        {
            "heading": h,
            "item_keys": c,
            "locators": [{"item_key": k, "pages": "abstract"} for k in c],
        }
        for h, c in zip(headings, chunks, strict=True)
    ]
    opt = {"approach": "review", "sections": sections}
    prompt = (
        "Narrative review. marine genetic resources; area-based management tools; "
        "environmental impact assessments; capacity-building. "
        "institutional arrangements and cross-cutting themes."
    )
    assert (
        validate_option(
            opt,
            retrieved_keys=pool,
            methods_passages=True,
            held_pdfs=pool,
            prompt=prompt,
            covered_keys=set(keys[:80]),
        )
        is None
    )


def test_scaffold_review_option_survives_validator():
    pool = {f"K{i:07d}" for i in range(150)}
    covered = sorted(pool)[:100]
    prompt = (
        "Narrative review of the BBNJ Agreement. marine genetic resources; "
        "area-based management; environmental impact assessments; capacity-building. "
        "institutional arrangements and cross-cutting themes."
    )
    opt = scaffold_review_option(prompt=prompt, covered_keys=covered, option_id=901)
    assert (
        validate_option(
            opt,
            retrieved_keys=pool,
            methods_passages=True,
            held_pdfs=pool,
            prompt=prompt,
            covered_keys=set(covered),
        )
        is None
    )
    used = {k for s in opt["sections"] for k in s["item_keys"]}
    assert len(used) >= review_key_floor(
        pool_len=150, covered_len=len(covered), approach="review"
    )
    headings = [s["heading"] for s in opt["sections"]]
    assert "Marine genetic resources and benefit-sharing" in headings
    assert "Capacity-building and transfer of marine technology" in headings
    assert "held work" not in " ".join(s["job"] for s in opt["sections"]).lower()
    assert "BBNJ" in opt["title"] or "capacity-building" in opt["title"].casefold()


def test_finish_order_compose_before_style():
    assert FINISH_STEP_ORDER.index("compress") < FINISH_STEP_ORDER.index("compose")
    assert FINISH_STEP_ORDER.index("compose") < FINISH_STEP_ORDER.index("claim_check")
    assert FINISH_STEP_ORDER.index("claim_check") < FINISH_STEP_ORDER.index(
        "cite_support"
    )
    assert FINISH_STEP_ORDER.index("cite_support") < FINISH_STEP_ORDER.index("screen")
    assert FINISH_STEP_ORDER.index("compose") < FINISH_STEP_ORDER.index("rewrite")
    assert FINISH_STEP_ORDER.index("assess") < FINISH_STEP_ORDER.index(
        "plain_sidecar"
    )
    assert FINISH_STEP_ORDER.index("plain_sidecar") == len(FINISH_STEP_ORDER) - 1
    assert "coherence" not in FINISH_STEP_ORDER


def test_finish_profile_light_skips_heavy_steps(tmp_path: Path):
    from dataclasses import replace

    cfg = replace(_enable(_cfg(tmp_path)), factory_finish_profile="light")
    order = finish_step_order(cfg)
    assert not any(step in FINISH_LIGHT_SKIP for step in order)


def test_finish_draft_on_step_callback(tmp_path: Path):
    from paperful.factory.schemas import factory_dir
    from paperful.fsio import atomic_write_text

    cfg = _enable(_cfg(tmp_path))
    factory_id = "finish-steps"
    paper = factory_dir(cfg, factory_id) / "paper"
    paper.mkdir(parents=True, exist_ok=True)
    atomic_write_text(paper / "draft.md", "# Draft\n\nBody [@AAAAAAAA].\n")
    seen: list[tuple[str, str]] = []

    def ev(step: str, pipeline: str, event: str, _detail: str = "") -> None:
        seen.append((step, pipeline, event))

    steps = {
        "evidence": lambda _c, _w, _x: {},
        "stuff": lambda _c, _w, _x: {},
    }

    finish_draft(
        cfg,
        factory_id=factory_id,
        option={"option_id": 1},
        selection={"allowed_keys": ["AAAAAAAA"]},
        steps=steps,
        on_step=ev,
    )
    assert ("evidence", "write", "start") in seen
    assert ("evidence", "write", "done") in seen


def test_compose_reverts_on_marker_change(tmp_path: Path, monkeypatch):
    from paperful.factory import finish as finish_mod

    cfg = _enable(_cfg(tmp_path))

    def fake_chat(_client, request):
        content = request.messages[0]["content"]
        return content.replace("«PF", "broken")

    monkeypatch.setattr("paperful.llm.get_client", lambda _cfg: object())
    monkeypatch.setattr("paperful.llm.client.chat", fake_chat)
    monkeypatch.setattr(finish_mod, "finish_llm_timeout", lambda _cfg: 1.0)

    ctx: dict = {
        "prompt": "Narrative review",
        "selection": {"question": "How?"},
        "option": {},
        "allowed_keys": {"AAAAAAAA"},
    }
    out = compose_manuscript(
        cfg, "# T\n\nKeep [@AAAAAAAA, abstract].\n", ctx
    )
    assert out is None
    assert "compose_reverted" in str(ctx.get("compose_skip") or "")


def test_assess_marks_thin_unused_and_skips_briefing():
    text = (
        "# Title\n\n## Marine Genetic Resources and Benefit-Sharing\n\n"
        "Short [@AAAAAAAA, abstract].\n"
    )
    unused = [
        {
            "heading": "Marine Genetic Resources and Benefit-Sharing",
            "item_key": "BBBBBBBB",
            "pages": "2",
            "text": "more",
        }
    ]
    payload = assess_draft(
        text,
        prompt="Narrative review of the BBNJ Agreement marine genetic resources",
        question="In what ways is this a new era?",
        approach="argument",
        unused_snippets=unused,
        option={
            "sections": [
                {
                    "heading": "Marine Genetic Resources and Benefit-Sharing",
                    "job": "Argue infrastructure.",
                }
            ]
        },
    )
    assert "Marine Genetic Resources and Benefit-Sharing" in payload["thin_headings"]
    assert payload["deepen"] is True
    assert should_deepen(
        genre="briefing",
        approach="argument",
        thin=["Background"],
        unused=unused,
        body_words=40,
    ) is False


def test_finish_assess_deepens_once(tmp_path: Path, monkeypatch):
    from paperful.factory import finish as finish_mod
    from paperful.factory.schemas import BANNER, factory_dir
    from paperful.fsio import atomic_write_json, atomic_write_text

    cfg = _enable(_cfg(tmp_path))
    factory_id = "run-deep"
    paper = factory_dir(cfg, factory_id) / "paper"
    paper.mkdir(parents=True)
    atomic_write_text(
        paper / "draft.md",
        f"<!-- {BANNER} -->\n\n# T\n\n"
        "## Background\n\nShort [@AAAAAAAA, abstract].\n\n"
        "## References\n\n- A\n",
    )
    atomic_write_json(
        paper / "write_meta.json",
        {
            "unused_snippets": [
                {
                    "heading": "Background",
                    "item_key": "AAAAAAAA",
                    "pages": "2",
                    "text": "Second held passage about the mechanism in detail.",
                }
            ]
        },
    )
    monkeypatch.setattr(
        finish_mod,
        "compose_manuscript",
        lambda _cfg, text, _ctx: text,
    )
    completes: list[str] = []

    def complete(prompt):
        completes.append(prompt)
        return "Extra grounded sentence from leftover [@AAAAAAAA, p. 2]."

    def retrieve(_q, _keys):
        return [
            {
                "item_key": "AAAAAAAA",
                "pages": "2",
                "text": "Second held passage about the mechanism in detail.",
            }
        ]

    def noop(*_a, **_k):
        return {}

    steps = {name: noop for name in FINISH_STEP_ORDER if name != "assess"}
    steps["assess"] = default_finish_steps(cfg)["assess"]
    result = finish_draft(
        cfg,
        factory_id=factory_id,
        option={
            "option_id": 1,
            "approach": "argument",
            "question": "How do institutions interact?",
            "allowed_keys": ["AAAAAAAA"],
            "sections": [
                {
                    "heading": "Background",
                    "job": "Develop the mechanism.",
                    "item_keys": ["AAAAAAAA"],
                    "locators": [
                        {"item_key": "AAAAAAAA", "pages": "abstract"},
                        {"item_key": "AAAAAAAA", "pages": "p. 2"},
                    ],
                }
            ],
        },
        selection={
            "allowed_keys": ["AAAAAAAA"],
            "approach": "argument",
            "question": "How do institutions interact?",
        },
        prompt="Narrative review of institutions",
        retrieve=retrieve,
        complete=complete,
        steps=steps,
    )
    body = result.draft_path.read_text(encoding="utf-8")
    assert completes
    assert "Extra grounded sentence" in body
    assess = json.loads((paper / "assess.json").read_text(encoding="utf-8"))
    assert assess.get("deepened") is True
    assert assess.get("deepen") is False


def test_scaffold_review_title_names_topic():
    prompt = (
        "Narrative review of the BBNJ Agreement. marine genetic resources; "
        "area-based management; environmental impact assessments; capacity-building."
    )
    assert "BBNJ" in review_title_for(prompt, ["marine genetic", "capacity"])
    assert (
        display_heading_for("capacity")
        == "Capacity-building and transfer of marine technology"
    )


def test_filter_factory_voice_and_quote_fragment():
    from paperful.factory.write import filter_sentence

    allowed = {"AAAAAAAA": {"abstract"}}
    dropped, reason = filter_sentence(
        "Held work shows a package deal [@AAAAAAAA, abstract].",
        allowed=allowed,
        public_dois=set(),
        unread=set(),
        retrieved_keys={"AAAAAAAA"},
    )
    assert dropped is None and reason == "factory_voice"
    dropped, reason = filter_sentence(
        '"The BBNJ Agreement seeks [@AAAAAAAA, abstract]',
        allowed=allowed,
        public_dois=set(),
        unread=set(),
        retrieved_keys={"AAAAAAAA"},
    )
    assert dropped is None and reason == "fragment"


def test_keep_body_drops_repeated_claim():
    from paperful.factory.write import _keep_body

    para = (
        "The package deal links genetic resources, area-based tools, impact "
        "assessments, and capacity-building in one instrument [@AAAAAAAA, abstract]."
    )
    added, drop_n, _cites, dropped = _keep_body(
        para + "\n\n" + para,
        section_allowed={"AAAAAAAA": {"abstract"}},
        public=set(),
        unread_keys=set(),
        retrieved_keys={"AAAAAAAA"},
        hay=para,
        passages=[{"item_key": "AAAAAAAA", "pages": "abstract", "text": para}],
        cites=[],
        dropped_lines=[],
        drop_n=0,
    )
    assert len(added) == 1
    assert drop_n >= 1
    assert any("repeated_claim" in line for line in dropped)


def test_compress_fixture_drops_dups_voice_and_fragments():
    from paperful.factory.assess import assess_draft, word_count, heading_word_counts
    from paperful.factory.write import MARKER_RE

    raw = (
        Path(__file__).parent / "fixtures" / "factory_compress_v1" / "draft.md"
    ).read_text(encoding="utf-8")
    out, stats = compress_manuscript(raw)
    assert stats["dropped_paragraphs"] >= 1
    assert "held work" not in out.lower()
    assert '"The BBNJ Agreement seeks' not in out
    methods = heading_word_counts(out).get("Methods", 0)
    assert methods > 0
    assert out.lower().count("inclusion followed the held shelf") == 1
    assert "Marine genetic resources and benefit-sharing" in out
    assert all(
        MARKER_RE.search(sent)
        for sent in out.split("\n")
        if sent.strip() and not sent.startswith("#") and not sent.startswith("<!--") and not sent.startswith("-")
    )
    payload = assess_draft(out, prompt="Narrative review of the BBNJ Agreement", approach="review")
    abstract_words = heading_word_counts(out).get("Abstract", 0)
    assert abstract_words < 300
    assert word_count(out) < 9000
    fat = assess_draft(
        raw.replace(
            "The BBNJ Agreement seeks to conserve marine biodiversity beyond national jurisdiction [@Q4PBFLDW, abstract].",
            ("The BBNJ Agreement seeks to conserve marine biodiversity beyond national jurisdiction [@Q4PBFLDW, abstract]. " * 40),
        ),
        prompt="Narrative review of the BBNJ Agreement",
        approach="review",
    )
    assert fat["fat_abstract"] is True
    assert any("fat abstract" in n for n in fat["notes"])
    assert fat["deepen"] is False
    assert mixed_date_notes(out)


def test_write_draft_resumes_from_work_file(tmp_path: Path):
    from paperful.factory.schemas import BANNER, factory_dir
    from paperful.factory.write import write_draft
    from tests.test_factory import _cfg, _enable

    cfg = _enable(_cfg(tmp_path))
    paper = factory_dir(cfg, "run-resume") / "paper"
    paper.mkdir(parents=True)
    paper.joinpath("draft.work.md").write_text(
        f"<!-- {BANNER} -->\n\n# T\n\n## Background\n\n"
        "First section kept [@AAAAAAAA, p. 1].\n",
        encoding="utf-8",
    )
    seen: list[str] = []

    def retrieve(_q, _keys):
        return [{"item_key": "AAAAAAAA", "pages": "1", "text": "later"}]

    def complete(prompt):
        seen.append(prompt)
        return "Second section kept [@AAAAAAAA, p. 1]."

    result = write_draft(
        cfg,
        factory_id="run-resume",
        option={
            "title": "T",
            "sections": [
                {
                    "heading": "Background",
                    "job": "One.",
                    "item_keys": ["AAAAAAAA"],
                    "locators": [{"item_key": "AAAAAAAA", "pages": "1"}],
                },
                {
                    "heading": "Later",
                    "job": "Two.",
                    "item_keys": ["AAAAAAAA"],
                    "locators": [{"item_key": "AAAAAAAA", "pages": "1"}],
                },
            ],
        },
        selection={"allowed_keys": ["AAAAAAAA"], "public_metadata_dois": []},
        retrieve=retrieve,
        complete=complete,
    )
    text = result.draft_path.read_text(encoding="utf-8")
    assert "First section kept" in text
    assert "Second section kept" in text
    assert all("Heading: Background" not in p for p in seen)


def test_section_prompt_skips_operator_prompt_on_body():
    from paperful.factory.write import _section_prompt

    body = _section_prompt(
        "Marine genetic resources and benefit-sharing",
        {"job": "Survey literature."},
        [{"item_key": "AAAAAAAA", "pages": "abstract", "text": "x"}],
        [],
        question="Narrative review of the BBNJ Agreement with every package element listed",
    )
    assert "Operator prompt:" not in body
    assert "Develop the section job" in body
    abstract = _section_prompt(
        "Abstract",
        {"job": "Summarise."},
        [{"item_key": "AAAAAAAA", "pages": "abstract", "text": "x"}],
        [],
        question="Narrative review of the BBNJ Agreement",
    )
    assert "Operator prompt:" in abstract
    assert "Develop the section job" not in abstract
    assert "250 words" in abstract
