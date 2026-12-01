"""Phase 1: paint ``draft.styled.md`` after finishing. Canonical draft stays ``[@key]``."""

from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..config import Config
from ..fsio import atomic_write_json, atomic_write_text
from .schemas import BANNER, factory_dir
from .write import MARKER_RE

RunFn = Callable[..., Any]
_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,80}$")
_ITEM_TYPE_TO_CSL = {
    "journalArticle": "article-journal",
    "book": "book",
    "bookSection": "chapter",
    "conferencePaper": "paper-conference",
    "thesis": "thesis",
    "report": "report",
    "webpage": "webpage",
    "preprint": "article",
    "manuscript": "manuscript",
}
_ZOTERO_STYLE = "https://www.zotero.org/styles/{slug}"
_NS = {"csl": "http://purl.org/net/xbiblio/csl"}
_ESCAPED_NUM_CITE_RE = re.compile(r"\\\[(\d+(?:[\s,;\-–—]+\d+)*)\\\]")
_ESCAPED_PARENS_YEAR_RE = re.compile(r"\\\((\d{4})\\\)")
_EMPTY_LINK_RE = re.compile(r"\[([^\[\]]+)\]\(\)")


@dataclass
class CiteRenderResult:
    styled_path: Path | None
    skipped: str = ""
    engine: str = ""
    style_id: str = ""


def cited_keys(draft: str) -> list[str]:
    keys: list[str] = []
    seen: set[str] = set()
    for match in MARKER_RE.finditer(draft or ""):
        key = match.group("key").strip()
        if key and key not in seen:
            seen.add(key)
            keys.append(key)
    return keys


def refs_from_records(
    records: dict[str, dict[str, Any]], cited: list[str]
) -> list[dict[str, Any]]:
    """CSL-JSON for cited keys only. Uncited library items stay out."""
    out: list[dict[str, Any]] = []
    for key in cited:
        rec = records.get(key) or {}
        out.append(_record_to_csl(key, rec))
    return out


_PLACEHOLDER_CREATORS = frozenset(
    {
        "untitled",
        "unknown",
        "anonymous",
        "none",
        "null",
        "n/a",
        "na",
        "admin",
        "administrator",
        "webmaster",
        "editor",
        "editorial",
        "staff",
        "user",
        "author",
        "root",
        "default",
        "owner",
        "moderator",
        "guest",
        "system",
    }
)
_NON_NAME_SINGLE_TOKENS = frozenset(
    {
        "a",
        "an",
        "the",
        "and",
        "or",
        "of",
        "in",
        "on",
        "for",
        "to",
        "from",
        "with",
        "by",
        "at",
        "into",
        "over",
        "under",
        "based",
        "draft",
        "final",
        "report",
        "briefing",
        "overview",
        "summary",
        "introduction",
        "abstract",
        "chapter",
        "section",
        "page",
        "volume",
        "issue",
        "part",
        "table",
        "figure",
        "appendix",
        "supplement",
        "version",
        "edition",
        "preprint",
        "manuscript",
        "document",
        "article",
        "paper",
        "review",
        "note",
        "notes",
        "english",
        "french",
        "spanish",
        "german",
        "arabic",
        "chinese",
        "russian",
    }
)
_DOC_STAMP_PREFIX_RE = re.compile(
    r"^(?:(?:[A-Za-z]{3,14}\s*\.\s*:\s*[A-Z]{3,18}\s+)"
    r"(?:[A-Za-z]{3,14}\s*\.?\s*:\s*[A-Z]{3,18}\s+)*|"
    r"(?:[A-Za-z]{3,14}\s*:\s*[A-Z]{3,18}\s+){2,4})"
)
_PUB_HEADER_STAMP_RE = re.compile(
    r"^(?:(?:original|research|review|feature|clinical)\s+(?:article|paper|study|report)"
    r"|short\s+communication|brief\s+report)\s+",
    re.I,
)
_DATE_OR_DOI_STAMP_RE = re.compile(
    r"^(?:(?:received|accepted|revised|published(?:\s+online)?)\s*:\s*"
    r"(?:\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}|\d{4}-\d{2}-\d{2})\s+"
    r"|doi\s*:\s*10\.\d{4,9}/\S+\s+)+",
    re.I,
)
_FILE_TAG_PREFIX_RE = re.compile(
    r"^(?:\[?\s*(?:PDF|DOCX?|HTML|EPUB)\s*\]?\s*[:\-–—]?\s+)+",
    re.I,
)
_ORPHAN_COLON_DASH_RE = re.compile(r":\s*[-–—]\s+")
_PAGE_HEADER_PREFIX_RE = re.compile(r"^(?:-\s*)?\d{1,3}\s*[-–—]\s+")
_SEO_PIPE_SUFFIX_RE = re.compile(
    r"^(?P<main>.{18,}?)\s+\|\s+(?P<site>[A-Z][^\n|]{3,90})$"
)
_TITLE_PAREN_YEAR_RE = re.compile(r"\((?:[A-Za-z]{3,9}\s+)?((?:19|20)\d{2})\)")
_TRAILING_PAREN_DATE_RE = re.compile(r"\s*\((?:[A-Za-z]{3,9}\s+)?(?:19|20)\d{2}\)\s*$")


