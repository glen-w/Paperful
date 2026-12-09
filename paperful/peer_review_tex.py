"""LaTeX include-graph for ``peer-review --file``. Live text only.

Follows ``\\input`` / ``\\include`` / ``\\subfile`` from a main ``.tex``. Skips
commented lines, ``\\todo{}``, beamer slides, and folders that look like old
drafts or previous review reports. Does not vendor Claude Code skills.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

_INPUT = re.compile(
    r"""\\(?:input|include|subfile)\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}""",
    re.I,
)
_BIBLIOGRAPHY = re.compile(r"""\\bibliography\s*\{([^}]+)\}""", re.I)
_ADDBIB = re.compile(r"""\\addbibresource\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}""", re.I)
_TODO = re.compile(r"""\\todo\s*(?:\[[^\]]*\])?\s*\{[^{}]*\}""", re.I)
_COMMENT_LINE = re.compile(r"(?<!\\)%.*")
_SKIP_DIRS = frozenset(
    {
        "old",
        "archive",
        "previous",
        "submitted",
        "reviews",
        "build",
        "output",
        "_minted",
        ".git",
    }
)
_MAX_FILES = 40
_MAX_DEPTH = 8
_MAX_BYTES = 2 * 1024 * 1024


@dataclass
class TexGraph:
    root: Path
    files: list[Path] = field(default_factory=list)
    tables: list[Path] = field(default_factory=list)
    bibs: list[Path] = field(default_factory=list)
    text_by_file: dict[str, str] = field(default_factory=dict)
    skipped: list[str] = field(default_factory=list)


def strip_tex_comments(text: str) -> str:
    """Drop ``%`` comments (not ``\\%``) and ``\\todo{…}``."""
    out: list[str] = []
    for line in (text or "").splitlines():
        out.append(_COMMENT_LINE.sub("", line))
    return _TODO.sub("", "\n".join(out))


def _looks_like_table(path: Path) -> bool:
    blob = "/".join(path.parts).lower() + path.name.lower()
    return "table" in blob


def _skip_dir(path: Path, root: Path) -> bool:
    try:
        rel = path.resolve().relative_to(root.resolve())
    except ValueError:
        return True
    return any(part.lower() in _SKIP_DIRS for part in rel.parts)


def _resolve_tex(raw: str, current: Path, root: Path) -> Path | None:
    name = (raw or "").strip().strip("\"'")
    if not name or name.startswith("/"):
        return None
    name = name.replace("\\", "/")
    cand = (current.parent / name).resolve()
    if not cand.suffix:
        cand = cand.with_suffix(".tex")
    elif cand.suffix.lower() != ".tex":
        alt = Path(str(cand) + ".tex")
        if alt.is_file():
            cand = alt
    try:
        cand.relative_to(root.resolve())
    except ValueError:
        return None
    if _skip_dir(cand, root):
        return None
    return cand if cand.is_file() else None


def _resolve_bib(raw: str, current: Path, root: Path) -> Path | None:
    name = (raw or "").strip().strip("\"'")
    if not name:
        return None
    name = name.replace("\\", "/")
    if not name.lower().endswith(".bib"):
        name = name + ".bib"
    cand = (current.parent / name).resolve()
    try:
        cand.relative_to(root.resolve())
    except ValueError:
        return None
    if _skip_dir(cand, root) or not cand.is_file():
        return None
    return cand


def _read_tex(path: Path) -> str:
    if path.stat().st_size > _MAX_BYTES:
        return ""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="latin-1", errors="replace")
    except OSError:
        return ""


def load_tex_graph(main: Path) -> TexGraph:
    """Walk the live include-graph from ``main``. Missing files are skipped."""
    main = main.resolve()
    root = main.parent
    graph = TexGraph(root=root)
    if not main.is_file():
        graph.skipped.append("no_file")
        return graph
    raw0 = _read_tex(main)
    if re.search(r"\\documentclass(?:\[[^\]]*\])?\{beamer\}", raw0):
        graph.skipped.append("beamer")
    queue: list[tuple[Path, int]] = [(main, 0)]
    seen: set[Path] = set()
    while queue:
        path, depth = queue.pop(0)
        if path in seen or depth > _MAX_DEPTH or len(seen) >= _MAX_FILES:
            continue
        seen.add(path)
        raw = _read_tex(path)
        live = strip_tex_comments(raw)
        graph.files.append(path)
        graph.text_by_file[str(path)] = live
        if _looks_like_table(path) and path != main:
            graph.tables.append(path)
        for m in _INPUT.finditer(live):
            nxt = _resolve_tex(m.group(1), path, root)
            if nxt is None:
                graph.skipped.append(f"missing:{m.group(1).strip()}")
                continue
            if nxt not in seen:
                queue.append((nxt, depth + 1))
        for m in _BIBLIOGRAPHY.finditer(live):
            for part in m.group(1).split(","):
                bib = _resolve_bib(part.strip(), path, root)
                if bib is not None and bib not in graph.bibs:
                    graph.bibs.append(bib)
        for m in _ADDBIB.finditer(live):
            bib = _resolve_bib(m.group(1), path, root)
            if bib is not None and bib not in graph.bibs:
                graph.bibs.append(bib)
    for path in graph.files:
        if path != main and _looks_like_table(path) and path not in graph.tables:
            graph.tables.append(path)
    return graph


def combined_tex_text(graph: TexGraph) -> str:
    parts: list[str] = []
    for path in graph.files:
        body = graph.text_by_file.get(str(path), "").strip()
        if body:
            parts.append(body)
    return "\n\n".join(parts)
