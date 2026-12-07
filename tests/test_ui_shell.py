"""Workbench shell pages (wave 1)."""

from __future__ import annotations

import json
import time

import pytest

from paperful.config import Config
from paperful.serve import create_app, fastapi_available


@pytest.mark.smoke
@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_root_redirect_and_pages_render(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    import paperful.agent_ops as ops

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    doctor = lambda _cfg, probe=False: [
        {"name": "Zotero", "status": "red", "code": "zotero_down", "detail": "down"}
    ]
    monkeypatch.setattr(ops, "doctor_payload", doctor)
    monkeypatch.setattr("paperful.ui.app.doctor_payload", doctor)
    monkeypatch.setattr(
        ops,
        "collections_tree",
        lambda _cfg: {
            "ok": False,
            "error": "Zotero is not reachable",
            "collections": [],
        },
    )
    client = TestClient(create_app(cfg))
    assert client.get("/", follow_redirects=False).status_code == 302
    assert client.get("/", follow_redirects=False).headers["location"] == "/wanted"
    for path in (
        "/wanted",
        "/discover",
        "/ask",
        "/library",
        "/wiki",
        "/activity",
        "/system",
    ):
        res = client.get(path)
        assert res.status_code == 200
        assert "Paperful" in res.text
        assert 'class="brand-logo"' in res.text
        assert 'class="brand-mark"' in res.text
        assert 'src="/static/icon.png"' in res.text
        assert "/static/fonts/fonts.css" in res.text
    logo = client.get("/static/icon.png")
    assert logo.status_code == 200
    assert logo.headers["content-type"].startswith("image/")
    wanted = client.get("/wanted")
    assert wanted.status_code == 200
    nav = wanted.text
    assert nav.index('href="/wanted"') < nav.index('href="/discover"')
    assert nav.index('href="/discover"') < nav.index('href="/ask"')
    assert nav.index('href="/ask"') < nav.index('href="/library"')
    assert nav.index('href="/library"') < nav.index('href="/wiki"')
    assert nav.index('href="/wiki"') < nav.index('href="/activity"')
    assert "Zotero offline" in wanted.text
    assert "Start Zotero" in wanted.text or "Pick a collection" in wanted.text
    assert 'formaction="/wanted/attach"' in wanted.text
    assert "/repair" not in wanted.text
    assert "/peer-review" not in wanted.text
    assert "/rewrite" not in wanted.text
    assert "/stuff" not in wanted.text
    assert 'href="/index"' not in wanted.text
    client.cookies.set("pf_advanced", "1")
    res = client.get("/wanted")
    assert "/repair" in res.text
    assert "/peer-review" in res.text
    assert "/rewrite" in res.text
    assert "/stuff" in res.text
    assert "/v1/ask" not in res.text
    assert client.get("/repair").status_code == 200
    peer_review = client.get("/peer-review")
    assert peer_review.status_code == 200
    rewrite = client.get("/rewrite")
    assert rewrite.status_code == 200
    assert "Suggest edits" in rewrite.text
    assert "accept or reject the tracked changes in Word" in rewrite.text
    assert "Run Peer review first" in rewrite.text
    assert 'href="/peer-review"' in rewrite.text
    stuff = client.get("/stuff")
    assert stuff.status_code == 200
    assert "Extra citations you already hold" in stuff.text
    assert 'name="item_key"' in stuff.text
    assert 'name="file"' in stuff.text
    assert 'name="lane"' in stuff.text
    assert ">Stuff</a>" in res.text
    assert 'name="pack_dir"' not in rewrite.text
    assert ">Rewrite</a>" not in res.text
    assert ">Suggest edits</a>" in res.text
    assert "drop-zone" in peer_review.text
    assert 'name="item_key"' in peer_review.text
    assert 'name="file"' in peer_review.text
    assert 'name="ai_model"' in peer_review.text
    assert 'name="vale"' in peer_review.text
    assert 'name="discourse"' in peer_review.text
    assert 'name="forensics"' in peer_review.text
    assert client.get("/mirror").status_code == 200
    assert client.get("/index").status_code == 200
    assert client.get("/briefs").status_code == 200
    # Briefs is reached from Index, not from the nav (13 Advanced nav items).
    assert 'href="/briefs"' not in res.text
    assert 'href="/briefs"' in client.get("/index").text
    wanted_adv = client.get("/wanted")
    assert "Recover" in wanted_adv.text
    assert "Handoff" in wanted_adv.text


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_discover_grow_shows_refs_gap(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    import paperful.agent_ops as ops

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    monkeypatch.setattr(ops, "doctor_payload", lambda _cfg, probe=False: [])
    monkeypatch.setattr("paperful.ui.app.doctor_payload", lambda _cfg, probe=False: [])
    monkeypatch.setattr(
        ops,
        "collections_tree",
        lambda _cfg: {"ok": True, "collections": []},
    )
    client = TestClient(create_app(cfg))
    client.cookies.set("pf_advanced", "1")
    grow = client.get("/discover?tab=grow")
    assert grow.status_code == 200
    assert "Refs gap" in grow.text


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_html_pages_do_not_block_on_doctor(tmp_path, monkeypatch):
    """Health chip must not run full doctor on ordinary HTML routes (GUI hang)."""
    from fastapi.testclient import TestClient

    import paperful.agent_ops as ops

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    calls = {"n": 0}

    def counting_doctor(_cfg, probe=False):
        calls["n"] += 1
        return [
            {"name": "Zotero", "status": "red", "code": "zotero_down", "detail": "down"}
        ]

    # mount_ui binds doctor_payload at import time — patch the UI module name.
    monkeypatch.setattr("paperful.ui.app.doctor_payload", counting_doctor)
    monkeypatch.setattr(
        ops,
        "collections_tree",
        lambda _cfg: {"ok": True, "collections": []},
    )
    client = TestClient(create_app(cfg))

    wanted = client.get("/wanted")
    assert wanted.status_code == 200
    assert "health-amber" in wanted.text
    assert calls["n"] == 0

    settings = client.get("/settings")
    assert settings.status_code == 200
    assert calls["n"] == 0

    system = client.get("/system")
    assert system.status_code == 200
    assert calls["n"] == 1
    assert "health-red" in system.text

    wanted2 = client.get("/wanted")
    assert wanted2.status_code == 200
    assert "health-red" in wanted2.text
    assert 'aria-label="System health: red · Zotero offline' in wanted2.text
    assert calls["n"] == 1


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_wanted_miss_surface_icon(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from paperful.store import Manifest
    from paperful.ui import jobs

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    monkeypatch.setattr("paperful.ui.app.doctor_payload", lambda _cfg, probe=False: [])
    monkeypatch.setattr(
        "paperful.ui.app.collections_tree",
        lambda _cfg: {"ok": True, "collections": []},
    )

    class _Item:
        key = "M1"
        title = "No identifier"
        doi = None
        has_pdf = False
        year = None
        arxiv_id = None
        url = ""

    monkeypatch.setattr(
        jobs,
        "_load_scope_items",
        lambda _c, _col: ([_Item()], Manifest(cfg.manifest_path)),
    )
    client = TestClient(create_app(cfg))
    client.cookies.set("pf_collection", "ocean")
    page = client.get("/wanted?tab=missing")
    assert page.status_code == 200
    assert 'class="miss-status miss-status--no_doi"' in page.text
    assert 'aria-label="No DOI or identifier to search"' in page.text
    assert "No DOI or identifier to search" in page.text


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_wanted_verification_icon_on_held(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from paperful.store import Manifest, Record, STATUS_OK
    from paperful.ui import jobs

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    monkeypatch.setattr("paperful.ui.app.doctor_payload", lambda _cfg, probe=False: [])
    monkeypatch.setattr(
        "paperful.ui.app.collections_tree",
        lambda _cfg: {"ok": True, "collections": []},
    )

    class _Item:
        key = "H1"
        title = "Mismatch"
        doi = "10.1/a"
        has_pdf = True
        year = 2024
        arxiv_id = None
        url = ""

    manifest = Manifest(cfg.manifest_path)
    manifest.write(
        Record(
            itemKey="H1",
            status=STATUS_OK,
            doi="10.1/a",
            pdf_doi="10.9/b",
            source="unpaywall",
            path="h.pdf",
        )
    )
    monkeypatch.setattr(
        jobs,
        "_load_scope_items",
        lambda _c, _col: ([_Item()], manifest),
    )
    client = TestClient(create_app(cfg))
    client.cookies.set("pf_collection", "ocean")
    page = client.get("/wanted?tab=held")
    assert page.status_code == 200
    assert 'class="miss-status miss-status--doi_mismatch"' in page.text
    assert "DOI does not match" in page.text


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_wanted_ghost_pdf_on_missing_tab(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from paperful.store import Manifest
    from paperful.ui import jobs

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    monkeypatch.setattr("paperful.ui.app.doctor_payload", lambda _cfg, probe=False: [])
    monkeypatch.setattr(
        "paperful.ui.app.collections_tree",
        lambda _cfg: {"ok": True, "collections": []},
    )

    class _Item:
        key = "G1"
        title = "Ghost"
        doi = "10.1/g"
        has_pdf = True
        year = 2024
        arxiv_id = None
        url = ""

    monkeypatch.setattr(
        jobs,
        "_load_scope_items",
        lambda _c, _col: ([_Item()], Manifest(cfg.manifest_path)),
    )
    client = TestClient(create_app(cfg))
    client.cookies.set("pf_collection", "ocean")
    page = client.get("/wanted")
    assert page.status_code == 200
    assert 'href="/wanted?tab=missing"' in page.text
    assert 'class="miss-status miss-status--missing"' in page.text
    assert "No PDF file on disk" in page.text


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_wanted_items_are_paginated(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from paperful.store import Manifest
    from paperful.ui import jobs

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    monkeypatch.setattr("paperful.ui.app.doctor_payload", lambda _cfg, probe=False: [])
    monkeypatch.setattr(
        "paperful.ui.app.collections_tree",
        lambda _cfg: {"ok": True, "collections": []},
    )

    class _Item:
        def __init__(self, n: int):
            self.key = f"K{n:02d}"
            self.title = f"Paper {n:02d}"
            self.doi = None
            self.has_pdf = False
            self.year = 2000 + n
            self.arxiv_id = None
            self.url = ""

    items = [_Item(n) for n in range(30)]
    monkeypatch.setattr(
        jobs,
        "_load_scope_items",
        lambda _c, _col: (items, Manifest(cfg.manifest_path)),
    )
    client = TestClient(create_app(cfg))
    client.cookies.set("pf_collection", "ocean")
    page = client.get("/wanted?tab=missing&per_page=25")
    assert page.status_code == 200
    assert "Order by" in page.text
    assert "Per page" in page.text
    assert "Filter" in page.text
    assert "1–25" in page.text
    assert "of 30" in page.text
    assert "Paper 00" in page.text
    assert "Paper 24" in page.text
    assert "Paper 25" not in page.text
    assert 'href="/wanted?tab=missing&amp;per_page=25&amp;page=2"' in page.text
    next_page = client.get("/wanted?tab=missing&per_page=25&page=2")
    assert next_page.status_code == 200
    assert "Paper 25" in next_page.text
    assert "Paper 00" not in next_page.text
    newest = client.get("/wanted?tab=missing&per_page=25&order=year_new")
    assert newest.status_code == 200
    body = newest.text
    assert body.index("Paper 29") < body.index("Paper 28")


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_library_nests_collections(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    monkeypatch.setattr("paperful.ui.app.doctor_payload", lambda _cfg, probe=False: [])
    monkeypatch.setattr(
        "paperful.ui.app.collections_tree",
        lambda _cfg: {
            "ok": True,
            "collections": [
                {
                    "path": "AO",
                    "name": "AO",
                    "key": "1",
                    "items": 267,
                    "missing_pdf": 10,
                },
                {
                    "path": "AO/Mini meta studies",
                    "name": "Mini meta studies",
                    "key": "2",
                    "items": 0,
                    "missing_pdf": 0,
                },
                {
                    "path": "AO/Mini meta studies/Coffee",
                    "name": "Coffee",
                    "key": "3",
                    "items": 0,
                    "missing_pdf": 0,
                },
            ],
        },
    )
    client = TestClient(create_app(cfg))
    res = client.get("/library")
    assert res.status_code == 200
    assert "<details" in res.text
    assert 'class="coll-toggle"' in res.text
    assert "<summary" in res.text
    assert 'summary class="coll-head"' not in res.text
    assert "Mini meta studies" in res.text
    assert "Coffee" in res.text
    assert "built-in method items" not in res.text
    assert ">267<" in res.text
    assert 'class="icon-btn"' in res.text
    assert 'aria-label="Set scope to ' in res.text
    assert ">Set scope</button>" not in res.text


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_archive_lists_use_details(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    cfg.llm_enabled = True
    cfg.rag_enabled = True
    cfg.reports_dir.mkdir(parents=True)
    (cfg.reports_dir / "ocean-bbnj.html").write_text("<p>r</p>", encoding="utf-8")
    runs = cfg.state_dir / "runs"
    runs.mkdir(parents=True)
    (runs / "20260101T000000Z-lint.json").write_text("{}", encoding="utf-8")
    watch = cfg.state_dir / "snowball" / "watches" / "topic-watch"
    watch.mkdir(parents=True)
    monkeypatch.setattr("paperful.ui.app.doctor_payload", lambda _cfg, probe=False: [])
    monkeypatch.setattr(
        "paperful.ui.app.collections_tree",
        lambda _cfg: {"ok": True, "collections": []},
    )
    client = TestClient(create_app(cfg))
    client.cookies.set("pf_advanced", "1")
    briefs = client.get("/briefs")
    assert briefs.status_code == 200
    assert "<summary>Recent reports (1)</summary>" in briefs.text
    repair = client.get("/repair")
    assert repair.status_code == 200
    assert "<summary>Queued files (1)</summary>" in repair.text
    assert "20260101T000000Z-lint.json" in repair.text
    discover = client.get("/discover")
    assert discover.status_code == 200
    assert "<h2>Following</h2>" in discover.text
    assert "topic-watch" in discover.text
    index = client.get("/index")
    assert index.status_code == 200
    assert "<summary>Recent reports (1)</summary>" in index.text


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_pages_include_beginner_help(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    cfg.llm_enabled = True
    cfg.rag_enabled = True
    monkeypatch.setattr("paperful.ui.app.doctor_payload", lambda _cfg, probe=False: [])
    monkeypatch.setattr(
        "paperful.ui.app.collections_tree",
        lambda _cfg: {"ok": True, "collections": []},
    )
    client = TestClient(create_app(cfg))

    wanted = client.get("/wanted")
    assert wanted.status_code == 200
    assert 'class="page-lede"' in wanted.text
    assert "Missing</strong> has no file yet" in wanted.text
    assert 'class="help-tip"' in wanted.text
    assert 'class="help-tip-bubble"' in wanted.text
    assert "Zotero collection currently in scope" in wanted.text
    assert "Leave this off until you know what a control does" in wanted.text

    library = client.get("/library")
    assert library.status_code == 200
    assert "target icon sets the collection chip" in library.text

    discover = client.get("/discover")
    assert discover.status_code == 200
    assert "Nothing is added to Zotero until you Preview apply" in discover.text
    assert "Treat query words as OR" not in discover.text

    activity = client.get("/activity")
    assert "Jobs this workbench has started" in activity.text

    system = client.get("/system")
    assert "Health checks for Zotero" in system.text

    client.cookies.set("pf_advanced", "1")
    wanted_adv = client.get("/wanted")
    assert "Try again on items that already came back empty" in wanted_adv.text
    assert "The file may be a different paper" in wanted_adv.text

    discover_adv = client.get("/discover")
    assert "Treat query words as OR instead of AND" in discover_adv.text

    mirror = client.get("/mirror")
    assert mirror.status_code == 200
    assert "Accept gone (dangerous)" in mirror.text
    assert "different library" in mirror.text
    assert "help-tip--danger" in mirror.text
    assert "lazy: copy a PDF into the mirror" in mirror.text

    index = client.get("/index")
    assert index.status_code == 200
    assert "LLM extract lane" in index.text
    assert "Costs tokens" in index.text
    assert "Ignore cached answered-check rows" in index.text

    ask = client.get("/ask")
    assert ask.status_code == 200
    assert 'class="page-lede"' in ask.text

    briefs = client.get("/briefs")
    assert "Regenerate even when a summary already exists" in briefs.text

    repair = client.get("/repair")
    assert "Always Preview first" in repair.text
    assert "Title+year merges are off unless you opt in" in repair.text

    settings = client.get("/settings")
    assert "Unpaywall needs a real email" in settings.text

    peer_review = client.get("/peer-review")
    assert peer_review.status_code == 200
    assert "Get independent reviewer notes" in peer_review.text
    assert "Argue against my conclusions" in peer_review.text
    assert "Compare with published work (goes online)" in peer_review.text
    assert "Find gaps section by section" in peer_review.text
    assert "> MARG-S multi-agent" not in peer_review.text
    assert "> Verify (section swarm)" not in peer_review.text
    assert "> Claims (intra-doc ledger)" not in peer_review.text

    rewrite = client.get("/rewrite")
    assert rewrite.status_code == 200
    assert "Run Peer review first" in rewrite.text
    assert "Turn a peer-review pack into tracked changes" in rewrite.text

    stuff = client.get("/stuff")
    assert stuff.status_code == 200
    assert "no library write" in stuff.text
    assert "paperful stuff" in stuff.text


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_peer_review_workbench_llm_checkboxes(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    import paperful.agent_ops as ops
    from paperful.ui import jobs

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    cfg.llm_enabled = True
    cfg.peer_review_llm = True
    cfg.peer_review_advanced = True
    cfg.grobid_enabled = True
    monkeypatch.setattr(ops, "doctor_payload", lambda _cfg, probe=False: [])
    monkeypatch.setattr("paperful.ui.app.doctor_payload", lambda _cfg, probe=False: [])
    monkeypatch.setattr(
        ops,
        "collections_tree",
        lambda _cfg: {"ok": True, "collections": []},
    )
    seen: list[dict] = []

    def fake(cfg, cmd_id, **kw):
        seen.append(kw)
        return {"ok": True, "pack_dir": str(tmp_path / "pack")}

    jobs.peer_review_fn = fake
    try:
        client = TestClient(create_app(cfg))
        client.cookies.set("pf_advanced", "1")
        page = client.get("/peer-review")
        assert page.status_code == 200
        assert 'name="lane"' in page.text
        assert 'value="reviewers"' in page.text
        assert 'value="marg"' in page.text
        assert 'value="adversary"' in page.text
        assert 'value="outline"' in page.text
        assert 'value="claims"' in page.text
        assert 'value="verify"' in page.text
        assert 'name="grobid"' in page.text
        assert "Get independent reviewer notes" in page.text
        assert "Review experiments, clarity, and impact" in page.text
        assert "Argue against my conclusions" in page.text
        assert "Review this as an outline" in page.text
        assert "Show which claims this text supports" in page.text
        assert "Find gaps section by section" in page.text
        assert "Compare with this library" in page.text
        assert "Compare with published work (goes online)" in page.text
        assert "Not a truth check" in page.text
        assert "> MARG-S multi-agent" not in page.text
        assert "> Verify (section swarm)" not in page.text
        assert page.text.count("checked") >= 3
        res = client.post(
            "/peer-review",
            data={"lane": "reviewers", "grobid": "1", "llm": "1", "advanced": "1"},
            files={
                "file": (
                    "draft.md",
                    b"See Figure 2 under the ABC protocol.",
                    "text/markdown",
                )
            },
            follow_redirects=False,
        )
        assert res.status_code == 303
        loc = res.headers.get("location") or ""
        assert "run=" in loc
        deadline = time.time() + 3.0
        rec = {}
        cmd_id = loc.split("run=")[1].split("&")[0]
        while time.time() < deadline:
            rec = client.get(f"/v1/runs/{cmd_id}").json()
            if rec.get("status") in {"done", "failed"}:
                break
            time.sleep(0.02)
        assert rec.get("status") == "done", rec
        assert seen
        assert seen[0]["lanes"] == ["reviewers", "marg"]
        assert seen[0]["llm"] is True
        assert seen[0]["advanced"] is True
        assert seen[0]["grobid"] is True
    finally:
        jobs.peer_review_fn = None


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_peer_review_workbench_unions_extra_collections(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    import paperful.agent_ops as ops
    from paperful.ui import jobs

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    monkeypatch.setattr(ops, "doctor_payload", lambda _cfg, probe=False: [])
    monkeypatch.setattr("paperful.ui.app.doctor_payload", lambda _cfg, probe=False: [])
    monkeypatch.setattr(
        ops,
        "collections_tree",
        lambda _cfg: {"ok": True, "collections": []},
    )
    seen: list[dict] = []

    def fake(cfg, cmd_id, **kw):
        seen.append(kw)
        return {"ok": True, "pack_dir": str(tmp_path / "pack")}

    jobs.peer_review_fn = fake
    try:
        client = TestClient(create_app(cfg))
        client.cookies.set("pf_collection", "Lab papers")
        res = client.post(
            "/peer-review",
            data={"overlap_collection": "Prior art\nReviewer copies"},
            files={
                "file": (
                    "draft.md",
                    b"See Figure 2 under the ABC protocol.",
                    "text/markdown",
                )
            },
            follow_redirects=False,
        )
        assert res.status_code == 303
        loc = res.headers.get("location") or ""
        cmd_id = loc.split("run=")[1].split("&")[0]
        deadline = time.time() + 3.0
        rec = {}
        while time.time() < deadline:
            rec = client.get(f"/v1/runs/{cmd_id}").json()
            if rec.get("status") in {"done", "failed"}:
                break
            time.sleep(0.02)
        assert rec.get("status") == "done", rec
        assert seen
        assert seen[0]["collection"] == [
            "Lab papers",
            "Prior art",
            "Reviewer copies",
        ]
    finally:
        jobs.peer_review_fn = None


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_stuff_workbench_item_or_file(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    import paperful.agent_ops as ops
    from paperful.ui import jobs

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    cfg.rag_enabled = True
    monkeypatch.setattr(ops, "doctor_payload", lambda _cfg, probe=False: [])
    monkeypatch.setattr("paperful.ui.app.doctor_payload", lambda _cfg, probe=False: [])
    monkeypatch.setattr(
        ops,
        "collections_tree",
        lambda _cfg: {"ok": True, "collections": []},
    )
    seen: list[dict] = []

    def fake(cfg, cmd_id, **kw):
        seen.append(kw)
        return {
            "ok": True,
            "pack_dir": str(tmp_path / "pack"),
            "stuff_id": "file-draft",
            "counts": {"units": 2, "hits": 4, "skips": 0, "unique_sources": 1},
            "units": 2,
            "lane": kw.get("lane") or "manuscript",
        }

    jobs.stuff_fn = fake
    try:
        client = TestClient(create_app(cfg))
        client.cookies.set("pf_advanced", "1")
        page = client.get("/stuff")
        assert page.status_code == 200
        assert 'name="lane"' in page.text
        assert 'value="manuscript"' in page.text
        assert 'value="outline"' in page.text
        assert 'name="k"' in page.text
        assert "Write child note" not in page.text
        assert 'name="apply"' not in page.text
        empty = client.post("/stuff", data={}, follow_redirects=False)
        assert empty.status_code == 303
        assert "error=target" in (empty.headers.get("location") or "")
        res = client.post(
            "/stuff",
            data={"lane": "outline", "k": "2"},
            files={
                "file": (
                    "draft.md",
                    b"Coastal states must consult on BBNJ area-based tools.",
                    "text/markdown",
                )
            },
            follow_redirects=False,
        )
        assert res.status_code == 303
        loc = res.headers.get("location") or ""
        assert "run=" in loc
        deadline = time.time() + 3.0
        rec = {}
        cmd_id = loc.split("run=")[1].split("&")[0]
        while time.time() < deadline:
            rec = client.get(f"/v1/runs/{cmd_id}").json()
            if rec.get("status") in {"done", "failed"}:
                break
            time.sleep(0.02)
        assert rec.get("status") == "done", rec
        assert seen
        assert seen[0]["lane"] == "outline"
        assert seen[0]["k"] == 2
        assert seen[0]["item_key"] == ""
        assert seen[0]["staged_path"] is not None
        both = client.post(
            "/stuff",
            data={"item_key": "ABCD1234", "lane": "manuscript"},
            files={
                "file": ("draft.md", b"hello", "text/markdown"),
            },
            follow_redirects=False,
        )
        assert both.status_code == 303
        assert "error=target" in (both.headers.get("location") or "")
        jail = client.get(
            "/stuff/download/pack.md",
            params={"pack_dir": "/tmp"},
            follow_redirects=False,
        )
        assert jail.status_code in {303, 307, 302}
    finally:
        jobs.stuff_fn = None


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_rewrite_form_after_peer_review_pack(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    pack = cfg.state_dir / "peer-reviews" / "file-draft" / "20261027T000000Z"
    pack.mkdir(parents=True)
    (pack / "pack.json").write_text(
        json.dumps(
            {
                "schema": "paperful.peer_review.pack.v1",
                "input": {"title": "Draft"},
                "counts": {"findings": 3},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr("paperful.ui.app.doctor_payload", lambda _cfg, probe=False: [])
    monkeypatch.setattr(
        "paperful.ui.app.collections_tree",
        lambda _cfg: {"ok": True, "collections": []},
    )
    client = TestClient(create_app(cfg))
    client.cookies.set("pf_advanced", "1")
    page = client.get("/rewrite")
    assert page.status_code == 200
    assert 'name="pack_dir"' in page.text
    assert 'name="sanitize_invisible"' in page.text
    assert 'name="sanitize_c2pa"' in page.text
    assert 'name="sanitize_trackers"' in page.text
    assert "Suggest edits" in page.text
    assert "Run Peer review first" not in page.text
    assert ">Rewrite</a>" not in page.text


def test_dockerfile_includes_serve_extra():
    from pathlib import Path

    text = Path("Dockerfile").read_text(encoding="utf-8")
    assert "--extra serve" in text


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_html_404_and_500_pages(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    monkeypatch.setattr("paperful.ui.app.doctor_payload", lambda _c, probe=False: [])
    monkeypatch.setattr(
        "paperful.ui.app.collections_tree", lambda _c: {"ok": True, "collections": []}
    )
    client = TestClient(create_app(cfg), raise_server_exceptions=False)
    html = client.get("/nope", headers={"Accept": "text/html"})
    assert html.status_code == 404
    assert "Page not found" in html.text
    assert 'href="/activity"' in html.text
    api = client.get("/nope", headers={"Accept": "application/json"})
    assert api.status_code == 404
    assert api.json()["ok"] is False
    assert client.get("/v1/runs/zzz").json() == {"ok": False, "error": "not found"}
    # A job-queue overflow surfaces as a readable 503, not a trace page.
    from paperful.ui import commands

    monkeypatch.setattr(commands, "MAX_QUEUED_JOBS", 0)
    res = client.post(
        "/system/recheck",
        headers={"Accept": "text/html", "Referer": "http://testserver/system"},
        follow_redirects=False,
    )
    assert res.status_code == 503
    assert "The workbench is busy" in res.text
    assert "too many queued jobs" in res.text
    assert 'href="/system"' in res.text


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_system_renders_from_cache_and_recheck_is_a_job(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    calls = {"n": 0}

    def counting_doctor(_cfg, probe=False):
        calls["n"] += 1
        return [
            {
                "name": "Zotero",
                "status": "red",
                "code": "zotero_down",
                "detail": "down",
            },
            {"name": "email", "status": "green", "code": "", "detail": "a@b.org"},
        ]

    monkeypatch.setattr("paperful.ui.app.doctor_payload", counting_doctor)
    monkeypatch.setattr(
        "paperful.ui.app.collections_tree", lambda _c: {"ok": True, "collections": []}
    )
    client = TestClient(create_app(cfg))
    first = client.get("/system")
    assert first.status_code == 200
    assert calls["n"] == 1
    assert 'action="/system/recheck"' in first.text
    assert "status-red" in first.text
    # Green rows show detail, not an instruction; red rows show the next step.
    assert "<strong>" in first.text
    second = client.get("/system")
    assert calls["n"] == 1, "second visit must render from the process cache"
    assert "data-ts=" in second.text
    res = client.post("/system/recheck", follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"].startswith("/system?run=")
    cmd_id = res.headers["location"].split("run=")[1]
    from paperful.ui import commands

    for _ in range(200):
        rec = commands.read_command(cfg, cmd_id)
        if rec and rec["status"] in ("done", "failed"):
            break
        time.sleep(0.01)
    assert rec["status"] == "done"
    assert rec["verb"] == "doctor"
    assert rec["result"]["health"] == "red"
    assert calls["n"] == 2


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_library_counts_cached_and_refreshable(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    calls = {"n": 0}

    def counting_tree(_cfg):
        calls["n"] += 1
        return {
            "ok": True,
            "collections": [
                {"path": "A", "name": "A", "key": "K1", "items": 3, "missing_pdf": 1}
            ],
        }

    monkeypatch.setattr("paperful.ui.app.doctor_payload", lambda _c, probe=False: [])
    monkeypatch.setattr("paperful.ui.app.collections_tree", counting_tree)
    client = TestClient(create_app(cfg))
    assert client.get("/library").status_code == 200
    assert client.get("/library").status_code == 200
    assert calls["n"] == 1
    res = client.post("/library/refresh", follow_redirects=False)
    assert res.status_code == 303
    assert client.get(res.headers["location"]).status_code == 200
    assert calls["n"] == 2


@pytest.mark.skipif(not fastapi_available(), reason="paperful[serve] extra missing")
def test_library_citations_column_sort_and_refresh_job(tmp_path, monkeypatch):
    from datetime import datetime, timezone

    from fastapi.testclient import TestClient

    from paperful.metrics import write_cache
    from paperful.store import Manifest
    from paperful.ui import jobs

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)

    class _Item:
        def __init__(self, key: str, title: str):
            self.key = key
            self.title = title
            self.doi = "10.1000/" + key.lower()
            self.has_pdf = False
            self.year = 2020
            self.arxiv_id = None
            self.url = ""

    items = [_Item("LOW", "Aaa"), _Item("HIGH", "Bbb")]
    write_cache(
        cfg,
        {
            "LOW": {"cited_by_count": 2, "source": "openalex"},
            "HIGH": {"cited_by_count": 90, "source": "openalex"},
        },
        now=datetime(2026, 11, 26, tzinfo=timezone.utc),
    )
    monkeypatch.setattr("paperful.ui.app.doctor_payload", lambda _c, probe=False: [])
    monkeypatch.setattr(
        "paperful.ui.app.collections_tree",
        lambda _c: {
            "ok": True,
            "collections": [
                {
                    "path": "ocean",
                    "name": "ocean",
                    "key": "C1",
                    "items": 2,
                    "missing_pdf": 2,
                }
            ],
        },
    )
    monkeypatch.setattr(
        jobs,
        "load_scope_items_cached",
        lambda _c, _col, force=False: (items, Manifest(cfg.manifest_path)),
    )
    hooked = {"n": 0}

    def _hook(cfg_in, cmd_id, *, collection, stale_days=None, apply=False):
        hooked["n"] += 1
        hooked["collection"] = collection
        hooked["apply"] = apply
        return {"counts": {"updated": 2, "fetched": 2, "unresolved": 0}, "folder": ""}

    monkeypatch.setattr(jobs, "metrics_refresh_fn", _hook)
    client = TestClient(create_app(cfg))
    client.cookies.set("pf_collection", "ocean")
    page = client.get("/library")
    assert page.status_code == 200
    assert "Refresh citations" in page.text
    assert "Write notes in Zotero" in page.text
    assert ">Citations<" in page.text or "sort=citations" in page.text
    ranked = client.get("/library?sort=citations")
    assert ranked.status_code == 200
    body = ranked.text
    assert body.index("Bbb") < body.index("Aaa")
    res = client.post("/library/metrics", follow_redirects=False)
    assert res.status_code == 303
    loc = res.headers.get("location") or ""
    assert "run=" in loc
    deadline = time.time() + 3.0
    while time.time() < deadline and hooked["n"] == 0:
        time.sleep(0.02)
    assert hooked["n"] == 1
    assert hooked["collection"] == "ocean"
    assert hooked["apply"] is False
    notes = client.post("/library/metrics", data={"apply": "1"}, follow_redirects=False)
    assert notes.status_code == 303
    deadline = time.time() + 3.0
    while time.time() < deadline and hooked["n"] < 2:
        time.sleep(0.02)
    assert hooked["n"] == 2
    assert hooked["apply"] is True


def test_prefs_advanced_never_redirects_off_host(tmp_path, monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    monkeypatch.setattr("paperful.ui.app.doctor_payload", lambda _c, probe=False: [])
    monkeypatch.setattr(
        "paperful.ui.app.collections_tree", lambda _c: {"ok": True, "collections": []}
    )
    client = TestClient(create_app(cfg))
    res = client.post(
        "/prefs/advanced",
        data={"advanced": "1"},
        headers={"Referer": "http://testserver/discover?tab=people"},
        follow_redirects=False,
    )
    assert res.headers["location"] == "/discover?tab=people"
    res = client.post(
        "/prefs/collection",
        data={"collection": "A", "next": "//evil.example/x"},
        follow_redirects=False,
    )
    assert res.headers["location"] == "/library"
    res = client.post(
        "/prefs/collection",
        data={"collection": "A", "next": "/wanted?tab=held"},
        follow_redirects=False,
    )
    assert res.headers["location"] == "/wanted?tab=held"
