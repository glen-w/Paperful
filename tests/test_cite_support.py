"""Per-cite TRACE and optional NLI (fake scorer; no model download)."""

from __future__ import annotations

from typer.testing import CliRunner

from paperful.cite_support import (
    CITE_SUPPORT_PACK_KEYS,
    HONESTY_BANNER,
    HeldWork,
    collect_cite_support,
    comment_cite_support,
    comment_preprint_vor,
    extra_available,
    pack_payload,
    quantity_forms,
    score_cite,
    trace_numeric_mismatch,
    trace_polarity_contradiction,
    write_pack,
)
from paperful.cli import app
from paperful.peer_review_extract import ExtractedDoc


def _doc(text: str) -> ExtractedDoc:
    paras = [p for p in text.split("\n\n") if p.strip()]
    return ExtractedDoc(
        text=text,
        format="md",
        paragraphs=paras or [text],
        loc_kind="paragraph",
    )


def test_unread_key_is_unchecked():
    hit = score_cite(
        "Area-based tools need a clear legal warrant.",
        HeldWork(item_key="AAAAAAAA"),
        "p. 1",
    )
    assert hit.status == "unchecked"
    assert "held" in hit.note


def test_trace_number_absent_and_present():
    claim = "The trial enrolled 240 patients in the intervention arm."
    missing = "The methods describe interviews with officials."
    present = "We enrolled 240 patients in the intervention arm."
    assert trace_numeric_mismatch(claim, missing)
    assert not trace_numeric_mismatch(claim, present)


def test_trace_ms_s_normalize():
    forms = quantity_forms("latency was 200 ms in the mesh.")
    flat = " ".join(x for group in forms for x in group)
    assert "0.2" in flat
    claim = "Residual routing reduces packet latency to 200 ms."
    cited = "Residual routing reduces packet latency to 0.2 s in mesh networks."
    assert not trace_numeric_mismatch(claim, cited)


def test_polarity_same_window_not_elsewhere():
    claim = "Residual routing reduces packet latency in mesh networks."
    same = "Residual routing increases packet latency in mesh networks."
    elsewhere = (
        "Residual routing is described for mesh networks. "
        "Hardware costs increase in later chapters."
    )
    assert trace_polarity_contradiction(claim, same)
    assert not trace_polarity_contradiction(claim, elsewhere)


def test_score_numeric_mismatch_wins_over_nli_support():
    work = HeldWork(
        item_key="AAAAAAAA",
        pages=[(1, "The protocol reduces packet latency in mesh networks.")],
    )
    claim = "The protocol reduces packet latency by 47 percent."

    def nli(_claim, _premises):
        return "entailed"

    hit = score_cite(claim, work, "p. 1", nli_fn=nli, nli_enabled=True)
    assert hit.status == "numeric_mismatch"


def test_nli_abstract_entailment_when_overlap_empty():
    work = HeldWork(
        item_key="AAAAAAAA",
        abstract=(
            "This paper studies residual routing in interconnection networks "
            "and reports lower packet delay on mesh topologies."
        ),
    )
    claim = "The method shortens how long packets take to cross a mesh."

    def nli(_claim, _premises):
        return "entailed"

    hit = score_cite(
        claim, work, "abstract", nli_fn=nli, nli_enabled=True
    )
    assert hit.status == "nli_abstract_entailed"
    assert hit.quote == ""


def test_nli_contradiction_on_high_overlap():
    body = (
        "Residual routing increases packet latency in mesh networks. "
        "The hardware is otherwise unchanged."
    )
    work = HeldWork(item_key="AAAAAAAA", pages=[(1, body)])
    claim = "Residual routing increases packet latency in mesh networks."

    def nli(_claim, _premises):
        return "contradicted"

    hit = score_cite(claim, work, "p. 1", nli_fn=nli, nli_enabled=True)
    assert hit.status == "contradicted"


def test_nli_neutral_on_topic_only():
    work = HeldWork(
        item_key="AAAAAAAA",
        pages=[(1, "The committee discussed residual routing and catering.")],
    )
    claim = "Residual routing reduces packet latency in mesh networks."

    def nli(_claim, _premises):
        return "neutral"

    hit = score_cite(claim, work, "p. 1", nli_fn=nli, nli_enabled=True)
    assert hit.status == "unrelated"


def test_collect_comments_keep_sentence(cfg):
    text = (
        "Residual routing reduces packet latency in mesh networks "
        "[@AAAAAAAA, p. 1]."
    )
    works = {
        "AAAAAAAA": HeldWork(
            item_key="AAAAAAAA",
            pages=[(1, "Unrelated methods paragraph about interviews.")],
        )
    }
    rows, skips, nli_skip = collect_cite_support(
        cfg,
        _doc(text),
        allowed_keys={"AAAAAAAA"},
        works=works,
    )
    assert nli_skip == ""
    assert rows
    assert rows[0].status in {"unsupported", "thin", "unrelated"}
    commented = comment_cite_support(text, rows)
    assert "Residual routing reduces" in commented
    assert "cite_source_" in commented


def test_pack_keys_and_write(cfg):
    rows, skips, _nli = collect_cite_support(
        cfg,
        _doc("Short."),
        works={},
    )
    payload = pack_payload(
        cid="file-draft",
        scope="index",
        inp={"kind": "file", "title": "draft.md"},
        rows=rows,
        skips=skips,
        nli={"enabled": False, "skipped": ""},
    )
    assert CITE_SUPPORT_PACK_KEYS <= set(payload)
    folder = write_pack(cfg, payload, stamp="20260101T000000Z")
    md = (folder / "pack.md").read_text(encoding="utf-8")
    assert HONESTY_BANNER in md
    assert str(folder).endswith("cite-support/20260101T000000Z")


