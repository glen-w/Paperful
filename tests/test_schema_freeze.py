"""Golden fixtures and frozenset contracts for 1.0 trust schemas."""

from __future__ import annotations

import json
from pathlib import Path

from paperful.inbox_match import (
    INBOX_PROPOSAL_KEYS,
    SCHEMA as INBOX_SCHEMA,
    write_proposal,
)
from paperful.notehtml import NOTE_BLOCK_KEYS, SCHEMA as NOTE_SCHEMA, block, wrap, parse
from paperful.coverage import (
    COVERAGE_PACK_KEYS,
    SCHEMA as COVERAGE_SCHEMA,
    CoverageRow,
    write_pack as write_coverage_pack,
)
from paperful.precedent import (
    PRECEDENT_PACK_KEYS,
    SCHEMA as PRECEDENT_SCHEMA,
    PrecedentRow,
    write_pack as write_precedent_pack,
)
from paperful.evidence import (
    EVIDENCE_PACK_KEYS,
    SCHEMA as EVIDENCE_SCHEMA,
    EvidenceBatch,
    EvidenceRow,
    pack_payload as evidence_pack_payload,
    write_pack as write_evidence_pack,
)
from paperful.stuff import (
    STUFF_PACK_KEYS,
    SCHEMA as STUFF_SCHEMA,
    StuffHit,
    StuffRow,
    pack_payload,
    write_pack as write_stuff_pack,
)
from paperful.refs_gap import (
    REFS_GAP_PACK_KEYS,
    SCHEMA as REFS_SCHEMA,
    CiteRef,
    write_pack,
)
from paperful.runreport import (
    RUN_REPORT_ITEM_KEYS,
    RUN_REPORT_KEYS,
    RUN_REPORT_PATH_KEYS,
    RUN_REPORT_SUMMARY_KEYS,
    build_report,
)
from paperful.sections.command import SCHEMA as SECTIONS_SCHEMA, SECTION_KEYS
from paperful.sections.grobid import TEI_META_KEYS, TEI_SCHEMA
from paperful.store import ITEM_RECORD_KEYS, empty_item_record
from paperful.network.store import GRAPH_KEYS, META_KEYS, SCHEMA as NETWORK_SCHEMA
from paperful.search.store import (
    HIT_KEYS as SEARCH_HIT_KEYS,
    META_KEYS as SEARCH_META_KEYS,
    SCHEMA as SEARCH_SCHEMA,
    SUMMARY_KEYS as SEARCH_SUMMARY_KEYS,
)
from paperful.sr.protocol import (
    PROTOCOL_KEYS,
    SCHEMA as SR_PROTOCOL_SCHEMA,
    save_protocol,
)
from paperful.sr.screen import (
    SCREEN_KEYS,
    SCHEMA as SR_SCREEN_SCHEMA,
    append_screen_decision,
    load_screen_ledger,
)
from paperful.factory.schemas import (
    CORPUS_KEYS,
    CORPUS_SCHEMA,
    CURSOR_KEYS,
    CURSOR_SCHEMA,
    OPTION_KEYS,
    OPTION_SCHEMA,
    SELECTION_KEYS,
    SELECTION_SCHEMA,
)
from tests.conftest import make_item

FIX = Path(__file__).parent / "fixtures"


def test_run_report_keys_match_golden_and_minimal():
    keys = json.loads((FIX / "run_report_v1" / "keys.json").read_text(encoding="utf-8"))
    assert keys["top"] == sorted(RUN_REPORT_KEYS)
    assert keys["summary"] == sorted(RUN_REPORT_SUMMARY_KEYS)
    assert keys["paths"] == sorted(RUN_REPORT_PATH_KEYS)
    assert keys["item"] == sorted(RUN_REPORT_ITEM_KEYS)
    minimal = json.loads(
        (FIX / "run_report_v1" / "minimal.json").read_text(encoding="utf-8")
    )
    assert minimal["schema"] == "paperful.run_report.v1"
    assert RUN_REPORT_KEYS <= minimal.keys()
    assert RUN_REPORT_SUMMARY_KEYS <= minimal["summary"].keys()


