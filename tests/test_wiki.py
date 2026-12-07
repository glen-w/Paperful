from __future__ import annotations

from paperful.config import Config
from paperful.wiki.keep import allowed_from_pages, keep_markdown
from paperful.wiki.pages import (
    fingerprint_for,
    lock_page,
    read_page,
    write_page,
)
from paperful.wiki.paths import collection_slug, ensure_tree
from paperful.wiki.health import health_pack
from paperful.wiki.concepts import refresh_concepts


def test_keep_drops_unmarked_sentence():
    allowed = allowed_from_pages("ABCD1234", [(1, "the marsh stores carbon")])
    body, dropped = keep_markdown(
        "Hello world.\nThe marsh stores carbon [@ABCD1234, p. 1].",
        allowed=allowed,
        retrieved_keys={"ABCD1234"},
        passages=[{"item_key": "ABCD1234", "text": "the marsh stores carbon", "pages": "1"}],
        hay="the marsh stores carbon",
    )
    assert "[@ABCD1234, p. 1]" in body
    assert any(reason == "no_marker" for _sent, reason in dropped)


def test_lock_skips_overwrite(tmp_path):
    root = tmp_path / "wiki"
    ensure_tree(root, collection="ocean/blue")
    write_page(
        root,
        "sources/ABCD1234.md",
        "# Paper\n\nHeld [@ABCD1234, p. 1].\n",
        {"kind": "source", "key": "ABCD1234", "fingerprint": "aaa"},
    )
    lock_page(root, "sources/ABCD1234.md", locked=True)
    status = write_page(
        root,
        "sources/ABCD1234.md",
        "# Other\n",
        {"kind": "source", "key": "ABCD1234", "fingerprint": "bbb"},
    )
    assert status == "locked"
    page = read_page(root, "sources/ABCD1234.md")
    assert page is not None and "Held" in page.body


def test_unsafe_rel_rejected(tmp_path):
    root = tmp_path / "wiki"
    ensure_tree(root, collection="c")
    assert write_page(root, "../evil.md", "x", {}) == "unsafe"


def test_concept_needs_two_sources(tmp_path):
    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    root = cfg.wiki_dir / collection_slug("ocean")
    ensure_tree(root, collection="ocean")
    write_page(
        root,
        "sources/AAAA1111.md",
        "# A\n\nOne [@AAAA1111, p. 1].\n",
        {"kind": "source", "key": "AAAA1111", "concepts": ["blue-carbon"]},
    )
    n = refresh_concepts(cfg, "ocean")
    assert n == 0
    write_page(
        root,
        "sources/BBBB2222.md",
        "# B\n\nTwo [@BBBB2222, p. 2].\n",
        {"kind": "source", "key": "BBBB2222", "concepts": ["blue-carbon"]},
    )
    n = refresh_concepts(cfg, "ocean")
    assert n == 1
    assert (root / "concepts" / "blue-carbon.md").is_file()


def test_health_pack_missing_link(tmp_path):
    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    root = cfg.wiki_dir / collection_slug("ocean")
    ensure_tree(root, collection="ocean")
    write_page(
        root,
        "sources/AAAA1111.md",
        "# A\n\nSee [[sources/MISSING]].\nHeld [@AAAA1111, p. 1].\n",
        {"kind": "source", "key": "AAAA1111", "concepts": []},
    )
    pack = health_pack(cfg, "ocean")
    kinds = {row["kind"] for row in pack["findings"]}
    assert "missing_link" in kinds


def test_overview_lists_sources(tmp_path):
    from paperful.wiki.concepts import refresh_overview

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    root = cfg.wiki_dir / collection_slug("ocean")
    ensure_tree(root, collection="ocean")
    write_page(
        root,
        "sources/AAAA1111.md",
        "# A\n\nOne [@AAAA1111, p. 1].\n",
        {"kind": "source", "key": "AAAA1111", "concepts": ["blue-carbon"]},
    )
    write_page(
        root,
        "sources/BBBB2222.md",
        "# B\n\nTwo [@BBBB2222, p. 2].\n",
        {"kind": "source", "key": "BBBB2222", "concepts": ["blue-carbon"]},
    )
    assert refresh_overview(cfg, "ocean") == "wrote"
    assert (root / "overview.md").read_text(encoding="utf-8")
    pack = health_pack(cfg, "ocean")
    assert pack["schema"] == "paperful.wiki.health.v1"


