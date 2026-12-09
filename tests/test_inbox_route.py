"""Smart inbox collection routing."""

from __future__ import annotations

import json
from pathlib import Path

from paperful.inbox_match import MatchResult, write_proposal
from paperful.inbox_route import (
    SCORE_LAST_SCOPE,
    SCORE_SNOWBALL_DOI,
    route_collection,
)
from paperful.zot import Collection
from tests.conftest import make_item


def _cols(*paths: str) -> dict[str, Collection]:
    out: dict[str, Collection] = {}
    for i, path in enumerate(paths):
        key = f"K{i}"
        out[key] = Collection(key=key, name=path.split("/")[-1], parent=None, path=path)
    return out


class _Backend:
    def __init__(self, paths: tuple[str, ...] = ("ocean/bbnj", "climate/unfccc")):
        self._cols = _cols(*paths)

    def collections(self):
        return self._cols


def _write_snowball(cfg, *, run_id: str, collection: str, doi: str = "") -> Path:
    dest = cfg.state_dir / "snowball" / run_id
    dest.mkdir(parents=True)
    (dest / "summary.json").write_text(
        json.dumps({"target_collection": collection}) + "\n", encoding="utf-8"
    )
    if doi:
        row = {
            "ids": {"doi": doi},
            "biblio": {"title": "A queued BBNJ paper about marine biodiversity"},
        }
        (dest / "candidates.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    return dest


def test_snowball_doi_hit_routes(cfg):
    _write_snowball(cfg, run_id="r1", collection="ocean/bbnj", doi="10.1000/hit")
    matched = MatchResult(item=None, how="doi", doi="10.1000/hit", title="Hit")
    result = route_collection(cfg, _Backend(), matched)
    assert result.collection == "ocean/bbnj"
    assert result.how == "snowball"
    assert result.confidence == SCORE_SNOWBALL_DOI


def test_watch_inbox_doi_routes(cfg):
    cfg.snowball_target_collection = "ocean/bbnj"
    watch = cfg.state_dir / "snowball" / "watches" / "bbnj"
    watch.mkdir(parents=True)
    (watch / "watch.json").write_text(
        json.dumps({"schema": "paperful.snowball.watch.v1", "profile": ""}) + "\n",
        encoding="utf-8",
    )
    (watch / "inbox.jsonl").write_text(
        json.dumps({"ids": {"doi": "10.1000/watch"}}) + "\n", encoding="utf-8"
    )
    matched = MatchResult(item=None, how="doi", doi="10.1000/watch")
    result = route_collection(cfg, _Backend(), matched)
    assert result.collection == "ocean/bbnj"
    assert result.how == "watch"


def test_last_scope_ignored_on_drop(cfg):
    cfg.state_dir.mkdir(parents=True, exist_ok=True)
    (cfg.state_dir / "last-run.json").write_text(
        json.dumps({"scope": "ocean/bbnj, years 2021–2026"}) + "\n",
        encoding="utf-8",
    )
    matched = MatchResult(item=None, how="none", title="Unrelated title here")
    result = route_collection(cfg, _Backend(), matched, session="drop")
    assert result.collection == ""
    assert result.how == "none"


def test_last_scope_used_on_handoff(cfg):
    cfg.state_dir.mkdir(parents=True, exist_ok=True)
    (cfg.state_dir / "last-run.json").write_text(
        json.dumps({"scope": "ocean/bbnj, years 2021–2026"}) + "\n",
        encoding="utf-8",
    )
    matched = MatchResult(item=None, how="none", title="Unrelated title here")
    result = route_collection(cfg, _Backend(), matched, session="handoff")
    assert result.collection == "ocean/bbnj"
    assert result.how == "last_scope"
    assert result.confidence == SCORE_LAST_SCOPE


def test_snowball_recency_ignored_on_drop(cfg):
    _write_snowball(cfg, run_id="r1", collection="ocean/bbnj")
    matched = MatchResult(item=None, how="none", title="Unrelated title here")
    result = route_collection(cfg, _Backend(), matched, session="drop")
    assert result.collection == ""
    assert all(row[2] != "snowball" for row in result.candidates)


def test_filename_title_overlap(cfg):
    matched = MatchResult(item=None, how="none", title="BBNJ implementing agreement")
    result = route_collection(
        cfg,
        _Backend(("bbnj", "unfccc")),
        matched,
        filename="bbnj-agreement.pdf",
    )
    assert result.collection == "bbnj"
    assert result.how == "title"


def test_junk_stem_ignored(cfg):
    matched = MatchResult(item=None, how="none", title="")
    result = route_collection(cfg, _Backend(), matched, filename="download.pdf")
    assert result.collection == ""
    assert result.how == "none"


def test_tie_is_fail_closed(cfg):
    _write_snowball(cfg, run_id="a", collection="ocean/bbnj", doi="10.1000/same")
    _write_snowball(cfg, run_id="b", collection="climate/unfccc", doi="10.1000/same")
    matched = MatchResult(item=None, how="doi", doi="10.1000/same")
    result = route_collection(cfg, _Backend(), matched)
    assert result.collection == ""
    assert result.reason == "conflict"


def test_doi_library_unique_path(cfg):
    item = make_item(
        key="LIB1",
        doi="10.1000/lib",
        collection_paths=["ocean/bbnj"],
        has_pdf=True,
    )
    matched = MatchResult(item=None, how="doi", doi="10.1000/lib")
    result = route_collection(cfg, _Backend(), matched, items=[item])
    assert result.collection == "ocean/bbnj"
    assert result.how == "doi_library"


def test_llm_when_thin_fills_collection(cfg, monkeypatch):
    from tests.test_llm_verbs import StubLLM

    cfg.llm_enabled = True
    cfg.inbox_llm_route = "when_thin"
    stub = StubLLM(
        data={
            "match": True,
            "confidence": 0.88,
            "collection": "ocean/bbnj",
            "reason": "topic fit",
        }
    )
    monkeypatch.setattr("paperful.llm.get_client", lambda _cfg: stub)
    matched = MatchResult(
        item=None,
        how="none",
        title="An untitled excerpt",
        text="general methods and results " * 8,
    )
    result = route_collection(cfg, _Backend(), matched, text=matched.text)
    assert result.how == "llm"
    assert result.collection == "ocean/bbnj"
    assert stub.calls


def test_llm_unknown_path_discarded(cfg, monkeypatch):
    from tests.test_llm_verbs import StubLLM

    cfg.llm_enabled = True
    cfg.inbox_llm_route = "always"
    stub = StubLLM(
        data={
            "match": True,
            "confidence": 0.99,
            "collection": "invented/new",
            "reason": "hallucination",
        }
    )
    monkeypatch.setattr("paperful.llm.get_client", lambda _cfg: stub)
    matched = MatchResult(item=None, how="none", title="A paper", text="excerpt")
    result = route_collection(cfg, _Backend(), matched, text="excerpt")
    assert result.collection == ""
    assert result.reason == "llm path not in library"


def test_route_off_default(cfg):
    assert cfg.inbox_route == "off"
    assert cfg.inbox_llm_route == "off"


def _climate_items():
    return [
        make_item(
            key="C1",
            doi="10.1000/c1",
            title="Paris Agreement nationally determined contributions",
            abstract="nationally determined contributions paris agreement mitigation climate ndcs",
            collection_paths=["climate/unfccc"],
            has_pdf=True,
        ),
        make_item(
            key="O1",
            doi="10.1000/o1",
            title="BBNJ marine biodiversity beyond national jurisdiction",
            abstract="ocean biodiversity beyond national jurisdiction high seas marine",
            collection_paths=["ocean/bbnj"],
            has_pdf=True,
        ),
    ]


def test_content_catalog_unique_winner(cfg):
    cfg.inbox_content_route = "always"
    matched = MatchResult(
        item=None,
        how="none",
        title="Nationally determined contributions under the Paris Agreement",
        text="nationally determined contributions paris agreement mitigation ndcs",
    )
    result = route_collection(
        cfg, _Backend(), matched, text=matched.text, items=_climate_items()
    )
    assert result.collection == "climate/unfccc"
    assert result.collections == ["climate/unfccc"]
    assert result.how == "fingerprint"
    assert 0.58 <= result.confidence <= 0.86


def test_content_tie_fail_closed(cfg):
    cfg.inbox_content_route = "always"
    blob = "nationally determined contributions paris agreement mitigation ndcs"
    items = [
        make_item(
            key="A",
            doi="10.1000/a",
            title=blob,
            abstract=blob,
            collection_paths=["ocean/bbnj"],
            has_pdf=True,
        ),
        make_item(
            key="B",
            doi="10.1000/b",
            title=blob,
            abstract=blob,
            collection_paths=["climate/unfccc"],
            has_pdf=True,
        ),
    ]
    matched = MatchResult(item=None, how="none", title=blob, text=blob)
    result = route_collection(cfg, _Backend(), matched, text=blob, items=items)
    assert result.collection == ""
    assert result.reason in {"conflict", "thin"}


def test_fingerprint_distinctive_phrase_wins_shared_bbnj(cfg):
    cfg.inbox_content_route = "always"
    items = [
        make_item(
            key="CH",
            doi="10.1000/ch",
            title="Clearing house mechanism under the BBNJ Agreement",
            abstract="clearing house mechanism information sharing BBNJ",
            collection_paths=["ocean/BBNJ/clearing house"],
            has_pdf=True,
        ),
        make_item(
            key="FI",
            doi="10.1000/fi",
            title="Financial mechanism of the BBNJ Agreement",
            abstract="financial mechanism GEF special fund BBNJ",
            collection_paths=["ocean/BBNJ/finance"],
            has_pdf=True,
        ),
    ]
    paths = ("ocean/BBNJ/clearing house", "ocean/BBNJ/finance")
    matched = MatchResult(
        item=None,
        how="none",
        title="Operationalizing the clearing house mechanism",
        text="clearing house mechanism information sharing parties BBNJ",
    )
    result = route_collection(
        cfg, _Backend(paths), matched, text=matched.text, items=items
    )
    assert result.collection == "ocean/BBNJ/clearing house"
    assert result.how == "fingerprint"


def test_two_lanes_agree_files_path(cfg):
    cfg.inbox_content_route = "always"
    cfg.rag_enabled = True
    items = _climate_items()
    hits = [
        type("H", (), {"item_key": "C1"})(),
        type("H", (), {"item_key": "C1"})(),
        type("H", (), {"item_key": "C1"})(),
    ]
    matched = MatchResult(
        item=None,
        how="none",
        title="Nationally determined contributions under the Paris Agreement",
        text="nationally determined contributions paris agreement mitigation ndcs",
    )
    result = route_collection(
        cfg,
        _Backend(),
        matched,
        text=matched.text,
        items=items,
        rag_search=lambda _q: hits,
    )
    assert result.collection == "climate/unfccc"
    assert result.how in {"lanes", "fingerprint", "rag"}


def test_max_collections_two_lane_agree(cfg):
    cfg.inbox_content_route = "always"
    cfg.inbox_max_collections = 3
    cfg.inbox_route_min_confidence = 0.60
    cfg.rag_enabled = True
    blob = "nationally determined contributions paris agreement mitigation ndcs"
    items = [
        make_item(
            key="A",
            doi="10.1000/a",
            title=blob,
            abstract=blob,
            collection_paths=["ocean/bbnj"],
            has_pdf=True,
        ),
        make_item(
            key="B",
            doi="10.1000/b",
            title=blob,
            abstract=blob,
            collection_paths=["climate/unfccc"],
            has_pdf=True,
        ),
    ]
    hits = [
        type("H", (), {"item_key": "A"})(),
        type("H", (), {"item_key": "A"})(),
        type("H", (), {"item_key": "B"})(),
        type("H", (), {"item_key": "B"})(),
        type("H", (), {"item_key": "A"})(),
        type("H", (), {"item_key": "B"})(),
    ]
    matched = MatchResult(item=None, how="none", title=blob, text=blob)
    result = route_collection(
        cfg,
        _Backend(),
        matched,
        text=blob,
        items=items,
        rag_search=lambda _q: hits,
    )
    assert set(result.collections) == {"ocean/bbnj", "climate/unfccc"}


def test_name_only_collection_does_not_steal_content(cfg):
    cfg.inbox_content_route = "always"
    items = [
        make_item(
            key="C1",
            doi="10.1000/c1",
            title="Paris Agreement nationally determined contributions",
            abstract="nationally determined contributions paris agreement mitigation ndcs",
            collection_paths=["climate"],
            has_pdf=True,
        )
    ]
    matched = MatchResult(
        item=None,
        how="none",
        title="Nationally determined contributions under the Paris Agreement",
        text="nationally determined contributions paris agreement mitigation ndcs",
    )
    result = route_collection(
        cfg,
        _Backend(("climate", "unfccc")),
        matched,
        text=matched.text,
        items=items,
    )
    assert result.collection == "climate"
    assert result.how == "fingerprint"


def test_drop_fingerprint_not_last_scope(cfg):
    cfg.inbox_content_route = "when_thin"
    cfg.state_dir.mkdir(parents=True, exist_ok=True)
    (cfg.state_dir / "last-run.json").write_text(
        '{"scope": "ocean/bbnj"}\n', encoding="utf-8"
    )
    matched = MatchResult(
        item=None,
        how="none",
        title="Nationally determined contributions under the Paris Agreement",
        text="nationally determined contributions paris agreement mitigation ndcs",
    )
    result = route_collection(
        cfg, _Backend(), matched, text=matched.text, items=_climate_items()
    )
    assert result.collection == "climate/unfccc"
    assert result.how == "fingerprint"


def test_rag_neighbor_unique_path(cfg):
    cfg.inbox_content_route = "always"
    cfg.rag_enabled = True
    items = _climate_items()
    hits = [
        type("H", (), {"item_key": "C1"})(),
        type("H", (), {"item_key": "C1"})(),
        type("H", (), {"item_key": "C1"})(),
        type("H", (), {"item_key": "O1"})(),
    ]
    matched = MatchResult(item=None, how="none", title="NDC paper", text="ndc excerpt")
    result = route_collection(
        cfg,
        _Backend(),
        matched,
        text="ndc excerpt",
        items=items,
        rag_search=lambda _q: hits,
    )
    assert result.collection == "climate/unfccc"
    assert result.how == "rag"


def test_rag_missing_index_skipped(cfg):
    cfg.inbox_content_route = "always"
    cfg.rag_enabled = True

    def boom(_q):
        from paperful.rag.index import IndexMissing

        raise IndexMissing("no index")

    matched = MatchResult(item=None, how="none", title="Untitled excerpt here")
    result = route_collection(
        cfg, _Backend(), matched, text="methods results", items=_climate_items(), rag_search=boom
    )
    assert result.how != "rag"


def test_skip_collections_drops_current_path(cfg):
    cfg.inbox_content_route = "always"
    matched = MatchResult(
        item=None,
        how="none",
        title="Nationally determined contributions under the Paris Agreement",
        text="nationally determined contributions paris agreement mitigation ndcs",
    )
    result = route_collection(
        cfg,
        _Backend(),
        matched,
        text=matched.text,
        items=_climate_items(),
        skip_collections=["climate/unfccc"],
    )
    assert result.collection != "climate/unfccc"


def test_proposal_may_include_route_keys(cfg, tmp_path):
    cfg.inbox_dir = str(tmp_path / "drop")
    path = write_proposal(
        cfg,
        {
            "action": "create_parent",
            "pdf": str(tmp_path / "x.pdf"),
            "doi": "10.1000/x",
            "title": "X",
            "year": 2020,
            "how": "doi",
            "collection": "ocean/bbnj",
            "route_how": "snowball",
            "route_confidence": 0.95,
            "route_reason": "snowball 0.95",
            "route_candidates": [
                {"collection": "ocean/bbnj", "score": 0.95, "signal": "snowball"}
            ],
        },
    )
    body = json.loads(path.read_text(encoding="utf-8"))
    assert body["route_how"] == "snowball"
    assert body["schema"] == "paperful.inbox.proposal.v1"


def test_fingerprint_cache_written(cfg):
    from paperful.inbox_route import FINGERPRINT_SCHEMA, _fingerprint_cache_path

    cfg.inbox_content_route = "always"
    matched = MatchResult(
        item=None,
        how="none",
        title="Nationally determined contributions under the Paris Agreement",
        text="nationally determined contributions paris agreement mitigation ndcs",
    )
    route_collection(
        cfg, _Backend(), matched, text=matched.text, items=_climate_items()
    )
    dest = _fingerprint_cache_path(cfg)
    assert dest.is_file()
    body = json.loads(dest.read_text(encoding="utf-8"))
    assert body["schema"] == FINGERPRINT_SCHEMA
    assert "climate/unfccc" in body["collections"]
