"""Snowball/factory shared SearXNG web lane."""

from __future__ import annotations

from io import StringIO
from pathlib import Path

from rich.console import Console

from paperful.config import Config
from paperful.search.web_lane import attach_web_hits, web_enabled
from tests.test_search import StubLib


def _cfg(tmp_path: Path) -> Config:
    cfg = Config(
        email="t@example.org", out_dir=tmp_path / "out", state_dir=tmp_path / "state"
    )
    cfg.state_dir.mkdir(parents=True)
    cfg.out_dir.mkdir(parents=True)
    cfg.searxng_base_url = "http://searx.test"
    return cfg


def test_web_enabled_cli_overrides_config():
    cfg = Config()
    cfg.snowball_web = False
    assert web_enabled(cfg, True) is True
    assert web_enabled(cfg, False) is False
    assert web_enabled(cfg, None) is False
    cfg.snowball_web = True
    assert web_enabled(cfg, None) is True
    assert web_enabled(cfg, False) is False


def test_attach_web_hits_auto_creates_new_only(tmp_path: Path, monkeypatch):
    cfg = _cfg(tmp_path)
    lib = StubLib()

    def fake_run(_cfg, queries, **_kwargs):
        return {
            "candidates": [
                {
                    "url": "http://www.franciscoblaha.info/blog/x",
                    "title": "Blaha",
                    "status": "new",
                    "item_type": "blogPost",
                    "host": "franciscoblaha.info",
                },
                {
                    "url": "https://www.rifs-potsdam.de/en/blog/y",
                    "title": "RIFS",
                    "status": "review",
                    "item_type": "blogPost",
                    "host": "rifs-potsdam.de",
                },
            ],
            "summary": {"engine_suspended": False, "kept": 2, "new": 1, "review": 1},
        }

    monkeypatch.setattr("paperful.search.web_lane.run_search", fake_run)
    out = attach_web_hits(
        cfg,
        ["BBNJ"],
        gate="auto",
        collection="ocean/BBNJ",
        console=Console(file=StringIO(), highlight=False),
        backend=lib,
        watch_name="snowball-web-test",
    )
    assert out["created"] == 1
    assert out["review"] == ["https://www.rifs-potsdam.de/en/blog/y"]
    assert lib.created
