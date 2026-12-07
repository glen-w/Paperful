"""Wiki directory layout under ``state/wiki/<slug>/``."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import Config
from ..dedupe import scope_slug
from ..fsio import atomic_write_json, atomic_write_text

SCHEMA = "paperful.wiki.v1"
PAGE_SCHEMA = "paperful.wiki.page.v1"
WIKI_KEYS = frozenset({"schema", "collection", "slug", "updated_at"})
PAGE_KEYS = frozenset(
    {"schema", "kind", "key", "locked", "model", "prompt_sha", "fingerprint", "source_keys"}
)
WIKI_FROM_DEFAULT = ("ask", "summarize", "digest", "factory")
WIKI_FROM_KNOWN = frozenset(WIKI_FROM_DEFAULT)
AGENTS_MD = """# Wiki schema

This tree is compiled from PDFs you already hold. The files in `out/` are
the source of truth; this folder is a cite-checked companion.

- `sources/<KEY>.md` — one held paper. Body sentences end with `[@KEY, p. N]`.
- `concepts/` — only when two source pages name the same concept.
- `queries/` — filed Ask answers (`[wiki].auto_ingest`).
- `outputs/` — keepup/snowball/since digests and factory drafts.
- Lock a page with `locked: true` in the frontmatter so ingest will not
  overwrite your edit.

Obsidian can open this folder. The workbench Wiki tab reads the same files.
"""


def collection_slug(collection: str) -> str:
    return scope_slug(collection or "")


def wiki_dir(cfg: Config, collection: str) -> Path:
    return cfg.wiki_dir / collection_slug(collection)


def ensure_tree(root: Path, *, collection: str) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for name in ("sources", "concepts", "queries", "outputs", ".history"):
        (root / name).mkdir(parents=True, exist_ok=True)
    agents = root / "AGENTS.md"
    if not agents.is_file():
        atomic_write_text(agents, AGENTS_MD)
    for name in ("index.md", "log.md", "dropped.md", "overview.md"):
        path = root / name
        if not path.is_file():
            atomic_write_text(path, "")
    sidecar = root / "wiki.json"
    if not sidecar.is_file():
        write_sidecar(root, collection=collection, extra={})


def write_sidecar(root: Path, *, collection: str, extra: dict[str, Any]) -> None:
    body = {
        "schema": SCHEMA,
        "collection": collection,
        "slug": collection_slug(collection),
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        **extra,
    }
    atomic_write_json(root / "wiki.json", body)


def append_log(root: Path, line: str) -> None:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    path = root / "log.md"
    prev = path.read_text(encoding="utf-8") if path.is_file() else ""
    atomic_write_text(path, prev + f"## [{stamp}] {line.rstrip()}\n")


def append_dropped(root: Path, sentence: str, reason: str) -> None:
    path = root / "dropped.md"
    prev = path.read_text(encoding="utf-8") if path.is_file() else ""
    atomic_write_text(
        path, prev + f"{(sentence or '').strip()}\nreason: {reason}\n\n"
    )