def split_seo_title_suffix(title: str) -> tuple[str, str]:
    """Split ``Title | Institution - Site`` into ``(clean_title, site_label)``."""
    raw = re.sub(r"\s+", " ", html.unescape(title or "")).strip()
    m = _SEO_PIPE_SUFFIX_RE.match(raw)
    if not m:
        return raw, ""
    return m.group("main").strip(), m.group("site").strip()


def clean_record_title(title: str) -> str:
    unescaped = html.unescape(title or "")
    if "_" in unescaped and "http" not in unescaped.lower():
        unescaped = unescaped.replace("_", " ")
    cleaned, _ = split_seo_title_suffix(unescaped)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = re.sub(r"^[\*\u2022]+\s+", "", cleaned)
    cleaned = _PAGE_HEADER_PREFIX_RE.sub("", cleaned).strip()
    cleaned = _FILE_TAG_PREFIX_RE.sub("", cleaned).strip()
    cleaned = _DOC_STAMP_PREFIX_RE.sub("", cleaned).strip()
    cleaned = _PUB_HEADER_STAMP_RE.sub("", cleaned).strip()
    cleaned = _DATE_OR_DOI_STAMP_RE.sub("", cleaned).strip()
    cleaned = _ORPHAN_COLON_DASH_RE.sub(": ", cleaned).strip()
    return re.sub(r"\s{2,}", " ", cleaned)


def _is_garbled_family(family: str, key: str = "", *, given: str = "") -> bool:
    """Structural check for non-author artifacts leaked into creator fields."""
    fam = (family or "").strip()
    giv = (given or "").strip()
    if not fam or not any(ch.isalpha() for ch in fam):
        return True
    if key and fam == key:
        return True
    if re.fullmatch(r"[A-Z0-9]{8}", fam) and any(ch.isdigit() for ch in fam):
        return True
    low = fam.casefold().strip(".,;:()[]{}")
    if (
        "http://" in low
        or "https://" in low
        or "@" in low
        or low.endswith(".pdf")
        or low.startswith("doi:")
    ):
        return True
    if low in _PLACEHOLDER_CREATORS:
        return True
    if not giv and " " not in fam:
        bare = fam.strip("()[]{}")
        if bare.isupper() and len(bare) >= 2:
            return False
        if low in _NON_NAME_SINGLE_TOKENS:
            return True
    return False


_REPO_REPORT_DOI_RE = re.compile(
    r"^10\.(?:5281/zenodo\.|3289/|2139/ssrn\.|2172/|2760/|6084/m9\.figshare)",
    re.I,
)
_REPORT_TITLE_CUE_RE = re.compile(
    r"(?i)\b(?:workshop\s+report|technical\s+report|working\s+paper|"
    r"policy\s+brief|summary\s+for\s+policy[- ]?makers|white\s+paper)\b"
)


def _normalize_person_surname(fam: str, *, has_given: bool) -> str:
    cleaned = (fam or "").strip()
    if not cleaned:
        return ""
    # Preserve institutional acronyms (e.g. GESAMP, IPCC) when there is no given name.
    if (
        not has_given
        and cleaned.isupper()
        and 2 <= len(cleaned) <= 10
        and " " not in cleaned
    ):
        return cleaned
    if (
        has_given
        and cleaned.isupper()
        and len(cleaned) >= 2
        and any(ch.isalpha() for ch in cleaned)
    ):
        return "-".join(part.capitalize() for part in cleaned.split("-"))
    return cleaned


