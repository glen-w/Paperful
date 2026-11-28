"""Workbench hardening: Host, Settings, jobs, writes, uploads."""

from __future__ import annotations

import time

import pytest

from paperful.config import Config
from paperful.ui import commands
from paperful.write_policy import (
    disable_interactive_authorize,
    interactive_authorize_allowed,
)

fastapi_available = __import__("paperful.serve", fromlist=["x"]).fastapi_available
pytestmark = pytest.mark.skipif(
    not fastapi_available(), reason="paperful[serve] extra missing"
)


def test_interactive_authorize_blocked_in_http_context():
    assert interactive_authorize_allowed() is True
    with disable_interactive_authorize():
        assert interactive_authorize_allowed() is False
    assert interactive_authorize_allowed() is True


def test_ensure_write_does_not_authorize_during_http(monkeypatch):
    from paperful.library import LibraryError, ZoteroBackend

    called: list[str] = []

    class FakeZot:
        local_api_key = ""

    class FakeLocal:
        zot = FakeZot()

    class FakeAttacher:
        def supports_write(self) -> bool:
            return True

        def write_block_reason(self) -> str:
            return ""

        def authorize(self) -> bool:
            called.append("authorize")
            return True

    backend = ZoteroBackend.__new__(ZoteroBackend)
    backend.cfg = Config()
    backend.zl = FakeLocal()
    backend._attacher = FakeAttacher()
    with disable_interactive_authorize():
        with pytest.raises(LibraryError, match="not authorised"):
            backend._ensure_write()
    assert called == []
    backend._ensure_write()
    assert called == ["authorize"]


def test_settings_missing_config_does_not_claim_saved(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from paperful.serve import create_app

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    cfg.config_path = tmp_path / "config.toml"
    monkeypatch.setattr("paperful.ui.app.doctor_payload", lambda _c, probe=False: [])
    monkeypatch.setattr(
        "paperful.ui.app.collections_tree",
        lambda _c: {"ok": True, "collections": []},
    )
    client = TestClient(create_app(cfg))
    res = client.post(
        "/settings",
        data={"email": "me@example.org", "preset": "oa"},
        follow_redirects=False,
    )
    assert res.status_code == 303
    assert "saved=1" not in (res.headers.get("location") or "")
    assert "error=" in (res.headers.get("location") or "")
    assert not cfg.config_path.exists()


def test_queue_overflow_writes_no_record(tmp_path, monkeypatch):
    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    monkeypatch.setattr(commands, "MAX_QUEUED_JOBS", 1)
    monkeypatch.setattr(commands, "_ensure_worker", lambda: None)
    commands._queue.clear()
    commands._queue.append(("x", lambda: None))
    with pytest.raises(commands.QueueBusyError, match="too many queued"):
        commands.enqueue(cfg, "test", lambda _id: None)
    assert list((cfg.state_dir / "gui" / "commands").glob("*.json")) == []


def test_unowned_runtime_leaves_running_jobs(tmp_path):
    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    commands.write_command(
        cfg,
        {
            "id": "run1",
            "verb": "noop",
            "status": "running",
            "review_token": "",
            "error": "",
            "report_path": "",
            "created": time.time(),
        },
    )
    assert commands.prepare_gui_runtime(cfg, owned=False) is False
    rec = commands.read_command(cfg, "run1")
    assert rec is not None and rec["status"] == "running"
    assert commands.prepare_gui_runtime(cfg, owned=True) is True
    rec = commands.read_command(cfg, "run1")
    assert rec is not None and rec["status"] == "failed"


def test_failed_envelope_marks_job_failed(tmp_path):
    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)

    def work(cmd_id: str) -> None:
        rec = commands.read_command(cfg, cmd_id) or {}
        rec["result"] = {"ok": False, "exit": 1, "error": "collection is required"}
        commands.write_command(cfg, rec)

    cmd_id = commands.enqueue(cfg, "refs_gap", work)
    deadline = time.time() + 3
    rec = commands.read_command(cfg, cmd_id)
    while time.time() < deadline and rec and rec.get("status") == "queued":
        time.sleep(0.02)
        rec = commands.read_command(cfg, cmd_id)
    while time.time() < deadline and rec and rec.get("status") == "running":
        time.sleep(0.02)
        rec = commands.read_command(cfg, cmd_id)
    assert rec is not None
    assert rec["status"] == "failed"
    assert "collection is required" in (rec.get("error") or "")


def test_aw_suggest_bad_limit_is_400(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from paperful.serve import create_app

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    monkeypatch.setattr("paperful.ui.app.doctor_payload", lambda _c, probe=False: [])
    monkeypatch.setattr(
        "paperful.ui.app.collections_tree",
        lambda _c: {"ok": True, "collections": []},
    )
    client = TestClient(create_app(cfg))
    res = client.post(
        "/discover/aw/suggest",
        data={"list_name": "followed", "limit": "abc"},
        follow_redirects=False,
    )
    assert res.status_code == 303
    assert "whole+number" in (res.headers.get("location") or "")


def test_noop_route_absent_without_test_hooks(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from paperful.serve import create_app

    monkeypatch.delenv("PAPERFUL_TEST_HOOKS", raising=False)
    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    client = TestClient(create_app(cfg, test_hooks=False))
    res = client.post("/v1/gui/noop")
    assert res.status_code == 404


def test_docs_and_redoc_are_off(tmp_path):
    from fastapi.testclient import TestClient

    from paperful.serve import create_app

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    client = TestClient(create_app(cfg))
    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404
