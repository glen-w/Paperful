"""LaTeX include-graph extract and mechanical checkers."""

from __future__ import annotations

from pathlib import Path

from paperful.peer_review import build_peer_review
from paperful.peer_review_extract import extract_path
from paperful.peer_review_llm import findings_from_comments, quote_in_excerpt
from paperful.peer_review_tex import load_tex_graph, strip_tex_comments


_BODY = (
    "This paper studies household finance with enough letters to pass extract. "
    "The identification uses a difference in differences design. "
)


def _mini_paper(root: Path) -> Path:
    (root / "tables").mkdir()
    (root / "old").mkdir()
    (root / "old" / "draft.tex").write_text("% stale\n", encoding="utf-8")
    (root / "intro.tex").write_text(
        _BODY
        + "\\section{Data}\n"
        + "The sample has N = 100 households. Results are clustered by state.\n"
        + "\\section{Results}\n"
        + "We find 0.42 in Table~\\ref{tab:main}. N = 200.\n"
        "We are the first to show this pattern.\n"
        "See \\ref{missing}.\n"
        r"\cite{ok,ghost}" + "\n",
        encoding="utf-8",
    )
    (root / "tables" / "results.tex").write_text(
        r"\label{tab:main} coefficient 0.41 clustered by county N = 200" + "\n",
        encoding="utf-8",
    )
    (root / "refs.bib").write_text(
        "@article{ok, title={Held}, author={A}, year={2020}, journal={J}}\n"
        "@article{spare, title={Unused}, author={B}, year={2019}, journal={J}}\n",
        encoding="utf-8",
    )
    main = root / "main.tex"
    main.write_text(
        r"\documentclass{article}" + "\n"
        r"\begin{document}" + "\n"
        r"\begin{abstract} We study N = 50 households. \end{abstract}" + "\n"
        r"\input{intro}" + "\n"
        r"\input{tables/results}" + "\n"
        r"% \input{old/draft}" + "\n"
        r"\addbibresource{refs.bib}" + "\n"
        r"\end{document}" + "\n",
        encoding="utf-8",
    )
    return main


def test_strip_tex_comments_and_todo():
    raw = "Keep this. % gone\n100\\% kept\n\\todo{fix me} after"
    live = strip_tex_comments(raw)
    assert "gone" not in live
    assert "100\\%" in live or "100%" in live.replace("\\", "")
    assert "fix me" not in live
    assert "Keep this" in live


def test_include_graph_skips_commented_and_old(tmp_path: Path):
    main = _mini_paper(tmp_path)
    graph = load_tex_graph(main)
    names = {p.name for p in graph.files}
    assert "main.tex" in names
    assert "intro.tex" in names
    assert "results.tex" in names
    assert "draft.tex" not in names
    assert any(p.name == "refs.bib" for p in graph.bibs)
    assert any(p.name == "results.tex" for p in graph.tables)


def test_extract_tex_follows_includes(tmp_path: Path):
    main = _mini_paper(tmp_path)
    doc = extract_path(main)
    assert doc.format == "tex"
    assert doc.finding == "ok"
    assert "difference in differences" in doc.text
    assert "0.41" in doc.text
    assert "stale" not in doc.text
    assert doc.source_path.endswith("main.tex")


def test_tex_checkers_on_include_graph(cfg, tmp_path: Path):
    main = _mini_paper(tmp_path)
    pack = build_peer_review(cfg, file_path=main, offline=True, stage_uploads=True)
    codes = {f["code"] for f in pack["findings"] if not f.get("dismissed")}
    assert "dangling_ref" in codes
    assert "text_table_mismatch" in codes
    assert "sample_drift" in codes
    assert "spec_text_mismatch" in codes
    assert "unverified_priority" in codes
    assert "cite_not_in_bibliography" in codes
    details = " ".join(f["detail"] for f in pack["findings"] if f["code"] == "cite_not_in_bibliography")
    assert "ghost" in details


def test_tex_checkers_skip_non_tex(cfg, tmp_path: Path):
    src = tmp_path / "draft.md"
    src.write_text(
        "We are the first to show this with enough letters to pass extract minimum.\n"
        "N = 12. See 0.42 elsewhere.\n",
        encoding="utf-8",
    )
    pack = build_peer_review(cfg, file_path=src, offline=True)
    codes = {f["code"] for f in pack["findings"]}
    assert "text_table_mismatch" not in codes
    assert "dangling_ref" not in codes


def test_duplicate_label(cfg, tmp_path: Path):
    main = tmp_path / "main.tex"
    main.write_text(
        r"\documentclass{article}" + "\n"
        r"\begin{document}" + "\n"
        + _BODY
        + r"See \label{dup} and again \label{dup}." + "\n"
        r"\end{document}" + "\n",
        encoding="utf-8",
    )
    pack = build_peer_review(cfg, file_path=main, offline=True)
    codes = {f["code"] for f in pack["findings"] if not f.get("dismissed")}
    assert "duplicate_label" in codes


