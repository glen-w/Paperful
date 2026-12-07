"""Dry-run wiki health pack (no auto-rewrite)."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import Config
from ..fsio import atomic_write_json, atomic_write_text
from .pages import list_pages, prepare_root, read_page, wiki_safe_path
from .paths import append_log, collection_slug, write_sidecar

SCHEMA = "paperful.wiki.health.v1"
HEALTH_PACK_KEYS = frozenset(
    {"schema", "collection", "slug", "created_at", "findings", "counts"}
)
_LINK = re.compile(r"\[\[([^\]|#]+)(?:\|[^\]]+)?\]\]")
_MARKER = re.compile(r"\[@(?P<key>[A-Za-z0-9]+)")


def latest_health(root: Path) -> dict[str, Any] | None:
    health = root / "health"
    if not health.is_dir():
        return None
    stamps = sorted(
        (p for p in health.iterdir() if p.is_dir()),
        key=lambda p: p.name,
        reverse=True,
    )
    for dest in stamps:
        pack = dest / "pack.json"
        if pack.is_file():
            try:
                data = json.loads(pack.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict):
                return data
    return None


def health_pack(cfg: Config, collection: str) -> dict[str, Any]:
    root = prepare_root(cfg, collection)
    pages = list_pages(root)
    findings: list[dict[str, Any]] = []
    inbound: dict[str, int] = {rel: 0 for rel in pages}

    for rel in pages:
        page = read_page(root, rel)
        if page is None:
            continue
        for match in _LINK.finditer(page.body):
            target = match.group(1).strip().replace("\\", "/")
            target_rel = target if target.endswith(".md") else f"{target}.md"
            dest = wiki_safe_path(root, target_rel)
            if dest is None or not dest.is_file():
                findings.append(
                    {
                        "kind": "missing_link",
                        "page": rel,
                        "target": target,
                    }
                )
            else:
                dest_rel = dest.relative_to(root).as_posix()
                inbound[dest_rel] = inbound.get(dest_rel, 0) + 1
        if rel.startswith("sources/") and not (page.meta.get("concepts") or []):
            findings.append({"kind": "source_without_concepts", "page": rel})
        kind = str(page.meta.get("kind") or "")
        if kind in {"digest", "query", "factory"} or rel.startswith(("outputs/", "queries/")):
            grounded = page.meta.get("grounded")
            if grounded is False or (grounded is None and "[@" not in (page.body or "")):
                findings.append({"kind": "ungrounded_output", "page": rel})
            if kind == "factory":
                findings.extend(_factory_key_mismatch(page))
        if rel.startswith("concepts/") and "## Tension" in page.body:
            findings.append({"kind": "tension", "page": rel})

    for rel, count in inbound.items():
        if rel in {"index.md", "log.md", "dropped.md", "AGENTS.md", "overview.md"}:
            continue
        if count == 0 and rel.startswith(("sources/", "concepts/", "queries/", "outputs/")):
            findings.append({"kind": "orphan", "page": rel})

    findings.extend(_dropped_heavy(root))
    findings.extend(_ocr_and_stale(cfg, collection, root))

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = root / "health" / stamp
    dest.mkdir(parents=True, exist_ok=True)
    pack = {
        "schema": SCHEMA,
        "collection": collection,
        "slug": collection_slug(collection),
        "created_at": stamp,
        "findings": findings,
        "counts": {
            "pages": len(pages),
            "findings": len(findings),
        },
    }
    atomic_write_json(dest / "pack.json", pack)
    lines = [f"# Wiki health {collection}", "", f"{len(findings)} findings.", ""]
    for row in findings:
        lines.append(f"- `{row.get('kind')}` · {row.get('page')} {row.get('target') or ''}")
    atomic_write_text(dest / "pack.md", "\n".join(lines).rstrip() + "\n")
    write_sidecar(root, collection=collection, extra={"last_health": stamp})
    append_log(root, f"health | {len(findings)} findings | {stamp}")
    return pack


def _factory_key_mismatch(page: Any) -> list[dict[str, Any]]:
    declared = {str(k) for k in (page.meta.get("source_keys") or []) if k}
    if not declared:
        return []
    found = {m.group("key") for m in _MARKER.finditer(page.body or "")}
    extra = found - declared
    if not extra:
        return []
    return [
        {
            "kind": "ungrounded_output",
            "page": page.rel,
            "target": ",".join(sorted(extra)),
        }
    ]


def _dropped_heavy(root: Path) -> list[dict[str, Any]]:
    dropped = root / "dropped.md"
    if not dropped.is_file():
        return []
    counts: dict[str, int] = {}
    for match in _MARKER.finditer(dropped.read_text(encoding="utf-8")):
        counts[match.group("key")] = counts.get(match.group("key"), 0) + 1
    out: list[dict[str, Any]] = []
    for key, n in counts.items():
        page = read_page(root, f"sources/{key}.md")
        kept = (page.body or "").count("[@") if page else 0
        if n > kept:
            out.append({"kind": "dropped_heavy", "page": f"sources/{key}.md"})
    return out


def _ocr_and_stale(
    cfg: Config, collection: str, root: Path
) -> list[dict[str, Any]]:
    from ..grounding import pdf_pages_for
    from ..store import Manifest, items_from_mirror
    from .ingest import source_fingerprint_for

    findings: list[dict[str, Any]] = []
    try:
        items = items_from_mirror(cfg.out_dir, [collection] if collection else None)
        manifest = Manifest(cfg.manifest_path)
    except Exception:
        return findings
    for item in items:
        pages = [
            (n, text)
            for n, text in enumerate(
                pdf_pages_for(cfg, item, manifest, None) or [], start=1
            )
            if str(text).strip()
        ]
        rel = f"sources/{item.key}.md"
        page = read_page(root, rel)
        if not pages:
            findings.append({"kind": "needs_ocr", "page": rel})
            continue
        if page is None:
            continue
        fp = source_fingerprint_for(cfg, item, pages)
        if page.fingerprint and page.fingerprint != fp:
            findings.append({"kind": "stale_fingerprint", "page": rel})
    return findings
