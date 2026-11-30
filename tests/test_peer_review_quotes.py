"""Direct-quotation accuracy vs held cited PDFs."""

from __future__ import annotations

from paperful.config import Config
from paperful.peer_review_checks.quotes import scan_quote_source
from paperful.peer_review_direct_quotes import ellipsis_chunks, quote_interior
from paperful.peer_review_extract import ExtractedDoc
from paperful.store import write_json
from tests.conftest import make_item


def _doc(text: str) -> ExtractedDoc:
    return ExtractedDoc(
        text=text,
        format="md",
        paragraphs=text.split("\n\n"),
        finding="ok",
        loc_kind="paragraph",
    )


def test_quote_interior_and_ellipsis_chunks():
    text = 'He wrote "alpha beta gamma delta epsilon zeta" here.'
    start = text.index('"')
    end = text.rindex('"') + 1
    interior = quote_interior(text, start, end)
    assert interior.startswith("alpha")
    assert '"' not in interior
    chunks = ellipsis_chunks(
        "alpha beta gamma delta … epsilon zeta eta theta iota",
        min_words=4,
    )
    assert chunks == [
        "alpha beta gamma delta",
        "epsilon zeta eta theta iota",
    ]
    assert ellipsis_chunks("too short", min_words=6) == []


def test_quote_matches_held_source(tmp_path):
    cfg = Config(state_dir=tmp_path / "state", out_dir=tmp_path / "out")
    cfg.state_dir.mkdir(parents=True)
    page = (
        "The coastal state shall ensure transparent notification of "
        "environmental impact assessments under this part."
    )
    write_json(cfg.rag_dir / "text" / "LIB1.json", {"pages": [page]})
    item = make_item(
        key="LIB1",
        first_author="Smith",
        year=2020,
        title="Coastal notification duties",
        doi="10.1000/coast.2020",
    )
    doc = _doc(
        'The treaty states that "The coastal state shall ensure transparent '
        'notification of environmental impact assessments under this part." '
        "(Smith, 2020)\n"
    )
    findings = scan_quote_source(cfg, doc, scope_items=[item])
    assert findings == []


def test_quote_not_in_source(tmp_path):
    cfg = Config(state_dir=tmp_path / "state", out_dir=tmp_path / "out")
    cfg.state_dir.mkdir(parents=True)
    write_json(
        cfg.rag_dir / "text" / "LIB1.json",
        {"pages": ["An unrelated methods paragraph about sampling frames."]},
    )
    item = make_item(
        key="LIB1",
        first_author="Smith",
        year=2020,
        title="Coastal notification duties",
        doi="10.1000/coast.2020",
    )
    doc = _doc(
        'The treaty states that "The coastal state shall ensure transparent '
        'notification of environmental impact assessments under this part." '
        "(Smith, 2020)\n"
    )
    findings = scan_quote_source(cfg, doc, scope_items=[item])
    codes = {f.code for f in findings}
    assert "quote_not_in_source" in codes
    assert findings[0].extra.get("item_key") == "LIB1"


def test_ellipsis_chunks_must_each_appear(tmp_path):
    cfg = Config(state_dir=tmp_path / "state", out_dir=tmp_path / "out")
    cfg.state_dir.mkdir(parents=True)
    page = (
        "Parties shall promote capacity building for developing states "
        "and later shall ensure equitable access to marine genetic resources."
    )
    write_json(cfg.rag_dir / "text" / "LIB1.json", {"pages": [page]})
    item = make_item(key="LIB1", first_author="Smith", year=2020)
    # First chunk is in the page; second is invented.
    doc = _doc(
        'Article 1 says "Parties shall promote capacity building for '
        "developing states […] and invented words that never appear "
        'anywhere in the held source text at all." (Smith, 2020)\n'
    )
    findings = scan_quote_source(cfg, doc, scope_items=[item])
    assert any(f.code == "quote_not_in_source" for f in findings)


