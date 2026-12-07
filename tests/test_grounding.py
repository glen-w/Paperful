"""Disk-first PDF page text, including RAG extract cache."""

from __future__ import annotations

from pathlib import Path

from tests.conftest import make_item
from paperful.config import Config
from paperful.grounding import pdf_pages_for
from paperful.rag.extract import TEXT_SCHEMA, file_sha256, text_cache_path
from paperful.store import write_json


def _blank_pdf(path: Path) -> Path:
    from pypdf import PdfWriter

    path.parent.mkdir(parents=True, exist_ok=True)
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.write(path)
    return path


def test_pdf_pages_for_uses_rag_text_cache(cfg: Config, tmp_path: Path, monkeypatch):
    pdf = _blank_pdf(tmp_path / "out" / "KEY1.pdf")
    item = make_item(key="KEY1", pdf_path=str(pdf), has_pdf=True)
    write_json(
        text_cache_path(cfg, "KEY1"),
        {
            "schema": TEXT_SCHEMA,
            "key": "KEY1",
            "sha256": file_sha256(pdf),
            "parser": "hybrid",
            "parser_version": 1,
            "pages": ["cached hybrid text"],
        },
    )

    def boom(self, _path):
        raise AssertionError("light parser should not run when cache matches")

    monkeypatch.setattr("paperful.rag.extract.LightParser.pages", boom)
    assert pdf_pages_for(cfg, item, None, None) == ["cached hybrid text"]


def test_pdf_pages_for_falls_back_when_cache_sha_differs(
    cfg: Config, tmp_path: Path, monkeypatch
):
    pdf = _blank_pdf(tmp_path / "out" / "KEY1.pdf")
    item = make_item(key="KEY1", pdf_path=str(pdf), has_pdf=True)
    write_json(
        text_cache_path(cfg, "KEY1"),
        {
            "schema": TEXT_SCHEMA,
            "key": "KEY1",
            "sha256": "other-file",
            "parser": "hybrid",
            "parser_version": 1,
            "pages": ["stale"],
        },
    )
    monkeypatch.setattr(
        "paperful.rag.extract.LightParser.pages",
        lambda self, _path: ["from pdf"],
    )
    assert pdf_pages_for(cfg, item, None, None) == ["from pdf"]
