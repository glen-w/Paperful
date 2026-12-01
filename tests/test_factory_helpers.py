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
    strip_pipeline_comments,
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
        return [{"item_key": keys[0], "pages": "p. 1", "text": "a", "year": 2024}]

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
    assert "AAAAAAAA" not in keys


def test_prompt_required_headings_package_deal():
    from paperful.factory.options import prompt_required_headings, validate_option

    prompt = (
        "four package-deal elements: marine genetic resources; area-based "
        "management tools; environmental impact assessments; capacity-building. "
        "Add dedicated sections on institutional arrangements and cross-cutting themes."
    )
    labels = prompt_required_headings(prompt)
    assert any("institutional" in lbl for lbl in labels)
    assert any("cross-cutting" in lbl for lbl in labels)
    # Open-ended prompts without explicit section enumerations impose zero hardcoded headings:
    assert (
        prompt_required_headings(
            "Write a critical review of analytic and evocative autoethnography"
        )
        == []
    )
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
    monkeypatch.setattr("paperful.peer_review_ai_model.extra_available", lambda: False)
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

    monkeypatch.setattr("paperful.catalogue.open_library", lambda _cfg: _Backend())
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

    monkeypatch.setattr("paperful.scope.load_scope", lambda *_a, **_k: _Scope())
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


def test_run_factory_skip_collect_does_not_snowball(tmp_path: Path, monkeypatch):
    import json

    import typer
    from rich.console import Console

    from paperful.factory.collect import CollectHooks
    from paperful.factory_cmd import run_factory
    from tests.test_factory import _two_options

    cfg = _enable(_cfg(tmp_path))
    monkeypatch.setattr("paperful.cli_runtime._cfg", lambda _p: cfg)

    def boom(*_a, **_k):
        raise AssertionError("skip-collect must not snowball or fetch")

    hooks = CollectHooks(
        snowball=boom,
        grey=boom,
        run_pdfs=boom,
        gaps=lambda *_a: [],
        rag_ingest=lambda *_a: None,
    )

    class _Item:
        def __init__(self, key: str, year: int, has_pdf: bool):
            self.key = key
            self.year = year
            self.has_pdf = has_pdf

    class _Scope:
        items = [_Item("HELDPDF", 2020, True)]

    class _Backend:
        def get_item(self, key: str):
            return _Scope.items[0] if key == "HELDPDF" else None

    monkeypatch.setattr("paperful.scope.load_scope", lambda *_a, **_k: _Scope())
    with pytest.raises(typer.Exit) as exc:
        run_factory(
            Console(),
            prompt=["ocean"],
            collection=["ocean/BBNJ"],
            config=None,
            fmt="text",
            gates="option",
            library_only=True,
            hooks=hooks,
            propose=lambda _c: _two_options(),
            retrieved_keys={"HELDPDF"},
            backend=_Backend(),
        )
    assert exc.value.exit_code == 0
    runs = list((tmp_path / "state" / "factory").glob("*/corpus.json"))
    assert runs
    card = json.loads(runs[0].read_text(encoding="utf-8"))
    assert card["held_pdfs"] == ["HELDPDF"]
    assert card["grey_reason"] == "library_only"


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
    assert (
        prompt_genre(
            "concise briefing on proven technique/approaches for managing bipolar II"
        )
        == "briefing"
    )
    assert narrative_review_prompt(
        "Narrative review of the BBNJ Agreement. Organise the paper around MGR."
    )
    assert (
        prompt_genre(
            "Narrative review of the BBNJ Agreement. Organise the paper around MGR."
        )
        == "review"
    )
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
        "# Briefing: managing bipolar II\n\n## Core approaches and techniques\n\n"
        "IPSRT and lamotrigine are used in bipolar II [@AAAAAAAA].\n",
        prompt=prompt,
        passage_hay="IPSRT and lamotrigine show efficacy in bipolar II maintenance.",
    )
    assert good["ok"]
    assert "lamotrigine" in good["grounded_terms"]

    # Domain-agnostic rubric works identically on non-medical topics (e.g. Autoethnography):
    autoeth_prompt = (
        "concise briefing on reflexive techniques for analytic autoethnography"
    )
    autoeth_good = score_draft(
        "# Briefing: analytic autoethnography\n\n## Reflexive fieldnote triangulation\n\n"
        "Analytic autoethnography pairs reflexive fieldnotes with member checking [@BBBBBBBB].\n",
        prompt=autoeth_prompt,
        passage_hay="Analytic autoethnography pairs reflexive fieldnotes with member checking.",
    )
    assert autoeth_good["ok"]
    assert "autoethnography" in autoeth_good["subject_hits"]


def test_cover_library_fills_unique_keys_from_remaining():
    from paperful.factory.options import cover_library

    def retrieve(_query, keys):
        return [{"item_key": k, "pages": "abstract", "text": "t"} for k in keys[:10]]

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
    assert review_key_floor(pool_len=1709, covered_len=100, approach="review") == 48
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
    assert "Marine genetic resources" in headings
    assert "Capacity-building" in headings
    assert "held work" not in " ".join(s["job"] for s in opt["sections"]).lower()
    assert "BBNJ" in opt["title"] or "capacity-building" in opt["title"].casefold()

    # Open-ended non-policy review on >=100 shelf does NOT force 'Policy implications':
    open_prompt = "Write a narrative review of analytic and evocative autoethnography"
    open_opt = scaffold_review_option(
        prompt=open_prompt, covered_keys=covered, option_id=901
    )
    open_heads = [s["heading"] for s in open_opt["sections"]]
    assert "Policy implications" not in open_heads
    assert (
        validate_option(
            open_opt,
            retrieved_keys=pool,
            methods_passages=True,
            held_pdfs=pool,
            prompt=open_prompt,
            covered_keys=set(covered),
        )
        is None
    )


def test_finish_order_compose_before_style():
    assert FINISH_STEP_ORDER.index("compress") < FINISH_STEP_ORDER.index("compose")
    assert FINISH_STEP_ORDER.index("compose") < FINISH_STEP_ORDER.index("claim_check")
    assert FINISH_STEP_ORDER.index("claim_check") < FINISH_STEP_ORDER.index(
        "cite_support"
    )
    assert FINISH_STEP_ORDER.index("cite_support") < FINISH_STEP_ORDER.index("screen")
    assert FINISH_STEP_ORDER.index("compose") < FINISH_STEP_ORDER.index("rewrite")
    assert FINISH_STEP_ORDER.index("tell_loop") < FINISH_STEP_ORDER.index(
        "publish_clean"
    )
    assert FINISH_STEP_ORDER.index("publish_clean") < FINISH_STEP_ORDER.index("assess")
    assert FINISH_STEP_ORDER.index("assess") < FINISH_STEP_ORDER.index("plain_sidecar")
    assert FINISH_STEP_ORDER.index("plain_sidecar") == len(FINISH_STEP_ORDER) - 1
    assert "coherence" not in FINISH_STEP_ORDER
    assert "publish_clean" in FINISH_STEP_ORDER


def test_strip_pipeline_comments_keeps_banner_only():
    from paperful.factory.schemas import BANNER

    raw = (
        f"<!-- {BANNER} -->\n\n"
        "## Body\n\n"
        "Held claim [@AAAAAAAA, p. 2]. <!-- cite_source_contradicted: AAAAAAAA -->\n\n"
        "<!-- discourse:discourse_scaffold: monitoring, reporting, and verification -->\n"
        "<!-- factory:corpus-methods -->\nInventory.\n<!-- /factory:corpus-methods -->\n"
    )
    cleaned, notes = strip_pipeline_comments(raw)
    assert BANNER in cleaned
    assert "cite_source_contradicted" not in cleaned
    assert "discourse_scaffold" not in cleaned
    assert "factory:corpus-methods" not in cleaned
    assert any("cite_source_contradicted" in n for n in notes)
    assert any("discourse_scaffold" in n for n in notes)


