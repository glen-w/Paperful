"""Unit tests for factory query distillation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from paperful.config import Config
from paperful.factory.collect import (
    CollectHooks,
    _default_grey,
    _merge_candidate_rows,
    _run_multi_snowball,
    collect,
)
from paperful.factory.queries import (
    QueryPack,
    distill_queries,
    is_simple_prompt,
    validate_queries,
)
from paperful.factory.schemas import QUERIES_SCHEMA


def _cfg(tmp_path: Path, **kwargs) -> Config:
    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.out_dir.mkdir(parents=True, exist_ok=True)
    cfg.state_dir.mkdir(parents=True, exist_ok=True)
    cfg.llm_enabled = True
    cfg.llm_model = "test-model"
    for key, value in kwargs.items():
        setattr(cfg, key, value)
    return cfg


BBNJ_BRIEF = (
    "Narrative review of the literature on the BBNJ Agreement, with "
    "emphasis on scholarly and policy discussions since the agreement was "
    "adopted. Organise the paper around the four package-deal elements: "
    "(1) marine genetic resources and benefit-sharing; (2) area-based "
    "management tools, including marine protected areas; (3) environmental "
    "impact assessments; (4) capacity-building and transfer of marine "
    "technology. Add dedicated sections on institutional arrangements and "
    "cross-cutting themes."
)


def test_is_simple_prompt():
    assert is_simple_prompt("BBNJ Agreement")
    assert is_simple_prompt("marine protected areas")
    assert not is_simple_prompt(BBNJ_BRIEF)
    assert not is_simple_prompt("short\nbut multiline")
    assert not is_simple_prompt("Organise the paper around MPAs")


BRIEFING = "concise briefing on proven technique/approaches for managing bipolar II"


def test_passthrough_briefing_keeps_topic_core(tmp_path: Path):
    pack = distill_queries(
        _cfg(tmp_path, factory_query_distill="off"), BRIEFING
    )
    assert pack.mode == "passthrough"
    assert "bipolar" in pack.core.casefold()
    assert "briefing" not in pack.core.casefold()


def test_auto_distill_runs_for_briefing_prompt(tmp_path: Path):
    calls: list[str] = []

    def fake(prompt: str) -> dict[str, Any]:
        calls.append(prompt)
        return {
            "core": "bipolar II",
            "queries": ["bipolar II management", "bipolar II psychotherapy"],
        }

    pack = distill_queries(_cfg(tmp_path), BRIEFING, complete_json=fake)
    assert calls
    assert pack.mode == "distilled"
    assert pack.core == "bipolar II"


def test_passthrough_short_prompt_no_completer(tmp_path: Path):
    calls: list[str] = []

    def boom(prompt: str) -> dict[str, Any]:
        calls.append(prompt)
        raise AssertionError("completer must not run")

    pack = distill_queries(
        _cfg(tmp_path), "BBNJ Agreement", complete_json=boom
    )
    assert pack.mode == "passthrough"
    assert pack.queries == ["BBNJ Agreement"]
    assert pack.core == "BBNJ Agreement"
    assert calls == []


def test_query_distill_off_skips_llm(tmp_path: Path):
    calls: list[str] = []

    def boom(prompt: str) -> dict[str, Any]:
        calls.append(prompt)
        return {"core": "x", "queries": ["x"]}

    pack = distill_queries(
        _cfg(tmp_path, factory_query_distill="off"),
        BBNJ_BRIEF,
        complete_json=boom,
    )
    assert pack.mode == "passthrough"
    assert len(pack.queries) == 1
    assert calls == []


def test_bbnj_distill_fixture(tmp_path: Path):
    def fake(_prompt: str) -> dict[str, Any]:
        return {
            "core": "BBNJ Agreement",
            "queries": [
                "BBNJ Agreement",
                '"BBNJ" AND "marine genetic resources"',
                '"BBNJ" AND "marine protected areas"',
                '"BBNJ" AND "environmental impact assessment"',
                '"BBNJ" AND "capacity-building"',
                "Organise the paper around BBNJ",
                "x" * 200,
            ],
        }

    pack = distill_queries(
        _cfg(tmp_path, factory_query_distill="on"),
        BBNJ_BRIEF,
        complete_json=fake,
    )
    assert pack.mode == "distilled"
    assert pack.core == "BBNJ Agreement"
    assert pack.queries[0] == "BBNJ Agreement"
    assert any("marine genetic resources" in q for q in pack.queries)
    assert any("marine protected areas" in q for q in pack.queries)
    assert all("Organise" not in q for q in pack.queries)
    assert all(len(q) <= 120 for q in pack.queries)
    assert "dropped_outline_query" in pack.notes
    assert "dropped_long_query" in pack.notes


def test_fallback_on_completer_error(tmp_path: Path):
    def boom(_prompt: str) -> dict[str, Any]:
        raise RuntimeError("model down")

    pack = distill_queries(
        _cfg(tmp_path, factory_query_distill="on"),
        BBNJ_BRIEF,
        complete_json=boom,
    )
    assert pack.mode == "fallback"
    assert pack.queries
    assert any("queries_fallback" in n for n in pack.notes)


def test_fallback_when_llm_disabled(tmp_path: Path):
    pack = distill_queries(
        _cfg(tmp_path, factory_query_distill="on", llm_enabled=False),
        BBNJ_BRIEF,
    )
    assert pack.mode == "fallback"
    assert "llm_disabled" in pack.notes


def test_validate_queries_dedupes_and_clamps():
    cleaned, notes = validate_queries(
        [
            "BBNJ",
            "bbnj",
            "BBNJ AND MPA",
            "narrative review of oceans",
            "ok",
            "also",
            "more",
            "again",
            "extra",
        ],
        core="BBNJ Agreement",
        max_q=4,
    )
    assert cleaned[0] == "BBNJ Agreement"
    assert len(cleaned) <= 4
    assert "dropped_outline_query" in notes


def test_merge_candidate_rows_dedupes_doi():
    a = [{"ids": {"doi": "10.1/a", "openalex": "W1"}, "status": "new"}]
    b = [
        {"ids": {"doi": "10.1/a", "openalex": "W1"}, "status": "new"},
        {"ids": {"doi": "10.1/b", "openalex": "W2"}, "status": "new"},
    ]
    merged = _merge_candidate_rows([a, b], window=50)
    assert len(merged) == 2
    assert {r["ids"]["doi"] for r in merged} == {"10.1/a", "10.1/b"}


def test_run_multi_snowball_merges_and_sets_cites_query(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    cfg = _cfg(tmp_path, factory_cap=10, factory_auto_apply=False, factory_hop_depth=1)
    seen: list[tuple[str, str]] = []

    class FakeResult:
        def __init__(self, run_dir: Path):
            self.run_dir = run_dir

    def fake_run_search(_c, query, request, console=None):
        seen.append((query, request.cites_query))
        idx = len(seen)
        run_dir = tmp_path / "snow" / f"q{idx}"
        run_dir.mkdir(parents=True, exist_ok=True)
        lines = [
            {
                "ids": {"doi": f"10.1/{idx}", "openalex": f"W{idx}"},
                "status": "new",
                "biblio": {"year": 2024},
            }
        ]
        if idx > 1:
            # Overlap with first crawl's DOI so merge must dedupe.
            lines.append(
                {
                    "ids": {"doi": "10.1/1", "openalex": "W1"},
                    "status": "new",
                }
            )
        (run_dir / "candidates.jsonl").write_text(
            "\n".join(json.dumps(r) for r in lines) + "\n",
            encoding="utf-8",
        )
        return FakeResult(run_dir)

    monkeypatch.setattr("paperful.snowball.command.run_search", fake_run_search)
    pack = QueryPack(
        prompt=BBNJ_BRIEF,
        mode="distilled",
        core="BBNJ Agreement",
        queries=[
            "BBNJ Agreement",
            '"BBNJ" AND "marine genetic resources"',
            '"BBNJ" AND "marine protected areas"',
        ],
    )
    out = _run_multi_snowball(cfg, pack, "Demo")
    assert len(seen) == 3
    assert all(cites == "BBNJ Agreement" for _, cites in seen)
    dois = {r["ids"]["doi"] for r in out["rows"]}
    assert dois == {"10.1/1", "10.1/2", "10.1/3"}
    assert len(out["rows"]) == 3


def test_collect_writes_queries_json(tmp_path: Path):
    cfg = _cfg(tmp_path, factory_enabled=True, snowball_enabled=True, rag_enabled=True)
    cfg.factory_cap = 5

    def fake_distill(c: Config, prompt: str) -> QueryPack:
        return QueryPack(
            prompt=prompt,
            mode="distilled",
            core="BBNJ Agreement",
            queries=["BBNJ Agreement", '"BBNJ" AND "MPA"'],
        )

    result = collect(
        cfg,
        prompt=BBNJ_BRIEF,
        collection="Demo",
        factory_id="run-q",
        hooks=CollectHooks(
            distill=fake_distill,
            snowball=lambda *_a, **_k: {
                "rows": [
                    {
                        "status": "new",
                        "created_key": "AAAAAAAA",
                        "ids": {"doi": "10.1/a"},
                        "year": 2023,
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
        ),
    )
    path = tmp_path / "state" / "factory" / "run-q" / "queries.json"
    assert path.is_file()
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["schema"] == QUERIES_SCHEMA
    assert payload["mode"] == "distilled"
    assert payload["core"] == "BBNJ Agreement"
    assert len(payload["queries"]) == 2
    assert any(n.startswith("queries:distilled:") for n in result.notes)


def test_config_query_distill_keys(tmp_path: Path):
    from paperful.config import load_config

    path = tmp_path / "config.toml"
    path.write_text(
        'email = "t@example.org"\n'
        "[factory]\n"
        "query_distill = \"on\"\n"
        "query_max = 4\n",
        encoding="utf-8",
    )
    cfg = load_config(path)
    assert cfg.factory_query_distill == "on"
    assert cfg.factory_query_max == 4


def test_config_query_distill_rejects_bad_value(tmp_path: Path):
    from paperful.config import load_config

    path = tmp_path / "config.toml"
    path.write_text(
        'email = "t@example.org"\n[factory]\nquery_distill = "maybe"\n',
        encoding="utf-8",
    )
    with pytest.raises(Exception, match="query_distill"):
        load_config(path)


def test_default_grey_uses_distilled_query_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    cfg = _cfg(tmp_path, factory_grey="on", searxng_base_url="http://127.0.0.1:8888")
    seen: list[list[str]] = []

    def fake_grey_search(_cfg, queries, **_kwargs):
        seen.append(list(queries))
        return {"candidates": []}

    monkeypatch.setattr("paperful.search.run.run_search", fake_grey_search)
    out = _default_grey(
        cfg,
        ["BBNJ Agreement", '"BBNJ" AND "MPA"'],
        "Demo",
        remaining=0,
    )
    assert out["status"] == "ran"
    assert seen == [["BBNJ Agreement"], ['"BBNJ" AND "MPA"']]


def test_default_grey_skips_suspended_engine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    cfg = _cfg(tmp_path, factory_grey="on", searxng_base_url="http://127.0.0.1:8888")

    def fake_grey_search(_cfg, queries, **_kwargs):
        return {
            "candidates": [],
            "summary": {"engine_suspended": True, "reason": "engine_suspended"},
            "partial": True,
        }

    monkeypatch.setattr("paperful.search.run.run_search", fake_grey_search)
    out = _default_grey(cfg, ["BBNJ"], "Demo", remaining=0)
    assert out["status"] == "skipped"
    assert out["reason"] == "engine_suspended"


def test_default_grey_review_inbox(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    cfg = _cfg(tmp_path, factory_grey="on", searxng_base_url="http://127.0.0.1:8888")

    def fake_grey_search(_cfg, queries, **_kwargs):
        return {
            "candidates": [
                {
                    "url": "https://www.rifs-potsdam.de/en/blog/x",
                    "title": "RIFS",
                    "status": "review",
                    "item_type": "blogPost",
                }
            ],
            "summary": {"engine_suspended": False, "kept": 1, "new": 0, "review": 1},
        }

    monkeypatch.setattr("paperful.search.run.run_search", fake_grey_search)
    out = _default_grey(
        cfg, ["BBNJ"], "Demo", remaining=5, factory_id="20261129T000000Z-abcd"
    )
    assert out["status"] == "ran"
    assert out["review"] == ["https://www.rifs-potsdam.de/en/blog/x"]
    assert out["watch"] == "factory-20261129T000000Z-abcd"
    assert out["keys"] == []


def test_default_grey_skips_empty_terms(tmp_path: Path):
    cfg = _cfg(tmp_path, factory_grey="on", searxng_base_url="http://127.0.0.1:8888")
    out = _default_grey(cfg, ["", "  "], "Demo")
    assert out["status"] == "skipped"
    assert out["reason"] == "grey_search_skipped"


def test_shared_cap_decrements_auto_apply_max(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    cfg = _cfg(
        tmp_path,
        factory_cap=2,
        factory_auto_apply=True,
        factory_hop_depth=0,
        factory_max_candidates=50,
    )
    apply_caps: list[int] = []

    class FakeResult:
        def __init__(self, run_dir: Path):
            self.run_dir = run_dir

    def fake_run_search(_c, query, request, console=None):
        apply_caps.append(int(request.auto_apply_max or 0))
        idx = len(apply_caps)
        run_dir = tmp_path / "snow" / f"cap{idx}"
        run_dir.mkdir(parents=True, exist_ok=True)
        # Each crawl "creates" one parent under the shared cap.
        row = {
            "ids": {"doi": f"10.1/{idx}", "openalex": f"W{idx}"},
            "status": "new",
            "created_key": f"{'A' * 7}{idx}",
            "biblio": {"year": 2024},
        }
        (run_dir / "candidates.jsonl").write_text(
            json.dumps(row) + "\n", encoding="utf-8"
        )
        return FakeResult(run_dir)

    monkeypatch.setattr("paperful.snowball.command.run_search", fake_run_search)
    pack = QueryPack(
        prompt="long brief " * 20,
        mode="distilled",
        core="BBNJ",
        queries=["BBNJ", "BBNJ MGR", "BBNJ MPA"],
    )
    out = _run_multi_snowball(cfg, pack, "Demo")
    assert apply_caps[0] == 2
    assert apply_caps[1] == 1
    assert apply_caps[2] == 0
    assert len(out["rows"]) == 3


def test_run_multi_snowball_keeps_candidates_after_auto_apply_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from paperful.snowball.command import SnowballError

    cfg = _cfg(tmp_path, factory_cap=50, factory_auto_apply=True, factory_hop_depth=0)
    run_dir = cfg.state_dir / "snowball" / "20261129T120000Z"
    run_dir.mkdir(parents=True)
    row = {
        "ids": {"doi": "10.1/1", "openalex": "W1"},
        "status": "exists",
        "exists_match": {"item_key": "AAAAAAAA"},
        "biblio": {"year": 2020},
    }
    (run_dir / "candidates.jsonl").write_text(
        json.dumps(row) + "\n", encoding="utf-8"
    )

    def boom(*_a, **_k):
        raise SnowballError("gate auto would create 60 items; auto_apply_max is 50")

    monkeypatch.setattr("paperful.snowball.command.run_search", boom)
    pack = QueryPack(prompt="q", mode="passthrough", core="bipolar", queries=["bipolar"])
    out = _run_multi_snowball(cfg, pack, "Demo")
    assert len(out["rows"]) == 1
    assert out["rows"][0]["exists_match"]["item_key"] == "AAAAAAAA"


def test_collect_passes_distilled_queries_into_default_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Default snowball closes over QueryPack; grey default sees distilled terms."""
    cfg = _cfg(
        tmp_path,
        factory_enabled=True,
        snowball_enabled=True,
        rag_enabled=True,
        factory_cap=5,
        factory_auto_apply=False,
        factory_grey="on",
        searxng_base_url="http://127.0.0.1:8888",
    )
    snow_queries: list[str] = []
    grey_queries: list[list[str]] = []

    class FakeResult:
        def __init__(self, run_dir: Path):
            self.run_dir = run_dir

    class StubBackend:
        def ensure_collection_path(self, _path: str) -> str:
            return "COLKEY"

    def fake_run_search(_c, query, request, console=None):
        snow_queries.append(query)
        run_dir = tmp_path / "snow" / f"s{len(snow_queries)}"
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "candidates.jsonl").write_text("", encoding="utf-8")
        return FakeResult(run_dir)

    def fake_grey_search(_cfg, queries, **_kwargs):
        grey_queries.append(list(queries))
        return {"candidates": []}

    monkeypatch.setattr("paperful.snowball.command.run_search", fake_run_search)
    monkeypatch.setattr("paperful.search.run.run_search", fake_grey_search)

    def fake_distill(_c: Config, prompt: str) -> QueryPack:
        return QueryPack(
            prompt=prompt,
            mode="distilled",
            core="BBNJ Agreement",
            queries=["BBNJ Agreement", '"BBNJ" AND "MPA"'],
        )

    collect(
        cfg,
        prompt=BBNJ_BRIEF,
        collection="Demo",
        factory_id="run-grey",
        backend=StubBackend(),
        hooks=CollectHooks(
            distill=fake_distill,
            # leave snowball/grey None so defaults run
            run_pdfs=lambda *_a, **_k: {"ok": True},
            gaps=lambda *_a, **_k: [],
            rag_ingest=lambda *_a, **_k: None,
            copy_held=lambda *_a, **_k: True,
        ),
    )
    assert snow_queries == ["BBNJ Agreement", '"BBNJ" AND "MPA"']
    assert grey_queries == [["BBNJ Agreement"], ['"BBNJ" AND "MPA"']]
    assert (tmp_path / "state" / "factory" / "run-grey" / "queries.json").is_file()