def test_build_report_emits_frozen_summary_keys(cfg):
    class Stats:
        started_at = 0
        finished_at = 0
        items = []

    report = build_report(Stats(), cfg, command="run", scope="library", write_api=True)
    assert RUN_REPORT_KEYS <= report.keys()
    assert RUN_REPORT_SUMMARY_KEYS <= report["summary"].keys()
    for key in (
        "retryable",
        "browser_misses",
        "not_downloaded",
        "paywall_prices",
        "agent_after_playwright",
    ):
        assert key in report["summary"]


def test_refs_gap_pack_keys_match_golden(tmp_path: Path):
    keys = json.loads(
        (FIX / "refs_gap_pack_v1" / "keys.json").read_text(encoding="utf-8")
    )
    assert keys == sorted(REFS_GAP_PACK_KEYS)
    golden = json.loads(
        (FIX / "refs_gap_pack_v1" / "pack.json").read_text(encoding="utf-8")
    )
    assert golden["schema"] == REFS_SCHEMA
    assert REFS_GAP_PACK_KEYS <= golden.keys()
    folder = write_pack(
        tmp_path,
        "library",
        [
            CiteRef(
                doi="10.1000/a",
                title="A",
                year=2019,
                citing_keys=["SEED"],
                suggested_action="ingest-dois",
            )
        ],
        [],
    )
    pack = json.loads((folder / "pack.json").read_text(encoding="utf-8"))
    assert REFS_GAP_PACK_KEYS <= pack.keys()


def test_precedent_pack_keys_match_golden(tmp_path: Path):
    keys = json.loads(
        (FIX / "precedent_pack_v1" / "keys.json").read_text(encoding="utf-8")
    )
    assert keys == sorted(PRECEDENT_PACK_KEYS)
    golden = json.loads(
        (FIX / "precedent_pack_v1" / "pack.json").read_text(encoding="utf-8")
    )
    assert golden["schema"] == PRECEDENT_SCHEMA
    assert PRECEDENT_PACK_KEYS <= golden.keys()
    folder = write_precedent_pack(
        tmp_path,
        "library",
        "area-based management tools in ABNJ",
        [
            PrecedentRow(
                evidence="public-metadata-only",
                doi="10.1000/a",
                title="A",
                year=2019,
                suggested_action="ingest-dois",
            )
        ],
        [],
        {"held": 0, "public_metadata_only": 1, "openalex_fetched": 1, "deduped": 0},
    )
    pack = json.loads((folder / "pack.json").read_text(encoding="utf-8"))
    assert PRECEDENT_PACK_KEYS <= pack.keys()


def test_stuff_pack_keys_match_golden(cfg):
    keys = json.loads((FIX / "stuff_pack_v1" / "keys.json").read_text(encoding="utf-8"))
    assert keys == sorted(STUFF_PACK_KEYS)
    golden = json.loads(
        (FIX / "stuff_pack_v1" / "pack.json").read_text(encoding="utf-8")
    )
    assert golden["schema"] == STUFF_SCHEMA
    assert STUFF_PACK_KEYS <= golden.keys()
    payload = pack_payload(
        cid="file-draft",
        scope="index",
        lane="manuscript",
        k=3,
        inp={"kind": "file", "path": "draft.md", "title": "draft.md"},
        rows=[
            StuffRow(
                quote="Area-based management tools in ABNJ need a legal warrant.",
                loc="para 1",
                hits=[
                    StuffHit(
                        item_key="ITEM0001",
                        title="Held paper",
                        pages="p. 3",
                        score=0.91,
                        passage="Area-based management in ABNJ",
                        doi="10.1000/held",
                        year=2019,
                    )
                ],
            )
        ],
        skips=[],
        created_at="2026-01-01T00:00:00+00:00",
    )
    folder = write_stuff_pack(cfg, payload, stamp="20260101T000000Z")
    pack = json.loads((folder / "pack.json").read_text(encoding="utf-8"))
    assert STUFF_PACK_KEYS <= pack.keys()


