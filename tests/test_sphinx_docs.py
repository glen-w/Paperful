"""Sphinx guide corpus: git Markdown under docs/ is the single source of truth."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
INDEX = DOCS / "index.md"

_SKIP_STEMS = frozenset(
    {
        "index",
        # Dedicated page, linked from the guide, kept out of the sidebar.
        "scihub",
        "developer-factory",
        "factory",
        # Maintainer dogfood; listed in docs/conf.py exclude_patterns.
        "bbnj-author-lanes",
        "e2e-nba",
        "e2e-stack",
    }
)


def _toctree_stems(text: str) -> set[str]:
    stems: set[str] = set()
    for block in re.findall(r"```\{toctree\}.*?```", text, flags=re.DOTALL):
        for line in block.splitlines():
            line = line.strip()
            if not line or line.startswith(":") or line.startswith("```"):
                continue
            stems.add(line.split("#", 1)[0].strip())
    return stems


def _toctree_entries(text: str) -> list[str]:
    entries: list[str] = []
    for block in re.findall(r"```\{toctree\}.*?```", text, flags=re.DOTALL):
        for line in block.splitlines():
            line = line.strip()
            if not line or line.startswith(":") or line.startswith("```"):
                continue
            entries.append(line.split("#", 1)[0].strip())
    return entries


def _guide_markdown_stems() -> set[str]:
    return {p.stem for p in DOCS.glob("*.md") if p.stem not in _SKIP_STEMS}


@pytest.mark.docs
def test_every_guide_page_is_in_toctree():
    index_text = INDEX.read_text(encoding="utf-8")
    in_tree = _toctree_stems(index_text)
    on_disk = _guide_markdown_stems()

    missing = sorted(on_disk - in_tree)
    assert not missing, (
        "docs/*.md must appear in a toctree in docs/index.md "
        f"(missing: {', '.join(missing)})"
    )

    orphans = sorted(in_tree - on_disk)
    assert not orphans, (
        "docs/index.md toctree lists files that do not exist "
        f"(orphans: {', '.join(orphans)})"
    )


@pytest.mark.docs
def test_toctree_has_no_duplicate_entries():
    entries = _toctree_entries(INDEX.read_text(encoding="utf-8"))
    seen: set[str] = set()
    dupes: list[str] = []
    for entry in entries:
        if entry in seen:
            dupes.append(entry)
        seen.add(entry)
    assert not dupes, (
        f"duplicate toctree entries in docs/index.md: {', '.join(sorted(set(dupes)))}"
    )


def test_gui_md_documents_discover_and_wanted_routes():
    """Keep gui.md route table aligned with the workbench thicken wave."""
    text = (DOCS / "gui.md").read_text(encoding="utf-8")
    required = (
        "/discover/topic",
        "/discover/follow",
        "/discover/keep",
        "/discover/check-again",
        "/discover/aw/import",
        "/discover/aw/briefing",
        "/discover/network",
        "/discover/watch-briefing",
        "/discover/watch-digest",
        "/discover/ingest-apply",
        "/wanted/preview",
        "/wanted/grab",
        "/wanted/attach",
        "/wanted/recover",
        "/repair/preview",
        "/peer-review",
        "/rewrite",
        "/stuff",
        "/mirror/apply",
        "/briefs/summarize",
        "/ask",
        "/index/ask",
        "Briefs",
        "Stays CLI",
        "paperful evidence",
        "summarize --receipts",
        "docker compose up",
        "browser_agent_miss",
        "After Grab",
    )
    missing = [path for path in required if path not in text]
    assert not missing, (
        f"docs/gui.md missing workbench routes/surfaces: {', '.join(missing)}"
    )
    assert "gui profile" not in text


def test_walkthrough_pages_and_screenshots():
    """Keep GUI-first walkthroughs and captured workbench shots in tree."""
    for stem in (
        "walkthroughs",
        "first-fill",
        "grow-library",
        "tidy-library",
        "what-it-does",
    ):
        path = DOCS / f"{stem}.md"
        assert path.is_file(), f"missing {path.name}"
    index = (DOCS / "walkthroughs.md").read_text(encoding="utf-8")
    for needle in (
        "first-fill",
        "grow-library",
        "tidy-library",
        "Wanted",
        "what-it-does",
    ):
        assert needle in index, f"docs/walkthroughs.md missing {needle}"
    catalog = (DOCS / "what-it-does.md").read_text(encoding="utf-8")
    for needle in (
        "Wanted",
        "Discover",
        "Repair",
        "Ask",
        "Peer review",
        "Evidence",
        "🤖",
    ):
        assert needle in catalog, f"docs/what-it-does.md missing {needle}"
    landing = (ROOT / "website" / "index.html").read_text(encoding="utf-8")
    for needle in (
        'id="what"',
        "What it does",
        "tool-table",
        "./guide/what-it-does.html",
        "🤖",
    ):
        assert needle in landing, f"website/index.html missing {needle}"
    shots = DOCS / "_static" / "workflows"
    for name in (
        "wanted.png",
        "discover.png",
        "discover-people.png",
        "repair.png",
        "index.png",
        "index-ask.png",
        "system.png",
        "wanted-held.png",
        "mirror.png",
    ):
        assert (shots / name).is_file(), f"missing screenshot {name}"
    site = ROOT / "website" / "images"
    for name in (
        "workbench-wanted.png",
        "workbench-discover.png",
        "workbench-repair.png",
        "workbench-index.png",
    ):
        assert (site / name).is_file(), f"missing homepage shot {name}"


def test_docs_do_not_suppress_missing_xrefs():
    """Missing MyST links must fail the hosted guide, not hide in suppress_warnings."""
    conf = (DOCS / "conf.py").read_text(encoding="utf-8")
    assert "myst.xref_missing" not in conf


def test_docs_sidebar_does_not_stack_wordmarks():
    """Site chrome already names Paperful; Furo must not print the lockup twice more."""
    conf = (DOCS / "conf.py").read_text(encoding="utf-8")
    chrome = (DOCS / "_templates" / "page.html").read_text(encoding="utf-8")
    assert "what-it-does" in chrome
    assert "sidebar_hide_name" in conf
    assert '"light_logo": "icon.png"' in conf
    assert '"dark_logo": "icon.png"' in conf
    assert (DOCS / "_static" / "icon.png").is_file()
    assert (DOCS / "_static" / "docs.css").is_file()
    css = (DOCS / "_static" / "docs.css").read_text(encoding="utf-8")
    assert ".sidebar-brand-text" in css
    assert ".mobile-header .header-center" in css