def _record_to_csl(key: str, rec: dict[str, Any]) -> dict[str, Any]:
    item_type = str(rec.get("item_type") or rec.get("type") or "")
    raw_title = str(rec.get("title") or "")
    _, seo_site = split_seo_title_suffix(raw_title)
    cleaned_title = clean_record_title(raw_title)
    year = rec.get("year")
    extracted_from_title = False
    if not year:
        date_str = str(rec.get("date") or "").strip()
        dm = re.search(r"\b((?:19|20)\d{2})\b", date_str)
        if dm:
            year = int(dm.group(1))
    if not year:
        tm = _TITLE_PAREN_YEAR_RE.search(html.unescape(raw_title))
        if tm:
            year = int(tm.group(1))
            extracted_from_title = True
    issued: dict[str, Any] = {}
    if year:
        try:
            issued = {"date-parts": [[int(year)]]}
        except (TypeError, ValueError):
            issued = {}
    if extracted_from_title and issued:
        stripped_title = _TRAILING_PAREN_DATE_RE.sub("", cleaned_title).strip()
        if stripped_title:
            cleaned_title = stripped_title
    container = html.unescape(
        str(rec.get("publication_title") or rec.get("container-title") or "")
    ).strip()
    book_title = html.unescape(
        str(rec.get("book_title") or rec.get("collection-title") or "")
    ).strip()
    if not container and book_title:
        container = book_title
    publisher = html.unescape(
        str(rec.get("publisher") or rec.get("institution") or "")
    ).strip()
    if seo_site and not publisher and not container:
        publisher = seo_site
    authors: list[dict[str, str]] = _authors(rec, key=key)
    if not authors and seo_site and not _is_garbled_family(seo_site, key):
        authors = [{"literal": seo_site}]
    doi_val = str(rec.get("doi") or rec.get("DOI") or "").strip()
    csl_type = str(
        rec.get("type") or _ITEM_TYPE_TO_CSL.get(item_type, "article-journal")
    )
    if csl_type == "article-journal" and not container:
        if _REPO_REPORT_DOI_RE.match(doi_val) or _REPORT_TITLE_CUE_RE.search(
            cleaned_title
        ):
            csl_type = "report"
        elif doi_val and re.search(r"_[0-9]{2,3}$", doi_val):
            csl_type = "chapter"
    if csl_type == "report" and not publisher and doi_val:
        low_doi = doi_val.lower()
        if low_doi.startswith("10.5281/zenodo."):
            publisher = "Zenodo"
        elif low_doi.startswith("10.2139/ssrn."):
            publisher = "SSRN"
        elif low_doi.startswith("10.3289/"):
            publisher = "GEOMAR Helmholtz Centre for Ocean Research Kiel"
    entry: dict[str, Any] = {
        "id": key,
        "type": csl_type,
        "title": cleaned_title,
        "DOI": doi_val,
        "URL": rec.get("url") or rec.get("URL") or "",
        "container-title": container,
        "issued": issued,
    }
    if publisher:
        entry["publisher"] = publisher
    if authors:
        entry["author"] = authors
    return entry


