"""Workbench Wiki tab."""

from __future__ import annotations

import time

import pytest

from paperful.config import Config
from paperful.serve import create_app, fastapi_available
from paperful.ui import jobs
from paperful.wiki.pages import read_page, write_page
from paperful.wiki.paths import ensure_tree, wiki_dir


def _client(tmp_path, monkeypatch, *, llm=True):
    from fastapi.testclient import TestClient

    import paperful.agent_ops as ops
    import paperful.ui.app as ui_app

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    cfg.llm_enabled = llm
    monkeypatch.setattr(ops, "doctor_payload", lambda _c, probe=False: [])
    monkeypatch.setattr(ui_app, "doctor_payload", lambda _c, probe=False: [])
    monkeypatch.setattr(
        ops, "collections_tree", lambda _c: {"ok": True, "collections": []}
    )
    monkeypatch.setattr(
        ui_app, "collections_tree", lambda _c: {"ok": True, "collections": []}
    )
    return cfg, TestClient(create_app(cfg))


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_wiki_nav_after_library(tmp_path, monkeypatch):
    _cfg, client = _client(tmp_path, monkeypatch)
    page = client.get("/wanted")
    assert page.status_code == 200
    nav = page.text
    assert nav.index('href="/library"') < nav.index('href="/wiki"')
    assert nav.index('href="/wiki"') < nav.index('href="/activity"')


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_wiki_coach_without_chip(tmp_path, monkeypatch):
    _cfg, client = _client(tmp_path, monkeypatch)
    res = client.get("/wiki")
    assert res.status_code == 200
    assert "Pick a collection on Library" in res.text
    assert 'action="/wiki/ingest"' not in res.text


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_wiki_coach_without_llm(tmp_path, monkeypatch):
    _cfg, client = _client(tmp_path, monkeypatch, llm=False)
    client.cookies.set("pf_collection", "ocean")
    res = client.get("/wiki")
    assert res.status_code == 200
    assert "Turn on [llm]" in res.text
    assert 'action="/wiki/ingest"' not in res.text


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_wiki_reads_page_and_lock(tmp_path, monkeypatch):
    cfg, client = _client(tmp_path, monkeypatch)
    root = wiki_dir(cfg, "ocean")
    ensure_tree(root, collection="ocean")
    write_page(
        root,
        "sources/AAAA1111.md",
        "# Paper\n\nHeld [@AAAA1111, p. 1].\nSee [[sources/AAAA1111]].\n",
        {"kind": "source", "key": "AAAA1111"},
    )
    client.cookies.set("pf_collection", "ocean")
    res = client.get("/wiki", params={"page": "sources/AAAA1111.md"})
    assert res.status_code == 200
    assert "Held" in res.text
    assert 'href="/wiki?page=sources/AAAA1111.md"' in res.text
    grouped = client.get("/wiki", params={"q": "sources"})
    assert grouped.status_code == 200
    assert "Sources" in grouped.text
    assert 'action="/wiki/lock"' in res.text
    lock = client.post(
        "/wiki/lock",
        data={"page": "sources/AAAA1111.md"},
        follow_redirects=False,
    )
    assert lock.status_code == 303
    page = read_page(root, "sources/AAAA1111.md")
    assert page is not None and page.locked


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_wiki_unsafe_page(tmp_path, monkeypatch):
    cfg, client = _client(tmp_path, monkeypatch)
    ensure_tree(wiki_dir(cfg, "ocean"), collection="ocean")
    client.cookies.set("pf_collection", "ocean")
    res = client.get("/wiki", params={"page": "../etc/passwd.md"})
    assert res.status_code == 404
    assert "not a wiki page" in res.text


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_wiki_ingest_enqueues(tmp_path, monkeypatch):
    cfg, client = _client(tmp_path, monkeypatch)
    client.cookies.set("pf_collection", "ocean/BBNJ")
    seen: list[dict] = []

    def fake(cfg, cmd_id, **kw):
        seen.append(kw)
        return {"wrote": 1, "skipped": 0, "failed": 0, "collection": kw["collection"]}

    jobs.wiki_ingest_fn = fake
    try:
        page = client.get("/wiki")
        assert page.status_code == 200
        assert 'action="/wiki/ingest"' in page.text
        res = client.post(
            "/wiki/ingest",
            data={"limit": "3", "force": "1"},
            follow_redirects=False,
        )
        assert res.status_code == 303
        loc = res.headers.get("location") or ""
        assert "run=" in loc
        cmd_id = loc.split("run=")[1].split("&")[0]
        rec: dict = {}
        deadline = time.time() + 3
        while time.time() < deadline:
            rec = client.get(f"/v1/runs/{cmd_id}").json()
            if rec.get("status") in {"done", "failed"}:
                break
            time.sleep(0.02)
        assert rec.get("status") == "done"
        assert seen[0]["collection"] == "ocean/BBNJ"
        assert seen[0]["limit"] == 3
        assert seen[0]["force"] is True
    finally:
        jobs.wiki_ingest_fn = None


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_wiki_health_findings_link(tmp_path, monkeypatch):
    from paperful.wiki.health import health_pack
    from paperful.wiki.paths import ensure_tree

    cfg, client = _client(tmp_path, monkeypatch)
    root = wiki_dir(cfg, "ocean")
    ensure_tree(root, collection="ocean")
    write_page(
        root,
        "sources/AAAA1111.md",
        "# A\n\nSee [[sources/MISSING]].\nHeld [@AAAA1111, p. 1].\n",
        {"kind": "source", "key": "AAAA1111"},
    )
    health_pack(cfg, "ocean")
    client.cookies.set("pf_collection", "ocean")
    res = client.get("/wiki")
    assert res.status_code == 200
    assert "missing_link" in res.text
    assert 'href="/wiki?page=sources/AAAA1111.md"' in res.text
