"""Cite-render Phase 1: CSL slug, dependent parent, Pandoc assembly."""

from __future__ import annotations

from pathlib import Path

from paperful.factory.cite_render import (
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
        f"<!-- {BANNER} -->\n\nHello [@GOLDHOLD, p. 1].\n",
        encoding="utf-8",
    )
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
        csl=str(gold / "apa-mini.csl"),
    )
    assert result.skipped == "" or result.styled_path is not None