def test_evidence_pack_keys_match_golden(cfg):
    keys = json.loads(
        (FIX / "evidence_pack_v1" / "keys.json").read_text(encoding="utf-8")
    )
    assert keys == sorted(EVIDENCE_PACK_KEYS)
    payload = evidence_pack_payload(
        evidence_id="bbnj",
        scope="BBNJ",
        batch=EvidenceBatch(
            rows=[
                EvidenceRow(
                    key="ABCD1234",
                    title="Marine governance",
                    year=2019,
                    stem="marine -- ABCD1234",
                    design="journalArticle",
                    n="n = 42",
                    method="We surveyed twelve sites.",
                    finding="Most sites showed improvement.",
                    loc="p. 1",
                )
            ]
        ),
        created_at="2026-01-01T00:00:00+00:00",
    )
    assert payload["schema"] == EVIDENCE_SCHEMA
    assert EVIDENCE_PACK_KEYS <= payload.keys()
    folder = write_evidence_pack(cfg, payload, stamp="20260101T000000Z")
    pack = json.loads((folder / "pack.json").read_text(encoding="utf-8"))
    assert EVIDENCE_PACK_KEYS <= pack.keys()
    assert (folder / "table.csv").is_file()
    assert (folder / "pack.md").is_file()


def test_coverage_pack_keys_match_golden(tmp_path: Path):
    keys = json.loads(
        (FIX / "coverage_pack_v1" / "keys.json").read_text(encoding="utf-8")
    )
    assert keys == sorted(COVERAGE_PACK_KEYS)
    golden = json.loads(
        (FIX / "coverage_pack_v1" / "pack.json").read_text(encoding="utf-8")
    )
    assert golden["schema"] == COVERAGE_SCHEMA
    assert COVERAGE_PACK_KEYS <= golden.keys()
    folder = write_coverage_pack(
        tmp_path,
        "BBNJ",
        [
            CoverageRow(
                doi="10.1000/a",
                title="A",
                year=2019,
                status="missing",
                suggested_action="ingest-dois",
            )
        ],
        {"kind": "file", "ref": "briefing.md"},
    )
    pack = json.loads((folder / "pack.json").read_text(encoding="utf-8"))
    assert COVERAGE_PACK_KEYS <= pack.keys()


def test_inbox_proposal_keys_match_golden(cfg, tmp_path: Path):
    keys = json.loads(
        (FIX / "inbox_proposal_v1" / "keys.json").read_text(encoding="utf-8")
    )
    assert keys == sorted(INBOX_PROPOSAL_KEYS)
    golden = json.loads(
        (FIX / "inbox_proposal_v1" / "pending.json").read_text(encoding="utf-8")
    )
    assert golden["schema"] == INBOX_SCHEMA
    assert INBOX_PROPOSAL_KEYS <= golden.keys()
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
            "collection": "c",
        },
    )
    body = json.loads(path.read_text(encoding="utf-8"))
    assert INBOX_PROPOSAL_KEYS <= body.keys()


def test_note_block_keys_match_golden():
    keys = json.loads((FIX / "note_v1" / "keys.json").read_text(encoding="utf-8"))
    assert keys == sorted(NOTE_BLOCK_KEYS)
    golden = json.loads((FIX / "note_v1" / "block.json").read_text(encoding="utf-8"))
    assert golden["schema"] == NOTE_SCHEMA
    assert NOTE_BLOCK_KEYS <= golden.keys()
    meta = block(
        note_type="summary",
        verb="summarize",
        model="qwen",
        run_id="r1",
        prompt_sha="abc",
    )
    assert NOTE_BLOCK_KEYS <= meta.keys()
    html = wrap("<p>x</p>", note_type="summary", verb="summarize", model="qwen")
    assert NOTE_BLOCK_KEYS <= parse(html).keys()


def test_item_empty_shell_covers_required_keys():
    keys = json.loads((FIX / "item_v1" / "keys.json").read_text(encoding="utf-8"))
    assert keys == sorted(ITEM_RECORD_KEYS)
    shell = json.loads(
        (FIX / "item_v1" / "empty_shell.json").read_text(encoding="utf-8")
    )
    assert ITEM_RECORD_KEYS <= shell.keys()
    item = make_item(key="ARTICLE1", doi="10.1000/abc.1")
    live = empty_item_record(item)
    assert ITEM_RECORD_KEYS <= live.keys()
    assert set(live) >= ITEM_RECORD_KEYS


