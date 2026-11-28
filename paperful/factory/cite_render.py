"""Phase 1: paint ``draft.styled.md`` after finishing. Canonical draft stays ``[@key]``."""

from __future__ import annotations

import json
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
        out.append(
            {
                "id": key,
                "type": rec.get("type") or "article-journal",
                "title": rec.get("title") or "",
                "DOI": rec.get("doi") or rec.get("DOI") or "",
                "issued": {"date-parts": [[int(rec["year"])]]}
                if rec.get("year")
                else {},
                "author": _authors(rec),
            }
        )
    return out


def _authors(rec: dict[str, Any]) -> list[dict[str, str]]:
    creators = rec.get("creators") or rec.get("authors") or []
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
    return None, "style_unresolved"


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
    refs = refs_from_records(records or {}, cited)
    atomic_write_json(paper / "refs.json", refs)
    csl_path, style_id = resolve_csl(cfg, csl=csl, style=style, dest=paper)
    if csl_path is None:
        note = paper / "notes.md"
        extra = note.read_text(encoding="utf-8") if note.is_file() else ""
        atomic_write_text(note, extra + f"citeproc_skipped: {style_id}\n")
        return CiteRenderResult(styled_path=None, skipped=style_id, style_id=style_id)
    pandoc = shutil.which("pandoc")
    if not pandoc and runner is None:
        note = paper / "notes.md"
        extra = note.read_text(encoding="utf-8") if note.is_file() else ""
        atomic_write_text(note, extra + "citeproc_skipped: pandoc_missing\n")
        return CiteRenderResult(
            styled_path=None, skipped="pandoc_missing", style_id=style_id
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
            str(draft),
            "-o",
            str(styled),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    code = getattr(result, "returncode", 0)
    if code not in (0, None):
        note = paper / "notes.md"
        extra = note.read_text(encoding="utf-8") if note.is_file() else ""
        atomic_write_text(note, extra + "citeproc_skipped: pandoc_failed\n")
        return CiteRenderResult(
            styled_path=None, skipped="pandoc_failed", style_id=style_id
        )
    if styled.is_file():
        body = styled.read_text(encoding="utf-8")
        if BANNER not in body:
            atomic_write_text(styled, f"<!-- {BANNER} -->\n\n" + body)
    return CiteRenderResult(
        styled_path=styled if styled.is_file() else None,
        engine="pandoc",
        style_id=style_id,
    )
