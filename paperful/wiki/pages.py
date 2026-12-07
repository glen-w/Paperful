"""Frontmatter pages, lock, and history copies."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import Config
from ..fsio import atomic_write_text
from .paths import PAGE_SCHEMA, collection_slug, ensure_tree, wiki_dir

_FM = re.compile(r"\A---\n(.*?)\n---\n?", re.DOTALL)
_SAFE_SEG = re.compile(r"^[A-Za-z0-9._-]+$")
_REL = re.compile(r"^[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*$")


def wiki_root(cfg: Config, collection: str) -> Path:
    return wiki_dir(cfg, collection)


def page_rel_ok(rel: str) -> bool:
    text = (rel or "").strip().replace("\\", "/")
    if not text or text.startswith("/") or ".." in text.split("/"):
        return False
    if not text.endswith(".md"):
        text = text + ".md"
    return bool(_REL.match(text))


def normalize_rel(rel: str) -> str:
    text = (rel or "").strip().replace("\\", "/").lstrip("/")
    if text.endswith(".md"):
        return text
    return f"{text}.md"


def wiki_safe_path(root: Path, rel: str) -> Path | None:
    """Resolve ``rel`` under ``root``, or None if it escapes or is unsafe."""
    text = normalize_rel(rel)
    if not page_rel_ok(text):
        return None
    try:
        base = root.resolve()
        path = base.joinpath(*text.split("/")).resolve()
        path.relative_to(base)
    except (OSError, ValueError):
        return None
    return path


@dataclass
class WikiPage:
    rel: str
    path: Path
    meta: dict[str, Any] = field(default_factory=dict)
    body: str = ""

    @property
    def locked(self) -> bool:
        return bool(self.meta.get("locked"))

    @property
    def fingerprint(self) -> str:
        return str(self.meta.get("fingerprint") or "")


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    raw = text or ""
    match = _FM.match(raw)
    if not match:
        return {}, raw
    meta: dict[str, Any] = {}
    for line in match.group(1).splitlines():
        if ":" not in line:
            continue
        key, rest = line.split(":", 1)
        meta[key.strip()] = _parse_scalar(rest.strip())
    return meta, raw[match.end() :]


def dump_frontmatter(meta: dict[str, Any], body: str) -> str:
    lines = ["---"]
    for key in sorted(meta):
        lines.append(f"{key}: {_dump_scalar(meta[key])}")
    lines.append("---")
    lines.append("")
    return "\n".join(lines) + (body or "").lstrip("\n")


def _parse_scalar(raw: str) -> Any:
    text = raw.strip()
    if text.lower() in {"true", "yes"}:
        return True
    if text.lower() in {"false", "no"}:
        return False
    if text.startswith("[") and text.endswith("]"):
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            inner = text[1:-1].strip()
            if not inner:
                return []
            return [p.strip().strip("\"'") for p in inner.split(",") if p.strip()]
    if (text.startswith('"') and text.endswith('"')) or (
        text.startswith("'") and text.endswith("'")
    ):
        return text[1:-1]
    return text


def _dump_scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return json.dumps(list(value), ensure_ascii=False)
    if value is None:
        return ""
    text = str(value)
    if any(ch in text for ch in ":#{}[]"):
        return json.dumps(text, ensure_ascii=False)
    return text


def read_page(root: Path, rel: str) -> WikiPage | None:
    path = wiki_safe_path(root, rel)
    if path is None or not path.is_file():
        return None
    meta, body = parse_frontmatter(path.read_text(encoding="utf-8"))
    return WikiPage(rel=normalize_rel(rel), path=path, meta=meta, body=body)


def write_page(
    root: Path,
    rel: str,
    body: str,
    meta: dict[str, Any],
    *,
    force: bool = False,
) -> str:
    """Write a page. Returns ``wrote``, ``locked``, ``unchanged``, or ``unsafe``."""
    path = wiki_safe_path(root, rel)
    if path is None:
        return "unsafe"
    existing = read_page(root, rel)
    if existing and existing.locked and not force:
        return "locked"
    payload = dict(meta)
    payload.setdefault("schema", PAGE_SCHEMA)
    payload.setdefault("locked", False)
    fp = str(payload.get("fingerprint") or "")
    if existing and existing.fingerprint and existing.fingerprint == fp and not force:
        return "unchanged"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        _history_copy(root, normalize_rel(rel), path)
    atomic_write_text(path, dump_frontmatter(payload, body))
    return "wrote"


def _history_copy(root: Path, rel: str, path: Path) -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = root / ".history" / rel
    dest = dest.with_name(f"{dest.stem}-{stamp}{dest.suffix}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, dest)


def lock_page(root: Path, rel: str, *, locked: bool) -> bool:
    page = read_page(root, rel)
    if page is None:
        return False
    page.meta["locked"] = bool(locked)
    atomic_write_text(page.path, dump_frontmatter(page.meta, page.body))
    return True


def unlock_page(root: Path, rel: str) -> bool:
    return lock_page(root, rel, locked=False)


def fingerprint_for(*parts: str) -> str:
    h = hashlib.sha256()
    for part in parts:
        h.update((part or "").encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()[:16]


def list_pages(root: Path) -> list[str]:
    if not root.is_dir():
        return []
    out: list[str] = []
    for path in sorted(root.rglob("*.md")):
        if ".history" in path.parts:
            continue
        rel = path.relative_to(root).as_posix()
        if rel in {"AGENTS.md"}:
            continue
        out.append(rel)
    return out


def rebuild_index(root: Path, *, collection: str) -> None:
    lines = [f"# {collection or collection_slug(collection)}", ""]
    groups = {
        "sources": "Sources",
        "concepts": "Concepts",
        "queries": "Queries",
        "outputs": "Outputs",
    }
    for folder, title in groups.items():
        files = sorted((root / folder).glob("*.md")) if (root / folder).is_dir() else []
        if not files:
            continue
        lines.append(f"## {title}")
        lines.append("")
        for path in files:
            rel = path.relative_to(root).as_posix()
            stem = path.stem
            lines.append(f"- [[{rel[:-3]}|{stem}]]")
        lines.append("")
    if (root / "overview.md").is_file() and (root / "overview.md").stat().st_size:
        lines.append("## Overview")
        lines.append("")
        lines.append("- [[overview]]")
        lines.append("")
    back = _backlinks(root)
    if back:
        lines.append("## Backlinks")
        lines.append("")
        for target, sources in back:
            lines.append(f"### [[{target}]]")
            for src in sources:
                lines.append(f"- [[{src}]]")
            lines.append("")
    atomic_write_text(root / "index.md", "\n".join(lines).rstrip() + "\n")


_LINK = re.compile(r"\[\[([^\]|#]+)(?:\|[^\]]+)?\]\]")


def _backlinks(root: Path) -> list[tuple[str, list[str]]]:
    inbound: dict[str, list[str]] = {}
    for rel in list_pages(root):
        page = read_page(root, rel)
        if page is None:
            continue
        src = rel[:-3] if rel.endswith(".md") else rel
        for match in _LINK.finditer(page.body):
            target = match.group(1).strip().replace("\\", "/")
            if target.endswith(".md"):
                target = target[:-3]
            inbound.setdefault(target, []).append(src)
    rows = []
    for target, sources in sorted(inbound.items()):
        uniq = sorted(set(s for s in sources if s != target))
        if uniq:
            rows.append((target, uniq))
    return rows


def prepare_root(cfg: Config, collection: str) -> Path:
    root = wiki_dir(cfg, collection)
    ensure_tree(root, collection=collection)
    return root