def test_beamer_flagged_and_missing_input_skipped(tmp_path: Path):
    talk = tmp_path / "talk.tex"
    talk.write_text(
        r"\documentclass{beamer}" + "\n"
        r"\begin{document}Frame text here.\end{document}" + "\n",
        encoding="utf-8",
    )
    graph = load_tex_graph(talk)
    assert "beamer" in graph.skipped
    paper = tmp_path / "paper.tex"
    paper.write_text(
        r"\documentclass{article}\begin{document}\input{nope}" + "\n"
        + _BODY
        + r"\end{document}" + "\n",
        encoding="utf-8",
    )
    g2 = load_tex_graph(paper)
    assert any(s.startswith("missing:") for s in g2.skipped)
    assert "nope.tex" not in {p.name for p in g2.files}


def test_findings_from_comments_requires_quote_or_grounded_detail():
    hay = "methods used a cluster of schools in the sample."
    stats: dict[str, int] = {}
    empty = findings_from_comments(
        [{"code": "z", "detail": "quantum bananas invented elsewhere"}],
        hay=hay,
        reviewer_id="t",
        stats=stats,
    )
    assert empty == []
    assert stats["dropped_ungrounded"] == 1
    kept = findings_from_comments(
        [{"code": "z", "detail": "cluster of schools needs a caveat"}],
        hay=hay,
        reviewer_id="t",
    )
    assert [r.code for r in kept] == ["z"]
    assert kept[0].extra.get("unverified") is True


def test_quote_in_excerpt_collapses_whitespace():
    hay = "the  experiment   shows a result"
    assert quote_in_excerpt("the experiment shows", hay)
    assert not quote_in_excerpt("invented span here", hay)


def test_discipline_lane_keeps_grounded_quote(cfg, tmp_path, monkeypatch):
    import json

    def fake_chat(_client, request, **_kwargs):
        return json.dumps(
            {
                "summary": "The design is a difference in differences.",
                "comments": [
                    {
                        "code": "discipline_causal",
                        "quote": "difference in differences",
                        "detail": "Do not upgrade this design into a causal claim.",
                    }
                ],
                "questions": ["What would change the conclusion?"],
            }
        )

    monkeypatch.setattr("paperful.llm.client.chat", fake_chat)
    src = tmp_path / "draft.md"
    src.write_text(
        "This paper uses a difference in differences design with enough letters. "
        "We report household outcomes in the sample.\n",
        encoding="utf-8",
    )
    pack = build_peer_review(
        cfg,
        file_path=src,
        offline=True,
        lanes=("discipline",),
        llm_client=type("C", (), {"provider": "stub"})(),
    )
    assert pack["llm"]["lanes"] == ["discipline"]
    assert pack["llm"]["mode"] == "discipline"
    codes = {f["code"] for f in pack["findings"] if f.get("source") == "llm"}
    assert "discipline_causal" in codes
    assert "author_question" in codes


def test_findings_from_comments_drops_ungrounded_and_dupes():
    hay = "methods used a cluster of schools in the sample."
    stats: dict[str, int] = {}
    rows = findings_from_comments(
        [
            {
                "code": "x",
                "quote": "cluster of schools",
                "detail": "Check the clustering unit in methods.",
            },
            {
                "code": "x",
                "quote": "cluster of schools",
                "detail": "Repeat of the same span.",
            },
            {
                "code": "y",
                "quote": "this quote is not in the excerpt at all",
                "detail": "Should drop even if methods and sample appear.",
            },
        ],
        hay=hay,
        reviewer_id="t",
        stats=stats,
    )
    assert [r.code for r in rows] == ["x"]
    assert stats["dropped_ungrounded"] == 1
    assert stats["collapsed_dupes"] == 1


def test_peer_review_cli_accepts_tex_file(cfg, tmp_path, monkeypatch):
    import json

    from typer.testing import CliRunner

    from paperful.cli import app

    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text(
        f'email = "t@example.org"\nout_dir = "{cfg.out_dir}"\nstate_dir = "{cfg.state_dir}"\n',
        encoding="utf-8",
    )
    src = tmp_path / "main.tex"
    src.write_text(
        r"\documentclass{article}" + "\n"
        r"\begin{document}" + "\n"
        + _BODY
        + r"\end{document}" + "\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("PAPERFUL_OFFLINE", "1")
    runner = CliRunner()
    help_out = runner.invoke(app, ["peer-review", "--help"])
    assert help_out.exit_code == 0
    assert "tex" in help_out.stdout.lower()
    ok = runner.invoke(
        app,
        [
            "peer-review",
            "--file",
            str(src),
            "--config",
            str(cfg_path),
            "--format",
            "json",
        ],
    )
    assert ok.exit_code == 0, ok.output
    body = json.loads(ok.stdout)
    assert body["command"] == "peer-review"
    assert body["summary"]["findings"] >= 1
