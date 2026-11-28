"""``paperful.ask.trace.v1``: retrieve → context → cited, no passage text."""

from __future__ import annotations

import json
from pathlib import Path

from paperful.rag.answer import AnswerStream
from paperful.rag.prompt import build_context
from paperful.runreport import RUN_REPORT_ITEM_KEYS
from paperful.rag.retrieve import Hit
from paperful.rag.trace import (
    SCHEMA,
    TRACE_CONTEXT_KEYS,
    TRACE_HIT_KEYS,
    TRACE_KEYS,
    build_trace,
    format_trace_detail,
    format_trace_line,
)

FIX = Path(__file__).parent / "fixtures" / "ask_trace_v1"


def _hit(key: str, text: str, *, chunk: int = 0, score: float = 0.9, **over) -> Hit:
    base = dict(
        item_key=key,
        chunk_index=chunk,
        text=text,
        score=score,
        page_start=1,
        page_end=1,
        title="Paper",
        authors=["Doe"],
        year=2020,
        source="pdf",
    )
    base.update(over)
    return Hit(**base)


def test_trace_keys_match_golden():
    keys = json.loads((FIX / "keys.json").read_text(encoding="utf-8"))
    assert keys == sorted(TRACE_KEYS)
    golden = json.loads((FIX / "trace.json").read_text(encoding="utf-8"))
    assert golden["schema"] == SCHEMA
    assert TRACE_KEYS <= golden.keys()


def test_dropped_hits_are_those_cut_by_context_budget():
    hits = [
        _hit("AAAA1111", "x" * 500, score=0.9),
        _hit("BBBB2222", "y" * 500, score=0.4, page_start=2, page_end=2),
    ]
    _, sources, used = build_context(hits, max_chars=600)
    cited = [sources[0]]
    trace = build_trace(
        retrieve_as="q",
        ask_mode="simple",
        retrieved=hits,
        context_hits=used,
        sources=sources,
        cited=cited,
    )
    assert TRACE_KEYS <= trace.keys()
    assert [row["item_key"] for row in trace["retrieved"]] == ["AAAA1111", "BBBB2222"]
    assert [row["item_key"] for row in trace["context"]] == ["AAAA1111"]
    assert trace["cited"] == ["S1"]
    assert trace["unused"] == []
    assert [row["item_key"] for row in trace["dropped"]] == ["BBBB2222"]
    assert TRACE_HIT_KEYS <= trace["retrieved"][0].keys()
    assert TRACE_CONTEXT_KEYS <= trace["context"][0].keys()
    blob = json.dumps(trace)
    assert "x" * 20 not in blob and "y" * 20 not in blob


def test_unused_is_in_context_but_not_cited():
    hits = [
        _hit("AAAA1111", "first"),
        _hit("BBBB2222", "second", score=0.5),
    ]
    _, sources, used = build_context(hits, max_chars=10_000)
    trace = build_trace(
        retrieve_as="q",
        ask_mode="simple",
        retrieved=hits,
        context_hits=used,
        sources=sources,
        cited=[sources[0]],
    )
    assert trace["cited"] == ["S1"]
    assert [row["marker"] for row in trace["unused"]] == ["S2"]
    assert trace["dropped"] == []
    line = format_trace_line(trace)
    assert "retrieved 2" in line
    assert "in context 2" in line
    assert "cited S1" in line
    assert "unused S2" in line
    assert "dropped 0" in line
    detail = "\n".join(format_trace_detail(trace))
    assert "In context" in detail
    assert "Unused (in context, not cited)" in detail
    assert "BBBB2222" in detail
    assert "second" not in detail


def test_empty_trace_has_frozen_keys():
    trace = build_trace(
        retrieve_as="",
        ask_mode="simple",
        retrieved=[],
        context_hits=[],
        sources=[],
        cited=[],
    )
    assert TRACE_KEYS <= trace.keys()
    assert format_trace_line(trace).startswith("Trace: retrieved 0")
    assert "trace" not in RUN_REPORT_ITEM_KEYS


def test_answer_stream_trace_from_cited_markers_only():
    hits = [
        _hit("AAAA1111", "first"),
        _hit("BBBB2222", "second", score=0.5),
    ]
    _, sources, used = build_context(hits, max_chars=10_000)
    reply = AnswerStream(
        ["Algae [S1]."],
        used,
        sources,
        ask_mode="simple",
        retrieved=hits,
        retrieve_as="What do krill eat?",
    )
    reply.read()
    trace = reply.trace()
    assert trace["cited"] == ["S1"]
    assert [row["marker"] for row in trace["unused"]] == ["S2"]
    assert "first" not in json.dumps(trace)


def test_advanced_evidence_counts_copy_onto_trace():
    hits = [_hit("AAAA1111", "first")]
    _, sources, used = build_context(hits, max_chars=10_000)
    trace = build_trace(
        retrieve_as="q",
        ask_mode="advanced",
        retrieved=hits,
        context_hits=used,
        sources=sources,
        cited=sources,
        evidence={
            "candidates": 4,
            "kept": 1,
            "cite_hops_skipped": "thin",
            "retried": True,
        },
    )
    assert trace["candidates"] == 4
    assert trace["kept"] == 1
    assert trace["cite_hops_skipped"] == "thin"
    assert trace["retried"] is True