def test_clean_record_title_strips_page_header_prefix():
    from paperful.factory.cite_render import clean_record_title

    assert (
        clean_record_title("- 1 - Japan's view on The implications of the Agreement")
        == "Japan's view on The implications of the Agreement"
    )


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
    out = compose_manuscript(cfg, "# T\n\nKeep [@AAAAAAAA, abstract].\n", ctx)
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
    assert (
        should_deepen(
            genre="briefing",
            approach="argument",
            thin=["Background"],
            unused=unused,
            body_words=40,
        )
        is False
    )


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
        display_heading_for("relational ethics in family narratives")
        == "Relational ethics in family narratives"
    )
    assert (
        "autoethnography"
        in review_title_for(
            "Write a critical narrative review of analytic autoethnography."
        ).casefold()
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
        if sent.strip()
        and not sent.startswith("#")
        and not sent.startswith("<!--")
        and not sent.startswith("-")
    )
    payload = assess_draft(
        out, prompt="Narrative review of the BBNJ Agreement", approach="review"
    )
    assert payload["fat_abstract"] is False
    abstract_words = heading_word_counts(out).get("Abstract", 0)
    assert abstract_words < 300
    assert word_count(out) < 9000
    fat = assess_draft(
        raw.replace(
            "The BBNJ Agreement seeks to conserve marine biodiversity beyond national jurisdiction [@Q4PBFLDW, abstract].",
            (
                "The BBNJ Agreement seeks to conserve marine biodiversity beyond national jurisdiction [@Q4PBFLDW, abstract]. "
                * 40
            ),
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


def test_wave2_frame_then_bind_and_key_cards(tmp_path: Path, monkeypatch):
    from paperful.factory.options import (
        bind_option_passages,
        expand_truncated_heading,
        format_key_card,
        propose_options,
        recency_year_for,
    )

    crispr_prompt = (
        "Narrative review of CRISPR off-target detection since 2021: "
        "in silico prediction tools; cell-free biochemical assays; "
        "cell-based genome-wide assays."
    )
    assert recency_year_for(crispr_prompt) == 2021
    assert recency_year_for("Open-ended review of autoethnographic reflexivity") is None
    assert (
        expand_truncated_heading("In Silico", prompt=crispr_prompt)
        == "In silico prediction tools"
    )
    # Without an explicit facet in the prompt, headings are never rewritten by lookup table:
    assert expand_truncated_heading("Marine Genetic", prompt="") == "Marine Genetic"
    card = format_key_card(
        "U2BU5979",
        rec={
            "year": 2024,
            "item_type": "journalArticle",
            "first_author": "Humphries, Fran",
            "title": "Marine Genetic Resources Beyond National Jurisdiction",
        },
    )
    assert "U2BU5979" in card
    assert "[2024, journalArticle]" in card
    assert "Humphries — Marine Genetic Resources" in card

    pool = {f"K{i:07d}" for i in range(150)}
    listed = sorted(pool)[:100]
    prompt = (
        "Narrative review of policy discussions on the BBNJ Agreement: "
        "marine genetic resources and benefit-sharing; "
        "area-based management tools, including marine protected areas; "
        "environmental impact assessments; "
        "capacity-building; institutional arrangements; cross-cutting themes."
    )

    def retrieve(_q, keys):
        return [
            {"item_key": k, "pages": "p. 3", "text": "passage text", "year": 2025}
            for k in list(keys)[:15]
        ]

    compact_phase_a = {
        "option_id": 1,
        "title": "Post-Adoption BBNJ Implementation Synthesis",
        "approach": "review",
        "question": "How has BBNJ implementation evolved?",
        "sections": [
            {"heading": "Marine Genetic", "job": "ABS.", "seed_keys": [listed[0]]},
            {"heading": "Area Based", "job": "MPAs.", "seed_keys": [listed[1]]},
            {
                "heading": "Environmental Impact",
                "job": "EIA.",
                "seed_keys": [listed[2]],
            },
            {"heading": "Capacity", "job": "CBTT.", "seed_keys": [listed[3]]},
            {"heading": "Institutional", "job": "COP.", "seed_keys": [listed[4]]},
            {"heading": "Cross Cutting", "job": "Equity.", "seed_keys": [listed[5]]},
        ],
    }
    bound = bind_option_passages(
        compact_phase_a,
        prompt=prompt,
        retrieve_fn=retrieve,
        listed_keys=listed,
        retrieved_keys=pool,
        pool_len=150,
    )
    headings = [s["heading"] for s in bound["sections"]]
    assert headings[0] == "Abstract"
    assert headings[1] == "Methods"
    assert headings[-1] == "Policy implications"
    assert "Marine genetic resources and benefit-sharing" in headings
    assert "Area-based management tools, including marine protected areas" in headings
    assert (
        validate_option(
            bound,
            retrieved_keys=pool,
            methods_passages=True,
            held_pdfs=pool,
            prompt=prompt,
            covered_keys=set(listed),
        )
        is None
    )

    # When 2 LLM candidates survive, scaffolds 901/902 are NOT appended.
    bound2 = dict(bound, option_id=2, approach="policy", title="Policy Synthesis")
    cfg = _enable(_cfg(tmp_path))
    res = propose_options(
        cfg,
        factory_id="w2-opt",
        corpus={"held_pdfs": sorted(pool), "held_no_file": []},
        retrieved_keys=pool,
        methods_passages=True,
        propose=lambda _c: [bound, bound2],
        retrieve_fn=retrieve,
        prompt=prompt,
    )
    ids = [o["option_id"] for o in res.survivors]
    assert ids == [1, 2]
    assert 901 not in ids

    # Chunk-aware detect_methods_passages falls back to RAG search when state/sections is absent.
    (cfg.state_dir / "rag").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(
        "paperful.rag.index.ledger_path",
        lambda _c: cfg.state_dir / "rag" / "fake_ledger.jsonl",
    )
    (cfg.state_dir / "rag" / "fake_ledger.jsonl").write_text("{}\n", encoding="utf-8")

    class _Hit:
        section = "Materials and Methods"
        text = "Inclusion criteria and search strategy."

    monkeypatch.setattr("paperful.rag.retrieve.search", lambda *_a, **_k: [_Hit()])
    assert detect_methods_passages(cfg, ["K0000001"]) is True


def test_wave3_corpus_methods_temporal_conflicts_and_range_locators(tmp_path: Path):
    from paperful.factory.contract import verify_factory_output
    from paperful.factory.finish import detect_temporal_conflicts
    from paperful.factory.schemas import BANNER, empty_cursor, factory_dir
    from paperful.factory.write import (
        _section_prompt,
        expand_allowed_locators,
        filter_sentence,
        locator_ok,
        write_draft,
    )
    from paperful.fsio import atomic_write_json

    # 1. En-dash & constituent single-page citations inside multi-page chunks pass.
    allowed = expand_allowed_locators(
        {},
        [{"item_key": "AAAAAAAA", "pages": "pp. 3-5"}],
        allowed_keys={"AAAAAAAA"},
        unread=set(),
        public=set(),
    )
    assert locator_ok(
        "AAAAAAAA", "p. 4", allowed=allowed, public_dois=set(), unread=set()
    )
    kept, reason = filter_sentence(
        "Treaty text covers ranges [@AAAAAAAA, pp. 3–5].",
        allowed=allowed,
        public_dois=set(),
        unread=set(),
        retrieved_keys={"AAAAAAAA"},
    )
    assert reason is None and kept is not None

    # 2. Hijacked first-person fieldwork claims are dropped.
    bad_sent, bad_reason = filter_sentence(
        "Seven researchers observed 6 intergovernmental conferences [@AAAAAAAA, p. 4].",
        allowed=allowed,
        public_dois=set(),
        unread=set(),
        retrieved_keys={"AAAAAAAA"},
        hay="7 6",
    )
    assert bad_sent is None and bad_reason == "hijacked_method"

    # 3. Passage provenance header includes Author, Year, and item_type.
    prompt_txt = _section_prompt(
        "Marine genetic resources and benefit-sharing",
        {"job": "Survey ABS."},
        [
            {
                "item_key": "98PI64I9",
                "pages": "p. 2",
                "text": "Entered into force on 17 January 2026.",
                "year": 2026,
                "author": "Yu, M.",
                "item_type": "journalArticle",
            }
        ],
        [],
        mixed_dates=True,
    )
    assert "[Yu 2026, journalArticle]" in prompt_txt
    assert "past tense" in prompt_txt

    # 4. Temporal conflict detector catches EIF status clash and conflicting dates.
    clash = (
        "The BBNJ Agreement was adopted on 4 March 2023 and is not yet legally "
        "binding as it has not yet entered into force [@E5HZH67V, p. 2]. "
        "The BBNJ Agreement, adopted on 19 June 2023, entered into force on "
        "17 January 2026 [@98PI64I9, p. 2]."
    )
    conflicts = detect_temporal_conflicts(clash)
    assert len(conflicts) == 2

    # 5. Card-grounded Methods renders from corpus.json and passes verify_factory_output.
    cfg = _enable(_cfg(tmp_path))
    fid = "w3-meth"
    root = factory_dir(cfg, fid)
    (root / "options").mkdir(parents=True)
    now = "2026-11-30T00:00:00+00:00"
    cur = empty_cursor(
        factory_id=fid, prompt="Narrative review", collection="ocean/BBNJ"
    )
    cur["fingerprint"] = "fp"
    atomic_write_json(root / "cursor.json", cur)
    atomic_write_json(
        root / "corpus.json",
        {
            "schema": "paperful.factory.corpus.v1",
            "created_at": now,
            "collection": "ocean/BBNJ",
            "held_pdfs": ["AAAAAAAA", "BBBBBBBB"],
            "held_no_file": ["UUUUUUUU"],
            "new_parents": [],
            "missing_pdfs": ["UUUUUUUU"],
            "year_span": [2020, 2026],
            "grey": "skipped",
            "grey_reason": "library_only",
            "grey_review": [],
            "admit": "oa",
            "fetch_sources": ["unpaywall"],
            "fingerprint": "fp",
            "notes": [],
            "counts": {},
        },
    )
    opt = {
        "schema": "paperful.factory.option.v1",
        "option_id": 1,
        "title": "BBNJ Review",
        "approach": "review",
        "question": "How is BBNJ implemented?",
        "will_not_claim": [],
        "thin": False,
        "allowed_keys": ["AAAAAAAA", "BBBBBBBB"],
        "sections": [
            {
                "heading": "Methods",
                "job": "Describe scope.",
                "item_keys": ["AAAAAAAA"],
                "locators": [{"item_key": "AAAAAAAA", "pages": "p. 1"}],
            },
            {
                "heading": "Marine genetic resources",
                "job": "ABS.",
                "item_keys": ["BBBBBBBB"],
                "locators": [{"item_key": "BBBBBBBB", "pages": "p. 2"}],
            },
        ],
    }
    atomic_write_json(root / "options" / "1.json", opt)
    (root / "options" / "1.md").write_text("# BBNJ Review\n", encoding="utf-8")
    sel = {
        "schema": "paperful.factory.selection.v1",
        "created_at": now,
        "option_id": 1,
        "file_hash": "h",
        "allowed_keys": ["AAAAAAAA", "BBBBBBBB"],
        "public_metadata_dois": [],
        "authorizes_prose": True,
        "fingerprint": "fp",
        "question": "How is BBNJ implemented?",
        "approach": "review",
        "outline_revised": False,
    }
    atomic_write_json(root / "selection.json", sel)

    llm_prompts: list[str] = []

    def complete(p: str) -> str:
        llm_prompts.append(p)
        return "Benefit sharing applies to DSI [@BBBBBBBB, p. 2]."

    res = write_draft(
        cfg,
        factory_id=fid,
        option=opt,
        selection=sel,
        retrieve=lambda _q, _k: [
            {"item_key": "BBBBBBBB", "pages": "p. 2", "text": "DSI benefit sharing."}
        ],
        complete=complete,
        unread={"UUUUUUUU"},
    )
    draft_txt = res.draft_path.read_text(encoding="utf-8")
    assert BANNER in draft_txt
    assert "factory:corpus-methods" in draft_txt
    assert "2020 to 2026" in draft_txt
    assert all("Heading: Methods" not in p for p in llm_prompts)
    assert verify_factory_output(root, unread_keys={"UUUUUUUU"}) == []


def test_wave4_corpus_quarantine_biblio_clean_and_quote_stumps(tmp_path: Path):
    from paperful.factory.cite_render import refs_from_records
    from paperful.factory.enrich import screen_corpus_records
    from paperful.factory.finish import _usable_quote, grounded_stuff_insert

    cfg = _enable(_cfg(tmp_path))
    records = {
        "FB65FQNR": {
            "item_type": "webpage",
            "first_author": "Grok Bot",
            "year": 2026,
            "title": "* Briefing — National Implementation of the BBNJ Agreement",
        },
        "QATHIMW2": {
            "item_type": "report",
            "first_author": "Based",
            "institution": "UNEP",
            "year": 2016,
            "title": "Distr .: GENERAL Original : ENGLISH Area Based Planning Tools",
        },
        "K7SNKNR3": {
            "item_type": "report",
            "first_author": "K7SNKNR3",
            "title": "Deep Dive — BBNJ Agreement and CMS",
        },
        "3QEC3X9G": {
            "item_type": "journalArticle",
            "first_author": "Bodansky",
            "year": 2024,
            "title": "Four Treaties in One",
        },
    }
    quarantined, warns = screen_corpus_records(
        cfg, list(records.keys()), records=records
    )
    assert quarantined == {"FB65FQNR"}
    assert any("garbled_author:QATHIMW2:Based" in w for w in warns)
    assert any("garbled_author:K7SNKNR3:K7SNKNR3" in w for w in warns)

    csl_rows = {
        r["id"]: r
        for r in refs_from_records(
            {
                **records,
                "ENG12345": {
                    "item_type": "journalArticle",
                    "creators": [{"lastName": "English", "firstName": "Richard"}],
                    "year": 2021,
                    "title": "Nationalism and Political Violence",
                },
                "CNT12345": {
                    "item_type": "report",
                    "first_author": "(CONTAM)",
                    "year": 2024,
                    "title": "Risk assessment of inorganic arsenic",
                },
            },
            ["QATHIMW2", "K7SNKNR3", "3QEC3X9G", "ENG12345", "CNT12345"],
        )
    }
    assert csl_rows["QATHIMW2"]["title"] == "Area Based Planning Tools"
    assert csl_rows["QATHIMW2"]["author"] == [{"family": "UNEP"}]
    assert "author" not in csl_rows["K7SNKNR3"]
    assert csl_rows["3QEC3X9G"]["title"] == "Four Treaties in One"
    # Real human surnames ('English') with given names and institutional acronyms ('(CONTAM)') stay intact:
    assert csl_rows["ENG12345"]["author"] == [{"family": "English", "given": "Richard"}]
    assert csl_rows["CNT12345"]["author"] == [{"family": "(CONTAM)"}]

    # Real quote stumps from watched runs must all be rejected:
    bad_quotes = [
        "| Cult Med Psychiatry | | |---|---| | https://doi.org/10.1007/s11013-019-09665-2 | | | ORIGINAL PAPER | |",
        "Psychiatrists questioned diagnostic fads, including bipolar spectrum disorder. 123 Cult Med Psychiatry",
        "Summary of divalproex maintenance. **FIGURE 4** Divalproex as a first-line therapy [Colour figure can be viewed at wileyonlinelibrary.com].",
        "Short-term use is desirable but some pa-ents experience symptoma-c relief and func-onal improvement.",
        "The BBNJ Agreement seeks to reduce disparities by facilitating opportunities for countries to express interest in research cruises and",
        "More specific suggestions for how obligations in Draft Article 6 could advance regional EBM are explored in Section 4.2 below.",
    ]
    for q in bad_quotes:
        assert not _usable_quote(q), f"Expected stump rejected: {q}"

    good_q = (
        "Clinicians treating Bipolar II have a responsibility to balance "
        "their own and their patient's preferences and values."
    )
    assert _usable_quote(good_q)

    # Quote weaves directly onto the citing paragraph rather than a disconnected tail stump.
    manuscript = (
        "## Acute Management\n\n"
        "Shared decision-making supports adherence [@L6UCEHMF, p. 2].\n\n"
        "Later paragraph covers lithium dosing [@8C3LFFBV, p. 21].\n\n"
        "## References\n\n- L\n"
    )
    woven = grounded_stuff_insert(
        manuscript,
        [{"item_key": "L6UCEHMF", "passage": good_q, "pages": "p. 2"}],
        allowed_keys={"L6UCEHMF", "8C3LFFBV"},
    )
    first_para = woven.split("\n\n")[1]
    assert good_q in first_para


def test_wave5_vale_cite_masking_and_opaque_key_filter(tmp_path: Path):
    from paperful.factory.finish import (
        _drop_pre_citeproc_noise,
        _is_numbered_style,
        _vale_manuscript,
    )
    from paperful.factory.schemas import BANNER

    cfg = _enable(_cfg(tmp_path))
    csl_dir = cfg.state_dir / "csl"
    csl_dir.mkdir(parents=True, exist_ok=True)
    (csl_dir / "custom-num.csl").write_text(
        '<style version="1.0"><info><category citation-format="numeric"/></info></style>',
        encoding="utf-8",
    )
    (csl_dir / "custom-ad.csl").write_text(
        '<style version="1.0"><info><category citation-format="author-date"/></info></style>',
        encoding="utf-8",
    )
    assert _is_numbered_style("custom-num", cfg=cfg) is True
    assert _is_numbered_style("custom-ad", cfg=cfg) is False

    raw = (
        f"<!-- {BANNER} -->\n\n# Review\n\n"
        "Treaty governs ABNJ [@QNWBSYGU, p. 2] and DSI [@9BEXXQMS, p. 8].\n\n"
        "## References\n\n- Humphries (2024).\n"
    )
    mp_txt = _vale_manuscript(raw, style="custom-num", cfg=cfg)
    assert "[1]" in mp_txt and "[2]" in mp_txt
    assert "[@QNWBSYGU" not in mp_txt
    assert "## References" not in mp_txt

    apa_txt = _vale_manuscript(
        raw,
        style="custom-ad",
        records={"QNWBSYGU": {"first_author": "Humphries, F.", "year": 2024}},
        cfg=cfg,
    )
    assert "(Humphries, 2024, p. 2)" in apa_txt

    noisy_findings = [
        {
            "code": "vale_customjournal_citationstyle",
            "detail": "Journal uses numbered citations [1].",
        },
        {
            "code": "existing_or_new_code",
            "detail": "The citation key 'QNWBSYGU' appears to be an internal identifier or hash.",
        },
        {
            "code": "clarity",
            "detail": "The acronym 'BBNJ' is used here without being defined.",
        },
    ]
    cleaned = _drop_pre_citeproc_noise(noisy_findings, {"QNWBSYGU", "9BEXXQMS"})
    assert len(cleaned) == 1
    assert cleaned[0]["code"] == "clarity"


def test_wave6_relevance_gate_resume_hygiene_and_telemetry(tmp_path: Path, monkeypatch):
    from rich.console import Console

    from paperful.factory.collect import filter_relevant_candidates
    from paperful.factory.cursor import write_cursor
    from paperful.factory.finish import HYGIENE_STAGES
    from paperful.factory.queries import QueryPack
    from paperful.factory.schemas import (
        BANNER,
        STAGES,
        TELEMETRY_SCHEMA,
        empty_cursor,
        factory_dir,
    )
    from paperful.factory_cmd import _continue_body
    from paperful.fsio import atomic_write_json, atomic_write_text

    assert {"compose", "assess", "collect_run"} <= set(STAGES)
    assert {"compose", "assess"} <= HYGIENE_STAGES

    # 1. Pre-apply relevance filter drops off-topic OpenAlex keyword noise.
    pack = QueryPack(
        prompt="high seas monitoring control and surveillance under BBNJ",
        mode="distilled",
        core="BBNJ Agreement",
        queries=[
            '"high seas" "monitoring, control and surveillance"',
            "BBNJ compliance",
        ],
    )
    candidates = [
        {
            "status": "new",
            "biblio": {
                "title": "Strengthening monitoring, control and surveillance under the BBNJ Agreement"
            },
        },
        {
            "status": "new",
            "biblio": {
                "title": "Salmonid bacterial gill disease in inland freshwater hatcheries"
            },
        },
        {
            "status": "exists",
            "item_key": "AAAAAAAA",
            "biblio": {"title": "Unrelated already held item"},
        },
        {"status": "new", "created_key": "BBBBBBBB", "year": 2023},
    ]
    kept_rows, screened = filter_relevant_candidates(
        candidates, pack, min_relevance=0.25
    )
    assert screened == 1
    assert len(kept_rows) == 3

    # 2. Interrupted hygiene without finish_step runs hygiene from start & writes telemetry.json.
    cfg = _enable(_cfg(tmp_path))
    fid = "w6-res"
    root = factory_dir(cfg, fid)
    (root / "options").mkdir(parents=True)
    (root / "paper").mkdir(parents=True)
    opt = {
        "schema": "paperful.factory.option.v1",
        "option_id": 1,
        "title": "Review",
        "approach": "review",
        "question": "Q?",
        "will_not_claim": [],
        "thin": False,
        "allowed_keys": ["AAAAAAAA"],
        "sections": [
            {
                "heading": "Background",
                "job": "J",
                "item_keys": ["AAAAAAAA"],
                "locators": [{"item_key": "AAAAAAAA", "pages": "p. 1"}],
            }
        ],
    }
    atomic_write_json(root / "options" / "1.json", opt)
    atomic_write_text(root / "options" / "1.md", "# Review\n")
    atomic_write_text(
        root / "paper" / "draft.md",
        f"<!-- {BANNER} -->\n\n# Review\n\n## Background\n\nHeld claim [@AAAAAAAA, p. 1].\n",
    )
    cur = empty_cursor(factory_id=fid, prompt="Q?", collection="Demo")
    cur["stage"] = "compose"
    cur["status"] = "running"
    cur["fingerprint"] = "fp"
    write_cursor(cfg, cur)

    ran_steps: list[str] = []

    def step_ev(_c, _w, _ctx):
        ran_steps.append("evidence")
        return {}

    _continue_body(
        Console(quiet=True),
        cfg,
        factory_id=fid,
        option_id=1,
        fmt="text",
        style=None,
        csl=None,
        retrieve=None,
        complete=None,
        finish_steps={"evidence": step_ev},
        records={"AAAAAAAA": {"title": "Held", "year": 2024}},
        cite_runner=None,
        unread=set(),
        public_dois=[],
        fingerprint="fp",
        json_out=False,
    )
    assert "evidence" in ran_steps
    telem_path = root / "paper" / "telemetry.json"
    assert telem_path.is_file()
    telem = json.loads(telem_path.read_text(encoding="utf-8"))
    assert telem["schema"] == TELEMETRY_SCHEMA
    assert "hygiene_s" in telem["stage_timings"]
    assert any(row["step"] == "evidence" for row in telem["hygiene_steps"])


def test_open_ended_multi_domain_prompts_and_recency_floor():
    from paperful.factory.genre import (
        briefing_prompt,
        narrative_review_prompt,
        prompt_genre,
    )
    from paperful.factory.options import (
        _wants_policy_section,
        prompt_required_headings,
        recency_year_for,
        review_title_for,
        scaffold_briefing_option,
    )

    # 1. Humanities / qualitative research prompt
    hum = (
        "Narrative review of reflexivity in digital autoethnography: "
        "(1) relational ethics and consent; (2) platform materiality and archives; "
        "(3) voice, vulnerability, and representation."
    )
    facets_hum = prompt_required_headings(hum)
    assert len(facets_hum) >= 3
    assert any("ethics" in f.lower() for f in facets_hum)
    assert _wants_policy_section(hum, "review") is False
    assert narrative_review_prompt(hum) is True
    assert prompt_genre(hum) == "review"
    assert "autoethnography" in review_title_for(hum).lower()

    # 2. Computer science / systems briefing prompt
    cs = (
        "Concise briefing on fault-tolerant consensus in geo-replicated databases: "
        "leaderless replication, quorum intersection, and tail-latency mitigation"
    )
    assert briefing_prompt(cs) is True
    assert prompt_genre(cs) == "briefing"
    cs_opt = scaffold_briefing_option(
        prompt=cs,
        covered_keys=["K0000001", "K0000002", "K0000003", "K0000004"],
        option_id=101,
    )
    cs_heads = [s["heading"] for s in cs_opt["sections"]]
    assert "Abstract" not in cs_heads and "Methods" not in cs_heads
    assert any("quorum" in h.lower() or "replication" in h.lower() for h in cs_heads)

    # 3. Relative recency window parsing ("last 5 years")
    floor = recency_year_for(
        "Systematic review over the last 5 years of CRISPR delivery"
    )
    assert floor is not None and 2020 <= floor <= 2026


def test_structural_creator_and_title_hygiene_edge_cases(tmp_path: Path):
    from paperful.factory.cite_render import clean_record_title, refs_from_records
    from paperful.factory.enrich import screen_corpus_records

    # Human surname "English, Richard" must survive, while bare language tag "English" is dropped
    csl_human = refs_from_records(
        {
            "H1": {
                "title": "Nationalism and Historical Method",
                "authors": ["English, Richard"],
                "year": 2022,
            },
            "L1": {
                "title": "Untitled Report",
                "authors": ["English"],
                "year": 2022,
            },
        },
        ["H1", "L1"],
    )
    by_human = {row["id"]: row for row in csl_human}
    assert by_human["H1"]["author"] == [{"family": "English", "given": "Richard"}]
    assert "author" not in by_human["L1"]

    # URL/email in creator + institutional acronym "(CONTAM)"
    csl_inst = refs_from_records(
        {
            "U1": {
                "title": "Portal Entry",
                "authors": ["https://example.org/team", "editor@journal.org"],
                "year": 2023,
            },
            "I1": {
                "title": "Panel Opinion",
                "authors": ["EFSA Panel on Contaminants in the Food Chain (CONTAM)"],
                "year": 2024,
            },
        },
        ["U1", "I1"],
    )
    by_id = {row["id"]: row for row in csl_inst}
    assert "author" not in by_id["U1"]
    assert by_id["I1"]["author"] == [
        {"family": "EFSA Panel on Contaminants in the Food Chain (CONTAM)"}
    ]

    # Multi-stamp PDF frontmatter cleanup + corpus record quarantine
    dirty = (
        "ORIGINAL ARTICLE  Accepted: 12 May 2024  DOI: 10.1000/xyz  "
        "Adaptive Governance in River Basins"
    )
    cleaned_title = clean_record_title(dirty)
    assert cleaned_title == "Adaptive Governance in River Basins"

    cfg = _enable(_cfg(tmp_path))
    quarantined, warnings = screen_corpus_records(
        cfg,
        ["N1", "G1", "H1"],
        records={
            "N1": {"item_type": "note", "title": "Scratch note"},
            "G1": {
                "item_type": "journalArticle",
                "title": "Valid Paper",
                "first_author": "https://bad.example.org",
            },
            "H1": {
                "item_type": "book",
                "title": "Nationalism",
                "first_author": "English, Richard",
            },
        },
    )
    assert quarantined == {"N1"}
    assert any("garbled_author:G1" in w for w in warnings)
    assert not any("H1" in w for w in warnings)


def test_core_honesty_step_degraded_vs_optional_polish_skipped(tmp_path: Path):
    from rich.console import Console

    from paperful.factory.contract import BANNER
    from paperful.factory.cursor import (
        empty_cursor,
        factory_dir,
        load_cursor,
        write_cursor,
    )
    from paperful.factory.finish import finish_draft
    from paperful.factory_cmd import _continue_body
    from paperful.fsio import atomic_write_json, atomic_write_text

    cfg = _enable(_cfg(tmp_path))
    fid = "deg1"
    root = factory_dir(cfg, fid)
    (root / "paper").mkdir(parents=True)
    draft = root / "paper" / "draft.md"
    atomic_write_text(
        draft,
        f"<!-- {BANNER} -->\n\n# Review\n\n## Findings\n\nSupported claim [@AAAAAAAA, p. 1].\n",
    )

    def boom_claim(_c, _w, _ctx):
        raise RuntimeError("broken claim checker")

    def boom_scrub(_c, _w, _ctx):
        raise RuntimeError("broken scrubber")

    res = finish_draft(
        cfg,
        factory_id=fid,
        option={"allowed_keys": ["AAAAAAAA"]},
        selection={},
        steps={"claim_check": boom_claim, "scrub": boom_scrub},
    )
    assert any(d.startswith("claim_check:") for d in res.degraded)
    assert not any(d.startswith("scrub:") for d in res.degraded)
    by_step = {row["step"]: row for row in res.step_timings}
    assert by_step["claim_check"]["status"] == "degraded"
    assert by_step["scrub"]["status"] == "skipped"

    # End-to-end _continue_body surfaces degraded_core_hygiene in cursor + telemetry.json
    fid2 = "deg2"
    root2 = factory_dir(cfg, fid2)
    (root2 / "options").mkdir(parents=True)
    (root2 / "paper").mkdir(parents=True)
    opt = {
        "schema": "paperful.factory.option.v1",
        "option_id": 1,
        "title": "Review",
        "approach": "review",
        "question": "Q?",
        "will_not_claim": [],
        "thin": False,
        "allowed_keys": ["AAAAAAAA"],
        "sections": [
            {
                "heading": "Findings",
                "job": "J",
                "item_keys": ["AAAAAAAA"],
                "locators": [{"item_key": "AAAAAAAA", "pages": "p. 1"}],
            }
        ],
    }
    atomic_write_json(root2 / "options" / "1.json", opt)
    atomic_write_text(root2 / "options" / "1.md", "# Review\n")
    atomic_write_text(
        root2 / "paper" / "draft.md",
        f"<!-- {BANNER} -->\n\n# Review\n\n## Findings\n\nSupported claim [@AAAAAAAA, p. 1].\n",
    )
    cur = empty_cursor(factory_id=fid2, prompt="Q?", collection="Demo")
    cur["stage"] = "compose"
    cur["status"] = "running"
    cur["fingerprint"] = "fp"
    write_cursor(cfg, cur)
    _continue_body(
        Console(quiet=True),
        cfg,
        factory_id=fid2,
        option_id=1,
        fmt="text",
        style=None,
        csl=None,
        retrieve=None,
        complete=None,
        finish_steps={"claim_check": boom_claim},
        records={"AAAAAAAA": {"title": "Held", "year": 2024}},
        cite_runner=None,
        unread=set(),
        public_dois=[],
        fingerprint="fp",
        json_out=False,
    )
    telem = json.loads((root2 / "paper" / "telemetry.json").read_text(encoding="utf-8"))
    assert telem["counts"]["hygiene_degraded"] == 1
    assert any("claim_check" in d for d in telem["degraded"])
    assert "degraded_core_hygiene" in load_cursor(cfg, fid2)["notes"]


def test_wave2_dedup_creator_clean_and_review_frontmatter(tmp_path: Path):
    from paperful.factory.cite_render import (
        clean_author_label,
        clean_record_title,
        refs_from_records,
    )
    from paperful.factory.enrich import deduplicate_corpus_records
    from paperful.factory.options import bind_option_passages
    from paperful.factory.write import _passage_provenance_tag, write_corpus_methods

    cfg = _enable(_cfg(tmp_path))

    # 1. Duplicate Zotero records (like V6XP53DS + QUAWGQH3) collapse read-only.
    recs = {
        "V6XP53DS": {
            "title": "PDF RFMOs and the BBNJ Agreement: - الأمم المتحدة",
            "year": 2024,
            "doi": "",
        },
        "QUAWGQH3": {
            "title": "RFMOs and the BBNJ Agreement: الأمم المتحدة",
            "year": 2024,
            "doi": "",
        },
        "UNIQUE01": {
            "title": "Distinct Treaty Implementation Architecture Beyond National Jurisdiction",
            "year": 2025,
            "doi": "10.1000/unique.1",
        },
    }
    dedup_map, warns = deduplicate_corpus_records(
        cfg, ["V6XP53DS", "QUAWGQH3", "UNIQUE01"], records=recs
    )
    assert len(dedup_map) == 1
    assert "UNIQUE01" not in dedup_map
    assert any(w.startswith("deduplicated:") for w in warns)

    # 2. CMS handle "admin" is dropped, CSL "family" is resolved, and "PDF " prefix is stripped.
    assert (
        clean_record_title("PDF RFMOs and the BBNJ Agreement: - الأمم المتحدة")
        == "RFMOs and the BBNJ Agreement: الأمم المتحدة"
    )
    cms_rec = {
        "title": "Politics of Hosting the Secretariat",
        "year": 2026,
        "item_type": "webpage",
        "first_author": "admin",
        "creators": [{"lastName": "admin"}],
    }
    assert clean_author_label(cms_rec, key="YEBTXUED") == ""
    csl_rows = refs_from_records({"YEBTXUED": cms_rec}, ["YEBTXUED"])
    assert "author" not in csl_rows[0]
    prov_cms = _passage_provenance_tag(
        {"item_key": "YEBTXUED", "year": 2026}, records={"YEBTXUED": cms_rec}
    )
    assert "admin" not in prov_cms.lower()
    assert "Unattributed 2026" in prov_cms

    gaebel_rec = {
        "title": "Fit-for-purpose STB",
        "year": 2024,
        "item_type": "journalArticle",
        "authors": [{"family": "Gaebel", "given": "Christine"}],
    }
    prov_gaebel = _passage_provenance_tag(
        {"item_key": "D79VI9F9", "year": 2024}, records={"D79VI9F9": gaebel_rec}
    )
    assert "Gaebel 2024" in prov_gaebel

    # 3. Merged "Abstract and Methodological Framework..." splits into Abstract + Methods + Intro.
    raw_opt = {
        "option_id": 1,
        "title": "Synthesis",
        "approach": "review",
        "question": "How has the agreement been operationalized?",
        "sections": [
            {
                "heading": "Abstract and Methodological Framework for the Narrative Review",
                "job": "Frame the synthesis.",
                "seed_keys": ["UNIQUE01"],
            },
            {
                "heading": "Substantive Pillar One",
                "job": "Analyze pillar one.",
                "seed_keys": ["V6XP53DS"],
            },
        ],
    }
    bound = bind_option_passages(
        raw_opt,
        prompt="Narrative review of the literature on treaty implementation.",
        retrieve_fn=lambda _q, keys: [
            {"item_key": k, "pages": "p. 2", "text": "Evidence."} for k in keys[:2]
        ],
        listed_keys=["UNIQUE01", "V6XP53DS"],
        retrieved_keys={"UNIQUE01", "V6XP53DS"},
        pool_len=120,
        cfg=cfg,
    )
    heads = [s["heading"] for s in bound["sections"]]
    assert heads[0] == "Abstract"
    assert heads[1] == "Methods"
    assert "Introduction and Analytical Context" in heads

    # 4. write_corpus_methods documents quarantined and deduplicated counts cleanly.
    m_txt = write_corpus_methods(
        corpus={
            "collection": "demo/col",
            "held_pdfs": ["UNIQUE01", "V6XP53DS"],
            "held_no_file": [],
            "new_parents": [],
            "year_span": [2020, 2026],
            "grey_reason": "library_only",
            "excluded_synthetic_keys": ["FB65FQNR"],
            "deduplicated_keys": {"QUAWGQH3": "V6XP53DS"},
        },
        queries_pack=None,
        option=bound,
        selection={"allowed_keys": ["UNIQUE01", "V6XP53DS"]},
    )
    assert "excluded 1 non-bibliographic" in m_txt
    assert "collapsed 1 duplicate" in m_txt


def test_wave3_cross_section_hub_cap_and_round_robin_passages(tmp_path: Path) -> None:
    from collections import Counter

    from paperful.config import Config
    from paperful.factory.options import bind_option_passages
    from paperful.factory.write import prioritize_uncited_passages

    cfg = Config(out_dir=tmp_path)
    # 50 keys: 5 hub keys returned at the top of every query + 45 specialist keys.
    hub_keys = [f"HUBKEY0{i}" for i in range(1, 6)]
    spec_keys = [f"SPEC{i:04d}" for i in range(1, 46)]
    all_keys = hub_keys + spec_keys

    def _hub_heavy_retrieve(_q: str, pool: list[str]) -> list[dict[str, str]]:
        # Always rank hub keys ahead of specialist keys to simulate BM25 overview bias.
        ordered = [k for k in hub_keys if k in pool] + [
            k for k in spec_keys if k in pool
        ]
        return [
            {"item_key": k, "pages": f"p. {(idx % 9) + 1}", "text": f"Passage for {k}"}
            for idx, k in enumerate(ordered[:24])
        ]

    cover_snippets = {
        k: [
            {
                "item_key": k,
                "pages": "p. 14",
                "text": "genetic sequence benefit sharing",
            }
        ]
        if k.endswith("0040")
        else [
            {
                "item_key": k,
                "pages": "p. 7",
                "text": "environmental impact assessment thresholds",
            }
        ]
        for k in all_keys
    }
    key_cards = {
        k: (
            f"- {k} (2025) Author: Digital sequence benefit sharing mechanisms"
            if k.endswith("0040")
            else f"- {k} (2025) Author: Specialist marine governance paper"
        )
        for k in all_keys
    }

    raw_opt = {
        "option_id": 1,
        "title": "Synthesis",
        "approach": "review",
        "question": "How are governance mechanisms structured?",
        "sections": [
            {"heading": "Abstract", "job": "Summarize.", "seed_keys": ["HUBKEY01"]},
            {"heading": "Methods", "job": "Methods.", "seed_keys": ["HUBKEY01"]},
            {
                "heading": "Genetic Resources and Benefit Sharing",
                "job": "Analyze digital sequence benefit sharing.",
                "seed_keys": ["HUBKEY01"],
            },
            {
                "heading": "Area-Based Management Tools",
                "job": "Analyze spatial conservation.",
                "seed_keys": ["HUBKEY02"],
            },
            {
                "heading": "Environmental Impact Assessments",
                "job": "Analyze EIA screening thresholds.",
                "seed_keys": ["HUBKEY03"],
            },
            {
                "heading": "Capacity Building and Technology Transfer",
                "job": "Analyze institutional finance.",
                "seed_keys": ["HUBKEY04"],
            },
        ],
    }

    bound = bind_option_passages(
        raw_opt,
        prompt="Narrative review of treaty implementation mechanisms.",
        retrieve_fn=_hub_heavy_retrieve,
        listed_keys=all_keys,
        retrieved_keys=set(all_keys),
        pool_len=120,
        cfg=cfg,
        cover_snippets=cover_snippets,
        key_cards=key_cards,
    )
    non_front = [
        s
        for s in bound["sections"]
        if s["heading"].casefold() not in {"abstract", "methods"}
    ]
    counts: Counter[str] = Counter()
    for sec in non_front:
        for k in sec["item_keys"]:
            counts[k] += 1
    # Hub keys cannot monopolize all 4 thematic sections when specialist keys exist.
    for hk in hub_keys:
        assert counts[hk] <= 2

    # Lexical affinity routes SPEC0040 (genetic sequence benefit sharing) to Genetic Resources,
    # and hydrates its real p. 14 locator instead of falling back to "abstract".
    mgr_sec = next(s for s in non_front if "Genetic Resources" in s["heading"])
    assert "SPEC0040" in mgr_sec["item_keys"]
    mgr_locs = {loc["item_key"]: loc["pages"] for loc in mgr_sec["locators"]}
    assert mgr_locs["SPEC0040"] == "p. 14"

    # Uncited Round-1 passages precede already-cited hub passages in Batch 1.
    raw_passages = [
        {"item_key": "HUBKEY01", "pages": "p. 1", "text": "Hub 1"},
        {"item_key": "HUBKEY02", "pages": "p. 2", "text": "Hub 2"},
        {"item_key": "SPEC0009", "pages": "p. 3", "text": "Fresh 9"},
        {"item_key": "SPEC0010", "pages": "p. 4", "text": "Fresh 10"},
        {"item_key": "HUBKEY01", "pages": "p. 5", "text": "Hub 1 second"},
    ]
    reordered = prioritize_uncited_passages(
        raw_passages,
        already_cited_keys={"HUBKEY01", "HUBKEY02"},
        section_keys=["HUBKEY01", "HUBKEY02", "SPEC0009", "SPEC0010"],
    )
    assert [p["item_key"] for p in reordered[:4]] == [
        "SPEC0009",
        "SPEC0010",
        "HUBKEY01",
        "HUBKEY02",
    ]
    assert reordered[4]["pages"] == "p. 5"


def test_wave4_ref_sync_acronym_guard_scrub_date_and_zot_resilience(
    tmp_path: Path, monkeypatch
) -> None:
    import httpx

    from paperful.catalogue import MirrorCatalogue, open_library
    from paperful.config import Config
    from paperful.factory.finish import (
        acronym_expansions_consistent,
        repair_prose_glitches,
        revise_keeps,
        sync_markdown_references,
    )
    from paperful.peer_review_extract import ExtractedDoc
    from paperful.peer_review_llm import suggested_from_llm
    from paperful.zot import ZoteroLocal

    cfg = Config(out_dir=tmp_path)

    # 1. Post-hygiene ## References synchronization prunes dropped keys & adds new ones.
    draft_with_orphan_ref = (
        "# Title\n\n"
        "## Pillar\n\n"
        "Treaty capacity rules require stable funding [@KEEP0001, p. 4]. "
        "Monitoring expands transparency [@NEWKEY02, p. 9].\n\n"
        "## References\n\n"
        "- Smith (2025). Kept paper. [KEEP0001]\n"
        "- Orphan (2024). Dropped by claim check. [3374B37D]\n"
        "<!-- discourse:hedge: sample -->\n"
    )
    synced = sync_markdown_references(
        draft_with_orphan_ref,
        cfg=cfg,
        records={
            "NEWKEY02": {
                "title": "Transparency in Ocean Governance",
                "year": 2026,
                "creators": [{"family": "Gaebel", "given": "C."}],
            }
        },
    )
    assert "[3374B37D]" not in synced
    assert "[KEEP0001]" in synced
    assert "- Gaebel (2026). Transparency in Ocean Governance. [NEWKEY02]" in synced
    assert "<!-- discourse:hedge: sample -->" in synced

    # 2. Acronym-expansion initialism guard blocks mismatched expansions in revise_keeps.
    orig_sent = "Spatial plans deploy SPEIs in deep basins [@KEEP0001, p. 4]."
    bad_edit = (
        "Spatial plans deploy Area of Particular Environmental Interest (SPEIs) "
        "in deep basins [@KEEP0001, p. 4]."
    )
    good_edit = (
        "Spatial plans deploy Area-Based Management Tools (ABMTs) and SPEIs "
        "in deep basins [@KEEP0001, p. 4]."
    )
    assert not acronym_expansions_consistent(orig_sent, bad_edit)
    assert not revise_keeps(orig_sent, bad_edit, {"KEEP0001"})
    assert acronym_expansions_consistent(orig_sent, good_edit)
    assert revise_keeps(orig_sent, good_edit, {"KEEP0001"})
    assert acronym_expansions_consistent(
        "",
        "Parties under the United Nations Convention on the Law of the Sea (UNCLOS) "
        "convene at the Conference of the Parties (COP) to limit Greenhouse Gases (GHGs).",
    )
    assert not acronym_expansions_consistent(
        "",
        "States adopted a Marine Policy Framework (MPAs) across basins.",
    )

    # 3. Deterministic scrub repairs bare `(YYYY) <verb>` and doubled quote-commas.
    glitchy = (
        "## Governance\n\n"
        'Treaties define "common heritage,", while setting rules [@8J8AWH3B, p. 3]. '
        "(2024) suggest trade-offs between strict liability and participation [@8J8AWH3B, p. 11].\n"
    )
    repaired = repair_prose_glitches(
        glitchy,
        cfg=cfg,
        records={
            "8J8AWH3B": {
                "title": "Liability Trade-offs",
                "year": 2024,
                "creators": [
                    {"lastName": "Gaebel", "firstName": "C."},
                    {"lastName": "Ardron", "firstName": "J."},
                    {"lastName": "Gjerde", "firstName": "K."},
                ],
            }
        },
    )
    assert '"common heritage", while' in repaired
    assert "]. Gaebel et al. (2024) suggest trade-offs" in repaired
    assert "]. (2024) suggest" not in repaired

    # 4. Reviewer current-date grounding header prevents false temporal flags on 2025-2026 works.
    seen_prompts: list[str] = []

    class _StubReviewClient:
        def chat_stream(self, req):
            for msg in req.messages:
                if msg.get("role") == "user":
                    seen_prompts.append(str(msg.get("content") or ""))
            yield '{"summary":"ok","comments":[],"questions":[]}'

    doc = ExtractedDoc(
        text="Recent treaty analyses from 2026 evaluate benefit sharing.",
        format="md",
        paragraphs=["Recent treaty analyses from 2026 evaluate benefit sharing."],
    )
    suggested_from_llm(
        cfg,
        doc,
        [],
        item=None,
        client=_StubReviewClient(),
        force=True,
        lanes=("reviewers",),
    )
    assert seen_prompts
    assert "Current UTC date:" in seen_prompts[0]
    assert "are published sources, not future projections." in seen_prompts[0]

    # 5. ZoteroLocal.listing retries transient 500s, and open_library falls back to mirror on HTTPError.
    monkeypatch.setattr("paperful.zot.time.sleep", lambda _s: None)
    calls = {"n": 0}

    def _flaky_transport(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/items/top"):
            calls["n"] += 1
            if calls["n"] == 1:
                return httpx.Response(500, request=request, text="SQLite busy")
            return httpx.Response(
                200,
                request=request,
                headers={"Last-Modified-Version": "42"},
                json=[
                    {
                        "key": "KEEP0001",
                        "data": {"key": "KEEP0001", "title": "Recovered"},
                    }
                ],
            )
        return httpx.Response(
            200,
            request=request,
            headers={"X-Zotero-Version": "7.0", "Zotero-API-Version": "3"},
            text="ok",
        )

    class _FakePyZot:
        endpoint = "http://localhost:23119/api"

        def __init__(self) -> None:
            self.client = httpx.Client(transport=httpx.MockTransport(_flaky_transport))

    monkeypatch.setattr("paperful.zot.zotero.Zotero", lambda *_a, **_kw: _FakePyZot())
    zl = ZoteroLocal()
    rows, ver = zl.listing("/items/top")
    assert ver == 42
    assert len(rows) == 1 and rows[0]["key"] == "KEEP0001"
    assert calls["n"] == 2

    # Mirror fallback when run_sync raises httpx.HTTPStatusError during contention.
    cat = MirrorCatalogue(tmp_path)
    monkeypatch.setattr(MirrorCatalogue, "usable", lambda _self: True)
    monkeypatch.setattr(MirrorCatalogue, "state", lambda _self: {"version": 42})
    monkeypatch.setattr(MirrorCatalogue, "age_line", lambda _self: "mirror v42")

    class _LiveStub:
        def ping(self):
            return {"ok": True}

        def changes(self, _v: int):
            return {}

    def _boom_sync(*_a, **_k) -> None:
        req = httpx.Request("GET", "http://localhost:23119/api/users/0/items")
        resp = httpx.Response(500, request=req)
        raise httpx.HTTPStatusError(
            "500 Internal Server Error", request=req, response=resp
        )

    monkeypatch.setattr("paperful.sync.run_sync", _boom_sync)
    said: list[str] = []
    fb_backend = open_library(cfg, live=_LiveStub(), status=said.append)
    assert fb_backend is not None
    assert any("Could not refresh" in s for s in said)
    del cat


def test_wave3_100key_6section_hub_cap_and_breadth_benchmark(tmp_path: Path) -> None:
    from collections import Counter

    from paperful.config import Config
    from paperful.factory.options import bind_option_passages
    from paperful.factory.write import retrieve_section_passages

    cfg = Config(out_dir=tmp_path)
    hub_keys = [f"HUBKEY0{i}" for i in range(1, 6)]
    spec_keys = [f"SPEC{i:04d}" for i in range(1, 96)]
    all_keys = hub_keys + spec_keys
    assert len(all_keys) == 100

    themes = [
        ("Marine Genetic Resources", "genetic sequence benefit sharing"),
        ("Area-Based Management Tools", "spatial conservation protected areas"),
        ("Environmental Impact Assessments", "impact screening cumulative thresholds"),
        (
            "Capacity Building and Technology",
            "institutional finance technology transfer",
        ),
        ("Institutional Arrangements", "conference secretariat scientific body"),
        ("Cross-Cutting Governance", "dispute settlement compliance transparency"),
    ]

    cover_snippets = {}
    key_cards = {}
    for idx, k in enumerate(all_keys):
        _, theme_words = themes[idx % len(themes)]
        pg = f"p. {(idx % 22) + 2}"
        cover_snippets[k] = [
            {"item_key": k, "pages": pg, "text": f"Evidence on {theme_words}."}
        ]
        key_cards[k] = f"- {k} (2025) Author: Study of {theme_words}"

    def _retrieve(q: str, pool: list[str]) -> list[dict[str, str]]:
        q_low = q.lower()
        # 5 hub keys always appear first, followed by matching or remaining pool keys.
        hubs = [k for k in hub_keys if k in pool]
        matched = [
            k
            for k in pool
            if k not in hubs
            and any(
                tok in cover_snippets[k][0]["text"].lower()
                for tok in q_low.split()
                if len(tok) >= 5
            )
        ]
        rest = [k for k in pool if k not in hubs and k not in matched]
        ordered = [*hubs, *matched, *rest]
        return [
            {
                "item_key": k,
                "pages": cover_snippets[k][0]["pages"],
                "text": cover_snippets[k][0]["text"],
            }
            for k in ordered[:24]
        ]

    raw_opt = {
        "option_id": 1,
        "title": "Six-Section Literature Review",
        "approach": "review",
        "question": "How are the six governance dimensions structured?",
        "sections": [
            {
                "heading": heading,
                "job": f"Synthesize {words}.",
                "seed_keys": [hub_keys[i % 5]],
            }
            for i, (heading, words) in enumerate(themes)
        ],
    }

    bound = bind_option_passages(
        raw_opt,
        prompt="Narrative review of governance mechanisms across six pillars.",
        retrieve_fn=_retrieve,
        listed_keys=all_keys,
        retrieved_keys=set(all_keys),
        pool_len=150,
        cfg=cfg,
        cover_snippets=cover_snippets,
        key_cards=key_cards,
    )
    all_bound_keys = {k for s in bound["sections"] for k in s["item_keys"]}
    assert len(all_bound_keys) >= 48

    # Every bound locator uses real pages from cover_snippets rather than fallback "abstract".
    all_locs = [loc["pages"] for s in bound["sections"] for loc in s["locators"]]
    assert all_locs and "abstract" not in all_locs

    non_front = [
        s
        for s in bound["sections"]
        if s["heading"].casefold() not in {"abstract", "methods"}
    ]
    sec_counts: Counter[str] = Counter()
    for sec in non_front:
        for k in sec["item_keys"]:
            sec_counts[k] += 1
    for hk in hub_keys:
        assert sec_counts[hk] <= 2

    # Simulate Batch-1 (12 passages/section) exposure across the thematic sections.
    surfaced_in_batch1: set[str] = set()
    for sec in non_front:
        batch = retrieve_section_passages(
            cfg,
            _retrieve,
            f"{sec['heading']} {sec['job']}",
            sec["item_keys"],
            heading=sec["heading"],
            job=sec["job"],
            cap=24,
            already_cited_keys=set(surfaced_in_batch1),
        )[:12]
        surfaced_in_batch1.update(str(p["item_key"]) for p in batch)
    assert len(surfaced_in_batch1) >= 40


def test_resume_defensive_deduplication_and_notes_logging(
    tmp_path: Path, monkeypatch
) -> None:
    import json
    from rich.console import Console

    from paperful.factory.cursor import create_run, set_stage, write_cursor
    from paperful.factory.schemas import CORPUS_SCHEMA
    from paperful.factory_cmd import run_factory
    from tests.test_factory import _cfg, _enable

    cfg = _enable(_cfg(tmp_path))
    monkeypatch.setattr("paperful.cli_runtime._cfg", lambda _p: cfg)
    cursor = create_run(cfg, prompt="ocean governance", collection="Demo")
    fid = str(cursor["factory_id"])
    cursor = set_stage(
        cfg, cursor, stage="options", status="needs_human", fingerprint="fp1"
    )
    cursor["resume_after"] = "corpus"
    cursor["gates"] = ["option"]
    write_cursor(cfg, cursor)
    run_root = tmp_path / "state" / "factory" / fid
    (run_root / "corpus.json").write_text(
        json.dumps(
            {
                "schema": CORPUS_SCHEMA,
                "collection": "Demo",
                "held_pdfs": ["UNIQUE01", "V6XP53DS", "QUAWGQH3"],
                "held_no_file": [],
                "new_parents": [],
                "missing_pdfs": [],
                "year_span": [2024, 2025],
                "grey": "skipped",
                "grey_reason": "library_only",
                "precedent": {"held": [], "public_metadata_only_dois": []},
                "questions": [],
                "answered": [],
                "methods_passages": True,
                "indexed_keys": ["UNIQUE01", "V6XP53DS", "QUAWGQH3"],
                "notes": [],
                "fingerprint": "fp1",
            }
        ),
        encoding="utf-8",
    )
    records = {
        "UNIQUE01": {"title": "Distinct Treaty Study", "year": 2024, "doi": "10.1/u1"},
        "V6XP53DS": {
            "title": "Capacity-Building and Transfer of Marine Technology",
            "year": 2025,
            "doi": "10.1016/j.marpol.2025.106001",
            "creators": [{"lastName": " Harden-Davies", "firstName": "H."}],
        },
        "QUAWGQH3": {
            "title": "PDF Capacity-Building and Transfer of Marine Technology",
            "year": 2025,
            "doi": "https://doi.org/10.1016/j.marpol.2025.106001",
        },
    }
    seen_propose_keys: list[set[str]] = []

    def _propose(corpus):
        seen_propose_keys.append(set(corpus.get("held_pdfs") or []))
        return [
            {
                "option_id": i,
                "title": f"Opt {i}",
                "approach": "argument",
                "question": "How?",
                "sections": [
                    {
                        "heading": "Analysis",
                        "job": "Assess.",
                        "item_keys": ["UNIQUE01", "V6XP53DS"],
                        "locators": [
                            {"item_key": "UNIQUE01", "pages": "p. 1"},
                            {"item_key": "V6XP53DS", "pages": "p. 2"},
                        ],
                    }
                ],
                "will_not_claim": [],
            }
            for i in (1, 2)
        ]

    import pytest
    import typer

    with pytest.raises(typer.Exit) as exc_info:
        run_factory(
            Console(),
            prompt=[],
            collection=[],
            config=None,
            fmt="text",
            gates="option",
            resume=fid,
            propose=_propose,
            retrieve=lambda _q, keys: [
                {"item_key": k, "pages": "p. 1", "text": "x"} for k in keys
            ],
            records=records,
            methods_passages=True,
        )
    assert exc_info.value.exit_code == 0
    assert seen_propose_keys and "QUAWGQH3" not in seen_propose_keys[0]
    updated_card = json.loads((run_root / "corpus.json").read_text(encoding="utf-8"))
    assert updated_card["deduplicated_keys"] == {"QUAWGQH3": "V6XP53DS"}
    notes_txt = (run_root / "paper" / "notes.md").read_text(encoding="utf-8")
    assert "deduplicated:QUAWGQH3->V6XP53DS" in notes_txt


def test_wave4_read_only_mirror_detaches_live_and_version_skew_backoff(
    tmp_path: Path, monkeypatch
) -> None:
    import httpx

    from paperful.catalogue import MirrorCatalogue, open_library
    from paperful.config import Config
    from paperful.zot import ZoteroLocal

    cfg = Config(out_dir=tmp_path)
    sleeps: list[float] = []
    monkeypatch.setattr("paperful.zot.time.sleep", lambda s: sleeps.append(float(s)))

    # Version skew between page 1 (v10) and page 2 (v11) retries with jittered backoff, then succeeds at v11.
    page_calls = {"n": 0}

    def _skew_transport(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/items/top"):
            page_calls["n"] += 1
            n = page_calls["n"]
            if n == 1:
                return httpx.Response(
                    200,
                    request=request,
                    headers={"Last-Modified-Version": "10"},
                    json=[
                        {"key": "A", "data": {"key": "A"}},
                        {"key": "B", "data": {"key": "B"}},
                    ],
                )
            if n == 2:
                return httpx.Response(
                    200,
                    request=request,
                    headers={"Last-Modified-Version": "11"},
                    json=[{"key": "C", "data": {"key": "C"}}],
                )
            if n == 3:
                return httpx.Response(
                    200,
                    request=request,
                    headers={"Last-Modified-Version": "11"},
                    json=[
                        {"key": "A", "data": {"key": "A"}},
                        {"key": "B", "data": {"key": "B"}},
                    ],
                )
            return httpx.Response(
                200,
                request=request,
                headers={"Last-Modified-Version": "11"},
                json=[{"key": "C", "data": {"key": "C"}}],
            )
        return httpx.Response(
            200,
            request=request,
            headers={"X-Zotero-Version": "7.0", "Zotero-API-Version": "3"},
            text="ok",
        )

    class _FakeSkewZot:
        endpoint = "http://localhost:23119/api"

        def __init__(self) -> None:
            self.client = httpx.Client(transport=httpx.MockTransport(_skew_transport))

    monkeypatch.setattr("paperful.zot.zotero.Zotero", lambda *_a, **_kw: _FakeSkewZot())
    zl = ZoteroLocal()
    rows, ver = zl.listing("/items/top", page=2)
    assert ver == 11
    assert [r["key"] for r in rows] == ["A", "B", "C"]
    assert len(sleeps) == 1 and 0.35 <= sleeps[0] <= 0.55

    # read_only=True detaches live backend on MirrorFirstBackend so subsequent reads never hit Zotero.
    monkeypatch.setattr(MirrorCatalogue, "usable", lambda _self: True)
    monkeypatch.setattr(MirrorCatalogue, "state", lambda _self: {"version": 11})
    monkeypatch.setattr("paperful.sync.run_sync", lambda *_a, **_k: None)

    class _LiveOk:
        def ping(self):
            return {"ok": True}

        def changes(self, _v: int):
            return {}

    ro_backend = open_library(cfg, live=_LiveOk(), read_only=True)
    assert getattr(ro_backend, "live", "missing") is None


def test_watch_fixes_cite_support_comment_et_al_year_and_utc_review_lanes():
    from paperful.factory.contract import body_sentence_problems
    from paperful.factory.finish import repair_prose_glitches
    from paperful.peer_review_extract import ExtractedDoc
    from paperful.peer_review_llm import utc_date_header
    from paperful.peer_review_marg import _leader_user

    # 1. Trailing cite_support / preprint_vor HTML audit comments must not trip missing-marker check.
    draft_with_comment = (
        "# Title\n\n## Section\n\n"
        "First claim is supported [@AAAAAAAA, p. 2]. "
        "Second claim flagged for human check [@E5HZH67V, p. 4]. "
        "<!-- cite_source_unsupported: E5HZH67V -->\n\n"
        "## References\n\n- A [AAAAAAAA]\n- E [E5HZH67V]\n"
    )
    assert (
        body_sentence_problems(draft_with_comment, allowed={"AAAAAAAA", "E5HZH67V"})
        == []
    )

    # 2. Secondary attribution 'Humphries et al. (2025) demonstrated' must NOT get double-prefixed,
    # while true sentence-initial orphan '(2025) demonstrated' still gets repaired.
    recs = {
        "CQEHIB7Z": {
            "title": "Ocean Commons",
            "year": 2025,
            "creators": [
                {"lastName": "Schütz Veiga", "firstName": "J."},
                {"lastName": "Marcos", "firstName": "H."},
            ],
        }
    }
    para = (
        "Visibility matters [@CQEHIB7Z, p. 7]. "
        "Humphries et al. (2025) demonstrated that failures arose from invisibility [@CQEHIB7Z, p. 7]. "
        "(2025) argue that metadata standards solve this [@CQEHIB7Z, p. 7]."
    )
    repaired = repair_prose_glitches(para, records=recs)
    assert "Humphries et al. (2025) demonstrated" in repaired
    assert "Humphries et al. Schütz Veiga" not in repaired
    assert "Schütz Veiga and Marcos (2025) argue" in repaired

    # 3. Optional peer-review sub-lanes include Current UTC date banner.
    hdr = utc_date_header()
    assert "Current UTC date:" in hdr
    leader_prompt = _leader_user("clarity", [], [], "CHM Review")
    assert "Current UTC date:" in leader_prompt
    assert ExtractedDoc is not None


def test_wave1_batch_budget_live_record_year_and_pair_marker_recovery(
    tmp_path: Path,
) -> None:
    """Wave 1: per-batch word ceilings let Batch 2 run, live record.json grounds years, and pair-splits recover markers."""
    from dataclasses import replace as dc_replace

    from paperful.factory.finish import marker_keys
    from paperful.factory.write import _hay_for, _keep_body, write_draft

    # 1. Multi-batch word budget caps verbose Batch 1 so Batch 2 runs and contributes cited keys.
    cfg = dc_replace(
        _enable(_cfg(tmp_path)), factory_write_batch=4, factory_write_per_key=1
    )
    fid = "w1-batch"
    keys = [f"KEY{i:05d}" for i in range(8)]
    locators = [{"item_key": k, "pages": "p. 2"} for k in keys]
    opt = {
        "schema": "paperful.factory.option.v1",
        "option_id": 1,
        "title": "Synthesis",
        "approach": "review",
        "question": "How do distributed registries interoperate?",
        "will_not_claim": [],
        "thin": False,
        "allowed_keys": keys,
        "sections": [
            {
                "heading": "Interoperability Architecture",
                "level": 2,
                "job": "Compare registry architectures.",
                "item_keys": keys,
                "locators": locators,
            }
        ],
    }
    sel = {"allowed_keys": keys, "question": opt["question"]}

    def fake_retrieve(query: str, pool: list[str]) -> list[dict]:
        return [
            {
                "item_key": key,
                "pages": "p. 2",
                "text": f"Architecture study {idx} analyses distributed metadata schemas and federated queries.",
            }
            for idx, key in enumerate(keys)
            if key in pool
        ]

    prompts_seen: list[str] = []

    def verbose_complete(prompt: str) -> str:
        prompts_seen.append(prompt)
        if "Questions:" in prompt or "Return JSON only" in prompt:
            return '{"questions": []}'
        batch_keys = [k for k in keys if f"- {k}" in prompt]
        paras: list[str] = []
        # Emit 4 huge ~260-word paragraphs on Batch 1 (~1,040w total) with distinct alphabetic tokens so
        # Batch 1 would have eaten >85% of cap without Wave 1's per-batch ceiling!
        letters = "abcdefghijklmnopqrstuvwxyz"
        for i, bk in enumerate(batch_keys):
            tag = letters[i % 26] + letters[(keys.index(bk)) % 26]
            unique_terms = " ".join(
                f"lexeme{tag}{letters[w // 26]}{letters[w % 26]}" for w in range(250)
            )
            paras.append(
                f"Analysis for source {tag} covers {unique_terms} in registry node [@{bk}, p. 2]."
            )
        return "\n\n".join(paras)

    res = write_draft(
        cfg,
        factory_id=fid,
        option=opt,
        selection=sel,
        retrieve=fake_retrieve,
        complete=verbose_complete,
        records={k: {"year": 2025, "title": f"Study {k}"} for k in keys},
    )
    draft_text = res.draft_path.read_text(encoding="utf-8")
    cited = marker_keys(draft_text)
    assert any("Word budget for this passage batch (1 of 2)" in p for p in prompts_seen)
    assert any("Word budget for this passage batch (2 of 2)" in p for p in prompts_seen)
    assert cited & set(keys[:4]), "Batch 1 keys should be cited"
    assert cited & set(keys[4:]), "Batch 2 must not be starved by verbose Batch 1"
    dropped_text = res.dropped_path.read_text(encoding="utf-8")
    assert "reason: batch_over_cap" in dropped_text

    # 2. Live-CLI _hay_for loads year from mirror record.json when records=None (and title fallback year).
    cfg2 = _enable(_cfg(tmp_path / "live"))
    item_dir = cfg2.out_dir / "Clearing-House Design -- LYU2026A"
    item_dir.mkdir(parents=True, exist_ok=True)
    (item_dir / "record.json").write_text(
        json.dumps({"key": "LYU2026A", "title": "Clearing-House Design", "year": 2026}),
        encoding="utf-8",
    )
    grey_dir = cfg2.out_dir / "Prep Com Deep Dive -- GREY2025"
    grey_dir.mkdir(parents=True, exist_ok=True)
    (grey_dir / "record.json").write_text(
        json.dumps(
            {
                "key": "GREY2025",
                "title": "Prep Com Deep Dive — Overall briefing (April 2025)",
            }
        ),
        encoding="utf-8",
    )
    passages_live = [
        {
            "item_key": "LYU2026A",
            "pages": "p. 4",
            "text": "Distributed interoperability links regional clearing nodes through federated APIs.",
        },
        {
            "item_key": "GREY2025",
            "pages": "p. 1",
            "text": "Preparatory commission delegates debated open-access repository governance.",
        },
    ]
    hay_live = _hay_for(passages_live, None, cfg=cfg2)
    assert "2026" in hay_live
    assert "2025" in hay_live
    added_live, drop_live, _, dropped_live = _keep_body(
        "Writing in 2026, Lyu argued that distributed interoperability links regional clearing nodes [@LYU2026A, p. 4]. "
        "The April 2025 briefing noted that delegates debated repository governance [@GREY2025, p. 1]. "
        "Writing in 2026, 47 states ratified the protocol [@LYU2026A, p. 4].",
        section_allowed={"LYU2026A": {"p. 4"}, "GREY2025": {"p. 1"}},
        public=set(),
        unread_keys=set(),
        retrieved_keys={"LYU2026A", "GREY2025"},
        hay=hay_live,
        passages=passages_live,
        cites=[],
        dropped_lines=[],
        drop_n=0,
    )
    assert len(added_live) == 1
    assert "Writing in 2026, Lyu argued" in added_live[0]
    assert "April 2025 briefing" in added_live[0]
    assert drop_live == 1
    assert "47 states" in "\n".join(dropped_live)
    assert "reason: invented_number" in "\n".join(dropped_live)

    # 3. Pair-split no_marker recovery attaches adjacent [@KEY, loc] ONLY when lexically supported by KEY's passage.
    pair_body = (
        "Distributed interoperability links regional clearing nodes through federated schemas. "
        "This architecture avoids centralized bottlenecks across regional hubs [@LYU2026A, p. 4].\n\n"
        "Satellite bathymetry transforms deep-seabed manganese nodule prospecting. "
        "Regional clearing nodes still rely on federated APIs [@LYU2026A, p. 4]."
    )
    added_pair, drop_pair, _, dropped_pair = _keep_body(
        pair_body,
        section_allowed={"LYU2026A": {"p. 4"}},
        public=set(),
        unread_keys=set(),
        retrieved_keys={"LYU2026A"},
        hay=hay_live,
        passages=passages_live,
        cites=[],
        dropped_lines=[],
        drop_n=0,
    )
    assert len(added_pair) == 2
    assert (
        "Distributed interoperability links regional clearing nodes through federated schemas [@LYU2026A, p. 4]."
        in added_pair[0]
    )
    assert drop_pair == 1
    assert "Satellite bathymetry" in "\n".join(dropped_pair)
    assert "reason: no_marker" in "\n".join(dropped_pair)


def test_wave2_cited_only_screen_and_working_paper_review_profile(
    tmp_path: Path, monkeypatch
) -> None:
    """Wave 2: screen queries only cited keys; critique_revise suppresses submission noise, tunes MARG aspects, and respects ai_model='off'."""
    from dataclasses import replace as dc_replace

    from paperful.factory.finish import _drop_pre_citeproc_noise, default_finish_steps
    from paperful.factory.schemas import BANNER

    # 1. screen queries ONLY the 2 cited keys in draft.work.md, skipping 8 uncited allowed_keys.
    cfg = _enable(_cfg(tmp_path))
    paper = tmp_path / "state" / "factory" / "w2-scr" / "paper"
    paper.mkdir(parents=True)
    working = paper / "draft.work.md"
    working.write_text(
        f"<!-- {BANNER} -->\n\n## Section\n\n"
        "First claim [@CITED001, p. 1]. Second claim [@CITED002, p. 3].\n",
        encoding="utf-8",
    )
    allowed_10 = {f"UNCIT{i:03d}" for i in range(8)} | {"CITED001", "CITED002"}
    ctx = {
        "option": {"option_id": 1, "allowed_keys": sorted(allowed_10)},
        "selection": {"allowed_keys": sorted(allowed_10)},
        "allowed_keys": allowed_10,
        "notes_path": paper / "notes.md",
        "dropped_path": paper / "dropped.md",
    }
    queried_keys: list[str] = []

    class _Item:
        def __init__(self, key: str) -> None:
            self.key = key

    class _Backend:
        def get_item(self, key: str):
            queried_keys.append(key)
            return _Item(key)

    class _Client:
        def close(self) -> None:
            pass

    monkeypatch.setattr("paperful.catalogue.open_library", lambda _c, **_kw: _Backend())
    monkeypatch.setattr("paperful.library.mirrored", lambda _c, b: b)
    monkeypatch.setattr("paperful.pipeline.make_client", lambda _c: _Client())
    monkeypatch.setattr("paperful.screen.screen_items", lambda *_a, **_k: [])
    default_finish_steps(cfg)["screen"](cfg, working, ctx)
    assert queried_keys == ["CITED001", "CITED002"]

    # 2. _drop_pre_citeproc_noise filters submission frontmatter Vale codes & deduplicates/skips defined acronyms.
    draft_sample = (
        "## Overview\n\n"
        "The Clearing-House Mechanism (CHM) coordinates Ocean Biogeographic Information System (OBIS) nodes [@CITED001, p. 1].\n"
    )
    noisy_findings = [
        {"code": "vale_marinepolicy_requiredkeywords", "detail": "Add Keywords."},
        {
            "code": "vale_marinepolicy_requiredcompetinginterests",
            "detail": "Add Declaration of competing interest.",
        },
        {
            "code": "vale_marinepolicy_requireddataavailability",
            "detail": "Add Data availability.",
        },
        {"code": "vale_marinepolicy_numberedsections", "detail": "Number sections."},
        {"code": "vale_marinepolicy_acronyms", "detail": "'CHM' has no definition."},
        {"code": "vale_marinepolicy_acronyms", "detail": "'ISA' has no definition."},
        {"code": "vale_marinepolicy_acronyms", "detail": "'ISA' has no definition."},
        {"code": "clarity", "detail": "Tighten transition in paragraph 2."},
    ]
    cleaned = _drop_pre_citeproc_noise(
        noisy_findings, {"CITED001"}, draft_text=draft_sample
    )
    assert [r["code"] for r in cleaned] == ["vale_marinepolicy_acronyms", "clarity"]
    assert "'ISA'" in cleaned[0]["detail"]

    # 3. critique_revise passes review-tailored MARG aspects ("clarity", "impact", "evidence-base")
    # and does NOT record 'ai_model_unavailable' when factory_ai_model == 'off'.
    cfg_off = dc_replace(cfg, factory_ai_model="off", factory_forensics="off")
    paper_cr = tmp_path / "state" / "factory" / "w2-cr" / "paper"
    paper_cr.mkdir(parents=True)
    work_cr = paper_cr / "draft.work.md"
    work_cr.write_text(
        f"<!-- {BANNER} -->\n\n## Section\n\nGrounded claim [@CITED001, p. 1].\n",
        encoding="utf-8",
    )
    seen_cfgs: list = []

    def fake_peer_review(rcfg, **_kw):
        seen_cfgs.append(rcfg)
        return {"findings": []}

    monkeypatch.setattr("paperful.peer_review.build_peer_review", fake_peer_review)
    monkeypatch.setattr("paperful.peer_review_ai_model.extra_available", lambda: True)
    ctx_cr = {
        "option": {
            "option_id": 1,
            "approach": "review",
            "allowed_keys": ["CITED001"],
        },
        "selection": {"approach": "review", "allowed_keys": ["CITED001"]},
        "approach": "review",
        "allowed_keys": {"CITED001"},
        "notes_path": paper_cr / "notes.md",
        "dropped_path": paper_cr / "dropped.md",
        "llm_client": object(),
        "style": "marine-policy",
    }
    default_finish_steps(cfg_off)["critique_revise"](cfg_off, work_cr, ctx_cr)
    assert len(seen_cfgs) == 1
    assert seen_cfgs[0].peer_review_advanced_aspects == (
        "clarity",
        "impact",
        "evidence-base",
    )
    notes_cr = (
        (paper_cr / "notes.md").read_text(encoding="utf-8")
        if (paper_cr / "notes.md").is_file()
        else ""
    )
    assert "ai_model_unavailable" not in notes_cr
    assert "forensics_unavailable" not in notes_cr


def test_wave3_selective_subtopic_anchor_floor_on_broad_shelf() -> None:
    """Wave 3: selective sub-topic anchors prioritize sub-topic items on >=200-item shelves without perturbing broad collection-wide prompts."""
    from paperful.factory.options import bind_option_passages, select_subtopic_keys

    chm_keys = [f"CHMK{i:04d}" for i in range(25)]
    off_keys = [f"OFFK{i:04d}" for i in range(35)]
    all_keys = off_keys[:10] + chm_keys + off_keys[10:]
    cards: dict[str, str] = {}
    for k in chm_keys:
        cards[k] = (
            f"{k} (2025) — Governance and architecture of the BBNJ Clearing-House Mechanism and CHM nodes"
        )
    for k in off_keys:
        cards[k] = (
            f"{k} (2024) — Pelagic longline fisheries observer coverage in BBNJ governance"
        )

    # Narrow sub-topic prompt ("Clearing House mechanism"): "bbnj" is 100% ubiquitous (>65%),
    # while "clearing", "house", "chm" match 25/60 (41.7%) -> selective!
    ordered, off_set = select_subtopic_keys(
        all_keys,
        cards,
        prompt="Narrative review of the literature on the BBNJ Clearing House mechanism.",
        pool_len=250,
    )
    assert ordered[:25] == chm_keys
    assert off_set == set(off_keys)

    # Broad collection-wide prompt ("BBNJ governance"): >65% match -> no-op!
    broad_ordered, broad_off = select_subtopic_keys(
        all_keys,
        cards,
        prompt="State of the art review on BBNJ governance.",
        pool_len=250,
    )
    assert broad_ordered == all_keys
    assert broad_off == set()

    # bind_option_passages excludes off-anchor fisheries observer items when >=20 on-anchor items exist.
    def fake_retrieve(query: str, pool: list[str]) -> list[dict]:
        return [
            {"item_key": k, "pages": "p. 3", "text": cards[k]}
            for k in pool[:12]
        ]

    bound = bind_option_passages(
        {
            "option_id": 1,
            "title": "CHM Review",
            "approach": "review",
            "question": "How is the BBNJ Clearing House mechanism structured?",
            "sections": [
                {"heading": "Institutional Mandate", "job": "Mandate and nodes."},
                {"heading": "Data Interoperability", "job": "Metadata and APIs."},
            ],
        },
        prompt="Narrative review of the literature on the BBNJ Clearing House mechanism.",
        retrieve_fn=fake_retrieve,
        listed_keys=all_keys,
        retrieved_keys=set(all_keys),
        pool_len=250,
        key_cards=cards,
    )
    used_in_sections = {
        k for sec in bound["sections"] for k in (sec.get("item_keys") or [])
    }
    assert used_in_sections <= set(chm_keys)
    assert not (used_in_sections & set(off_keys))


def test_wave4_telemetry_heartbeats_cursor_reconcile_and_cli_commands(
    tmp_path: Path,
) -> None:
    """Wave 4: non-TTY heartbeats, dead-PID/legacy cursor reconciliation, factory list/status CLI, relative context_log, and full stage_timings."""
    from io import StringIO

    from rich.console import Console
    from typer.testing import CliRunner

    from paperful.cli import app
    from paperful.factory.collect import _heartbeat_track
    from paperful.factory.cursor import (
        create_run,
        list_factory_runs,
        load_cursor,
        reconcile_stale_cursor,
        write_cursor,
    )
    from paperful.factory.finish import _copy_context_log
    from paperful.factory.schemas import empty_cursor, factory_dir
    from paperful.fsio import atomic_write_json

    # 1. Non-TTY _heartbeat_track emits item 1, every 20 items, and final item.
    buf = StringIO()
    log_con = Console(file=buf, force_terminal=False, width=120)
    wrapped = _heartbeat_track(
        lambda xs: iter(xs),
        log=log_con,
        prefix="factory f1: rag ingest",
        emit_non_tty=True,
        every_items=20,
    )
    consumed = list(wrapped(range(25)))
    assert len(consumed) == 25
    out_hb = buf.getvalue()
    assert "1/25 items" in out_hb
    assert "20/25 items" in out_hb
    assert "25/25 items" in out_hb

    # 2. Stale-PID and legacy >6h running cursors reconcile to 'aborted', while live PID stays 'running'.
    cfg = _enable(_cfg(tmp_path))
    live_cur = create_run(cfg, prompt="Live test", collection="ocean/BBNJ")
    live_id = live_cur["factory_id"]
    assert live_cur["status"] == "running"
    live_loaded = reconcile_stale_cursor(cfg, load_cursor(cfg, live_id))
    assert live_loaded["status"] == "running"

    dead_cur = empty_cursor(
        factory_id="20261128T200000Z-deadpid1",
        prompt="Orphaned run",
        collection="ocean/BBNJ",
    )
    dead_cur["pid"] = 999_999_991
    write_cursor(cfg, dead_cur)
    reconciled_dead = reconcile_stale_cursor(
        cfg, load_cursor(cfg, "20261128T200000Z-deadpid1")
    )
    assert reconciled_dead["status"] == "aborted"
    assert "stale_running_cursor_reconciled" in reconciled_dead["notes"]

    legacy_cur = empty_cursor(
        factory_id="20261128T100000Z-legacy01",
        prompt="Legacy orphan",
        collection="ocean/BBNJ",
    )
    legacy_cur["updated_at"] = "2020-01-01T00:00:00+00:00"
    legacy_dir = factory_dir(cfg, "20261128T100000Z-legacy01")
    legacy_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_json(legacy_dir / "cursor.json", legacy_cur)
    runs = list_factory_runs(cfg, reconcile=True)
    by_id = {r["factory_id"]: r for r in runs}
    assert by_id["20261128T100000Z-legacy01"]["status"] == "aborted"
    assert by_id["20261128T200000Z-deadpid1"]["status"] == "aborted"
    assert by_id[live_id]["status"] == "running"

    # 3. _copy_context_log writes run-relative 'context_log: paper/context.json' (no host path leak).
    src_ctx = tmp_path / "peer_ctx.json"
    src_ctx.write_text('{"hits": []}', encoding="utf-8")
    paper_dir = factory_dir(cfg, live_id) / "paper"
    paper_dir.mkdir(parents=True, exist_ok=True)
    notes_p = paper_dir / "notes.md"
    _copy_context_log(
        {"llm": {"context": {"log_path": str(src_ctx)}}}, paper_dir, notes_p
    )
    notes_txt = notes_p.read_text(encoding="utf-8")
    assert notes_txt.strip() == "context_log: paper/context.json"
    assert str(tmp_path) not in notes_txt

    # 4. CLI: `factory list`, `factory status`, and `--skip-collect` help string.
    cfg_toml = tmp_path / "paperful.toml"
    cfg_toml.write_text(
        f'email = "t@example.org"\nout_dir = "{cfg.out_dir}"\nstate_dir = "{cfg.state_dir}"\n'
        "[factory]\nenabled = true\n",
        encoding="utf-8",
    )
    runner = CliRunner()
    help_res = runner.invoke(app, ["factory", "run", "--help"])
    assert help_res.exit_code == 0
    assert "With --resume:" not in help_res.stdout

    list_res = runner.invoke(
        app, ["factory", "list", "--config", str(cfg_toml), "--format", "json"]
    )
    assert list_res.exit_code == 0
    list_payload = json.loads(list_res.stdout)
    assert list_payload["summary"]["count"] >= 3

    stat_res = runner.invoke(
        app,
        [
            "factory",
            "status",
            "20261128T200000Z-deadpid1",
            "--config",
            str(cfg_toml),
            "--format",
            "json",
        ],
    )
    assert stat_res.exit_code == 0
    stat_payload = json.loads(stat_res.stdout)
    assert stat_payload["summary"]["status"] == "aborted"


def test_deep_test_hardening_edges(tmp_path: Path, monkeypatch) -> None:
    """Deep-test expansion: 7-batch default write_batch=4 + QA headroom, pair-split adversarial refusals, queries.json reuse, and gated continue telemetry."""
    from dataclasses import replace as dc_replace

    from rich.console import Console

    from paperful.factory.collect import CollectHooks
    from paperful.factory.contract import verify_factory_output
    from paperful.factory.finish import marker_keys, sync_markdown_references
    from paperful.factory.options import _load_run_queries, select_subtopic_keys
    from paperful.factory.schemas import factory_dir
    from paperful.factory.write import _keep_body, _reference_line, write_draft
    from paperful.factory_cmd import run_factory, run_factory_continue
    from paperful.fsio import atomic_write_json

    # 1. Default factory_write_batch=4 across 28 keys (7 batches): ALL 7 batches run AND _section_qa runs!
    cfg = dc_replace(_enable(_cfg(tmp_path)), factory_write_batch=4, factory_write_per_key=1)
    keys28 = [f"K{i:07d}" for i in range(28)]
    opt28 = {
        "schema": "paperful.factory.option.v1",
        "option_id": 1,
        "title": "Seven Batch Stress",
        "approach": "review",
        "question": "How do clearing nodes coordinate?",
        "will_not_claim": [],
        "thin": False,
        "allowed_keys": keys28,
        "sections": [
            {
                "heading": "Clearing Node Coordination",
                "level": 2,
                "job": "Synthesize node coordination.",
                "item_keys": keys28,
                "locators": [{"item_key": k, "pages": "p. 1"} for k in keys28],
            }
        ],
    }

    def retrieve28(_q: str, pool: list[str]) -> list[dict]:
        return [
            {
                "item_key": k,
                "pages": "p. 1",
                "text": "Regional clearing hubs synchronize metadata registries and interoperability.",
            }
            for k in keys28
            if k in pool
        ]

    seen_batch_prompts: list[str] = []
    qa_called = {"n": 0}
    letters = "abcdefghijklmnopqrstuvwxyz"

    def complete28(prompt: str) -> str:
        if 'Return JSON only: {"questions"' in prompt:
            qa_called["n"] += 1
            return '{"questions": ["How do regional hubs validate schemas?"]}'
        seen_batch_prompts.append(prompt)
        b_keys = [k for k in keys28 if f"- {k}" in prompt]
        paras: list[str] = []
        # Emit two ~140-word paragraphs per 4-key batch (~280w > ~180w slot_cap) so batch_over_cap trims
        # the second paragraph and keeps cumulative words under 88% across all 7 batches!
        for j in range(min(2, len(b_keys))):
            bk = b_keys[j]
            idx = keys28.index(bk)
            tag = letters[idx // 26] + letters[idx % 26]
            words = " ".join(
                f"term{tag}{letters[w // 26]}{letters[w % 26]}" for w in range(130)
            )
            paras.append(f"Registry hub {tag} coordinates {words} [@{bk}, p. 1].")
        return "\n\n".join(paras)

    res28 = write_draft(
        cfg,
        factory_id="dt-7batch",
        option=opt28,
        selection={"allowed_keys": keys28, "question": opt28["question"]},
        retrieve=retrieve28,
        complete=complete28,
        records={k: {"year": 2025, "title": f"Node {k}"} for k in keys28},
    )
    for b_num in range(1, 8):
        assert any(
            f"Word budget for this passage batch ({b_num} of 7)" in p
            for p in seen_batch_prompts
        ), f"Batch {b_num} of 7 did not run!"
    assert qa_called["n"] == 1, "_section_qa must still have word-budget headroom after 7 batches"
    cited28 = marker_keys(res28.draft_path.read_text(encoding="utf-8"))
    assert len(cited28) >= 7

    # 2. Adversarial pair-split marker inheritance refusals (invented number, absence claim, multi-marker next, cross-paragraph).
    p_src = [
        {
            "item_key": "SRC00001",
            "pages": "p. 2",
            "text": "Federated metadata clearing registries harmonize regional ocean portals.",
        },
        {
            "item_key": "SRC00002",
            "pages": "p. 3",
            "text": "Regional ocean portals exchange standardized metadata schemas.",
        },
    ]
    adv_body = (
        # (a) Invented number '93' in setup sentence -> MUST drop as no_marker (not rescued!)
        "Federated metadata clearing registries connect 93 regional ocean portals. "
        "Harmonized schemas support interoperability [@SRC00001, p. 2].\n\n"
        # (b) Forbidden absence claim in setup sentence (and even with a marker!) -> MUST drop!
        "No one has examined federated metadata clearing registries in regional ocean portals. "
        "Regional ocean portals rely on schemas [@SRC00001, p. 2]. "
        "No prior art covers clearing schemas [@SRC00001, p. 2].\n\n"
        # (c) Lead sentence must not inherit a two-marker neighbour. The cluster
        # itself is dropped: neither passage overlaps "frameworks standardize".
        "Federated metadata clearing registries harmonize regional ocean portals. "
        "Both frameworks standardize schemas [@SRC00001, p. 2] [@SRC00002, p. 3].\n\n"
        # (d) Unmarked sentence at end of paragraph followed by marked sentence in NEXT paragraph -> MUST drop!
        "Federated metadata clearing registries harmonize regional ocean portals.\n\n"
        "Regional ocean portals exchange standardized metadata schemas [@SRC00002, p. 3]."
    )
    adv_added, adv_drops, _, _ = _keep_body(
        adv_body,
        section_allowed={"SRC00001": {"p. 2"}, "SRC00002": {"p. 3"}},
        public=set(),
        unread_keys=set(),
        retrieved_keys={"SRC00001", "SRC00002"},
        hay="Federated metadata clearing registries harmonize regional ocean portals p. 2 p. 3 2025",
        passages=p_src,
        cites=[],
        dropped_lines=[],
        drop_n=0,
    )
    assert adv_drops == 6
    joined_adv = "\n".join(adv_added)
    assert "93 regional" not in joined_adv
    assert "No one has" not in joined_adv
    assert "No prior art" not in joined_adv

    # 3. Canonical ## References (_reference_line + sync_markdown_references) reflects Wave 3 grey-lit sanitizer.
    grey_recs = {
        "UNSW2026": {
            "title": "Supporting the Coherence of the BBNJ Clearing-House Mechanism | Centre for Sustainable Development Reform - UNSW SYDNEY",
            "year": 2026,
        },
        "PREP2025": {
            "title": "Summary_Briefing — Overall Prep Com (April 2025)",
            "publisher": "High Seas Alliance",
        },
    }
    line_unsw = _reference_line(cfg, "UNSW2026", grey_recs)
    line_prep = _reference_line(cfg, "PREP2025", grey_recs)
    assert "Centre for Sustainable Development Reform - UNSW SYDNEY (2026)" in line_unsw
    assert " | " not in line_unsw
    assert "High Seas Alliance (2025). Summary Briefing" in line_prep
    synced_md = sync_markdown_references(
        "# Draft\n\n## Findings\n\nClaim [@UNSW2026, abstract]. Next [@PREP2025, p. 1].\n\n## References\n",
        cfg=cfg,
        records=grey_recs,
    )
    assert "[UNSW2026]" in synced_md and "[PREP2025]" in synced_md

    # 4. _load_run_queries reads queries.json ('core' + 'queries') without invoking distill_queries.
    fid_q = "dt-qcache"
    q_dir = factory_dir(cfg, fid_q)
    q_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_json(
        q_dir / "queries.json",
        {"core": "Clearing-House Mechanism", "queries": ["BBNJ CHM", "clearing house"]},
    )
    monkeypatch.setattr(
        "paperful.factory.queries.distill_queries",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("distill_queries should not be called")),
    )
    core_q, qs_list = _load_run_queries(cfg, factory_id=fid_q, prompt="general review")
    assert core_q == "Clearing-House Mechanism"
    assert qs_list == ["BBNJ CHM", "clearing house"]
    # Verify core_query drives sub-topic selection even when prompt itself is generic.
    cards_q = {
        **{f"CHM{i:05d}": "Clearing-House Mechanism interoperable node" for i in range(15)},
        **{f"GEN{i:05d}": "General marine biodiversity treaty negotiation" for i in range(25)},
    }
    ord_q, off_q = select_subtopic_keys(
        list(cards_q), cards_q, prompt="Review of recent developments", core_query=core_q, pool_len=250
    )
    assert len(off_q) == 25 and ord_q[:15] == [f"CHM{i:05d}" for i in range(15)]

    # 5. Two-step gated `run` (--gates option) + `continue` preserves front-end timings into telemetry.json.
    cfg_gate = _enable(_cfg(tmp_path / "gated"))
    monkeypatch.setattr("paperful.cli_runtime._cfg", lambda _p: cfg_gate)
    monkeypatch.setattr(
        "paperful.factory_cmd.strengthen_outline",
        lambda _cfg, *, factory_id, option, fingerprint="": option,
    )

    hooks_g = CollectHooks(
        ensure_collection=lambda _b, c: c,
        snowball=lambda _c, _p, _col: {
            "rows": [{"status": "exists", "key": "AAAAAAAA", "year": 2024}],
            "run_dir": "",
        },
        grey=lambda *_a, **_k: {"status": "skipped", "reason": "grey_off", "rows": []},
        run_pdfs=lambda *_a, **_k: {"ok": True},
        gaps=lambda *_a, **_k: [],
        rag_ingest=lambda *_a, **_k: None,
        copy_held=lambda *_a, **_k: True,
    )
    two_opts = [
        {
            "option_id": i,
            "title": f"Framing {i}",
            "approach": "argument",
            "question": "How do clearing nodes interoperate?",
            "will_not_claim": [],
            "sections": [
                {
                    "heading": "Interoperability",
                    "job": "Analyze APIs.",
                    "item_keys": ["AAAAAAAA"],
                    "locators": [{"item_key": "AAAAAAAA", "pages": "p. 1"}],
                }
            ],
        }
        for i in (1, 2)
    ]
    import typer

    try:
        run_factory(
            Console(quiet=True),
            prompt=["How do clearing nodes interoperate?"],
            collection=["Demo"],
            config=None,
            fmt="text",
            gates="option",
            hooks=hooks_g,
            propose=lambda _c: two_opts,
            retrieve=lambda _q, _k: [
                {"item_key": "AAAAAAAA", "pages": "p. 1", "text": "Clearing nodes interoperate via APIs."}
            ],
            complete=lambda _p: "Clearing nodes interoperate via APIs [@AAAAAAAA, p. 1].",
            finish_steps={},
            records={"AAAAAAAA": {"title": "Nodes", "year": 2024}},
            retrieved_keys={"AAAAAAAA"},
        )
    except typer.Exit as exc:
        assert exc.exit_code == 0

    fid_gate = next((cfg_gate.state_dir / "factory").iterdir()).name
    run_factory_continue(
        Console(quiet=True),
        factory_id=fid_gate,
        option=1,
        config=None,
        fmt="text",
        retrieve=lambda _q, _k: [
            {"item_key": "AAAAAAAA", "pages": "p. 1", "text": "Clearing nodes interoperate via APIs."}
        ],
        complete=lambda _p: "Clearing nodes interoperate via APIs [@AAAAAAAA, p. 1].",
        finish_steps={},
        records={"AAAAAAAA": {"title": "Nodes", "year": 2024}},
        cite_runner=lambda *_a, **_k: type("R", (), {"returncode": 1})(),
        live_fingerprint="",
    )
    gate_root = cfg_gate.state_dir / "factory" / fid_gate
    gate_tel = json.loads((gate_root / "paper" / "telemetry.json").read_text(encoding="utf-8"))
    assert {"queries_s", "rag_ingest_s", "collect_s", "options_s", "strengthen_s", "write_s", "hygiene_s", "cite_s"} <= set(
        gate_tel["stage_timings"]
    )
    assert verify_factory_output(gate_root) == []


def test_review_floor_follows_bindable_pool_and_auto_pick_stays_review():
    from paperful.factory.genre import auto_pick_option

    assert review_key_floor(
        pool_len=1700, covered_len=100, approach="review", bindable_len=40
    ) == 40
    assert review_key_floor(
        pool_len=1700, covered_len=100, approach="argument", bindable_len=40
    ) == 4
    prompt = "Narrative review of the literature on coastal governance mechanisms."
    review = {
        "option_id": 2,
        "title": "Institutions",
        "approach": "review",
        "sections": [{"heading": "Abstract", "item_keys": ["AAAAAAAA"]}],
        "allowed_keys": ["AAAAAAAA"],
    }
    argument = {
        "option_id": 2,
        "title": "Coastal governance mechanisms and institutions",
        "approach": "argument",
        "sections": [{"heading": "Coastal governance mechanisms", "item_keys": ["BBBBBBBB"] * 12}],
        "allowed_keys": ["BBBBBBBB"],
    }
    chosen = auto_pick_option([argument, review], prompt)
    assert chosen["approach"] == "review"
    with pytest.raises(ValueError, match="no review option"):
        auto_pick_option([argument], prompt)


def test_cluster_keeps_supported_markers_and_drops_a_fourth():
    from paperful.factory.write import filter_sentence

    passages = [
        {
            "item_key": "AAAAAAAA",
            "text": "Coastal governance mechanisms depend on shared institutional capacity and interoperability.",
        },
        {
            "item_key": "BBBBBBBB",
            "text": "Coastal governance mechanisms depend on shared institutional capacity and interoperability.",
        },
        {
            "item_key": "CCCCCCCC",
            "text": "Unrelated fisheries observer coverage in distant pelagic waters.",
        },
    ]
    allowed = {k: {"abstract", "p.1", "1"} for k in ("AAAAAAAA", "BBBBBBBB", "CCCCCCCC")}
    kept, reason = filter_sentence(
        "Coastal governance mechanisms depend on shared institutional capacity "
        "[@AAAAAAAA, p. 1] [@BBBBBBBB, p. 1] [@CCCCCCCC, p. 1].",
        allowed=allowed,
        public_dois=set(),
        unread=set(),
        retrieved_keys=set(allowed),
        passages=passages,
    )
    assert reason is None
    assert kept is not None
    assert "[@AAAAAAAA" in kept and "[@BBBBBBBB" in kept
    assert "CCCCCCCC" not in kept
    dropped, why = filter_sentence(
        "Coastal governance mechanisms depend on shared institutional capacity "
        "[@AAAAAAAA, p. 1] [@BBBBBBBB, p. 1] [@AAAAAAAA, p. 1] [@BBBBBBBB, p. 1].",
        allowed=allowed,
        public_dois=set(),
        unread=set(),
        retrieved_keys=set(allowed),
        passages=passages,
    )
    assert dropped is None and why == "too_many_markers"
    single, _ = filter_sentence(
        "Coastal governance mechanisms depend on shared institutional capacity [@AAAAAAAA, p. 1].",
        allowed=allowed,
        public_dois=set(),
        unread=set(),
        retrieved_keys=set(allowed),
        passages=passages,
    )
    assert single is not None and single.count("[@") == 1


def test_pin_foundational_passages_on_later_batches():
    from paperful.factory.write import pin_foundational_passages

    passages = [
        {"item_key": "LOWKEY00", "text": "low"},
        {"item_key": "HIGHKEY0", "text": "high"},
    ]
    batches = [passages[:1], passages[:1]]
    pinned = pin_foundational_passages(
        batches, passages, {"HIGHKEY0": 40, "LOWKEY00": 1}
    )
    assert pinned[1][0]["item_key"] == "HIGHKEY0"
    assert pinned[1][0]["foundational"] is True


def test_working_lanes_and_acronym_collision_rule():
    from paperful.factory.finish import (
        _drop_pre_citeproc_noise,
        acronym_expansions_consistent,
        acronym_prompt_rule,
    )
    from paperful.factory.lanes import FACTORY_WORKING_LANES, resolve_factory_lanes

    assert resolve_factory_lanes() == FACTORY_WORKING_LANES
    assert resolve_factory_lanes(raw="full") == FACTORY_FULL_LANES
    titles = "Alpha Beta Committee (ABC)\nAnnual Budget Code (ABC)\n"
    rule = acronym_prompt_rule(titles)
    assert "Alpha Beta Committee" in rule and "Annual Budget Code" in rule
    assert acronym_prompt_rule("Alpha Beta Committee (ABC)") == ""
    original = "The Alpha Beta Committee (ABC) met."
    added = original + " The Annual Budget Code (ABC) differs."
    assert not acronym_expansions_consistent(original, added)
    assert acronym_expansions_consistent(original, original + " It met again.")
    findings = [
        {"code": "cite_not_in_bibliography", "detail": "missing [@AAAAAAAA]"},
        {"code": "clarity", "detail": "page number missing"},
    ]
    kept = _drop_pre_citeproc_noise(findings, draft_text="See [@AAAAAAAA].")
    assert [row["code"] for row in kept] == ["clarity"]


def test_assess_records_cluster_share():
    from paperful.factory.assess import assess_draft

    sentences = ["Point [@AAAAAAAA, p. 1] [@BBBBBBBB, p. 2]."] * 30
    sentences += ["Other [@CCCCCCCC, p. 1]."] * 70
    text = "# Title\n\n## Body\n\n" + " ".join(sentences) + "\n"
    payload = assess_draft(text, prompt="Narrative review of coastal governance.", approach="review")
    assert payload["multi_marker_sentences"] == 30
    assert payload["top_key_share"] > 0


def test_enrich_stage_timings_and_stale_cursor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import os
    import time

    from paperful.factory.collect import CollectResult
    from paperful.factory.cursor import list_factory_runs, write_cursor
    from paperful.factory.enrich import enrich_corpus
    from paperful.factory.schemas import empty_cursor
    from tests.test_factory import _cfg, _enable

    def _slow_screen(_cfg_obj, _keys):
        time.sleep(0.01)
        return set(), []

    def _slow_dedup(_cfg_obj, _keys, records=None):
        time.sleep(0.01)
        return {}, []

    def _prec(_cfg_obj, _prompt, _collection, result):
        result.notes.append("precedent_skipped:down")

    monkeypatch.setattr("paperful.factory.enrich.screen_corpus_records", _slow_screen)
    monkeypatch.setattr("paperful.factory.enrich.deduplicate_corpus_records", _slow_dedup)
    monkeypatch.setattr("paperful.factory.enrich.indexed_keys", lambda *_a, **_k: set())
    monkeypatch.setattr(
        "paperful.factory.enrich.detect_methods_passages", lambda *_a, **_k: False
    )
    monkeypatch.setattr("paperful.factory.enrich._attach_precedent", _prec)
    monkeypatch.setattr(
        "paperful.factory.enrich._attach_questions", lambda *_a, **_k: None
    )
    cfg = _enable(_cfg(tmp_path))
    result = CollectResult(collection="Demo")
    enrich_corpus(cfg, prompt="Narrative review.", collection="Demo", result=result)
    assert result.stage_timings["screen_records_s"] > 0
    assert result.stage_timings["dedup_s"] > 0
    assert "precedent_s" in result.stage_timings
    assert "precedent_skipped:down" in result.notes

    old = empty_cursor(
        factory_id="old-run",
        prompt="p",
        collection="Demo",
        created_at="2026-11-01T00:00:00+00:00",
    )
    old["status"] = "running"
    path = write_cursor(cfg, old)
    stored = json.loads(path.read_text(encoding="utf-8"))
    stored["updated_at"] = "2026-11-01T00:00:00+00:00"
    stored.pop("pid", None)
    path.write_text(json.dumps(stored), encoding="utf-8")
    live = empty_cursor(factory_id="live-run", prompt="p", collection="Demo")
    live["status"] = "running"
    live["pid"] = os.getpid()
    write_cursor(cfg, live)
    rows = {row["factory_id"]: row for row in list_factory_runs(cfg, reconcile=True)}
    assert rows["old-run"]["status"] == "aborted"
    assert rows["old-run"]["stale_reconciled"] is True
    assert rows["live-run"]["status"] == "running"


def test_hay_for_record_title_grounds_g77(tmp_path: Path):
    from paperful.factory.write import _hay_for, filter_sentence
    from tests.test_factory import _cfg, _enable

    cfg = _enable(_cfg(tmp_path))
    item_dir = cfg.out_dir / "G77 statement -- JNWCSVVQ"
    item_dir.mkdir(parents=True, exist_ok=True)
    (item_dir / "record.json").write_text(
        json.dumps(
            {
                "key": "JNWCSVVQ",
                "title": "G77 and China statement on the mechanism",
                "year": 2024,
            }
        ),
        encoding="utf-8",
    )
    passages = [
        {
            "item_key": "JNWCSVVQ",
            "pages": "p. 1",
            "text": "Phased development matches capacity needs with providers.",
        }
    ]
    hay = _hay_for(passages, None, cfg=cfg)
    allowed = {"JNWCSVVQ": {"1", "p. 1", "abstract"}}
    kept, reason = filter_sentence(
        "The G77 and China proposed phased development [@JNWCSVVQ, p. 1].",
        allowed=allowed,
        public_dois=set(),
        unread=set(),
        retrieved_keys={"JNWCSVVQ"},
        hay=hay,
        passages=passages,
    )
    assert reason is None and kept is not None
    dropped, why = filter_sentence(
        "In 2024, 47 states ratified the mechanism [@JNWCSVVQ, p. 1].",
        allowed=allowed,
        public_dois=set(),
        unread=set(),
        retrieved_keys={"JNWCSVVQ"},
        hay=hay,
        passages=passages,
    )
    assert dropped is None and why == "invented_number"


def test_numbers_ok_skips_letter_glued_digits():
    from paperful.rewrite_grounding import numbers_ok

    assert numbers_ok("The G77 and China proposed a phased mechanism.", "")
    assert not numbers_ok("In 2026, 47 states ratified it.", "2026")
    assert numbers_ok("In 2026, Lyu argued this.", "2026")