def test_scare_quote_without_cite_skipped(tmp_path):
    cfg = Config(state_dir=tmp_path / "state", out_dir=tmp_path / "out")
    cfg.state_dir.mkdir(parents=True)
    write_json(
        cfg.rag_dir / "text" / "LIB1.json",
        {"pages": ["unused page text for scare quote test case here."]},
    )
    item = make_item(key="LIB1", first_author="Smith", year=2020)
    doc = _doc(
        'The so-called "coastal state shall ensure transparent notification '
        'of environmental impact assessments" is contested.\n'
    )
    assert scan_quote_source(cfg, doc, scope_items=[item]) == []


def test_quote_no_held_text(tmp_path):
    cfg = Config(state_dir=tmp_path / "state", out_dir=tmp_path / "out")
    cfg.state_dir.mkdir(parents=True)
    item = make_item(key="LIB1", first_author="Smith", year=2020)
    doc = _doc(
        'The treaty states that "The coastal state shall ensure transparent '
        'notification of environmental impact assessments under this part." '
        "(Smith, 2020)\n"
    )
    findings = scan_quote_source(cfg, doc, scope_items=[item])
    assert any(f.code == "quote_no_held_text" for f in findings)


def test_quote_pandoc_marker(tmp_path):
    cfg = Config(state_dir=tmp_path / "state", out_dir=tmp_path / "out")
    cfg.state_dir.mkdir(parents=True)
    page = (
        "The coastal state shall ensure transparent notification of "
        "environmental impact assessments under this part."
    )
    write_json(cfg.rag_dir / "text" / "LIB1.json", {"pages": [page]})
    item = make_item(key="LIB1", first_author="Smith", year=2020)
    good = _doc(
        'Quote: "The coastal state shall ensure transparent notification of '
        'environmental impact assessments under this part." [@LIB1]\n'
    )
    assert scan_quote_source(cfg, good, scope_items=[item]) == []
    bad = _doc(
        'Quote: "Words that do not appear in the held PDF text at all forever." '
        "[@LIB1]\n"
    )
    assert any(
        f.code == "quote_not_in_source"
        for f in scan_quote_source(cfg, bad, scope_items=[item])
    )


def test_no_scope_returns_empty(tmp_path):
    cfg = Config(state_dir=tmp_path / "state", out_dir=tmp_path / "out")
    doc = _doc('"Some long enough quoted phrase for testing here." (Smith, 2020)\n')
    assert scan_quote_source(cfg, doc, scope_items=[]) == []


def test_quote_cite_unresolved(tmp_path):
    cfg = Config(state_dir=tmp_path / "state", out_dir=tmp_path / "out")
    cfg.state_dir.mkdir(parents=True)
    write_json(
        cfg.rag_dir / "text" / "LIB1.json",
        {"pages": ["The coastal state shall ensure transparent notification here."]},
    )
    # Scope has Jones; cite names Smith — signal present, item unresolved.
    item = make_item(key="LIB1", first_author="Jones", year=2019)
    doc = _doc(
        'The treaty states that "The coastal state shall ensure transparent '
        'notification of environmental impact assessments under this part." '
        "(Smith, 2020)\n"
    )
    findings = scan_quote_source(cfg, doc, scope_items=[item])
    assert any(f.code == "quote_cite_unresolved" for f in findings)


def test_narrative_cite_and_casefold_match(tmp_path):
    cfg = Config(state_dir=tmp_path / "state", out_dir=tmp_path / "out")
    cfg.state_dir.mkdir(parents=True)
    page = (
        "the coastal state shall ensure transparent notification of "
        "environmental impact assessments under this part."
    )
    write_json(cfg.rag_dir / "text" / "LIB1.json", {"pages": [page]})
    item = make_item(key="LIB1", first_author="Smith", year=2020)
    doc = _doc(
        'Smith (2020) wrote that "The coastal state shall ensure transparent '
        'notification of environmental impact assessments under this part."\n'
    )
    assert scan_quote_source(cfg, doc, scope_items=[item]) == []


