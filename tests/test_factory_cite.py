"""Cite-render Phase 1: CSL slug, dependent parent, Pandoc assembly."""

from __future__ import annotations

from pathlib import Path

from paperful.factory.cite_render import (
    collapse_nested_doi_links,
    join_citation_clusters,
    load_cited_records,
    render_styled,
    resolve_csl,
    split_draft_for_citeproc,
)
from paperful.factory.gold import write_gold_corpus
from paperful.factory.schemas import BANNER
from tests.test_factory import _cfg, _enable


DEPENDENT = """<?xml version="1.0" encoding="utf-8"?>
<style xmlns="http://purl.org/net/xbiblio/csl" version="1.0" class="in-text">
  <info><id>http://www.zotero.org/styles/child</id></info>
  <link rel="independent-parent" href="http://www.zotero.org/styles/apa-mini"/>
</style>
"""

PARENT = """<?xml version="1.0" encoding="utf-8"?>
<style xmlns="http://purl.org/net/xbiblio/csl" version="1.0" class="in-text">
  <info><id>http://www.zotero.org/styles/apa-mini</id></info>
  <citation><layout><text variable="title"/></layout></citation>
  <bibliography><layout><text variable="title"/></layout></bibliography>
</style>
"""

CSL_M = """<?xml version="1.0"?>
<style xmlns="http://purl.org/net/xbiblio/csl" version="1.1mlz1" class="in-text">
  <info><id>x</id></info>
</style>
"""


class _Resp:
    def __init__(self, text: str, status: int = 200):
        self.text = text
        self.status_code = status


def test_split_preserves_not_read():
    text = f"<!-- {BANNER} -->\n\nBody [@AAAAAAAA, p. 1].\n\n## References\nA\n\n## Not read\nB\n"
    body, refs, tail = split_draft_for_citeproc(text)
    assert "Body" in body
    assert "References" in refs
    assert "Not read" in tail
    assert "Not read" not in body


def test_resolve_csl_refuses_url(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    path, reason = resolve_csl(
        cfg, csl="https://zotero.org/styles/apa", style=None, dest=tmp_path
    )
    assert path is None
    assert reason == "style_url_refused"


def test_resolve_csl_local_file(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    gold = write_gold_corpus(tmp_path / "gold")
    csl = gold / "apa-mini.csl"
    dest = tmp_path / "paper"
    dest.mkdir()
    path, style_id = resolve_csl(cfg, csl=str(csl), style=None, dest=dest)
    assert path is not None and path.is_file()
    assert style_id.endswith(".csl")


def test_dependent_parent_fetch(tmp_path: Path, monkeypatch):
    cfg = _enable(_cfg(tmp_path))

    class _Http:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url):
            if url.endswith("/child"):
                return _Resp(DEPENDENT)
            if url.endswith("/apa-mini"):
                return _Resp(PARENT)
            return _Resp("", 404)

    monkeypatch.setattr("paperful.http.client", lambda **_k: _Http())
    path, reason = resolve_csl(cfg, csl=None, style="child", dest=tmp_path / "paper")
    assert path is not None
    assert reason in {"apa-mini", "child"}
    assert path.is_file()


def test_csl_m_refused(tmp_path: Path, monkeypatch):
    cfg = _enable(_cfg(tmp_path))

    class _Http:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url):
            del url
            return _Resp(CSL_M)

    monkeypatch.setattr("paperful.http.client", lambda **_k: _Http())
    path, reason = resolve_csl(cfg, csl=None, style="weird", dest=tmp_path / "paper")
    assert path is None
    assert reason == "csl_m_unsupported"


