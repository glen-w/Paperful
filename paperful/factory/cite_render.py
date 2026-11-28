"""Phase 1: paint ``draft.styled.md`` after finishing. Canonical draft stays ``[@key]``."""

from __future__ import annotations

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


def _record_to_csl(key: str, rec: dict[str, Any]) -> dict[str, Any]:
    item_type = str(rec.get("item_type") or rec.get("type") or "")
    year = rec.get("year")
    issued: dict[str, Any] = {}
    if year:
        try:
            issued = {"date-parts": [[int(year)]]}
        except (TypeError, ValueError):
            issued = {}
    return {
        "id": key,
        "type": rec.get("type") or _ITEM_TYPE_TO_CSL.get(item_type, "article-journal"),
        "title": rec.get("title") or "",
        "DOI": rec.get("doi") or rec.get("DOI") or "",
        "URL": rec.get("url") or rec.get("URL") or "",
        "container-title": rec.get("publication_title")
        or rec.get("container-title")
        or "",
        "issued": issued,
        "author": _authors(rec),
    }


def _authors(rec: dict[str, Any]) -> list[dict[str, str]]:
    creators = rec.get("creators") or rec.get("authors") or rec.get("author") or []
    out: list[dict[str, str]] = []
    for row in creators:
        if isinstance(row, dict):
            out.append(
                {
                    "family": str(row.get("lastName") or row.get("family") or ""),
                    "given": str(row.get("firstName") or row.get("given") or ""),
                }
            )
        elif isinstance(row, str) and row.strip():
            out.append({"family": row.strip()})
    return out


def load_cited_records(cfg: Config, cited: list[str]) -> dict[str, dict[str, Any]]:
    """Better BibTeX when Zotero is up; otherwise mirrored ``record.json``."""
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
        loaded.update(load_cited_records(cfg, missing))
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
    cite_in = paper / "draft.citeproc-in.md"
    atomic_write_text(
        cite_in,
        body.rstrip() + "\n\n# References\n\n::: {#refs}\n:::\n",
    )
    styled = paper / "draft.styled.md"
    run = runner or subprocess.run
    result = run(
        [
            pandoc or "pandoc",
            "-t",
            "markdown",
            "-s",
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
        painted = styled.read_text(encoding="utf-8")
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