def test_numeric_cite_via_bibliography(tmp_path):
    cfg = Config(state_dir=tmp_path / "state", out_dir=tmp_path / "out")
    cfg.state_dir.mkdir(parents=True)
    page = (
        "The coastal state shall ensure transparent notification of "
        "environmental impact assessments under this part."
    )
    write_json(cfg.rag_dir / "text" / "LIB1.json", {"pages": [page]})
    item = make_item(
        key="LIB1",
        first_author="Smith",
        year=2020,
        title="ABC protocol yields",
        doi="10.1000/abc",
    )
    doc = _doc(
        'Results\n\nQuote: "The coastal state shall ensure transparent '
        'notification of environmental impact assessments under this part." [1]\n\n'
        "References\n\n"
        "[1] Smith, A. (2020). ABC protocol yields. https://doi.org/10.1000/abc\n"
    )
    assert scan_quote_source(cfg, doc, scope_items=[item]) == []
    bad = _doc(
        'Results\n\nQuote: "Words that do not appear in the held PDF text at all forever." [1]\n\n'
        "References\n\n"
        "[1] Smith, A. (2020). ABC protocol yields. https://doi.org/10.1000/abc\n"
    )
    assert any(
        f.code == "quote_not_in_source"
        for f in scan_quote_source(cfg, bad, scope_items=[item])
    )


def test_smart_quotes_and_block_quote(tmp_path):
    cfg = Config(state_dir=tmp_path / "state", out_dir=tmp_path / "out")
    cfg.state_dir.mkdir(parents=True)
    page = (
        "The coastal state shall ensure transparent notification of "
        "environmental impact assessments under this part."
    )
    write_json(cfg.rag_dir / "text" / "LIB1.json", {"pages": [page]})
    item = make_item(key="LIB1", first_author="Smith", year=2020)
    smart = _doc(
        "Lead \u201cThe coastal state shall ensure transparent notification of "
        "environmental impact assessments under this part.\u201d (Smith, 2020)\n"
    )
    assert scan_quote_source(cfg, smart, scope_items=[item]) == []
    block = _doc(
        "> The coastal state shall ensure transparent notification of "
        "environmental impact assessments under this part.\n"
        "(Smith, 2020)\n"
    )
    assert scan_quote_source(cfg, block, scope_items=[item]) == []


def test_run_checks_invokes_quote_source(tmp_path, monkeypatch):
    from paperful.peer_review_checks import run as run_mod

    cfg = Config(state_dir=tmp_path / "state", out_dir=tmp_path / "out")
    cfg.state_dir.mkdir(parents=True)
    write_json(
        cfg.rag_dir / "text" / "LIB1.json",
        {"pages": ["An unrelated methods paragraph about sampling frames."]},
    )
    item = make_item(key="LIB1", first_author="Smith", year=2020)
    doc = _doc(
        'The treaty states that "The coastal state shall ensure transparent '
        'notification of environmental impact assessments under this part." '
        "(Smith, 2020)\n"
    )
    monkeypatch.setattr(run_mod, "_file_health", lambda _d: [])
    monkeypatch.setattr(run_mod, "_structure", lambda *_a, **_k: [])
    monkeypatch.setattr(run_mod, "_bibliography_and_cites", lambda *_a, **_k: [])
    monkeypatch.setattr(run_mod, "_floats", lambda *_a: [])
    monkeypatch.setattr(run_mod, "_acronyms", lambda *_a: [])
    monkeypatch.setattr(run_mod, "_glossary_acronyms", lambda *_a, **_k: [])
    monkeypatch.setattr(run_mod, "_abstract_numbers", lambda *_a: [])
    monkeypatch.setattr(run_mod, "_mentions_and_urls", lambda *_a: [])
    monkeypatch.setattr(run_mod, "scan_readiness", lambda *_a, **_k: [])
    monkeypatch.setattr(run_mod, "_checklists", lambda *_a, **_k: [])
    monkeypatch.setattr(run_mod, "_stats", lambda *_a: [])
    monkeypatch.setattr(run_mod, "_prose", lambda *_a: [])
    monkeypatch.setattr(run_mod, "_style_metrics", lambda *_a: [])
    monkeypatch.setattr(cfg, "peer_review_discourse", False)
    monkeypatch.setattr(run_mod, "_pps_fingerprint_findings", lambda *_a, **_k: [])
    monkeypatch.setattr(run_mod, "_overlap", lambda *_a, **_k: [])
    findings, _rows, _secs = run_mod.run_checks(
        cfg,
        doc,
        item=None,
        collections=[],
        library=False,
        offline=True,
        client=None,
        backend=None,
        scope_items=[item],
        force=False,
    )
    assert any(f.code == "quote_not_in_source" for f in findings)
