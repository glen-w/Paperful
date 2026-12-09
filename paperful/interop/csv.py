"""Bibliographic CSV / TSV interchange (Zotero export, included.csv, DOI lists)."""

from __future__ import annotations

import csv
import io
import re
from typing import Any

from .bibtex import _person
from ..identity import publication_year
from ..resolve import normalize_doi

CSV_FIELDS = (
    "title",
    "doi",
    "year",
    "authors",
    "journal",
    "url",
    "abstract",
    "isbn",
    "item_type",
)

_ALIASES: dict[str, frozenset[str]] = {
    "doi": frozenset({"doi", "digital object identifier", "do", "dc.identifier.doi"}),
    "title": frozenset(
        {
            "title",
            "article title",
            "item title",
            "document title",
            "ti",
            "t1",
            "name",
        }
    ),
    "year": frozenset(
        {
            "year",
            "publication year",
            "published year",
            "year published",
            "date",
            "py",
            "y1",
        }
    ),
    "abstract": frozenset({"abstract", "abstract note", "ab", "summary"}),
    "url": frozenset({"url", "link", "uris", "uri", "l3"}),
    "isbn": frozenset({"isbn"}),
    "authors": frozenset({"author", "authors", "creator", "creators", "au", "a1"}),
    "journal": frozenset(
        {
            "publication title",
            "journal",
            "source",
            "venue",
            "publication",
            "journal title",
        }
    ),
    "item_type": frozenset({"item type", "type", "ty", "document type"}),
}

_DOI_URL = re.compile(r"https?://(?:dx\.)?doi\.org/", re.I)


def parse_csv(text: str, *, dialect: str | None = None) -> list[dict[str, Any]]:
    sample = text.lstrip("\ufeff")
    if not sample.strip():
        return []
    chosen = dialect or _sniff(sample)
    reader = csv.DictReader(io.StringIO(sample), dialect=chosen)
    if reader.fieldnames is None:
        return []
    index = _header_index(reader.fieldnames)
    records: list[dict[str, Any]] = []
    for raw in reader:
        if not raw:
            continue
        rec = _from_row(raw, index)
        if rec.get("title") or rec.get("doi"):
            records.append(rec)
    return records


def records_to_csv(records: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(CSV_FIELDS), extrasaction="ignore")
    writer.writeheader()
    for rec in records:
        authors = " and ".join(
            _creator_csv(c) for c in rec.get("creators") or [] if isinstance(c, dict)
        )
        writer.writerow(
            {
                "title": rec.get("title") or "",
                "doi": rec.get("doi") or "",
                "year": rec.get("year") or rec.get("date") or "",
                "authors": authors,
                "journal": rec.get("publication_title") or "",
                "url": rec.get("url") or "",
                "abstract": rec.get("abstract") or "",
                "isbn": rec.get("isbn") or "",
                "item_type": rec.get("item_type") or "",
            }
        )
    return buf.getvalue()


def _sniff(sample: str) -> str:
    header = sample.splitlines()[0] if sample else ""
    try:
        dialect = csv.Sniffer().sniff(header[:4096], delimiters=",\t;")
        if dialect.delimiter in {",", "\t", ";"}:
            return dialect
    except csv.Error:
        pass
    if header.count("\t") > header.count(","):
        return "excel-tab"
    return "excel"


def _header_index(fieldnames: list[str | None]) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in fieldnames:
        if not raw:
            continue
        lowered = raw.strip().lower()
        for dest, aliases in _ALIASES.items():
            if dest in out:
                continue
            if lowered in aliases:
                out[dest] = raw
    return out


def _cell(row: dict[str, Any], index: dict[str, str], key: str) -> str:
    src = index.get(key)
    if not src:
        return ""
    return str(row.get(src) or "").strip()


def _from_row(row: dict[str, Any], index: dict[str, str]) -> dict[str, Any]:
    doi_raw = _cell(row, index, "doi") or _cell(row, index, "url")
    doi = normalize_doi(_DOI_URL.sub("", doi_raw)) or ""
    year = publication_year(_cell(row, index, "year"))
    authors = _cell(row, index, "authors")
    creators = [_person(part, "author") for part in _split_authors(authors)]
    isbn = _cell(row, index, "isbn")
    extra = f"ISBN: {isbn}" if isbn else ""
    return {
        "item_type": _cell(row, index, "item_type") or "journalArticle",
        "title": _cell(row, index, "title"),
        "creators": [c for c in creators if c.get("lastName")],
        "date": str(year or _cell(row, index, "year") or ""),
        "year": year,
        "publication_title": _cell(row, index, "journal"),
        "doi": doi or None,
        "url": _cell(row, index, "url") or None,
        "abstract": _cell(row, index, "abstract"),
        "extra": extra,
        "isbn": isbn or None,
        "tags": [],
        "notes": [],
        "pdfs": [],
        "collection_paths": [],
    }


def _split_authors(raw: str) -> list[str]:
    text = (raw or "").strip()
    if not text:
        return []
    if " and " in text.lower():
        return [
            p.strip() for p in re.split(r"\s+and\s+", text, flags=re.I) if p.strip()
        ]
    if ";" in text:
        return [p.strip() for p in text.split(";") if p.strip()]
    if "|" in text:
        return [p.strip() for p in text.split("|") if p.strip()]
    return [text]


def _creator_csv(creator: dict[str, Any]) -> str:
    last = (creator.get("lastName") or creator.get("name") or "").strip()
    first = (creator.get("firstName") or "").strip()
    if last and first:
        return f"{last}, {first}"
    return last