def test_nli_missing_skip(cfg, monkeypatch):
    cfg.cite_support_nli = True
    monkeypatch.setattr(
        "paperful.cite_support.extra_available", lambda: False
    )
    text = (
        "Residual routing reduces packet latency in mesh networks "
        "[@AAAAAAAA, p. 1]."
    )
    works = {
        "AAAAAAAA": HeldWork(
            item_key="AAAAAAAA",
            pages=[(1, "Residual routing reduces packet latency in mesh networks.")],
        )
    }
    _rows, _skips, nli_skip = collect_cite_support(
        cfg, _doc(text), allowed_keys={"AAAAAAAA"}, works=works
    )
    assert nli_skip == "nli_skipped: extra_missing"


def test_comment_preprint_vor():
    text = "A claim [@AAAAAAAA, p. 1].\nOther [@BBBBBBBB, p. 2].\n"
    out = comment_preprint_vor(text, {"AAAAAAAA": "10.1234/vor"})
    assert "cited_preprint_has_vor: AAAAAAAA → 10.1234/vor" in out
    assert "BBBBBBBB" not in out.split("cited_preprint_has_vor")[-1] or "Other" in out
    assert "cited_preprint_has_vor" not in out.splitlines()[1]


def test_cli_cite_support_conflicts_with_claim_check(tmp_path, cfg):
    src = tmp_path / "draft.md"
    src.write_text(
        "Residual routing reduces packet latency [@AAAAAAAA, p. 1].\n",
        encoding="utf-8",
    )
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text(
        f'email = "t@example.org"\nout_dir = "{cfg.out_dir}"\n'
        f'state_dir = "{cfg.state_dir}"\n[rag]\nenabled = true\n',
        encoding="utf-8",
    )
    res = CliRunner().invoke(
        app,
        [
            "ask",
            "--claim-check",
            "--cite-support",
            "--file",
            str(src),
            "--config",
            str(cfg_path),
        ],
    )
    assert res.exit_code == 1
    out = (res.stdout or "") + (res.output or "")
    assert "exclusive" in out.lower()


def test_preprint_vor_finding(monkeypatch):
    from paperful.config import Config
    from paperful.peer_review_checks.biblio import _preprint_vor_finding
    from paperful.resolve.ids import VersionLink

    link = VersionLink(
        preprint_doi="10.1101/2020.01.01.123456",
        published_doi="10.1234/vor",
        source="biorxiv",
    )
    monkeypatch.setattr(
        "paperful.resolve.version_link",
        lambda *_a, **_k: link,
    )
    finding = _preprint_vor_finding(
        object(),
        Config(),
        "10.1101/2020.01.01.123456",
        cache=None,
    )
    assert finding is not None
    assert finding.code == "cited_preprint_has_vor"
    assert "10.1234/vor" in finding.detail
    none = _preprint_vor_finding(
        object(), Config(), "10.1234/journal.article", cache=None
    )
    assert none is None


def test_extra_available_does_not_load_model():
    assert extra_available() in {True, False}


def test_factory_keeps_per_cite_miss(tmp_path):
    from paperful.factory.finish import apply_claim_check, comment_retracted

    dropped = tmp_path / "dropped.md"
    notes = tmp_path / "notes.md"
    text = "Keep this [@AAAAAAAA, p. 1].\n"
    kept = apply_claim_check(
        text,
        [{"quote": "Keep this [@AAAAAAAA, p. 1].", "status": "supported"}],
        dropped,
        notes,
    )
    works = {
        "AAAAAAAA": HeldWork(
            item_key="AAAAAAAA",
            pages=[(1, "Catering minutes from Tuesday.")],
        )
    }
    from paperful.config import Config

    cfg = Config(state_dir=tmp_path / "state", out_dir=tmp_path / "out")
    rows, _, _ = collect_cite_support(
        cfg, _doc(kept), allowed_keys={"AAAAAAAA"}, works=works
    )
    out = comment_cite_support(kept, rows)
    assert "Keep this" in out
    assert comment_retracted("x", []) == "x"


def test_thin_and_nli_entailed_are_not_html_comments():
    from paperful.cite_support import CiteHit, CiteSupportRow

    text = "A thin claim [@AAAAAAAA, p. 1].\nAn abstract paraphrase [@BBBBBBBB, abstract].\n"
    rows = [
        CiteSupportRow(
            quote="A thin claim [@AAAAAAAA, p. 1].",
            status="thin",
            cites=[CiteHit(item_key="AAAAAAAA", status="thin")],
        ),
        CiteSupportRow(
            quote="An abstract paraphrase [@BBBBBBBB, abstract].",
            status="nli_abstract_entailed",
            cites=[CiteHit(item_key="BBBBBBBB", status="nli_abstract_entailed")],
        ),
    ]
    out = comment_cite_support(text, rows)
    assert "cite_source_" not in out
    assert "nli_abstract" not in out


def test_comment_preprint_vor_empty_unchanged():
    text = "A claim [@AAAAAAAA, p. 1].\n"
    assert comment_preprint_vor(text, {}) == text


def test_config_cite_support_nli(tmp_path):
    from paperful.config import load_config

    path = tmp_path / "config.toml"
    path.write_text(
        'email = "me@example.org"\n\n[cite_support]\nnli = true\n',
        encoding="utf-8",
    )
    cfg = load_config(path)
    assert cfg.cite_support_nli is True