def test_ingest_stub_complete_keeps_marked_sentence(tmp_path, monkeypatch):
    from tests.conftest import make_item
    from paperful.wiki.ingest import ingest_source
    from paperful.wiki.paths import wiki_dir

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.llm_enabled = True
    item = make_item(key="AAAA1111", collection_paths=["ocean"])
    hay = "the marsh stores carbon in peat"
    monkeypatch.setattr(
        "paperful.wiki.ingest.pdf_pages_for",
        lambda *_a, **_k: [hay],
    )
    status, why = ingest_source(
        cfg,
        "ocean",
        item,
        complete=lambda _p: (
            "The marsh stores carbon in peat [@AAAA1111, p. 1].\nCONCEPTS: blue-carbon\n"
        ),
    )
    assert status == "wrote", why
    page = read_page(wiki_dir(cfg, "ocean"), "sources/AAAA1111.md")
    assert page is not None
    assert "[@AAAA1111, p. 1]" in page.body
    assert page.meta.get("prompt_sha")


def test_ingest_uses_rag_text_cache_when_pdf_has_no_layer(tmp_path, monkeypatch):
    from pypdf import PdfWriter
    from tests.conftest import make_item
    from paperful.rag.extract import TEXT_SCHEMA, file_sha256, text_cache_path
    from paperful.store import write_json
    from paperful.wiki.ingest import ingest_source
    from paperful.wiki.paths import wiki_dir

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.llm_enabled = True
    pdf = tmp_path / "out" / "AAAA1111.pdf"
    pdf.parent.mkdir(parents=True)
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.write(pdf)
    item = make_item(
        key="AAAA1111",
        collection_paths=["ocean"],
        pdf_path=str(pdf),
        has_pdf=True,
    )
    hay = "the marsh stores carbon in peat"
    write_json(
        text_cache_path(cfg, "AAAA1111"),
        {
            "schema": TEXT_SCHEMA,
            "key": "AAAA1111",
            "sha256": file_sha256(pdf),
            "parser": "hybrid",
            "parser_version": 1,
            "pages": [hay],
        },
    )
    status, why = ingest_source(
        cfg,
        "ocean",
        item,
        complete=lambda _p: (
            "The marsh stores carbon in peat [@AAAA1111, p. 1].\nCONCEPTS: blue-carbon\n"
        ),
    )
    assert status == "wrote", why
    page = read_page(wiki_dir(cfg, "ocean"), "sources/AAAA1111.md")
    assert page is not None
    assert "[@AAAA1111, p. 1]" in page.body


def test_ingest_receipts_only_skips_without_html(tmp_path, monkeypatch):
    from tests.conftest import make_item
    from paperful.wiki.ingest import ingest_source

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    item = make_item(key="AAAA1111", collection_paths=["ocean"])
    monkeypatch.setattr(
        "paperful.wiki.ingest.pdf_pages_for",
        lambda *_a, **_k: ["the marsh stores carbon"],
    )
    status, why = ingest_source(cfg, "ocean", item, receipts_only=True)
    assert status == "failed"
    assert why == "no receipts"


def test_empty_hay_drops_quoted_span():
    body, dropped = keep_markdown(
        'The marsh stores carbon “peat” [@ABCD1234, p. 1].',
        allowed={"ABCD1234": {"1", "p.1", "abstract", "body"}},
        retrieved_keys={"ABCD1234"},
        hay="",
    )
    assert any(reason == "quote_not_in_text" for _s, reason in dropped)
    assert "peat" not in body


def test_overview_never_keeps_unmarked_llm(tmp_path):
    from paperful.wiki.concepts import refresh_overview

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    root = cfg.wiki_dir / collection_slug("ocean")
    ensure_tree(root, collection="ocean")
    write_page(
        root,
        "sources/AAAA1111.md",
        "# A\n\nOne [@AAAA1111, p. 1].\n",
        {"kind": "source", "key": "AAAA1111"},
    )
    status = refresh_overview(
        cfg, "ocean", complete=lambda _p: "Invented claims with no markers at all.\n"
    )
    assert status in {"wrote", "unchanged"}
    page = read_page(root, "overview.md")
    assert page is not None
    assert "Invented claims" not in page.body


def test_slice_pages_uses_sections_sidecar(tmp_path):
    from paperful.wiki.ingest import slice_pages_for_draft

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    dest = cfg.state_dir / "sections"
    dest.mkdir(parents=True)
    dest.joinpath("AAAA1111.json").write_text(
        '{"schema":"paperful.sections.v1","fields":{"methods":{"pages":"20"},"results":{"pages":"21"}}}',
        encoding="utf-8",
    )
    pages = [(n, f"p{n}") for n in range(1, 25)]
    sliced = slice_pages_for_draft(cfg, "AAAA1111", pages)
    assert [n for n, _ in sliced] == [20, 21]