def test_sections_v1_keys_match_golden():
    keys = json.loads((FIX / "sections_v1" / "keys.json").read_text(encoding="utf-8"))
    assert keys == sorted(SECTION_KEYS)
    golden = json.loads(
        (FIX / "sections_v1" / "minimal.json").read_text(encoding="utf-8")
    )
    assert golden["schema"] == SECTIONS_SCHEMA
    assert SECTION_KEYS <= golden.keys()


def test_network_v1_keys_match_golden():
    golden = json.loads(
        (FIX / "network" / "gjerde_ego" / "graph.json").read_text(encoding="utf-8")
    )
    assert golden["schema"] == NETWORK_SCHEMA
    assert GRAPH_KEYS <= golden.keys()
    assert sorted(GRAPH_KEYS) == sorted({"schema", "ego", "nodes", "edges"})
    assert "run_id" in META_KEYS and "orcid" in META_KEYS
    assert NETWORK_SCHEMA == "paperful.network.v1"


def test_search_v1_keys_frozen():
    assert SEARCH_SCHEMA == "paperful.search.v1"
    assert "run_id" in SEARCH_META_KEYS and "query" in SEARCH_META_KEYS
    assert "engine_host" in SEARCH_META_KEYS
    assert {
        "url",
        "title",
        "score",
        "host",
        "playbook",
        "kind",
        "status",
    } <= SEARCH_HIT_KEYS
    assert {"hits", "kept", "exists", "blocked", "new"} <= SEARCH_SUMMARY_KEYS


def test_sr_protocol_v1_keys_match_golden(tmp_path: Path):
    keys = json.loads(
        (FIX / "sr_protocol_v1" / "keys.json").read_text(encoding="utf-8")
    )
    assert keys == sorted(PROTOCOL_KEYS)
    golden = json.loads(
        (FIX / "sr_protocol_v1" / "minimal.json").read_text(encoding="utf-8")
    )
    assert golden["schema"] == SR_PROTOCOL_SCHEMA
    assert PROTOCOL_KEYS <= golden.keys()
    path = save_protocol(
        tmp_path, "demo", {"title": "T", "question": "Q?", "exclude_reasons": []}
    )
    live = json.loads(path.read_text(encoding="utf-8"))
    assert PROTOCOL_KEYS <= live.keys()
    assert set(live) == PROTOCOL_KEYS


def test_sr_prisma_v1_counts_are_exact():
    from paperful.sr.prisma import SCHEMA as PRISMA_SCHEMA, counts_hold, prisma_counts

    counts = prisma_counts(4, included=1, excluded=1, maybe=0)
    assert PRISMA_SCHEMA == "paperful.sr.prisma.v1"
    assert counts_hold(counts)
    assert set(counts) == {
        "identified",
        "screened",
        "included",
        "excluded",
        "maybe",
        "pending",
    }


def test_sr_screen_v1_keys_match_golden(tmp_path: Path):
    keys = json.loads((FIX / "sr_screen_v1" / "keys.json").read_text(encoding="utf-8"))
    assert keys == sorted(SCREEN_KEYS)
    golden = json.loads(
        (FIX / "sr_screen_v1" / "minimal.json").read_text(encoding="utf-8")
    )
    assert golden["schema"] == SR_SCREEN_SCHEMA
    assert SCREEN_KEYS <= golden.keys()
    append_screen_decision(
        tmp_path,
        "demo",
        identity="https://openalex.org/W1",
        decision="include",
        reason="on_topic",
        reviewer="r1",
    )
    rows = load_screen_ledger(tmp_path, "demo")
    assert len(rows) == 1
    assert SCREEN_KEYS <= rows[0].keys()
    assert set(rows[0]) == SCREEN_KEYS


def test_grobid_tei_v1_keys_match_golden():
    keys = json.loads((FIX / "grobid_tei_v1" / "keys.json").read_text(encoding="utf-8"))
    assert keys == sorted(TEI_META_KEYS)
    golden = json.loads(
        (FIX / "grobid_tei_v1" / "meta.json").read_text(encoding="utf-8")
    )
    assert golden["schema"] == TEI_SCHEMA
    assert TEI_META_KEYS <= golden.keys()