def _authors(rec: dict[str, Any], *, key: str = "") -> list[dict[str, str]]:
    creators = rec.get("creators") or rec.get("authors") or rec.get("author") or []
    out: list[dict[str, str]] = []
    for row in creators:
        if isinstance(row, dict):
            if row.get("literal"):
                lit = html.unescape(str(row.get("literal") or "")).strip()
                if lit and not _is_garbled_family(lit, key):
                    out.append({"literal": lit})
                continue
            fam = html.unescape(
                str(row.get("lastName") or row.get("family") or row.get("name") or "")
            ).strip()
            giv = html.unescape(
                str(row.get("firstName") or row.get("given") or "")
            ).strip()
            if _is_garbled_family(fam, key, given=giv):
                continue
            fam = _normalize_person_surname(fam, has_given=bool(giv))
            out.append({"family": fam, "given": giv})
        elif isinstance(row, str) and row.strip():
            parts = html.unescape(row).split(",", 1)
            fam = parts[0].strip()
            giv = parts[1].strip() if len(parts) > 1 else ""
            if _is_garbled_family(fam, key, given=giv):
                continue
            fam = _normalize_person_surname(fam, has_given=bool(giv))
            entry = {"family": fam}
            if giv:
                entry["given"] = giv
            out.append(entry)
    if not out:
        first_auth = html.unescape(str(rec.get("first_author") or "")).strip()
        if first_auth:
            parts = first_auth.split(",", 1)
            fam = parts[0].strip()
            giv = parts[1].strip() if len(parts) > 1 else ""
            if not _is_garbled_family(fam, key, given=giv):
                entry = {"family": fam}
                if giv:
                    entry["given"] = giv
                out.append(entry)
    if not out:
        inst = html.unescape(
            str(rec.get("institution") or rec.get("publisher") or "")
        ).strip()
        if inst and not _is_garbled_family(inst, key):
            out.append({"family": inst})
    return out


def clean_author_label(
    rec: dict[str, Any], *, key: str = "", fallback_author: str = ""
) -> str:
    """Return a clean surname or institutional creator label, or empty string."""
    authors = _authors(rec, key=key)
    if authors:
        return str(authors[0].get("family") or authors[0].get("literal") or "").strip()
    if fallback_author:
        parts = html.unescape(fallback_author).split(",", 1)
        fam = parts[0].strip()
        giv = parts[1].strip() if len(parts) > 1 else ""
        if fam and not _is_garbled_family(fam, key, given=giv):
            return fam
    _, seo_site = split_seo_title_suffix(str(rec.get("title") or ""))
    if seo_site and not _is_garbled_family(seo_site, key):
        return seo_site
    return ""


def _hydrate_doi_via_crossref(doi: str, email: str) -> dict[str, Any]:
    """Fetch missing author/container/year fields from Crossref with a short timeout."""
    from urllib.parse import quote

    cleaned = (doi or "").strip()
    if not cleaned.startswith("10."):
        return {}
    try:
        from ..http import client as http_client

        params = {"mailto": email} if email else None
        url = "https://api.crossref.org/works/" + quote(cleaned, safe="/()")
        with http_client(
            timeout=4.0, follow_redirects=True, guard=False, retries=0
        ) as http:
            resp = http.get(url, params=params)
        if resp.status_code >= 400:
            return {}
        msg = (resp.json() or {}).get("message") or {}
    except Exception:
        return {}
    patch: dict[str, Any] = {}
    cr_authors: list[dict[str, str]] = []
    for a in msg.get("author") or []:
        if not isinstance(a, dict):
            continue
        if a.get("name"):
            cr_authors.append({"literal": str(a["name"]).strip()})
        elif a.get("family"):
            cr_authors.append(
                {
                    "family": str(a.get("family") or "").strip(),
                    "given": str(a.get("given") or "").strip(),
                }
            )
    if cr_authors:
        patch["author"] = cr_authors
    titles = msg.get("title") or []
    if isinstance(titles, list) and titles and str(titles[0]).strip():
        patch["title"] = html.unescape(re.sub(r"<[^>]+>", "", str(titles[0]).strip()))
    containers = msg.get("container-title") or []
    if isinstance(containers, list) and containers and str(containers[0]).strip():
        patch["container-title"] = html.unescape(str(containers[0]).strip())
    pub = str(msg.get("publisher") or "").strip()
    if pub:
        patch["publisher"] = html.unescape(pub)
    cr_type = str(msg.get("type") or "").strip()
    if cr_type in {"book-chapter", "book-section"}:
        patch["type"] = "chapter"
    elif cr_type in {"report", "posted-content"}:
        patch["type"] = "report"
    for field_name in ("published-print", "published-online", "issued"):
        parts = ((msg.get(field_name) or {}).get("date-parts") or [[]])[0]
        if parts and isinstance(parts[0], int):
            patch["year"] = parts[0]
            break
    return patch


