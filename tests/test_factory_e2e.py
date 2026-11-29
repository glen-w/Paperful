"""Hermetic coverage for factory E2E helper (no live crawl)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from paperful.factory.e2e import collection_name, env_enabled, overlay_config
from tests.test_factory import _cfg, _enable


def test_overlay_pins_model(tmp_path: Path):
    cfg = _enable(_cfg(tmp_path))
    dest = tmp_path / "overlay.toml"
    body = overlay_config(cfg, model="gemma4:31b", dest=dest, cap=15, style="apa")
    assert dest.is_file()
    assert "gemma4:31b" in body
    assert "enabled = true" in body
    assert "cap = 15" in body
    assert "finish_profile =" in body
    assert "full" in body


def test_collection_names():
    fresh = collection_name("fresh", "qwen3.8:latest", "stamp")
    seeded = collection_name("seeded", "gemma4:31b", "stamp")
    assert fresh.startswith("e2e/factory-")
    assert "held" in seeded


def test_env_gate():
    assert env_enabled() is (os.environ.get("PAPERFUL_E2E") == "1")


def test_bench_helpers(tmp_path: Path):
    from paperful.factory.e2e import bench_dir, summary_payload

    cfg = _enable(_cfg(tmp_path))
    dest = bench_dir(cfg, "stamp")
    assert dest.is_dir()
    assert summary_payload(ok=True)["ok"] is True


@pytest.mark.e2e_live
def test_e2e_live_opt_in():
    if os.environ.get("PAPERFUL_E2E") != "1":
        pytest.skip("set PAPERFUL_E2E=1")