def test_fingerprint_changes_when_late_page_changes():
    from paperful.wiki.pages import fingerprint_for

    a = fingerprint_for("K", "head\n" + ("x" * 9000) + "\ntail-a", "m", "p")
    b = fingerprint_for("K", "head\n" + ("x" * 9000) + "\ntail-b", "m", "p")
    assert a != b


def test_wiki_cli_show_grep_health_json(tmp_path):
    from typer.testing import CliRunner

    from paperful.cli import app

    cfg = tmp_path / "config.toml"
    cfg.write_text(
        f'email = "t@example.org"\nout_dir = "{tmp_path / "out"}"\n'
        f'state_dir = "{tmp_path / "state"}"\n'
    )
    root = tmp_path / "state" / "wiki" / "ocean"
    ensure_tree(root, collection="ocean")
    write_page(
        root,
        "sources/AAAA1111.md",
        "# A\n\nHeld [@AAAA1111, p. 1].\n",
        {"kind": "source", "key": "AAAA1111", "concepts": ["blue-carbon"]},
    )
    runner = CliRunner()
    shown = runner.invoke(
        app, ["wiki", "show", "sources/AAAA1111.md", "-C", "ocean", "--config", str(cfg)]
    )
    assert shown.exit_code == 0
    assert "Held" in shown.output
    grepped = runner.invoke(
        app, ["wiki", "grep", "Held", "-C", "ocean", "--config", str(cfg)]
    )
    assert grepped.exit_code == 0
    assert "sources/AAAA1111.md" in grepped.output
    health = runner.invoke(
        app, ["wiki", "health", "-C", "ocean", "--config", str(cfg), "--format", "json"]
    )
    assert health.exit_code == 0
    assert "paperful.agent.json.v1" in health.output


def test_fingerprint_stable():
    assert fingerprint_for("a", "b") == fingerprint_for("a", "b")
    assert fingerprint_for("a") != fingerprint_for("b")


def test_wiki_cli_needs_collection_and_status_lock_health(tmp_path):
    from typer.testing import CliRunner

    from paperful.cli import app

    cfg = tmp_path / "config.toml"
    cfg.write_text(
        f'email = "t@example.org"\nout_dir = "{tmp_path / "out"}"\n'
        f'state_dir = "{tmp_path / "state"}"\n'
    )
    runner = CliRunner()
    assert runner.invoke(app, ["wiki", "status", "--config", str(cfg)]).exit_code == 1
    assert runner.invoke(app, ["wiki", "ingest", "--config", str(cfg)]).exit_code == 1
    assert (
        runner.invoke(app, ["wiki", "lock", "sources/X.md", "--config", str(cfg)]).exit_code
        == 1
    )
    assert runner.invoke(app, ["wiki", "health", "--config", str(cfg)]).exit_code == 1

    missing = runner.invoke(
        app, ["wiki", "status", "-C", "ocean", "--config", str(cfg)]
    )
    assert missing.exit_code == 1
    assert "No wiki" in missing.output

    dry = runner.invoke(
        app,
        ["wiki", "ingest", "-C", "ocean", "--dry-run", "--config", str(cfg)],
    )
    assert dry.exit_code == 0
    assert "Wiki ingest" in dry.output
    assert "compiling held PDFs" in dry.output
    assert "wrote" in dry.output

    root = tmp_path / "state" / "wiki" / "ocean"
    ensure_tree(root, collection="ocean")
    write_page(
        root,
        "sources/AAAA1111.md",
        "# A\n\nHeld [@AAAA1111, p. 1].\n",
        {"kind": "source", "key": "AAAA1111"},
    )
    status = runner.invoke(
        app, ["wiki", "status", "-C", "ocean", "--config", str(cfg)]
    )
    assert status.exit_code == 0
    assert "sources/AAAA1111.md" in status.output
    locked = runner.invoke(
        app,
        ["wiki", "lock", "sources/AAAA1111.md", "-C", "ocean", "--config", str(cfg)],
    )
    assert locked.exit_code == 0
    unlocked = runner.invoke(
        app,
        ["wiki", "unlock", "sources/AAAA1111.md", "-C", "ocean", "--config", str(cfg)],
    )
    assert unlocked.exit_code == 0
    missing_page = runner.invoke(
        app,
        ["wiki", "lock", "sources/NOPE.md", "-C", "ocean", "--config", str(cfg)],
    )
    assert missing_page.exit_code == 1
    health = runner.invoke(
        app, ["wiki", "health", "-C", "ocean", "--config", str(cfg)]
    )
    assert health.exit_code == 0
    assert "findings" in health.output

    write_page(
        root,
        "sources/AAAA1111.md",
        "# A2\n\nHeld again [@AAAA1111, p. 1].\n",
        {"kind": "source", "key": "AAAA1111", "fingerprint": "changed"},
    )
    hist = runner.invoke(
        app,
        ["wiki", "history", "sources/AAAA1111.md", "-C", "ocean", "--config", str(cfg)],
    )
    assert hist.exit_code == 0
    assert "AAAA1111-" in hist.output