def _hydrate_doi_via_openalex(doi: str, email: str) -> dict[str, Any]:
    """Fallback OpenAlex DOI lookup when Crossref lacks DataCite/repository works."""
    from urllib.parse import quote

    cleaned = (doi or "").strip()
    if not cleaned.startswith("10."):
        return {}
    try:
        from ..http import client as http_client

        params = {"mailto": email} if email else None
        url = "https://api.openalex.org/works/https://doi.org/" + quote(
            cleaned, safe="/()"
        )
        with http_client(
            timeout=4.0, follow_redirects=True, guard=False, retries=0
        ) as http:
            resp = http.get(url, params=params)
        if resp.status_code >= 400:
            return {}
        data = resp.json() or {}
    except Exception:
        return {}
    patch: dict[str, Any] = {}
    oa_authors: list[dict[str, str]] = []
    for auth in data.get("authorships") or []:
        if not isinstance(auth, dict):
            continue
        disp = str((auth.get("author") or {}).get("display_name") or "").strip()
        if not disp:
            continue
        parts = disp.rsplit(" ", 1)
        if len(parts) == 2:
            oa_authors.append({"family": parts[1].strip(), "given": parts[0].strip()})
        else:
            oa_authors.append({"literal": disp})
    if oa_authors:
        patch["author"] = oa_authors
    disp_title = str(data.get("display_name") or data.get("title") or "").strip()
    if disp_title:
        patch["title"] = html.unescape(disp_title)
    loc = data.get("primary_location") or {}
    src = loc.get("source") if isinstance(loc, dict) else {}
    venue = str((src or {}).get("display_name") or "").strip()
    if venue:
        patch["container-title"] = html.unescape(venue)
    yr = data.get("publication_year")
    if isinstance(yr, int):
        patch["year"] = yr
    wtype = str(data.get("type") or "").strip()
    if wtype in {"report", "preprint"}:
        patch["type"] = "report"
    elif wtype == "book-chapter":
        patch["type"] = "chapter"
    return patch


def hydrate_missing_metadata(
    cfg: Config,
    keys: list[str],
    *,
    records: dict[str, dict[str, Any]] | None = None,
    run_root: Path | None = None,
    allow_network: bool = False,
) -> dict[str, dict[str, Any]]:
    """Build a key -> record map, hydrating missing authors/venues for DOI items."""
    from ..mirror import load_record

    cache_path = (Path(run_root) / "records_hydrated.json") if run_root else None
    cached: dict[str, dict[str, Any]] = {}
    if cache_path and cache_path.is_file():
        try:
            blob = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(blob, dict):
                cached = {
                    str(k): dict(v) for k, v in blob.items() if isinstance(v, dict)
                }
        except Exception:
            cached = {}

    out: dict[str, dict[str, Any]] = {}
    unique_keys = [str(k).strip() for k in dict.fromkeys(keys) if str(k).strip()]
    bbt = _probe_bbt(unique_keys) if allow_network and unique_keys else {}
    dirty = False
    net_budget = 25
    for key in unique_keys:
        rec: dict[str, Any] = {}
        if key in cached:
            rec.update(cached[key])
        disk = load_record(cfg.out_dir, key) or {}
        if disk:
            for dk, dv in disk.items():
                if dv not in (None, "", [], {}):
                    rec.setdefault(dk, dv)
        if key in bbt:
            for bk, bv in bbt[key].items():
                if bv not in (None, "", [], {}):
                    rec.setdefault(bk, bv)
        if records and isinstance(records.get(key), dict):
            rec.update(records[key])
        doi_val = str(rec.get("doi") or rec.get("DOI") or "").strip()
        has_auth = bool(_authors(rec, key=key))
        has_venue = bool(
            str(
                rec.get("publication_title")
                or rec.get("container-title")
                or rec.get("book_title")
                or ""
            ).strip()
        )
        if (
            allow_network
            and net_budget > 0
            and doi_val.startswith("10.")
            and (
                not has_auth
                or (not has_venue and not _REPO_REPORT_DOI_RE.match(doi_val))
            )
        ):
            net_budget -= 1
            email_str = str(getattr(cfg, "email", "") or "")
            patch = _hydrate_doi_via_crossref(doi_val, email_str)
            if not patch:
                patch = _hydrate_doi_via_openalex(doi_val, email_str)
            if patch:
                if not has_auth and patch.get("author"):
                    rec["author"] = patch["author"]
                if not has_venue and patch.get("container-title"):
                    rec["container-title"] = patch["container-title"]
                if not rec.get("publisher") and patch.get("publisher"):
                    rec["publisher"] = patch["publisher"]
                if not rec.get("year") and patch.get("year"):
                    rec["year"] = patch["year"]
                if patch.get("type") and not rec.get("type"):
                    rec["type"] = patch["type"]
                if patch.get("title"):
                    cur_t = str(rec.get("title") or "")
                    if not cur_t or cur_t == cur_t.lower():
                        rec["title"] = patch["title"]
                cached[key] = dict(rec)
                dirty = True
        out[key] = rec
    if dirty and cache_path is not None:
        from contextlib import suppress

        with suppress(OSError):
            atomic_write_json(cache_path, cached)
    return out


