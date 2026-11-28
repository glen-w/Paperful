"""Checked-in gold tiny corpus for factory contract and live sweeps."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..fsio import atomic_write_text
from ..store import ITEM_SCHEMA

GOLD_COLLECTION = "GoldDemo"
HELD_KEYS = ("GOLDHOLD", "GOLDMTDS", "GOLDCLMS", "GOLDNUMS")
ABSTRACT_KEY = "GOLDABST"
UNREAD_KEY = "GOLDUNRD"
ALL_KEYS = (*HELD_KEYS, ABSTRACT_KEY, UNREAD_KEY)

_ITEMS: tuple[dict[str, Any], ...] = (
    {
        "item_key": "GOLDHOLD",
        "title": "Held claims in ocean governance",
        "year": 2020,
        "doi": "10.1000/gold.hold",
        "abstract": "Page one states that 12 interviews were coded in 2020.",
        "pages": [
            "Twelve interviews were coded in 2020. Methods used thematic analysis.",
            "Findings rest on held transcripts. The sample size was 12.",
        ],
    },
    {
        "item_key": "GOLDMTDS",
        "title": "Methodology of qualitative synthesis",
        "year": 2018,
        "doi": "10.1000/gold.methods",
        "abstract": "Methodology section describes double coding of transcripts.",
        "pages": [
            "Methodology. Double coding of transcripts improved reliability.",
            "Inter-rater agreement reached 0.81 on the second pass.",
        ],
    },
    {
        "item_key": "GOLDCLMS",
        "title": "Claims about interview synthesis",
        "year": 2019,
        "doi": "10.1000/gold.claims",
        "abstract": "Thematic analysis can be rigorous when audit trails are kept.",
        "pages": [
            "Thematic analysis can be rigorous when audit trails are kept.",
            "Researchers stored memos beside the codebook.",
        ],
    },
    {
        "item_key": "GOLDNUMS",
        "title": "Numbers in a small qualitative study",
        "year": 2021,
        "doi": "10.1000/gold.nums",
        "abstract": "The study reports 12 interviews and 4 themes.",
        "pages": [
            "The study reports 12 interviews and 4 themes.",
            "No theme was supported by fewer than 3 participants.",
        ],
    },
    {
        "item_key": "GOLDABST",
        "title": "Abstract-only record without a PDF",
        "year": 2017,
        "doi": "10.1000/gold.abstract",
        "abstract": "This abstract-only item has no PDF on disk.",
        "pages": (),
    },
    {
        "item_key": "GOLDUNRD",
        "title": "Unread missing PDF",
        "year": 2016,
        "doi": "10.1000/gold.unread",
        "abstract": "Listed as unread; no page cites allowed.",
        "pages": (),
    },
)


def fixture_root() -> Path:
    return (
        Path(__file__).resolve().parents[2]
        / "tests"
        / "fixtures"
        / "factory_gold_corpus"
    )


def record_for(item: dict[str, Any]) -> dict[str, Any]:
    key = str(item["item_key"])
    return {
        "schema": ITEM_SCHEMA,
        "item_key": key,
        "item_type": "journalArticle",
        "version": 1,
        "date_added": "2020-01-01T00:00:00Z",
        "date_modified": "2020-01-01T00:00:00Z",
        "title": item["title"],
        "creators": [{"firstName": "Ada", "lastName": "Gold"}],
        "year": item["year"],
        "date": str(item["year"]),
        "publication_title": "Gold Journal",
        "doi": item["doi"],
        "library_doi": item["doi"],
        "doi_source": "library",
        "doi_verified": True,
        "pdf_doi": item["doi"] if item["pages"] else None,
        "arxiv_id": None,
        "pmid": None,
        "url": f"https://example.org/{key}",
        "extra": "",
        "abstract": item["abstract"],
        "tags": [],
        "relations": {},
        "fields": {"pages": "1-2", "volume": "1"},
        "collections": [{"key": None, "path": GOLD_COLLECTION}],
        "collection_paths": [GOLD_COLLECTION],
        "attachments": [],
        "fetch": None,
        "notes": [],
    }


def write_pdf(path: Path, pages: list[str]) -> None:
    objects: list[bytes] = []
    # obj 1 catalog, 2 pages, 3 font, then page/content pairs
    font_id = 3
    next_id = 4
    page_ids: list[int] = []
    content_ids: list[int] = []
    for text in pages:
        page_ids.append(next_id)
        content_ids.append(next_id + 1)
        next_id += 2
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{i} 0 R" for i in page_ids)
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for text, cid in zip(pages, content_ids):
        safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 12 Tf 72 720 Td ({safe}) Tj ET".encode("latin-1", "replace")
        objects.append(
            (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Contents {cid} 0 R /Resources << /Font << /F1 {font_id} 0 R >> >> >>"
            ).encode()
        )
        objects.append(
            f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream"
        )
    # Rebuild in id order: we appended catalog, pages, font, then pairs matching page_ids order.
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{i} 0 obj\n".encode())
        out.extend(body)
        out.extend(b"\nendobj\n")
    xref_at = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode())
    out.extend(
        (
            f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_at}\n%%EOF\n"
        ).encode()
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(out))


def write_gold_corpus(root: Path | None = None) -> Path:
    dest = Path(root or fixture_root())
    dest.mkdir(parents=True, exist_ok=True)
    out = dest / "out" / GOLD_COLLECTION
    for item in _ITEMS:
        folder = out / f"{item['title'][:40]} -- {item['item_key']}"
        folder.mkdir(parents=True, exist_ok=True)
        atomic_write_text(
            folder / "record.json",
            __import__("json").dumps(record_for(item), indent=2) + "\n",
        )
        pages = list(item["pages"] or [])
        if pages:
            write_pdf(folder / "paper.pdf", pages)
    _write_csl(dest / "apa-mini.csl", numbered=False)
    _write_csl(dest / "numbered-mini.csl", numbered=True)
    atomic_write_text(
        dest / "README.md",
        "Gold tiny corpus for factory contract tests. Synthetic items only.\n",
    )
    return dest


def _write_csl(path: Path, *, numbered: bool) -> None:
    if numbered:
        layout = (
            "<bibliography>\n"
            "  <layout>\n"
            '    <text variable="citation-number" suffix=". "/>\n'
            '    <text variable="title"/>\n'
            "  </layout>\n"
            "</bibliography>\n"
        )
        cite = (
            "<citation>\n"
            '  <layout prefix="(" suffix=")" delimiter="; ">\n'
            '    <text variable="citation-number"/>\n'
            "  </layout>\n"
            "</citation>\n"
        )
        class_attr = 'class="in-text"'
        info_id = "numbered-mini"
    else:
        layout = (
            "<bibliography>\n"
            "  <layout>\n"
            '    <names variable="author"><name/></names>\n'
            '    <date variable="issued" prefix=" (" suffix="). ">'
            '<date-part name="year"/></date>\n'
            '    <text variable="title"/>\n'
            "  </layout>\n"
            "</bibliography>\n"
        )
        cite = (
            "<citation>\n"
            '  <layout prefix="(" suffix=")" delimiter="; ">\n'
            '    <names variable="author"><name form="short"/></names>\n'
            '    <date variable="issued" prefix=", "><date-part name="year"/></date>\n'
            "  </layout>\n"
            "</citation>\n"
        )
        class_attr = 'class="in-text"'
        info_id = "apa-mini"
    xml = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        f'<style xmlns="http://purl.org/net/xbiblio/csl" version="1.0" {class_attr}>\n'
        "<info>\n"
        f"  <title>{info_id}</title>\n"
        f"  <id>http://www.zotero.org/styles/{info_id}</id>\n"
        "</info>\n"
        f"{cite}{layout}"
        "</style>\n"
    )
    atomic_write_text(path, xml)


if __name__ == "__main__":
    write_gold_corpus()