def test_metrics_v1_keys_match_golden():
    from paperful.metrics import PACK_KEYS, PACK_SCHEMA, ROW_KEYS, SCHEMA

    keys = json.loads((FIX / "metrics_v1" / "keys.json").read_text(encoding="utf-8"))
    assert keys["row"] == sorted(ROW_KEYS)
    assert keys["pack"] == sorted(PACK_KEYS)
    row = json.loads((FIX / "metrics_v1" / "row.json").read_text(encoding="utf-8"))
    pack = json.loads((FIX / "metrics_v1" / "pack.json").read_text(encoding="utf-8"))
    assert row["schema"] == SCHEMA
    assert pack["schema"] == PACK_SCHEMA
    assert ROW_KEYS <= row.keys()
    assert PACK_KEYS <= pack.keys()


def test_factory_cursor_v1_keys_match_golden():
    keys = json.loads(
        (FIX / "factory_cursor_v1" / "keys.json").read_text(encoding="utf-8")
    )
    assert keys == sorted(CURSOR_KEYS)
    golden = json.loads(
        (FIX / "factory_cursor_v1" / "cursor.json").read_text(encoding="utf-8")
    )
    assert golden["schema"] == CURSOR_SCHEMA
    assert CURSOR_KEYS <= golden.keys()
    assert set(golden) == CURSOR_KEYS


def test_factory_corpus_v1_keys_match_golden():
    keys = json.loads(
        (FIX / "factory_corpus_v1" / "keys.json").read_text(encoding="utf-8")
    )
    assert keys == sorted(CORPUS_KEYS)
    golden = json.loads(
        (FIX / "factory_corpus_v1" / "minimal.json").read_text(encoding="utf-8")
    )
    assert golden["schema"] == CORPUS_SCHEMA
    assert CORPUS_KEYS <= golden.keys()
    assert set(golden) == CORPUS_KEYS


def test_factory_option_v1_keys_match_golden():
    keys = json.loads(
        (FIX / "factory_option_v1" / "keys.json").read_text(encoding="utf-8")
    )
    assert keys == sorted(OPTION_KEYS)
    golden = json.loads(
        (FIX / "factory_option_v1" / "minimal.json").read_text(encoding="utf-8")
    )
    assert golden["schema"] == OPTION_SCHEMA
    assert OPTION_KEYS <= golden.keys()
    assert set(golden) == OPTION_KEYS


def test_wiki_schemas_required_keys(tmp_path):
    from paperful.config import Config
    from paperful.wiki.health import HEALTH_PACK_KEYS, SCHEMA as HEALTH_SCHEMA, health_pack
    from paperful.wiki.pages import parse_frontmatter, write_page
    from paperful.wiki.paths import PAGE_KEYS, PAGE_SCHEMA, SCHEMA, WIKI_KEYS, ensure_tree

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    root = cfg.wiki_dir / "ocean"
    ensure_tree(root, collection="ocean")
    write_page(
        root,
        "sources/AAAA1111.md",
        "# A\n\nHeld [@AAAA1111, p. 1].\n",
        {
            "kind": "source",
            "key": "AAAA1111",
            "locked": False,
            "model": "m",
            "prompt_sha": "p",
            "fingerprint": "f",
            "source_keys": ["AAAA1111"],
        },
    )
    meta, _body = parse_frontmatter(
        (root / "sources" / "AAAA1111.md").read_text(encoding="utf-8")
    )
    assert meta.get("schema") == PAGE_SCHEMA
    assert PAGE_KEYS <= meta.keys()
    sidecar = json.loads((root / "wiki.json").read_text(encoding="utf-8"))
    assert sidecar.get("schema") == SCHEMA
    assert WIKI_KEYS <= sidecar.keys()
    pack = health_pack(cfg, "ocean")
    assert pack.get("schema") == HEALTH_SCHEMA
    assert HEALTH_PACK_KEYS <= pack.keys()


def test_factory_selection_v1_keys_match_golden():
    keys = json.loads(
        (FIX / "factory_selection_v1" / "keys.json").read_text(encoding="utf-8")
    )
    assert keys == sorted(SELECTION_KEYS)
    golden = json.loads(
        (FIX / "factory_selection_v1" / "minimal.json").read_text(encoding="utf-8")
    )
    assert golden["schema"] == SELECTION_SCHEMA
    assert SELECTION_KEYS <= golden.keys()
    assert set(golden) == SELECTION_KEYS