def load_cited_records(
    cfg: Config,
    cited: list[str],
    *,
    run_root: Path | None = None,
) -> dict[str, dict[str, Any]]:
    """Better BibTeX + mirror + cached/Crossref hydration for cited keys."""
    cached: dict[str, dict[str, Any]] = {}
    if run_root is not None and (run_root / "records_hydrated.json").is_file():
        try:
            blob = json.loads(
                (run_root / "records_hydrated.json").read_text(encoding="utf-8")
            )
            if isinstance(blob, dict):
                cached = {
                    str(k): dict(v) for k, v in blob.items() if isinstance(v, dict)
                }
        except Exception:
            cached = {}
    out: dict[str, dict[str, Any]] = {}
    missing = list(cited)
    bbt = _probe_bbt(cited)
    if bbt:
        for key, rec in bbt.items():
            out[key] = rec
        missing = [k for k in cited if k not in out]
    from ..mirror import load_record

    for key in missing:
        rec = load_record(cfg.out_dir, key) or {}
        out[key] = rec
    for key in cited:
        if key in cached:
            merged = dict(cached[key])
            for ok, ov in (out.get(key) or {}).items():
                if ov not in (None, "", [], {}):
                    merged.setdefault(ok, ov)
            out[key] = merged
    return out


def _probe_bbt(cited: list[str]) -> dict[str, dict[str, Any]]:
    if not cited:
        return {}
    try:
        from ..zot import zotero_local_host

        host = zotero_local_host()
        from ..http import client as http_client

        url = f"http://{host}:23119/better-bibtex/json-rpc"
        payload = {
            "jsonrpc": "2.0",
            "method": "item.export",
            "params": [cited, "Better CSL JSON"],
        }
        with http_client(
            timeout=2.0, follow_redirects=True, guard=False, retries=0
        ) as http:
            resp = http.post(url, json=payload)
        if resp.status_code >= 400:
            return {}
        body = resp.json()
        result = body.get("result") if isinstance(body, dict) else None
        rows: list[Any]
        if isinstance(result, str):
            rows = json.loads(result)
        elif isinstance(result, list):
            rows = result
        else:
            return {}
        mapped: dict[str, dict[str, Any]] = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            cid = str(row.get("id") or row.get("citation-key") or "")
            if cid in cited:
                mapped[cid] = row
        return mapped
    except Exception:
        return {}


def resolve_csl(
    cfg: Config,
    *,
    csl: str | None,
    style: str | None,
    dest: Path,
) -> tuple[Path | None, str]:
    if csl:
        low = csl.strip().lower()
        if low.startswith("http://") or low.startswith("https://"):
            return None, "style_url_refused"
        path = Path(csl).expanduser()
        if path.is_file():
            cached = dest / "style.csl"
            shutil.copyfile(path, cached)
            return cached, path.name
        return None, "csl_missing"
    slug = (style or cfg.factory_style or "").strip()
    if not slug:
        return None, "no_style"
    if slug.startswith("http://") or slug.startswith("https://"):
        return None, "style_url_refused"
    cached = dest / "style.csl"
    local = Path(slug)
    if local.is_file():
        shutil.copyfile(local, cached)
        return cached, local.name
    from .style_pack import pack_csl_slug

    pack_slug = pack_csl_slug(slug)
    if pack_slug:
        slug = pack_slug
    if not _SLUG_RE.match(slug):
        return None, "style_unresolved"
    state_csl = Path(cfg.state_dir) / "csl" / f"{slug}.csl"
    if state_csl.is_file():
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(state_csl, cached)
        return cached, slug
    fetched, reason = _fetch_zotero_csl(cfg, slug)
    if fetched is None:
        return None, reason
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(fetched, cached)
    return cached, slug