def test_health_pack_extra_kinds(tmp_path):
    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    root = cfg.wiki_dir / collection_slug("ocean")
    ensure_tree(root, collection="ocean")
    write_page(
        root,
        "sources/AAAA1111.md",
        "# A\n\nHeld [@AAAA1111, p. 1].\n",
        {"kind": "source", "key": "AAAA1111", "concepts": ["blue-carbon"]},
    )
    write_page(
        root,
        "outputs/digest-1.md",
        "# Digest\n\nNo markers at all.\n",
        {"kind": "digest", "grounded": False},
    )
    write_page(
        root,
        "concepts/blue-carbon.md",
        "# Blue carbon\n\n## Tension\n\nQuotes disagree.\n",
        {"kind": "concept"},
    )
    (root / "dropped.md").write_text(
        "dropped [@AAAA1111, p. 1]\ndropped [@AAAA1111, p. 2]\n",
        encoding="utf-8",
    )
    pack = health_pack(cfg, "ocean")
    kinds = {row["kind"] for row in pack["findings"]}
    assert "ungrounded_output" in kinds
    assert "tension" in kinds
    assert "dropped_heavy" in kinds


def test_ingest_collection_track_none_unchanged(tmp_path, monkeypatch):
    from tests.conftest import make_item
    from paperful.wiki.ingest import ingest_collection

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    seen: list[str] = []

    def track(rows):
        for row in rows:
            seen.append(row.key)
            yield row

    monkeypatch.setattr(
        "paperful.wiki.ingest.items_from_mirror",
        lambda *_a, **_k: [make_item(key="AAAA1111", collection_paths=["ocean"])],
    )
    monkeypatch.setattr(
        "paperful.wiki.ingest.ingest_source",
        lambda *_a, **_k: ("wrote", ""),
    )
    monkeypatch.setattr("paperful.wiki.ingest.refresh_concepts", lambda *_a, **_k: None)
    monkeypatch.setattr("paperful.wiki.ingest.refresh_overview", lambda *_a, **_k: None)
    result = ingest_collection(cfg, "ocean", track=track, concepts=False)
    assert seen == ["AAAA1111"]
    assert result.wrote == 1
    silent = ingest_collection(cfg, "ocean", dry_run=True, track=None)
    assert silent.wrote == 1
    assert "would ingest 1" in silent.reasons[0]


def test_ingest_stale_filters_items(tmp_path, monkeypatch):
    from tests.conftest import make_item
    from paperful.wiki.ingest import ingest_collection

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    fresh = make_item(key="AAAA1111", collection_paths=["ocean"])
    stale = make_item(key="BBBB2222", collection_paths=["ocean"])
    monkeypatch.setattr(
        "paperful.wiki.ingest.items_from_mirror",
        lambda *_a, **_k: [fresh, stale],
    )
    monkeypatch.setattr(
        "paperful.wiki.ingest.source_is_stale",
        lambda _cfg, _coll, item: item.key == "BBBB2222",
    )
    result = ingest_collection(cfg, "ocean", dry_run=True, stale=True)
    assert result.wrote == 1
    assert "would ingest 1" in result.reasons[0]


def test_source_is_stale_when_fingerprint_drifts(tmp_path, monkeypatch):
    from tests.conftest import make_item
    from paperful.wiki.ingest import source_is_stale
    from paperful.wiki.paths import wiki_dir

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    item = make_item(key="AAAA1111", collection_paths=["ocean"])
    root = wiki_dir(cfg, "ocean")
    ensure_tree(root, collection="ocean")
    write_page(
        root,
        "sources/AAAA1111.md",
        "# A\n\nHeld [@AAAA1111, p. 1].\n",
        {"kind": "source", "key": "AAAA1111", "fingerprint": "old"},
    )
    monkeypatch.setattr(
        "paperful.wiki.ingest.pdf_pages_for",
        lambda *_a, **_k: ["the marsh stores carbon"],
    )
    monkeypatch.setattr(
        "paperful.wiki.ingest.Manifest",
        lambda *_a, **_k: object(),
    )
    assert source_is_stale(cfg, "ocean", item) is True
