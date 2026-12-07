"""Concept pages (two sources minimum) and overview.md."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from pathlib import Path

from ..config import Config
from .keep import keep_markdown
from .pages import (
    fingerprint_for,
    prepare_root,
    read_page,
    rebuild_index,
    write_page,
)
from .paths import append_dropped, append_log

CompleteFn = Callable[[str], str]

_NEG = (" not ", " no ", " cannot ", " never ", " fail")


def refresh_concepts(
    cfg: Config,
    collection: str,
    *,
    complete: CompleteFn | None = None,
) -> int:
    """Write concept pages named by at least two source pages. Returns count written."""
    del complete  # concepts are quote+link joins, not a second model pass
    root = prepare_root(cfg, collection)
    glossary = _glossary_slugs(cfg)
    by_concept: dict[str, list[str]] = defaultdict(list)
    quotes: dict[str, dict[str, str]] = defaultdict(dict)
    hay_parts: list[str] = []
    for path in sorted((root / "sources").glob("*.md")):
        page = read_page(root, f"sources/{path.name}")
        if page is None:
            continue
        names = page.meta.get("concepts") or []
        if not isinstance(names, list):
            continue
        key = str(page.meta.get("key") or path.stem)
        hay_parts.append(page.body)
        for name in names:
            slug = str(name).strip()
            if not slug:
                continue
            if glossary and slug not in glossary and _bare(slug) not in glossary:
                # Hapax outside the house glossary still count; glossary only aliases.
                slug = glossary.get(_bare(slug), slug)
            by_concept[slug].append(key)
            picked = _sentence_for_concept(page.body, slug)
            if picked:
                quotes[slug][key] = picked
    wrote = 0
    hay = "\n".join(hay_parts)
    for slug, keys in sorted(by_concept.items()):
        uniq = sorted(set(keys))
        if len(uniq) < 2:
            continue
        lines = [f"# {slug.replace('-', ' ')}", ""]
        pair: list[str] = []
        for key in uniq:
            lines.append(f"- [[sources/{key}]]")
            quote = quotes[slug].get(key)
            if quote:
                lines.append(f"  {quote}")
                pair.append(quote)
        if len(pair) >= 2 and _contrast(pair[0], pair[1]):
            lines.append("")
            lines.append("## Tension")
            lines.append("")
            lines.append(f"- {pair[0]}")
            lines.append(f"- {pair[1]}")
        lines.append("")
        body = "\n".join(lines)
        allowed: dict[str, set[str]] = {k: {"abstract", "body"} for k in uniq}
        kept, dropped = keep_markdown(
            body,
            allowed=allowed,
            retrieved_keys=set(uniq),
            hay=hay,
        )
        for sent, reason in dropped:
            append_dropped(root, sent, reason or "dropped")
        status = write_page(
            root,
            f"concepts/{slug}.md",
            kept or "\n".join(f"- [[sources/{k}]]" for k in uniq) + "\n",
            {
                "kind": "concept",
                "key": slug,
                "locked": False,
                "source_keys": uniq,
                "fingerprint": fingerprint_for(slug, *uniq),
            },
        )
        if status == "wrote":
            wrote += 1
            append_log(root, f"concept | {slug} | {status}")
    rebuild_index(root, collection=collection)
    return wrote


def refresh_overview(
    cfg: Config,
    collection: str,
    *,
    complete: CompleteFn | None = None,
) -> str:
    root = prepare_root(cfg, collection)
    sources = sorted((root / "sources").glob("*.md"))
    if not sources:
        return "unchanged"
    skeleton = _overview_skeleton(root, collection)
    keys: list[str] = []
    hay_parts: list[str] = []
    blobs: list[str] = [skeleton, ""]
    for path in sources:
        page = read_page(root, f"sources/{path.name}")
        if page is None:
            continue
        key = str(page.meta.get("key") or path.stem)
        keys.append(key)
        blobs.append(f"## [[sources/{path.stem}]]")
        blobs.append("")
        first = _first_marked_sentence(page.body)
        if first:
            blobs.append(first)
            hay_parts.append(first)
            hay_parts.append(page.body)
        blobs.append("")
    raw = "\n".join(blobs)
    if complete is not None:
        raw = complete(
            "Write a short collection overview in markdown. "
            "Every body sentence must end with [@KEY, p. N] from these source briefs. "
            "Name tensions as [[concepts/slug]] links.\n\n"
            + raw
        )
    allowed = {k: {"abstract", "body"} for k in keys}
    kept, dropped = keep_markdown(
        raw,
        allowed=allowed,
        retrieved_keys=set(keys),
        hay="\n".join(hay_parts),
    )
    for sent, reason in dropped:
        append_dropped(root, sent, reason or "dropped")
    if "[@" not in (kept or ""):
        kept = skeleton
    return write_page(
        root,
        "overview.md",
        kept,
        {
            "kind": "overview",
            "locked": False,
            "source_keys": keys,
            "fingerprint": fingerprint_for("overview", *keys),
        },
    )


def _overview_skeleton(root: Path, collection: str) -> str:
    lines = [f"# Overview — {collection}", ""]
    concepts = sorted((root / "concepts").glob("*.md")) if (root / "concepts").is_dir() else []
    if concepts:
        lines.append("## Concepts")
        lines.append("")
        for path in concepts:
            lines.append(f"- [[concepts/{path.stem}]]")
        lines.append("")
    sources = sorted((root / "sources").glob("*.md")) if (root / "sources").is_dir() else []
    if sources:
        lines.append("## Sources")
        lines.append("")
        for path in sources:
            lines.append(f"- [[sources/{path.stem}]]")
        lines.append("")
    return "\n".join(lines)


def _sentence_for_concept(body: str, slug: str) -> str:
    needle = slug.replace("-", " ").lower()
    token = slug.replace("-", "").lower()
    marked = []
    for line in (body or "").splitlines():
        if "[@" not in line:
            continue
        marked.append(line.strip())
        low = line.lower()
        if needle in low or token in low.replace("-", "").replace(" ", ""):
            return line.strip()
    return marked[0] if marked else ""


def _first_marked_sentence(body: str) -> str:
    for line in (body or "").splitlines():
        if "[@" in line:
            return line.strip()
    return ""


def _contrast(a: str, b: str) -> bool:
    def neg(text: str) -> bool:
        low = f" {text.lower()} "
        return any(tok in low for tok in _NEG)

    return neg(a) != neg(b) and a.strip() != b.strip()


def _bare(slug: str) -> str:
    return slug.replace("-", "").lower()


def _glossary_slugs(cfg: Config) -> dict[str, str]:
    root = getattr(cfg, "glossary_dir", None)
    path = Path(root) if root else None
    if path is None or not path.is_dir():
        return {}
    out: dict[str, str] = {}
    try:
        from ..glossary import load_glossary
        from ..dedupe import scope_slug

        entries, _issues = load_glossary(cfg)
        for entry in entries:
            token = str(getattr(entry, "token", "") or "").strip()
            expansion = str(getattr(entry, "expansion", "") or "").strip()
            if token:
                out[_bare(token)] = scope_slug(token)[:40]
            if expansion:
                out[_bare(scope_slug(expansion))] = scope_slug(expansion)[:40]
    except Exception:
        return {}
    return out