def _fetch_zotero_csl(
    cfg: Config, slug: str, *, hop: int = 0
) -> tuple[Path | None, str]:
    if hop > 1:
        return None, "csl_parent_unresolved"
    cache_dir = Path(cfg.state_dir) / "csl"
    cache_dir.mkdir(parents=True, exist_ok=True)
    dest = cache_dir / f"{slug}.csl"
    if dest.is_file():
        return dest, slug
    try:
        from ..http import client as http_client

        url = _ZOTERO_STYLE.format(slug=slug)
        with http_client(
            timeout=15.0, follow_redirects=True, guard=True, retries=0
        ) as http:
            resp = http.get(url)
        if resp.status_code == 404:
            return None, "citeproc_skipped: csl_404"
        if resp.status_code >= 400:
            return None, "citeproc_skipped: csl_fetch_failed"
        xml_text = resp.text
    except Exception:
        return None, "citeproc_skipped: csl_offline"
    parsed, reason = _parse_csl(xml_text)
    if parsed is None:
        return None, reason
    parent = _independent_parent(parsed)
    if parent and parent != slug:
        parent_path, parent_reason = _fetch_zotero_csl(cfg, parent, hop=hop + 1)
        if parent_path is None:
            return None, parent_reason
        return parent_path, parent
    atomic_write_text(dest, xml_text)
    return dest, slug


def _parse_csl(xml_text: str) -> tuple[Any | None, str]:
    from defusedxml.ElementTree import fromstring

    try:
        root = fromstring(xml_text)
    except Exception:
        return None, "citeproc_skipped: csl_xml_invalid"
    version = (root.attrib.get("version") or "").strip()
    if "mlz" in version.lower() or version.startswith("1.1"):
        return None, "csl_m_unsupported"
    if version and version != "1.0":
        return None, "citeproc_skipped: csl_version"
    return root, ""


def _independent_parent(root: Any) -> str | None:
    for el in root.iter():
        rel = (el.attrib.get("rel") or "").strip()
        if rel != "independent-parent":
            continue
        href = el.attrib.get("href") or ""
        slug = href.rstrip("/").rsplit("/", 1)[-1]
        if slug and _SLUG_RE.match(slug):
            return slug
    return None


_CLUSTER_RE = re.compile(
    r"((?:\[(?:see\s+)?@[A-Za-z0-9]+(?:,\s*(?:p{1,2}\.\s*)?(?:\d+(?:\s*[-–—]\s*\d+)?|abstract|body))?\]\s*){2,})([.?!])",
    re.I,
)
_NESTED_DOI_RE = re.compile(
    r"https://doi\.org/\[(?P<shown>10\.[^\]\s]+)\]\(https://doi\.org/(?P<target>10\.[^)\s]+)\)",
    re.I,
)


def join_citation_clusters(text: str) -> str:
    """Turn consecutive terminal markers into one Pandoc citation group."""

    def _join(match: re.Match[str]) -> str:
        inners = re.findall(r"\[([^\]]+)\]", match.group(1))
        if len(inners) < 2:
            return match.group(0)
        return "[" + "; ".join(part.strip() for part in inners) + "]" + match.group(2)

    return _CLUSTER_RE.sub(_join, text or "")


def collapse_nested_doi_links(text: str) -> str:
    """Turn ``https://doi.org/[doi](https://doi.org/doi)`` into one angle-bracket URL."""

    def _collapse(match: re.Match[str]) -> str:
        shown = match.group("shown").replace("\\", "").rstrip("/")
        target = match.group("target").replace("\\", "").rstrip("/")
        if shown != target:
            return match.group(0)
        return f"<https://doi.org/{match.group('target').replace(chr(92), '')}>"

    return _NESTED_DOI_RE.sub(_collapse, text or "")


