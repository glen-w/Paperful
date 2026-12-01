"""Academic-quality harden waves: passage class, inventory outline, style pack, empty shelf."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from paperful.factory.cite_render import resolve_csl
from paperful.factory.collect import CollectHooks, FactoryCollectError, collect_library
from paperful.factory.finish import _drop_pre_citeproc_noise, default_finish_steps
from paperful.factory.genre import prompt_wants_inventory
from paperful.factory.options import bind_option_passages, normalize_review_frontmatter
from paperful.factory.passage_class import is_boilerplate_passage, prioritize_spine_keys
from paperful.factory.preflight import FactoryPreflightError, preflight
from paperful.factory.style_pack import pack_csl_slug
from paperful.factory.write import (
    _fit_para_under_cap,
    _keep_body,
    filter_sentence,
    retrieve_section_passages,
    rewrite_near_keys,
    write_corpus_methods,
)
from tests.test_factory import _cfg, _enable


def test_boilerplate_passage_class():
    assert is_boilerplate_passage(
        "This work was supported by The London School of Economics and Political Science."
    )
    assert is_boilerplate_passage(
        "The author(s) declares that he has no known competing financial interests."
    )
    assert not is_boilerplate_passage(
        "Fitzpatrick et al. mapped 530 degrowth policy proposals across 13 themes."
    )


def test_retrieve_section_passages_drops_boilerplate(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    junk = {
        "item_key": "AAAAAAAA",
        "pages": "p. 1",
        "text": "This work was supported by The London School of Economics.",
    }
    keep = {
        "item_key": "BBBBBBBB",
        "pages": "p. 2",
        "text": "Fitzpatrick et al. mapped 530 degrowth policy proposals across 13 themes.",
    }

    def retrieve(_q, keys, **_k):
        return [junk, keep] if "AAAAAAAA" in keys else []

    rows = retrieve_section_passages(
        cfg,
        retrieve,
        "Inventory of policy proposals",
        ["AAAAAAAA", "BBBBBBBB"],
        heading="Inventory",
        job="list policy inventories",
        already_cited_keys=set(),
    )
    texts = [str(r.get("text") or "") for r in rows]
    assert any("mapped 530" in t for t in texts)
    assert not any("supported by The London School" in t for t in texts)


def test_bare_key_cite_rewritten_to_marker():
    out = rewrite_near_keys(
        "Cosme reviewed 54 proposal papers [3UMVRCRM, p. 29].",
        {"3UMVRCRM"},
    )
    assert "[@3UMVRCRM, p. 29]" in out
    kept, reason = filter_sentence(
        "Cosme reviewed 54 proposal papers [3UMVRCRM, p. 29].",
        allowed={"3UMVRCRM": {"p. 29", "29"}},
        public_dois=set(),
        unread=set(),
        retrieved_keys={"3UMVRCRM"},
    )
    assert reason is None and kept is not None
    assert "[@3UMVRCRM" in kept


def test_keep_body_inherits_previous_marker():
    passage = "Distributed interoperability links regional clearing nodes through federated APIs."
    added, drop_n, cites, dropped = _keep_body(
        "Distributed interoperability links regional clearing nodes through federated APIs [@LYU2026A, p. 4]. "
        "Regional clearing nodes still rely on federated APIs.",
        section_allowed={"LYU2026A": {"p. 4"}},
        public=set(),
        unread_keys=set(),
        retrieved_keys={"LYU2026A"},
        hay=passage + " 2026",
        passages=[{"item_key": "LYU2026A", "pages": "p. 4", "text": passage}],
        cites=[],
        dropped_lines=[],
        drop_n=0,
    )
    assert drop_n == 0
    assert len(added) == 1
    assert added[0].count("[@LYU2026A, p. 4]") == 2
    assert "federated APIs [@LYU2026A, p. 4]" in added[0]
    assert not any("no_marker" in line for line in dropped)


def test_fit_para_splits_over_cap_instead_of_dropping_all():
    long = "word " * 20 + "[@AAAAAAAA, abstract]."
    extra = (
        "Short kept claim [@AAAAAAAA, abstract]. "
        "Second overflow claim about satellites and nodes [@AAAAAAAA, abstract]."
    )
    fitted, drop_n, dropped = _fit_para_under_cap(
        extra,
        [long],
        cap=26,
        drop_n=0,
        dropped_lines=[],
    )
    assert fitted is not None
    assert "Short kept claim" in fitted
    assert drop_n == 1
    assert "Second overflow" in "\n".join(dropped)
    assert "reason: over_cap" in "\n".join(dropped)


def test_inventory_prompt_injects_section():
    assert prompt_wants_inventory(
        "Literature review of degrowth, including inventories of degrowth policies."
    )
    sections = normalize_review_frontmatter(
        [
            {"heading": "Abstract", "job": "sum"},
            {"heading": "Methods", "job": "how"},
            {"heading": "Thematic clusters", "job": "themes"},
        ],
        approach="review",
        genre="review",
        eff_pool_len=80,
        prompt="Literature review of degrowth, including inventories of degrowth policies.",
    )
    heads = [s["heading"] for s in sections]
    assert "Inventory of policy proposals" in heads
    assert heads.index("Inventory of policy proposals") == heads.index("Methods") + 1


def test_spine_keys_lead_listed_order():
    ordered = prioritize_spine_keys(
        ["AAAAAAA1", "W8B932YI"],
        cover_snippets={
            "AAAAAAA1": [{"text": "An unrelated urban housing case."}],
            "W8B932YI": [
                {
                    "text": "We conducted a systematic mapping of degrowth policy proposals using ROSES."
                }
            ],
        },
        key_cards={},
    )
    assert ordered[0] == "W8B932YI"


def test_jcp_pack_csl_and_preflight(tmp_path: Path):
    assert pack_csl_slug("jcp") == "elsevier-harvard"
    cfg = _enable(_cfg(tmp_path))
    preflight(cfg, collection="Demo", prompt="hello", style="jcp")
    with pytest.raises(FactoryPreflightError, match="not a CSL"):
        preflight(cfg, collection="Demo", prompt="hello", style="Not A Slug!!")


def test_resolve_csl_uses_jcp_pack_alias(tmp_path: Path, monkeypatch):
    cfg = _enable(_cfg(tmp_path))
    dest = tmp_path / "paper"
    dest.mkdir()
    cached = tmp_path / "state" / "csl"
    cached.mkdir(parents=True)
    harvard = cached / "elsevier-harvard.csl"
    harvard.write_text("<style id='elsevier-harvard'/>", encoding="utf-8")

    def boom(*_a, **_k):
        raise AssertionError("pack alias should use state/csl cache, not 404 jcp")

    monkeypatch.setattr("paperful.factory.cite_render._fetch_zotero_csl", boom)
    path, slug = resolve_csl(cfg, csl=None, style="jcp", dest=dest)
    assert slug == "elsevier-harvard"
    assert path is not None and path.is_file()


def _empty_ocean_energy_backend():
    class _Scope:
        items: list = []

    class _Backend:
        def get_item(self, key: str):  # noqa: ARG002
            return None

        def resolve_collection(self, spec: str):
            class C:
                key = "F7VTA3D7" if "energy" in spec else "7C5WKFLU"
                path = spec
                name = spec.rsplit("/", 1)[-1]

            return C()

        def collection_counts(self):
            return {"F7VTA3D7": (0, 0), "7C5WKFLU": (12173, 0)}

        def collections(self):
            class P:
                key = "7C5WKFLU"
                path = "ocean"
                name = "ocean"

            return {"7C5WKFLU": P()}

    return _Scope, _Backend


def test_preflight_skip_collect_empty_refuses_before_distill(
    tmp_path: Path, monkeypatch
):
    cfg = _enable(_cfg(tmp_path))
    _scope, backend_cls = _empty_ocean_energy_backend()

    def distill(*_a, **_k):
        raise AssertionError("empty shelf must not distill queries")

    monkeypatch.setattr("paperful.factory.collect.distill_queries", distill)
    monkeypatch.setattr("paperful.factory.queries.distill_queries", distill)
    monkeypatch.setattr("paperful.scope.load_scope", lambda *_a, **_k: _scope())
    with pytest.raises(FactoryPreflightError, match="is empty") as exc:
        preflight(
            cfg,
            collection="ocean/ocean energy",
            prompt="Literature review of ocean energy with a focus on 2016-2026",
            library_only=True,
            backend=backend_cls(),
        )
    msg = str(exc.value)
    assert "key F7VTA3D7" in msg
    assert "parent has 12173 items" in msg
    assert "paperful run -C ocean/ocean energy" in msg


def test_run_factory_skip_collect_empty_skips_run_dir(tmp_path: Path, monkeypatch):
    import typer
    from rich.console import Console

    from paperful.factory_cmd import run_factory

    cfg = _enable(_cfg(tmp_path))
    monkeypatch.setattr("paperful.cli_runtime._cfg", lambda _p: cfg)
    _scope, backend_cls = _empty_ocean_energy_backend()

    def distill(*_a, **_k):
        raise AssertionError("empty shelf must not distill queries")

    monkeypatch.setattr("paperful.factory.collect.distill_queries", distill)
    monkeypatch.setattr("paperful.factory.queries.distill_queries", distill)
    monkeypatch.setattr("paperful.scope.load_scope", lambda *_a, **_k: _scope())
    with pytest.raises(typer.Exit) as exc:
        run_factory(
            Console(),
            prompt=["Literature review of ocean energy with a focus on 2016-2026"],
            collection=["ocean/ocean energy"],
            config=None,
            fmt="text",
            library_only=True,
            backend=backend_cls(),
        )
    assert exc.value.exit_code == 1
    factory_root = tmp_path / "state" / "factory"
    assert not factory_root.exists() or not any(factory_root.iterdir())


def test_collect_library_empty_refuses_before_distill(tmp_path: Path, monkeypatch):
    cfg = _enable(_cfg(tmp_path))
    distilled = {"n": 0}

    def distill(cfg, prompt):  # noqa: ARG001
        distilled["n"] += 1
        raise AssertionError("empty shelf must not distill queries")

    monkeypatch.setattr("paperful.factory.collect.distill_queries", distill)
    _scope, backend_cls = _empty_ocean_energy_backend()
    monkeypatch.setattr("paperful.scope.load_scope", lambda *_a, **_k: _scope())
    with pytest.raises(FactoryCollectError, match="is empty") as exc:
        collect_library(
            cfg,
            prompt="Literature review of ocean energy with a focus on 2016-2026",
            collection="ocean/ocean energy",
            factory_id="empty1",
            backend=backend_cls(),
            hooks=CollectHooks(gaps=lambda *_a: [], rag_ingest=lambda *_a: None),
        )
    assert distilled["n"] == 0
    assert "key F7VTA3D7" in str(exc.value)
    assert "parent has 12173 items" in str(exc.value)
    assert "paperful run -C ocean/ocean energy" in str(exc.value)


def test_corpus_methods_mentions_prompt_recency():
    text = write_corpus_methods(
        corpus={
            "collection": "ocean/ocean energy",
            "held_pdfs": ["A"],
            "held_no_file": [],
            "new_parents": [],
            "notes": ["library_only"],
            "grey_reason": "library_only",
            "recency_year": 2016,
            "year_span": [2010, 2026],
        },
        queries_pack=None,
        option={"sections": []},
        selection={"allowed_keys": ["A"]},
    )
    assert "2016 onward" in text
    low = text.casefold()
    assert "scoping review" not in low
    assert "snowball" not in low
    assert "thematic synthesis" not in low
    assert "full text" not in low
    assert "unread" not in low
    assert "lacking accessible" not in low


def test_drop_submission_vale_prisma():
    kept = _drop_pre_citeproc_noise(
        [
            {"code": "vale_jcp_checklistprisma", "detail": "PRISMA"},
            {"code": "vale_missing_section", "detail": "Abstract"},
            {"code": "claim_thin", "detail": "thin"},
        ],
        allowed_keys=set(),
        draft_text="Body [@AAAAAAAA].",
    )
    codes = [r["code"] for r in kept]
    assert "vale_jcp_checklistprisma" not in codes
    assert "vale_missing_section" not in codes
    assert "claim_thin" in codes


def test_compose_skipped_on_working_lanes(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    working = tmp_path / "draft.work.md"
    working.write_text("## Body\n\nHeld [@AAAAAAAA, abstract].\n", encoding="utf-8")
    ctx: dict = {}
    out = default_finish_steps(cfg)["compose"](cfg, working, ctx)
    assert out.get("skipped") == "compose_skipped:working_lanes"
    assert ctx.get("compose_skip") == "compose_skipped:working_lanes"


def test_ensure_collection_path_reuses_unique_nested_leaf_and_rejects_ambiguous(
    tmp_path: Path,
):
    from paperful.library import LibraryError, ZoteroBackend
    from paperful.zot import Collection

    cfg = _cfg(tmp_path)

    class FakeZotAPI:
        def create_collections(self, payload):
            raise AssertionError(
                f"must not create duplicate root collection: {payload}"
            )

    class FakeZL:
        def __init__(self, cols):
            self.zot = FakeZotAPI()
            self._collections = cols
            self._fixed = cols

        def collections(self):
            return self._fixed

    cols_unique = {
        "OCEAN": Collection("OCEAN", "ocean", None, "ocean", "ocean"),
        "SUB": Collection("SUB", "mCDR", "OCEAN", "ocean/mCDR", "ocean/mCDR"),
    }
    be: Any = ZoteroBackend(cfg, FakeZL(cols_unique))  # type: ignore[arg-type]
    be._ensure_write = lambda: None
    assert be.ensure_collection_path("mCDR") == "SUB"

    cols_ambig = {
        **cols_unique,
        "DUP": Collection("DUP", "mCDR", None, "mCDR", "mCDR"),
    }
    be_ambig: Any = ZoteroBackend(cfg, FakeZL(cols_ambig))  # type: ignore[arg-type]
    be_ambig._ensure_write = lambda: None
    with pytest.raises(LibraryError, match="ambiguous"):
        be_ambig.ensure_collection_path("mCDR")


def test_collect_canonicalizes_nested_shelf_keeps_scope_and_filters_offtopic_exists(
    tmp_path: Path, monkeypatch
):
    from types import SimpleNamespace

    from paperful.factory.collect import CollectHooks, collect
    from paperful.factory.queries import QueryPack
    from paperful.zot import Collection

    cfg = _enable(_cfg(tmp_path))
    cfg.factory_cap = 10
    added_keys: list[str] = []

    class FakeBackend:
        def ensure_collection_path(self, spec: str) -> str:
            assert spec == "mCDR"
            return "8FGFZ4BL"

        def collections(self):
            return {
                "8FGFZ4BL": Collection(
                    "8FGFZ4BL", "mCDR", "OCEAN", "ocean/mCDR", "ocean/mCDR"
                )
            }

        def resolve_collection(self, spec: str):
            assert spec == "ocean/mCDR"
            return self.collections()["8FGFZ4BL"]

        def subtree_keys(self, root):
            return [root.key]

        def items_in_scope(self, keys, status="all"):
            return [
                SimpleNamespace(key="SHELF001", year=2024, has_pdf=True),
                SimpleNamespace(key="SHELF002", year=2025, has_pdf=True),
            ]

        def get_item(self, key: str):
            return SimpleNamespace(key=key, has_pdf=True)

    def fake_grey(_c, _p, _coll):
        return {"status": "ran", "rows": [], "keys": ["GREYNEW1"]}

    monkeypatch.setattr(
        "paperful.factory.collect._file_exists_into_collection",
        lambda _be, coll, keys: added_keys.extend([coll, *keys]),
    )
    res = collect(
        cfg,
        prompt="Literature review of marine carbon dioxide removal regulation",
        collection="mCDR",
        factory_id="mcdr-canon",
        backend=FakeBackend(),
        hooks=CollectHooks(
            distill=lambda _c, p: QueryPack(
                prompt=p,
                mode="distilled",
                core="marine carbon dioxide removal",
                queries=["marine carbon dioxide removal"],
            ),
            snowball=lambda _c, _p, coll: {
                "rows": [
                    {
                        "status": "exists",
                        "exists_match": {"item_key": "RELEVANT1"},
                        "has_pdf": True,
                        "biblio": {
                            "title": "Marine carbon dioxide removal legal framework",
                            "year": 2024,
                        },
                    },
                    {
                        "status": "exists",
                        "exists_match": {"item_key": "OFFTOPIC1"},
                        "has_pdf": True,
                        "biblio": {
                            "title": "A Natural-Resource-Based View of the Firm",
                            "year": 1995,
                        },
                    },
                    {
                        "status": "new",
                        "biblio": {
                            "title": "Marine carbon dioxide removal governance",
                            "year": 2025,
                        },
                    },
                ]
            },
            grey=fake_grey,
            copy_held=lambda *_a: True,
            run_pdfs=lambda *_a: {"ok": True},
            gaps=lambda *_a: [],
            rag_ingest=lambda *_a: None,
        ),
    )
    assert res.collection == "ocean/mCDR"
    assert "RELEVANT1" in res.held
    assert "SHELF001" in res.held and "SHELF002" in res.held
    assert "OFFTOPIC1" not in res.held
    assert added_keys[0] == "ocean/mCDR"
    assert "OFFTOPIC1" not in added_keys


def test_multi_snowball_recovers_from_auto_apply_max_overflow(
    tmp_path: Path, monkeypatch
):
    from paperful.factory.collect import _run_multi_snowball
    from paperful.factory.queries import QueryPack
    from paperful.snowball.candidate import Candidate
    from paperful.snowball.command import SnowballError
    from paperful.snowball.queue import load_queue, rewrite_candidates

    cfg = _enable(_cfg(tmp_path))
    cfg.factory_cap = 2
    cfg.factory_auto_apply = True
    cfg.factory_hop_depth = 0
    applied: list[list[str]] = []

    def fake_run_search(c, query, request, console=None):
        dest = c.state_dir / "snowball" / "20261201T040000Z"
        rows = [
            Candidate(
                run_id="20261201T040000Z",
                seed={"type": "search", "value": query},
                hop=0,
                direction="refs+keywords",
                ids={"doi": f"10.1/mcdr-{i}"},
                biblio={
                    "title": f"Marine carbon dioxide removal study {i}"
                    if i < 3
                    else "Unrelated poultry nutrition study",
                    "year": 2024,
                    "cited_by_count": 10 * i,
                },
                why="OpenAlex search",
                status="new",
                provenance={"backend": "openalex"},
                gate="auto",
                score=0.9,
            )
            for i in range(4)
        ]
        rewrite_candidates(dest, rows)
        raise SnowballError("gate auto would create 4 items; auto_apply_max is 2")

    def fake_run_apply(c, run_id, request, console=None):
        dest, q_rows = load_queue(c.state_dir, run_id)
        kept = [r for r in q_rows if r.keep is True]
        for idx, r in enumerate(kept, 1):
            r.created_key = f"NEWKEY0{idx}"
        applied.append([r.ids["doi"] for r in kept])
        rewrite_candidates(dest, q_rows)

    monkeypatch.setattr("paperful.snowball.command.run_search", fake_run_search)
    monkeypatch.setattr("paperful.snowball.command.run_apply", fake_run_apply)
    pack = QueryPack(
        prompt="mCDR review",
        mode="passthrough",
        core="marine carbon dioxide removal",
        queries=["marine carbon dioxide removal"],
    )
    out = _run_multi_snowball(cfg, pack, "ocean/mCDR")
    assert len(applied) == 1
    assert len(applied[0]) == 2
    created = [r.get("created_key") for r in out["rows"] if r.get("created_key")]
    assert created == ["NEWKEY01", "NEWKEY02"]


def test_grouped_pandoc_cites_and_loc_prefix_keep_multi_marker_sentence():
    from paperful.factory.write import filter_sentence, normalize_citation_brackets

    norm_semi = normalize_citation_brackets(
        "Screening bridges regimes [@862DE68R, p. 7; @M2DPL9W4, pp. 6-7]."
    )
    assert (
        norm_semi == "Screening bridges regimes [@862DE68R, p. 7] [@M2DPL9W4, pp. 6-7]."
    )

    norm_loc = normalize_citation_brackets(
        "Liability differs from EIA [@XCDXRZLW, loc pp. 15-16] [@862DE68R, loc pp. 8-9]."
    )
    assert (
        norm_loc
        == "Liability differs from EIA [@XCDXRZLW, pp. 15-16] [@862DE68R, pp. 8-9]."
    )

    passages = [
        {
            "item_key": "XCDXRZLW",
            "pages": "pp. 15-16",
            "text": "The London Protocol lacks developed liability procedures for environmental damage from dumping.",
        },
        {
            "item_key": "862DE68R",
            "pages": "pp. 8-9",
            "text": "The BBNJ framework mandates EIAs covering socio-economic, cultural, and health impacts.",
        },
    ]
    kept, reason = filter_sentence(
        "While the London Protocol lacks liability procedures for dumping damage, "
        "the BBNJ framework mandates EIAs covering socio-economic and cultural impacts "
        "[@XCDXRZLW, loc pp. 15-16; @862DE68R, loc pp. 8-9].",
        allowed={
            "XCDXRZLW": {"pp. 15-16", "15-16", "15", "16"},
            "862DE68R": {"pp. 8-9", "8-9", "8", "9"},
        },
        public_dois=set(),
        unread=set(),
        retrieved_keys={"XCDXRZLW", "862DE68R"},
        passages=passages,
    )
    assert reason is None
    assert kept is not None
    assert "[@XCDXRZLW, pp. 15-16] [@862DE68R, pp. 8-9]" in kept


def test_boilerplate_credit_reflist_stuff_abstract_and_fourth_wall_blocked():
    from paperful.factory.finish import _usable_quote, grounded_stuff_insert
    from paperful.factory.passage_class import is_boilerplate_passage
    from paperful.factory.write import filter_sentence

    credit = (
        "MB: Conceptualization, Formal analysis, Writing - original draft, Writing - review & editing. "
        "KB: Conceptualization, Formal analysis, Writing - original draft, Writing - review & editing."
    )
    data_avail = (
        "The original contributions presented in the study are included in the article/supplementary "
        "material, further inquiries can be directed to the corresponding author/s."
    )
    ref_list = (
        "References: Smith et al. (2018) 12(3):45 doi:10.1000/a; Jones et al. (2019) 8(1):12 doi:10.1000/b; "
        "Lee et al. (2020) pp. 10-22; Patel et al. (2021) 44(2):99 doi:10.1000/c; "
        "Gomez et al. (2022) pp. 5-9; Wang (2023) 19(4):101."
    )
    assert is_boilerplate_passage(credit) is True
    assert is_boilerplate_passage(data_avail) is True
    assert is_boilerplate_passage(ref_list) is True
    assert _usable_quote(credit) is False
    assert (
        _usable_quote("In the next section, we map how governance mechanisms interact.")
        is False
    )
    assert (
        _usable_quote(
            "Kelp forests have declined in 38% of their biogeographic regions (24)."
        )
        is False
    )

    # Stuff must skip ## Abstract and ## Methods, placing quotes only in matching body sections.
    draft = (
        "## Abstract\n\nGovernance mechanisms interact across marine treaties [@VV7SKMQ8, abstract].\n\n"
        "## Marine Governance\n\nPluralism strengthens marine assessment institutions [@VV7SKMQ8, p. 3].\n"
    )
    stuffed = grounded_stuff_insert(
        draft,
        [
            {
                "item_key": "VV7SKMQ8",
                "passage": "Pluralism strengthens institutional legitimacy across marine assessment regimes.",
                "pages": "3",
            }
        ],
        allowed_keys={"VV7SKMQ8"},
    )
    abs_part, body_part = stuffed.split("## Marine Governance", 1)
    assert '"Pluralism strengthens' not in abs_part
    assert '"Pluralism strengthens' in body_part

    # Fourth-wall RAG refusal sentences must be rejected even with a valid marker.
    kept, reason = filter_sentence(
        "The specific contribution of ocean energy is not quantified in the provided passages [@AAAAAAAA, p. 4].",
        allowed={"AAAAAAAA": {"p. 4", "4"}},
        public_dois=set(),
        unread=set(),
        retrieved_keys={"AAAAAAAA"},
    )
    assert kept is None
    assert reason == "factory_voice"


def test_csl_report_reclassification_surname_casing_and_metadata_hydration(
    tmp_path: Path, monkeypatch
):
    from paperful.factory.cite_render import hydrate_missing_metadata, refs_from_records

    refs = refs_from_records(
        {
            "J23BF9TJ": {
                "item_type": "journalArticle",
                "title": "The State of the Science for mCDR – A Summary for Policy-Makers",
                "doi": "10.5281/zenodo.15490406",
                "year": 2025,
                "creators": [{"lastName": "GESAMP", "firstName": ""}],
            },
            "ONEILL16": {
                "item_type": "journalArticle",
                "title": "ScenarioMIP for CMIP6",
                "publication_title": "Geoscientific Model Development",
                "doi": "10.5194/gmd-9-3461-2016",
                "year": 2016,
                "creators": [{"lastName": "HURTT", "firstName": "George C."}],
            },
        },
        ["J23BF9TJ", "ONEILL16"],
    )
    assert refs[0]["type"] == "report"
    assert refs[0]["author"][0]["family"] == "GESAMP"
    assert refs[1]["author"][0]["family"] == "Hurtt"

    cfg = _enable(_cfg(tmp_path))
    monkeypatch.setattr("paperful.factory.cite_render._probe_bbt", lambda _k: {})
    monkeypatch.setattr(
        "paperful.factory.cite_render._hydrate_doi_via_crossref",
        lambda doi, _email: {
            "author": [{"family": "Beringen", "given": "Ethan"}],
            "container-title": "International Journal of Marine and Coastal Law",
            "year": 2024,
        },
    )
    monkeypatch.setattr(
        "paperful.mirror.load_record",
        lambda _out, k: {
            "doi": "10.1163/15718085-bja10178",
            "title": "London protocol",
        },
    )
    hydrated = hydrate_missing_metadata(
        cfg,
        ["M2DPL9W4"],
        run_root=tmp_path / "run1",
        allow_network=True,
    )
    assert hydrated["M2DPL9W4"]["author"][0]["family"] == "Beringen"
    assert (tmp_path / "run1" / "records_hydrated.json").is_file()


def test_medium_shelf_breadth_facet_injection_bookends_and_abstract_written_last(
    tmp_path: Path,
):
    from paperful.factory.options import (
        cover_key_cap,
        extract_prompt_facets,
        normalize_review_frontmatter,
        review_key_floor,
    )
    from paperful.factory.write import write_draft

    assert cover_key_cap(6) == 6
    assert cover_key_cap(50) == 38
    assert cover_key_cap(1709) == 100
    assert review_key_floor(pool_len=12, covered_len=12, approach="review") == 4
    assert review_key_floor(pool_len=50, covered_len=38, approach="review") >= 20

    prompt = "Literature review of marine carbon dioxide removal (mMDR) techniques, regulation and legal framework"
    queries = [
        "marine carbon dioxide removal",
        "marine carbon dioxide removal AND techniques",
        "marine carbon dioxide removal AND regulation",
        "marine carbon dioxide removal AND legal framework",
    ]
    facets = extract_prompt_facets(prompt, queries=queries)
    assert "techniques" in [f.lower() for f in facets]

    norm_secs = normalize_review_frontmatter(
        [
            {
                "heading": "Foundations in the London Protocol",
                "job": "Legal regulation under LP.",
            },
            {"heading": "BBNJ Governance", "job": "High seas legal framework."},
        ],
        approach="review",
        genre="review",
        eff_pool_len=50,
        prompt=prompt,
        queries=queries,
    )
    heads = [s["heading"] for s in norm_secs]
    assert heads[0] == "Abstract"
    assert heads[1] == "Methods"
    assert any("Introduction" in h for h in heads)
    assert any("Techniques" in h for h in heads)
    assert heads[-1] == "Policy implications"

    # Verify Abstract is drafted AFTER body sections while remaining first in draft.md.
    cfg = _enable(_cfg(tmp_path))
    call_order: list[str] = []

    def fake_retrieve(q: str, keys: list[str]) -> list[dict]:
        return [
            {
                "item_key": k,
                "pages": "p. 2",
                "text": "Ocean alkalinity enhancement and BBNJ EIA procedures govern mCDR.",
            }
            for k in keys
        ]

    def fake_complete(p: str) -> str:
        m = [ln for ln in p.splitlines() if ln.startswith("Heading: ")]
        head_name = m[0].split("Heading: ", 1)[1] if m else ""
        call_order.append(head_name)
        if head_name == "Abstract":
            assert "Core section takeaways drafted in the body" in p
        return "Ocean alkalinity enhancement and BBNJ EIA procedures govern mCDR [@AAAAAAA1, p. 2]."

    option = {
        "option_id": 1,
        "title": "mCDR Review",
        "approach": "review",
        "question": "How is mCDR governed?",
        "allowed_keys": ["AAAAAAA1"],
        "sections": [
            {
                "heading": "Abstract",
                "job": "Summarise",
                "item_keys": ["AAAAAAA1"],
                "locators": [{"item_key": "AAAAAAA1", "pages": "p. 2"}],
            },
            {
                "heading": "Regulatory Regime",
                "job": "Analyse",
                "item_keys": ["AAAAAAA1"],
                "locators": [{"item_key": "AAAAAAA1", "pages": "p. 2"}],
            },
        ],
    }
    res = write_draft(
        cfg,
        factory_id="abs-last",
        option=option,
        selection={
            "allowed_keys": ["AAAAAAA1"],
            "question": "How is mCDR governed?",
            "approach": "review",
        },
        retrieve=fake_retrieve,
        complete=fake_complete,
    )
    assert call_order[0] == "Regulatory Regime"
    assert call_order[-1] == "Abstract"
    draft_txt = res.draft_path.read_text(encoding="utf-8")
    assert draft_txt.index("## Abstract") < draft_txt.index("## Regulatory Regime")


def test_semantic_sentence_dedup_acronym_first_use_vale_scrub_and_critique_prune(
    tmp_path: Path,
):
    from paperful.factory.finish import (
        compress_manuscript,
        drop_unsupported_critique_sentences,
        repair_prose_glitches,
    )

    raw_doc = (
        "<!-- This file is machine-written from held passages. It is not a submission. A human has to revise it. -->\n\n"
        "# Review\n\n"
        "## Abstract\n\n"
        "UNCLOS and BBNJ establish high-seas environmental duties [@AAAAAAA1, abstract].\n\n"
        "## Section One\n\n"
        "Writing in 2020, Smith noted that man-made structures under UNCLOS face strict dumping rules [@AAAAAAA1, p. 3]. "
        "Writing in 2021, Jones argued that coastal pipes fall outside dumping treaties [@BBBBBBB2, p. 4]. "
        "Writing in 2022, Lee reported that high-seas assessments require baseline monitoring [@CCCCCCC3, p. 5].\n\n"
        "## Section Two\n\n"
        "Man-made structures under UNCLOS face strict marine dumping rules [@AAAAAAA1, p. 3]. "
        "Independent verification strengthens carbon accounting [@BBBBBBB2, p. 6].\n"
    )
    compressed, stats = compress_manuscript(raw_doc)
    assert stats["dropped_sentences"] >= 1
    assert "Independent verification strengthens carbon accounting" in compressed

    repaired = repair_prose_glitches(compressed)
    assert "United Nations Convention on the Law of the Sea (UNCLOS)" in repaired
    assert "Biodiversity Beyond National Jurisdiction (BBNJ)" in repaired
    assert re.search(r"\bman-made\b", repaired, re.I) is None
    assert "human-made" in repaired.lower()
    assert "Lee (2022) reported" in repaired

    pruned, n_drop = drop_unsupported_critique_sentences(
        repaired,
        [
            {
                "code": "claim_unsupported_in_text",
                "quote": "coastal pipes fall outside dumping treaties",
            }
        ],
        dropped_path=tmp_path / "dropped.md",
    )
    assert n_drop == 1
    assert "coastal pipes fall outside dumping treaties" not in pruned
    assert "critique_unsupported" in (tmp_path / "dropped.md").read_text(
        encoding="utf-8"
    )


def test_openalex_fallback_hydration_chapter_publisher_and_load_cited_overlay(
    tmp_path: Path, monkeypatch
):
    from paperful.factory.cite_render import (
        hydrate_missing_metadata,
        load_cited_records,
        refs_from_records,
    )

    cfg = _enable(_cfg(tmp_path))
    monkeypatch.setattr("paperful.factory.cite_render._probe_bbt", lambda _k: {})
    monkeypatch.setattr(
        "paperful.factory.cite_render._hydrate_doi_via_crossref",
        lambda _doi, _email: {},
    )
    monkeypatch.setattr(
        "paperful.factory.cite_render._hydrate_doi_via_openalex",
        lambda doi, _email: (
            {
                "author": [{"family": "Craik", "given": "Neil"}],
                "title": "Not an Intractable Challenge: Geoengineering MSR in ABNJ",
                "type": "chapter",
                "year": 2021,
            }
            if "9789004422438_011" in doi
            else {
                "author": [{"family": "Steenkamp", "given": "Robert"}],
                "type": "report",
                "year": 2024,
            }
        ),
    )
    disk_map = {
        "XCDXRZLW": {
            "doi": "10.1163/9789004422438_011",
            "title": "not an intractable challenge: geoengineering msr in abnj",
        },
        "J8NL3BAJ": {
            "doi": "10.3289/cdrmare.59",
            "title": "Exploratory Talks Workshop Report",
        },
    }
    monkeypatch.setattr(
        "paperful.mirror.load_record", lambda _out, k: dict(disk_map.get(k) or {})
    )
    run_root = tmp_path / "run_oa"
    hydrated = hydrate_missing_metadata(
        cfg, ["XCDXRZLW", "J8NL3BAJ"], run_root=run_root, allow_network=True
    )
    assert hydrated["XCDXRZLW"]["author"][0]["family"] == "Craik"
    assert hydrated["XCDXRZLW"]["title"].startswith("Not an Intractable")

    # load_cited_records merges records_hydrated.json overlay without network.
    loaded = load_cited_records(cfg, ["XCDXRZLW", "J8NL3BAJ"], run_root=run_root)
    csl_rows = refs_from_records(loaded, ["XCDXRZLW", "J8NL3BAJ"])
    assert csl_rows[0]["type"] == "chapter"
    assert csl_rows[0]["author"][0]["family"] == "Craik"
    assert csl_rows[1]["type"] == "report"
    assert "GEOMAR" in csl_rows[1]["publisher"]


def test_comma_facet_extraction_nonpolicy_bookends_recency_and_autopick():
    from paperful.factory.genre import auto_pick_option
    from paperful.factory.options import (
        bind_option_passages,
        extract_prompt_facets,
        normalize_review_frontmatter,
    )

    # Pure comma + 'and' prompt without distilled queries still extracts 3 facets.
    prompt = "Literature review of perovskite solar cell architectures, degradation mechanisms and encapsulation strategies"
    facets = extract_prompt_facets(prompt)
    low_facets = [f.lower() for f in facets]
    assert any("architectures" in f for f in low_facets)
    assert any("degradation" in f for f in low_facets)
    assert any("encapsulation" in f for f in low_facets)

    # Non-policy review gets Synthesis, Research Gaps, and Future Directions bookend.
    secs = normalize_review_frontmatter(
        [
            {
                "heading": "Device Architectures",
                "job": "Compare perovskite cell architectures.",
            },
            {
                "heading": "Degradation Mechanisms",
                "job": "Analyse moisture and thermal degradation.",
            },
        ],
        approach="review",
        genre="review",
        eff_pool_len=45,
        prompt=prompt,
    )
    heads = [s["heading"] for s in secs]
    assert heads[0] == "Abstract"
    assert heads[1] == "Methods"
    assert "Introduction and Analytical Scope" in heads
    assert any("Encapsulation" in h for h in heads)
    assert heads[-1] == "Synthesis, Research Gaps, and Future Directions"

    # auto_pick_option prefers the survivor covering all facets over a narrow 1-facet survivor.
    narrow = {
        "option_id": 1,
        "title": "Perovskite Degradation",
        "approach": "review",
        "allowed_keys": ["AAAAAAA1", "AAAAAAA2"],
        "sections": [{"heading": "Degradation Mechanisms", "job": "Thermal decay."}],
    }
    full = {
        "option_id": 2,
        "title": "Perovskite Architectures, Degradation, and Encapsulation",
        "approach": "review",
        "allowed_keys": ["AAAAAAA1", "AAAAAAA2", "AAAAAAA3", "AAAAAAA4"],
        "sections": [
            {"heading": "Architectures", "job": "Cell stacks."},
            {"heading": "Degradation Mechanisms", "job": "Moisture decay."},
            {"heading": "Encapsulation Strategies", "job": "Barrier films."},
        ],
    }
    assert auto_pick_option([narrow, full], prompt)["option_id"] == 2

    # Recency tie-break prefers >=2016 items when topping up leftovers.
    keys = [f"KEY{i:05d}" for i in range(1, 21)]
    cards = {
        k: (
            f"- {k} (2011) Old: Ocean wave converter study"
            if idx < 6
            else f"- {k} (2024) Recent: Ocean wave converter study"
        )
        for idx, k in enumerate(keys)
    }
    bound = bind_option_passages(
        {
            "option_id": 1,
            "title": "Wave Energy",
            "approach": "review",
            "sections": [
                {
                    "heading": "Wave Converters",
                    "job": "Devices.",
                    "seed_keys": [keys[6]],
                },
                {
                    "heading": "Grid Integration",
                    "job": "Arrays.",
                    "seed_keys": [keys[7]],
                },
            ],
        },
        prompt="Literature review of ocean wave energy converters with a focus on 2016-2026",
        retrieve_fn=lambda _q, pool: [
            {"item_key": k, "pages": "p. 3", "text": "Ocean wave converter study."}
            for k in pool[:4]
        ],
        listed_keys=keys,
        retrieved_keys=set(keys),
        pool_len=40,
        key_cards=cards,
    )
    bound_keys = {k for s in bound["sections"] for k in (s.get("item_keys") or [])}
    recent_bound = sum(1 for k in bound_keys if int(k[-2:]) >= 7)
    assert recent_bound >= 8


def test_finish_grouped_cite_candidate_and_evidence_protected_critique(tmp_path: Path):
    from paperful.factory.finish import (
        drop_unsupported_critique_sentences,
        expand_first_use_acronyms,
        finish_draft,
    )
    from paperful.factory.schemas import BANNER, factory_dir
    from paperful.fsio import atomic_write_text

    # 1. Direct quotes and evidence-entailed claims survive critique_unsupported pruning.
    txt = (
        "## Section\n\n"
        '"Quoted claim about coastal pipes" [@AAAAAAA1, p. 4]. '
        "Coastal pipes discharge alkaline seawater under national permits [@BBBBBBB2, p. 5]. "
        "Unrelated unsupported speculation about lunar mining [@CCCCCCC3, p. 6].\n"
    )
    pruned, n_drop = drop_unsupported_critique_sentences(
        txt,
        [
            {
                "code": "claim_unsupported_in_text",
                "quote": "Quoted claim about coastal pipes",
            },
            {
                "code": "claim_unsupported_in_text",
                "quote": "Coastal pipes discharge alkaline seawater under national permits",
            },
            {
                "code": "claim_unsupported_in_text",
                "quote": "Unrelated unsupported speculation about lunar mining",
            },
        ],
        evidence_by_key={
            "BBBBBBB2": "Coastal pipes discharge alkaline seawater under national environmental permits.",
            "CCCCCCC3": "Deep ocean benthic boundary layer currents.",
        },
    )
    assert n_drop == 1
    assert '"Quoted claim about coastal pipes"' in pruned
    assert "alkaline seawater under national permits" in pruned
    assert "lunar mining" not in pruned

    # 2. Colliding acronyms are never auto-expanded, and quotes stay untouched.
    colliding = (
        "## Body\n\n"
        "Shared Socioeconomic Pathways (SSP) differ from Species Survival Plan (SSP) [@AAAAAAA1, p. 1]. "
        '"UNCLOS text inside quotes" stays verbatim while UNCLOS outside expands once [@AAAAAAA1, p. 2].\n'
    )
    exp = expand_first_use_acronyms(colliding)
    assert '"UNCLOS text inside quotes"' in exp
    assert "United Nations Convention on the Law of the Sea (UNCLOS) outside" in exp

    # 3. finish_draft accepts a hygiene step that emits grouped [@K1; @K2] markers without reverting.
    cfg = _enable(_cfg(tmp_path))
    fid = "fin-grp"
    paper = factory_dir(cfg, fid) / "paper"
    paper.mkdir(parents=True)
    draft_path = paper / "draft.md"
    atomic_write_text(
        draft_path,
        f"<!-- {BANNER} -->\n\n# Review\n\n## Body\n\nClaim [@AAAAAAA1, p. 1] [@BBBBBBB2, p. 2].\n\n## References\n\n- A [AAAAAAA1]\n- B [BBBBBBB2]\n",
    )

    def grouped_step(_c, working: Path, _ctx: dict) -> dict:
        cur = working.read_text(encoding="utf-8")
        return {
            "text": cur.replace(
                "[@AAAAAAA1, p. 1] [@BBBBBBB2, p. 2]",
                "[@AAAAAAA1, p. 1; @BBBBBBB2, p. 2]",
            )
        }

    res = finish_draft(
        cfg,
        factory_id=fid,
        option={
            "allowed_keys": ["AAAAAAA1", "BBBBBBB2"],
            "sections": [{"heading": "Body"}],
        },
        selection={"allowed_keys": ["AAAAAAA1", "BBBBBBB2"]},
        steps={"scrub": grouped_step},
        skip_until="scrub",
        stop_after="scrub",
    )
    assert not res.skipped
    final_txt = draft_path.read_text(encoding="utf-8")
    assert "[@AAAAAAA1, p. 1] [@BBBBBBB2, p. 2]" in final_txt


def test_bind_drops_off_prompt_membrane_key():
    on_topic = "GESAMP01"
    leak = "MEMB0001"
    pads = [f"PAD{i:05d}" for i in range(1, 16)]
    cards = {
        on_topic: (
            "- GESAMP01 GESAMP — The State of the Science for Marine "
            "Carbon Dioxide Removal (mCDR)"
        ),
        leak: (
            "- MEMB0001 Mollahosseini — Polymeric membranes in carbon capture, "
            "utilization, and storage"
        ),
        **{
            k: f"- {k} Author — Marine carbon dioxide removal field trial"
            for k in pads
        },
    }
    keys = [on_topic, leak, *pads]
    bound = bind_option_passages(
        {
            "option_id": 1,
            "title": "mCDR review",
            "approach": "review",
            "sections": [
                {
                    "heading": "Techniques",
                    "job": "mCDR methods.",
                    "seed_keys": [on_topic],
                },
                {
                    "heading": "Legal Framework",
                    "job": "BBNJ EIA.",
                    "seed_keys": [on_topic],
                },
            ],
        },
        prompt=(
            "Literature review of marine carbon dioxide removal (mCDR) "
            "techniques, regulation and legal framework"
        ),
        core_query="marine carbon dioxide removal",
        retrieve_fn=lambda _q, pool: [
            {
                "item_key": k,
                "pages": "p. 2",
                "text": "Marine carbon dioxide removal governance.",
            }
            for k in pool[:6]
        ],
        listed_keys=keys,
        retrieved_keys=set(keys),
        pool_len=40,
        key_cards=cards,
    )
    bound_keys = {k for s in bound["sections"] for k in (s.get("item_keys") or [])}
    assert on_topic in bound_keys
    assert leak not in bound_keys


def test_section_qa_retrieves_from_pool_keys_only(tmp_path: Path, monkeypatch):
    from paperful.factory import write as write_mod

    pools: list[list[str]] = []

    def fake_retrieve_section_passages(
        _cfg, _retrieve, _probe, keys, **_kwargs
    ):
        pools.append(list(keys))
        return [
            {
                "item_key": "SECTKEY1",
                "pages": "p. 2",
                "text": "London Protocol ocean fertilization research limits.",
            }
        ]

    monkeypatch.setattr(
        write_mod, "retrieve_section_passages", fake_retrieve_section_passages
    )
    cfg = _enable(_cfg(tmp_path))
    write_mod._section_qa(
        cfg,
        heading="Techniques",
        section={"job": "mCDR methods."},
        question="How is mCDR governed?",
        already=["Ocean alkalinity enhancement is early stage [@SECTKEY1, p. 2]."],
        retrieve=lambda *_a, **_k: [],
        complete=lambda _p: '{"questions": ["What does the London Protocol cover?"]}',
        keys=["SECTKEY1"],
        pool_keys={"SECTKEY1"},
        cover_ids=set(),
        section_allowed={"SECTKEY1": {"2", "p. 2"}},
        public=set(),
        unread_keys=set(),
        records=None,
        on_section=None,
        sec_i=1,
        total_sections=2,
    )
    assert pools
    assert set(pools[0]) == {"SECTKEY1"}