def test_render_styled_mocked_pandoc(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    gold = write_gold_corpus(tmp_path / "gold")
    paper = tmp_path / "state" / "factory" / "run1" / "paper"
    paper.mkdir(parents=True)
    (paper / "draft.md").write_text(
        f"<!-- {BANNER} -->\n\nHello [@GOLDHOLD, p. 1].\n\n## Not read\nGOLDUNRD\n",
        encoding="utf-8",
    )

    def runner(args, **_k):
        out = Path(args[-1])
        out.write_text(
            "Hello (Gold, 2020).\n\n# References\n\nGold 2020.\n", encoding="utf-8"
        )
        return type("R", (), {"returncode": 0})()

    result = render_styled(
        cfg,
        factory_id="run1",
        records={
            "GOLDHOLD": {"title": "Held", "year": 2020, "doi": "10.1000/gold.hold"}
        },
        csl=str(gold / "apa-mini.csl"),
        runner=runner,
    )
    assert result.styled_path is not None
    body = result.styled_path.read_text(encoding="utf-8")
    assert BANNER in body
    assert "Not read" in body
    assert "pandoc-citeproc" in body
    refs = (paper / "refs.json").read_text(encoding="utf-8")
    assert "GOLDHOLD" in refs
    assert "GOLDUNRD" not in refs


def test_load_cited_falls_back_to_mirror(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    gold = write_gold_corpus(tmp_path / "gold")
    cfg.out_dir = gold / "out"
    loaded = load_cited_records(cfg, ["GOLDHOLD"])
    assert loaded["GOLDHOLD"]["title"]


def test_pandoc_real_if_installed(tmp_path: Path):
    import shutil

    if not shutil.which("pandoc"):
        return
    cfg = _enable(_cfg(tmp_path))
    gold = write_gold_corpus(tmp_path / "gold")
    paper = tmp_path / "state" / "factory" / "runp" / "paper"
    paper.mkdir(parents=True)
    (paper / "draft.md").write_text(
        f"<!-- {BANNER} -->\n\n# Review Title\n\n## Section One\n\n"
        "Hello [@GOLDHOLD, p. 1].\n\n"
        "(2024) suggest trade-offs in design [@GOLDHOLD, p. 2].\n\n"
        "## References\n\n- Gold (2020). Held claims. [GOLDHOLD]\n",
        encoding="utf-8",
    )
    for csl_name, expect_sub in [
        ("apa-mini.csl", "(Gold, 2020)"),
        ("numbered-mini.csl", "(1)"),
    ]:
        result = render_styled(
            cfg,
            factory_id="runp",
            records={
                "GOLDHOLD": {
                    "title": "Held claims",
                    "year": 2020,
                    "creators": [{"family": "Gold", "given": "Ada"}],
                }
            },
            csl=str(gold / csl_name),
        )
        assert result.skipped == ""
        assert result.styled_path is not None and result.styled_path.is_file()
        painted = result.styled_path.read_text(encoding="utf-8")
        assert "[@GOLDHOLD" not in painted
        assert expect_sub in painted
        assert "## References" in painted
        assert "(2024) suggest trade-offs" in painted
        assert "(2025)" not in painted
        ref_tail = painted.split("## References", 1)[1]
        assert "Held claims" in ref_tail or "Gold" in ref_tail


def test_post_cite_contract_gate_quarantines_broken_styled_and_marks_degraded(
    tmp_path: Path, monkeypatch
) -> None:
    import json
    from rich.console import Console

    from paperful.factory.contract import verify_factory_output
    from paperful.factory_cmd import run_factory
    from tests.test_factory import _collect_hooks, _two_options

    cfg = _enable(_cfg(tmp_path))
    gold = write_gold_corpus(tmp_path / "gold")
    monkeypatch.setattr("paperful.cli_runtime._cfg", lambda _p: cfg)

    def _broken_cite_runner(cmd, **_kw):
        out_idx = cmd.index("-o") + 1
        Path(cmd[out_idx]).write_text(
            f"<!-- {BANNER} -->\n\n# Broken\n\nStill raw [@AAAAAAAA, p. 1].\n\n## References\n",
            encoding="utf-8",
        )
        return type("R", (), {"returncode": 0})()

    run_factory(
        Console(),
        prompt=["ocean"],
        collection=["Demo"],
        config=None,
        fmt="text",
        gates="none",
        csl=str(gold / "apa-mini.csl"),
        hooks=_collect_hooks(),
        propose=lambda _c: _two_options(),
        retrieve=lambda _q, _keys: [
            {"item_key": "AAAAAAAA", "pages": "p. 1", "text": "held 12 interviews"}
        ],
        complete=lambda _p: "Twelve interviews were coded [@AAAAAAAA, p. 1].",
        finish_steps={},
        records={"AAAAAAAA": {"title": "Held", "year": 2020, "doi": "10.1/a"}},
        cite_runner=_broken_cite_runner,
        retrieved_keys={"AAAAAAAA"},
        methods_passages=True,
    )
    run_root = next((tmp_path / "state" / "factory").iterdir())
    paper = run_root / "paper"
    assert (paper / "draft.md").is_file()
    assert not (paper / "draft.styled.md").exists()
    notes_txt = (paper / "notes.md").read_text(encoding="utf-8")
    assert "citeproc_contract_failed:" in notes_txt
    telemetry = json.loads((paper / "telemetry.json").read_text(encoding="utf-8"))
    assert "citeproc_contract_failed" in telemetry["degraded"]
    assert verify_factory_output(run_root) == []


def test_render_styled_strips_abstract_and_body_locators_from_citeproc_input(
    tmp_path: Path,
):
    cfg = _cfg(tmp_path)
    fid = "20261130T080000Z-locstrip"
    paper = cfg.state_dir / "factory" / fid / "paper"
    paper.mkdir(parents=True)
    csl_file = tmp_path / "num.csl"
    csl_file.write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<style xmlns="http://purl.org/net/xbiblio/csl" version="1.0" class="in-text">
  <info><id>http://www.zotero.org/styles/num-mini</id></info>
  <citation><layout prefix="[" suffix="]" delimiter=", "><text variable="citation-number"/><text variable="locator" prefix=", p. "/></layout></citation>
  <bibliography><layout><text variable="citation-number" prefix="[" suffix="] "/><text variable="title"/></layout></bibliography>
</style>
""",
        encoding="utf-8",
    )
    raw_draft = (
        f"<!-- {BANNER} -->\n\n# Title\n\n## Intro\n\n"
        "Writing in 2020, Humphries proposed a tiered approach [@KI32H3P3, abstract]. "
        "A second claim rests on full text [@KI32H3P3, body].\n\n"
        "## References\n\n- Humphries (2020) Tiered approach. [KI32H3P3]\n"
    )
    (paper / "draft.md").write_text(raw_draft, encoding="utf-8")

    import subprocess as _sp

    captured_in: list[str] = []

    def _inspect_runner(cmd: list[str], **_kw: object) -> _sp.CompletedProcess[str]:
        in_idx = cmd.index("-o") - 1
        cite_in_txt = Path(cmd[in_idx]).read_text(encoding="utf-8")
        captured_in.append(cite_in_txt)
        out_path = Path(cmd[cmd.index("-o") + 1])
        out_path.write_text(
            "# Title\n\n## Intro\n\nWriting in 2020, Humphries proposed a tiered approach [1]. "
            "A second claim rests on full text [1].\n\n## References\n\n[1] Tiered approach\n",
            encoding="utf-8",
        )
        return _sp.CompletedProcess(cmd, 0, "", "")

    res = render_styled(
        cfg,
        factory_id=fid,
        records={"KI32H3P3": {"title": "Tiered approach", "year": 2020}},
        csl=str(csl_file),
        runner=_inspect_runner,
    )
    assert res.skipped == ""
    assert captured_in and "[@KI32H3P3]" in captured_in[0]
    assert "abstract" not in captured_in[0]
    assert "body]" not in captured_in[0]
    # Canonical draft.md retains provenance locators untouched.
    assert "[@KI32H3P3, abstract]" in (paper / "draft.md").read_text(encoding="utf-8")


def test_wave3_grey_lit_csl_sanitizer_and_pandoc_render(tmp_path: Path) -> None:
    """Wave 3: HTML entities, underscore filenames, SEO pipe suffixes, and embedded parenthetical years sanitize cleanly."""
    import shutil as sh

    from paperful.factory.cite_render import (
        clean_author_label,
        clean_record_title,
        refs_from_records,
        render_styled,
    )

    records = {
        "ODIL2025": {
            "title": "Clearing-House Interoperability",
            "publication_title": "Ocean Development &amp; International Law",
            "year": 2025,
            "creators": [{"lastName": "Gaebel", "firstName": "C."}],
        },
        "SUMM2025": {
            "title": "Summary_Session 1_Basic Functions Across the Agreement",
            "year": 2025,
            "publisher": "UN DOALOS",
        },
        "UNSW2026": {
            "item_type": "webpage",
            "title": "Supporting the Coherence of the BBNJ Clearing-House Mechanism | Centre for Sustainable Development Reform - UNSW SYDNEY",
            "year": 2026,
            "url": "https://example.org/chm-coherence",
        },
        "PREP2025": {
            "item_type": "report",
            "title": "Prep Com Deep Dive — Overall briefing (April 2025)",
            "publisher": "High Seas Alliance",
        },
    }
    csl_rows = {
        r["id"]: r
        for r in refs_from_records(
            records, ["ODIL2025", "SUMM2025", "UNSW2026", "PREP2025"]
        )
    }
    assert (
        csl_rows["ODIL2025"]["container-title"]
        == "Ocean Development & International Law"
    )
    assert (
        csl_rows["SUMM2025"]["title"]
        == "Summary Session 1 Basic Functions Across the Agreement"
    )
    assert (
        csl_rows["UNSW2026"]["title"]
        == "Supporting the Coherence of the BBNJ Clearing-House Mechanism"
    )
    assert csl_rows["UNSW2026"]["author"] == [
        {"literal": "Centre for Sustainable Development Reform - UNSW SYDNEY"}
    ]
    assert (
        clean_author_label(records["UNSW2026"], key="UNSW2026")
        == "Centre for Sustainable Development Reform - UNSW SYDNEY"
    )
    assert csl_rows["PREP2025"]["issued"] == {"date-parts": [[2025]]}
    assert "(April 2025)" not in csl_rows["PREP2025"]["title"]
    assert (
        clean_record_title(records["SUMM2025"]["title"])
        == "Summary Session 1 Basic Functions Across the Agreement"
    )

    if sh.which("pandoc"):
        cfg = _cfg(tmp_path)
        fid = "20261130T090000Z-w3grey"
        paper = cfg.state_dir / "factory" / fid / "paper"
        paper.mkdir(parents=True)
        csl_file = tmp_path / "num-full.csl"
        csl_file.write_text(
            """<?xml version="1.0" encoding="utf-8"?>
<style xmlns="http://purl.org/net/xbiblio/csl" version="1.0" class="in-text">
  <info><id>http://www.zotero.org/styles/num-full</id></info>
  <citation><layout prefix="[" suffix="]" delimiter=", "><text variable="citation-number"/></layout></citation>
  <bibliography><layout suffix="."><text variable="citation-number" prefix="[" suffix="] "/><names variable="author" suffix=", "/><text variable="title" suffix=", "/><text variable="container-title" text-case="title" suffix=", "/><date variable="issued"><date-part name="year"/></date></layout></bibliography>
</style>
""",
            encoding="utf-8",
        )
        (paper / "draft.md").write_text(
            f"<!-- {BANNER} -->\n\n# Grey Check\n\n## Findings\n\n"
            "First [@ODIL2025, p. 2]. Second [@SUMM2025, p. 1]. "
            "Third [@UNSW2026, abstract]. Fourth [@PREP2025, p. 3].\n\n"
            "## References\n\n- Gaebel (2025) [ODIL2025]\n",
            encoding="utf-8",
        )
        res = render_styled(cfg, factory_id=fid, records=records, csl=str(csl_file))
        assert res.styled_path is not None
        rendered = res.styled_path.read_text(encoding="utf-8")
        assert "&Amp;" not in rendered
        assert "&amp;" not in rendered
        assert "Ocean Development & International Law" in rendered
        assert "Summary_Session" not in rendered
        assert "Centre for Sustainable Development Reform - UNSW SYDNEY" in rendered
        assert "2025." in rendered
        assert "n.d." not in rendered


def test_join_clusters_and_collapse_nested_dois():
    joined = join_citation_clusters(
        "General point [@AAAAAAAA, p. 1] [@BBBBBBBB, p. 4]. One [@CCCCCCCC, p. 2]."
    )
    assert "[@AAAAAAAA, p. 1; @BBBBBBBB, p. 4]." in joined
    assert "[@CCCCCCCC, p. 2]." in joined
    nested = (
        "https://doi.org/[10.1007/978-3-031-72100-7_15]"
        "(https://doi.org/10.1007/978-3-031-72100-7_15)"
    )
    collapsed = collapse_nested_doi_links(nested)
    assert collapsed == "<https://doi.org/10.1007/978-3-031-72100-7_15>"
    assert "https://doi.org/[" not in collapsed