def split_draft_for_citeproc(text: str) -> tuple[str, str, str]:
    """Body, raw References block, and Not-read/comments tail."""
    not_read = ""
    body = text
    if "\n## Not read" in text:
        body, not_read = text.split("\n## Not read", 1)
        not_read = "## Not read" + not_read
    refs = ""
    if "\n## References" in body:
        body, refs = body.split("\n## References", 1)
        refs = "## References" + refs
    return body, refs, not_read


def render_styled(
    cfg: Config,
    *,
    factory_id: str,
    records: dict[str, dict[str, Any]] | None = None,
    csl: str | None = None,
    style: str | None = None,
    runner: RunFn | None = None,
) -> CiteRenderResult:
    paper = factory_dir(cfg, factory_id) / "paper"
    draft = paper / "draft.md"
    if not draft.is_file():
        return CiteRenderResult(styled_path=None, skipped="no_draft")
    text = draft.read_text(encoding="utf-8")
    cited = cited_keys(text)
    loaded = dict(records or {})
    missing = [k for k in cited if k not in loaded]
    if missing:
        loaded.update(
            load_cited_records(cfg, missing, run_root=factory_dir(cfg, factory_id))
        )
    refs = refs_from_records(loaded, cited)
    atomic_write_json(paper / "refs.json", refs)
    csl_path, style_id = resolve_csl(cfg, csl=csl, style=style, dest=paper)
    if csl_path is None:
        _note(paper, f"citeproc_skipped: {style_id}")
        return CiteRenderResult(styled_path=None, skipped=style_id, style_id=style_id)
    pandoc = shutil.which("pandoc")
    if not pandoc and runner is None:
        _note(paper, "citeproc_skipped: pandoc_missing")
        return CiteRenderResult(
            styled_path=None, skipped="pandoc_missing", style_id=style_id
        )
    body, _raw_refs, tail = split_draft_for_citeproc(text)
    cite_body = re.sub(
        r"<!--(?!\s*This file is machine-written).*?-->", "", body, flags=re.S
    )
    cite_body = re.sub(
        r"(\[@[A-Za-z0-9._-]+),\s*(?:abstract|body)\s*(\])",
        r"\1\2",
        cite_body,
        flags=re.IGNORECASE,
    )
    cite_body = join_citation_clusters(cite_body)
    cite_in = paper / "draft.citeproc-in.md"
    atomic_write_text(
        cite_in,
        cite_body.rstrip() + "\n\n## References\n\n::: {#refs}\n:::\n",
    )
    styled = paper / "draft.styled.md"
    run = runner or subprocess.run
    result = run(
        [
            pandoc or "pandoc",
            "-f",
            "markdown-example_lists-fancy_lists",
            "-t",
            "gfm-raw_html",
            "--wrap=none",
            "-C",
            f"--bibliography={paper / 'refs.json'}",
            f"--csl={csl_path}",
            str(cite_in),
            "-o",
            str(styled),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    code = getattr(result, "returncode", 0)
    if code not in (0, None):
        _note(paper, "citeproc_skipped: pandoc_failed")
        return CiteRenderResult(
            styled_path=None, skipped="pandoc_failed", style_id=style_id
        )
    if styled.is_file():
        raw_painted = styled.read_text(encoding="utf-8")
        painted = collapse_nested_doi_links(raw_painted)
        painted = _ESCAPED_NUM_CITE_RE.sub(r"[\1]", painted)
        painted = _ESCAPED_PARENS_YEAR_RE.sub(r"(\1)", painted)
        painted = _EMPTY_LINK_RE.sub(r"\1", painted)
        parts = [painted.rstrip()]
        if BANNER not in painted:
            parts.insert(0, f"<!-- {BANNER} -->")
        prov = f"<!-- engine: pandoc-citeproc, style: {style_id} -->"
        if prov not in painted:
            parts.append(prov)
        if tail.strip():
            parts.append(tail.strip())
        atomic_write_text(styled, "\n\n".join(parts) + "\n")
    return CiteRenderResult(
        styled_path=styled if styled.is_file() else None,
        engine="pandoc",
        style_id=style_id,
    )


def _note(paper: Path, line: str) -> None:
    note = paper / "notes.md"
    extra = note.read_text(encoding="utf-8") if note.is_file() else ""
    atomic_write_text(note, extra + line + "\n")
