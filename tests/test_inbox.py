"""PDF drop-folder watch and ingest."""

from __future__ import annotations

from collections import deque
from pathlib import Path

import pytest

from paperful.handoff import HINT_OPENABLE, MissingPdf, parse_handoff
from paperful.inbox import (
    SeenLedger,
    build_doi_index,
    ensure_inbox_dirs,
    list_candidate_drops,
    list_candidate_pdfs,
    match_pdf,
    move_unmatched,
    process_candidates,
    wait_stable,
)
from paperful.store import Manifest, STATUS_ATTACHED
from tests.conftest import make_item


def test_parse_handoff_accepts_watch():
    assert parse_handoff("watch") == "watch"
    assert parse_handoff("WATCH") == "watch"


def test_ensure_inbox_dirs(cfg, tmp_path: Path):
    cfg.inbox_dir = str(tmp_path / "drop")
    root = ensure_inbox_dirs(cfg)
    assert root.is_dir()
    assert (root / "unmatched").is_dir()


def test_ensure_inbox_dirs_requires_config(cfg):
    cfg.inbox_dir = ""
    with pytest.raises(ValueError, match="inbox"):
        ensure_inbox_dirs(cfg)


def test_wait_stable_immediate_when_settle_zero(tmp_path: Path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF-1.4 x")
    assert wait_stable(pdf, 0.0) is True


def test_build_doi_index_skips_ambiguous_and_has_pdf():
    items = [
        make_item(key="A", doi="10.1000/x", has_pdf=False),
        make_item(key="B", doi="10.1000/x", has_pdf=False),
        make_item(key="C", doi="10.1000/y", has_pdf=True),
        make_item(key="D", doi="10.1000/z", has_pdf=False),
    ]
    index = build_doi_index(items)
    assert "10.1000/x" not in index
    assert "10.1000/y" not in index
    assert index["10.1000/z"].key == "D"


def test_match_pdf_doi_then_fifo(tmp_path: Path, monkeypatch):
    pdf = tmp_path / "p.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    item = make_item(key="DOI1", doi="10.1000/match", has_pdf=False)
    fifo_item = make_item(key="FIFO1", doi="10.1000/fifo", has_pdf=False)
    index = {"10.1000/match": item}
    queue = deque(
        [
            MissingPdf(
                key="FIFO1",
                title="t",
                doi="10.1000/fifo",
                url="https://x/a.pdf",
                hint=HINT_OPENABLE,
                attempts=[],
            )
        ]
    )
    by_key = {"FIFO1": fifo_item}

    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/match")
    hit = match_pdf(pdf, doi_index=index, fifo_queue=queue, items_by_key=by_key)
    assert hit.item is item and hit.how == "doi"
    assert len(queue) == 1

    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: None)
    hit = match_pdf(pdf, doi_index={}, fifo_queue=queue, items_by_key=by_key)
    assert hit.item is fifo_item and hit.how == "fifo"
    assert len(queue) == 0


def test_list_candidate_skips_partial_names(tmp_path: Path):
    good = tmp_path / "ok.pdf"
    good.write_bytes(b"%PDF")
    (tmp_path / "bad.pdf.crdownload").write_bytes(b"x")
    (tmp_path / "unmatched").mkdir()
    (tmp_path / "unmatched" / "other.pdf").write_bytes(b"%PDF")
    assert list_candidate_pdfs(tmp_path) == [good]


def test_move_unmatched(tmp_path: Path):
    root = tmp_path / "inbox"
    root.mkdir()
    pdf = root / "orphan.pdf"
    pdf.write_bytes(b"%PDF")
    dest = move_unmatched(root, pdf)
    assert dest.parent.name == "unmatched"
    assert dest.is_file()
    assert not pdf.exists()


def test_seen_ledger_skips_repeat(cfg, tmp_path: Path, monkeypatch):
    root = tmp_path / "inbox"
    cfg.inbox_dir = str(root)
    cfg.state_dir = tmp_path / "state"
    cfg.out_dir = tmp_path / "out"
    cfg.state_dir.mkdir()
    cfg.min_pdf_bytes = 1000
    ensure_inbox_dirs(cfg)
    pdf = root / "a.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"x" * 2000)
    item = make_item(key="K1", doi="10.1000/a", has_pdf=False)

    class Backend:
        def supports_write(self):
            return True

        def attach(self, key, path, title=None, note=None):
            class R:
                ok = True
                reason = "ok"

            return R()

    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/a")
    stats = process_candidates(
        cfg,
        Backend(),
        Manifest(cfg.manifest_path),
        [item],
        once=True,
        settle_seconds=0.0,
        on_status=lambda _m: None,
    )
    assert stats.attached == 1
    assert not pdf.exists()

    # Drop a new file with same bytes fingerprint after recreate — ledger should skip
    # once path exists again with identical content fingerprint from prior ingest.
    # Re-create under a new name so path differs; ledger keys on full fingerprint.
    pdf2 = root / "b.pdf"
    pdf2.write_bytes(b"%PDF-1.4 " + b"x" * 2000)
    item2 = make_item(key="K2", doi="10.1000/b", has_pdf=False)
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/b")
    stats2 = process_candidates(
        cfg,
        Backend(),
        Manifest(cfg.manifest_path),
        [item2],
        once=True,
        settle_seconds=0.0,
    )
    assert stats2.attached == 1

    # Same path+size+digest as a prior ledger row → skipped (mtime must match;
    # rewrite can cross a second boundary, so restore the recorded mtime).
    import json
    import os

    from paperful.inbox import _fingerprint

    pdf3 = root / "b.pdf"
    payload = b"%PDF-1.4 " + b"x" * 2000
    pdf3.write_bytes(payload)
    digest = __import__("hashlib").md5(payload).hexdigest()
    resolved = str(pdf3.resolve())
    for line in cfg.inbox_seen_path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        fp = str(row.get("fingerprint") or "")
        parts = fp.split("|")
        if len(parts) == 4 and parts[0] == resolved and parts[3] == digest:
            mtime = int(parts[2])
            os.utime(pdf3, (mtime, mtime))
            break
    ledger = SeenLedger(cfg.inbox_seen_path)
    assert ledger.has(_fingerprint(pdf3))
    stats3 = process_candidates(
        cfg,
        Backend(),
        Manifest(cfg.manifest_path),
        [make_item(key="K3", doi="10.1000/c", has_pdf=False)],
        once=True,
        settle_seconds=0.0,
    )
    assert stats3.skipped >= 1
    assert stats3.attached == 0


def test_process_unmatched_moves_file(cfg, tmp_path: Path, monkeypatch):
    root = tmp_path / "inbox"
    cfg.inbox_dir = str(root)
    cfg.state_dir = tmp_path / "state"
    cfg.out_dir = tmp_path / "out"
    cfg.state_dir.mkdir()
    cfg.min_pdf_bytes = 100
    ensure_inbox_dirs(cfg)
    pdf = root / "nope.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"y" * 200)
    monkeypatch.setattr(
        "paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/missing"
    )

    class Backend:
        def supports_write(self):
            return True

        def attach(self, *a, **k):
            raise AssertionError("should not attach")

    stats = process_candidates(
        cfg,
        Backend(),
        Manifest(cfg.manifest_path),
        [make_item(key="Z", doi="10.1000/other", has_pdf=False)],
        once=True,
        settle_seconds=0.0,
    )
    assert stats.unmatched == 1
    assert (root / "unmatched" / "nope.pdf").is_file()


def test_process_attach_by_doi(cfg, tmp_path: Path, monkeypatch):
    root = tmp_path / "inbox"
    cfg.inbox_dir = str(root)
    cfg.state_dir = tmp_path / "state"
    cfg.out_dir = tmp_path / "out"
    cfg.state_dir.mkdir()
    cfg.min_pdf_bytes = 1000
    ensure_inbox_dirs(cfg)
    pdf = root / "paper.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"z" * 2000)
    item = make_item(
        key="ATT1", doi="10.1000/ok", has_pdf=False, collection_paths=["Col"]
    )
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/ok")
    attached: list[str] = []

    class Backend:
        def supports_write(self):
            return True

        def attach(self, key, path, title=None, note=None):
            attached.append(key)

            class R:
                ok = True
                reason = "ok"

            return R()

    manifest = Manifest(cfg.manifest_path)
    stats = process_candidates(
        cfg,
        Backend(),
        manifest,
        [item],
        once=True,
        settle_seconds=0.0,
    )
    assert stats.attached == 1
    assert attached == ["ATT1"]
    assert manifest.records["ATT1"].status == STATUS_ATTACHED
    assert manifest.records["ATT1"].source == "inbox"
    assert not pdf.exists()


def test_process_fifo_when_no_doi(cfg, tmp_path: Path, monkeypatch):
    root = tmp_path / "inbox"
    cfg.inbox_dir = str(root)
    cfg.state_dir = tmp_path / "state"
    cfg.out_dir = tmp_path / "out"
    cfg.state_dir.mkdir()
    cfg.min_pdf_bytes = 1000
    ensure_inbox_dirs(cfg)
    pdf = root / "hand.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"f" * 2000)
    item = make_item(
        key="FIFO2", doi="10.1000/fifo2", has_pdf=False, collection_paths=["Col"]
    )
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: None)
    attached: list[str] = []

    class Backend:
        def supports_write(self):
            return True

        def attach(self, key, path, title=None, note=None):
            attached.append(key)

            class R:
                ok = True
                reason = "ok"

            return R()

    from paperful.inbox import fifo_from_missing

    queue = fifo_from_missing(
        [
            MissingPdf(
                key="FIFO2",
                title="t",
                doi="10.1000/fifo2",
                url="https://x/a.pdf",
                hint=HINT_OPENABLE,
                attempts=[],
            )
        ]
    )
    stats = process_candidates(
        cfg,
        Backend(),
        Manifest(cfg.manifest_path),
        [item],
        fifo_queue=queue,
        once=True,
        settle_seconds=0.0,
    )
    assert stats.attached == 1 and attached == ["FIFO2"]


def test_idle_stops_watch_loop(cfg, tmp_path: Path):
    root = tmp_path / "inbox"
    cfg.inbox_dir = str(root)
    cfg.state_dir = tmp_path / "state"
    cfg.out_dir = tmp_path / "out"
    cfg.state_dir.mkdir()
    ensure_inbox_dirs(cfg)

    class Backend:
        def supports_write(self):
            return True

        def attach(self, *a, **k):
            raise AssertionError("no files")

    import time as _time

    stats = process_candidates(
        cfg,
        Backend(),
        Manifest(cfg.manifest_path),
        [make_item(key="I", doi="10.1000/i", has_pdf=False)],
        once=False,
        idle_seconds=0.05,
        poll_seconds=0.02,
        settle_seconds=0.0,
        sleep_fn=_time.sleep,
    )
    assert stats.quit_reason == "idle"
    assert stats.attached == 0


def test_title_fingerprint_attach(cfg, tmp_path: Path, monkeypatch):
    root = tmp_path / "inbox"
    cfg.inbox_dir = str(root)
    cfg.state_dir = tmp_path / "state"
    cfg.out_dir = tmp_path / "out"
    cfg.state_dir.mkdir()
    cfg.min_pdf_bytes = 1000
    cfg.inbox_match = "doi+title"
    ensure_inbox_dirs(cfg)
    pdf = root / "Marine governance thresholds 2021.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"z" * 2000)
    item = make_item(
        key="T1",
        doi=None,
        title="Marine governance thresholds",
        year=2021,
        has_pdf=False,
        collection_paths=["Col"],
    )
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: None)
    monkeypatch.setattr(
        "paperful.inbox_match.text_from_pdf",
        lambda *_a, **_k: "Marine governance thresholds\n2021 ocean policy",
    )
    monkeypatch.setattr("paperful.pdfid._pypdf_title", lambda _p: "")
    attached: list[str] = []

    class Backend:
        def supports_write(self):
            return True

        def attach(self, key, path, title=None, note=None):
            attached.append(key)

            class R:
                ok = True
                reason = "ok"

            return R()

    stats = process_candidates(
        cfg,
        Backend(),
        Manifest(cfg.manifest_path),
        [item],
        once=True,
        settle_seconds=0.0,
    )
    assert stats.attached == 1
    assert attached == ["T1"]
    assert stats.events[0].how == "title_fingerprint"


def test_hold_before_unmatched(cfg, tmp_path: Path, monkeypatch):
    root = tmp_path / "inbox"
    cfg.inbox_dir = str(root)
    cfg.state_dir = tmp_path / "state"
    cfg.out_dir = tmp_path / "out"
    cfg.state_dir.mkdir()
    cfg.min_pdf_bytes = 100
    cfg.inbox_quarantine_after_s = 60.0
    ensure_inbox_dirs(cfg)
    pdf = root / "later.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"y" * 200)
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: None)

    class Backend:
        def supports_write(self):
            return True

        def attach(self, *a, **k):
            raise AssertionError("should not attach")

    stats = process_candidates(
        cfg,
        Backend(),
        Manifest(cfg.manifest_path),
        [make_item(key="Z", doi="10.1000/other", has_pdf=False)],
        once=True,
        settle_seconds=0.0,
    )
    assert stats.held == 1
    assert pdf.is_file()
    assert not (root / "unmatched" / "later.pdf").exists()


def test_gated_proposal_apply_reject(cfg, tmp_path: Path, monkeypatch):
    from paperful.inbox import apply_proposal, reject_proposal
    from paperful.inbox_match import list_proposals
    from paperful.resolve import WorkMeta

    root = tmp_path / "inbox"
    cfg.inbox_dir = str(root)
    cfg.state_dir = tmp_path / "state"
    cfg.out_dir = tmp_path / "out"
    cfg.state_dir.mkdir()
    cfg.min_pdf_bytes = 1000
    cfg.inbox_create = "create_gated"
    ensure_inbox_dirs(cfg)
    pdf = root / "drop.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"z" * 2000)
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/new")

    class Backend:
        def supports_write(self):
            return True

        def attach(self, *a, **k):
            class R:
                ok = True
                reason = "ok"

            return R()

        def ensure_collection_path(self, path):
            return "CK"

        def create_parent(self, payload):
            return "NEWP"

        def items_in_scope(self, keys):
            return []

    stats = process_candidates(
        cfg,
        Backend(),
        Manifest(cfg.manifest_path),
        [],
        once=True,
        settle_seconds=0.0,
        collection="BBNJ",
    )
    assert stats.created_gated == 1
    rows = list_proposals(cfg)
    assert len(rows) == 1
    pid = rows[0]["id"]
    reject_proposal(cfg, pid)
    assert list_proposals(cfg) == []
    # restore pending for apply
    rows[0]["status"] = "pending"
    from paperful.inbox_match import save_proposal

    save_proposal({**rows[0], "_path": rows[0]["_path"]})
    monkeypatch.setattr(
        "paperful.inbox._default_resolve",
        lambda _cfg: (
            lambda doi: WorkMeta(
                doi=doi,
                title="A sufficiently long new work title",
                year=2022,
                source="crossref",
                work_type="journal-article",
            )
        ),
    )
    # PDF was moved to review/
    review = list((root / "review").glob("*.pdf"))
    assert review
    data = apply_proposal(
        cfg,
        Backend(),
        Manifest(cfg.manifest_path),
        pid,
    )
    assert data["status"] == "applied"
    assert data["item_key"] == "NEWP"


def test_create_auto_unique_doi(cfg, tmp_path: Path, monkeypatch):
    from paperful.resolve import WorkMeta

    root = tmp_path / "inbox"
    cfg.inbox_dir = str(root)
    cfg.state_dir = tmp_path / "state"
    cfg.out_dir = tmp_path / "out"
    cfg.state_dir.mkdir()
    cfg.min_pdf_bytes = 1000
    cfg.inbox_create = "create_auto"
    ensure_inbox_dirs(cfg)
    pdf = root / "auto.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"z" * 2000)
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/auto")
    created: list[str] = []
    attached: list[str] = []
    tags: list[str] = []

    class Backend:
        def supports_write(self):
            return True

        def items_in_scope(self, keys):
            return []

        def ensure_collection_path(self, path):
            return "CK"

        def create_parent(self, payload):
            created.append(payload["DOI"])
            tags.extend(t["tag"] for t in payload.get("tags") or [])
            return "AUTO1"

        def attach(self, key, path, title=None, note=None):
            attached.append(key)

            class R:
                ok = True
                reason = "ok"

            return R()

    work = WorkMeta(
        doi="10.1000/auto",
        title="A sufficiently long auto created title",
        year=2021,
        source="crossref",
        work_type="journal-article",
    )
    stats = process_candidates(
        cfg,
        Backend(),
        Manifest(cfg.manifest_path),
        [],
        once=True,
        settle_seconds=0.0,
        collection="BBNJ",
        resolve_work=lambda doi: work,
        extra_tags=["bbnj"],
    )
    assert stats.created_auto == 1
    assert created == ["10.1000/auto"]
    assert attached == ["AUTO1"]
    assert "inbox-created" in tags
    assert "inbox:inbox" in tags
    assert "bbnj" in tags


def test_create_auto_title_only_fail_closed(cfg, tmp_path: Path, monkeypatch):
    root = tmp_path / "inbox"
    cfg.inbox_dir = str(root)
    cfg.state_dir = tmp_path / "state"
    cfg.out_dir = tmp_path / "out"
    cfg.state_dir.mkdir()
    cfg.min_pdf_bytes = 100
    cfg.inbox_create = "create_auto"
    ensure_inbox_dirs(cfg)
    pdf = root / "nodoi.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"y" * 200)
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: None)

    class Backend:
        def supports_write(self):
            return True

        def create_parent(self, payload):
            raise AssertionError("no create")

        def attach(self, *a, **k):
            raise AssertionError("no attach")

    stats = process_candidates(
        cfg,
        Backend(),
        Manifest(cfg.manifest_path),
        [],
        once=True,
        settle_seconds=0.0,
        collection="BBNJ",
    )
    assert stats.unmatched == 1
    assert (root / "unmatched" / "nodoi.pdf").is_file()


def test_llm_when_thin_logs_without_auto_attach(cfg, tmp_path: Path, monkeypatch):
    from tests.test_llm_verbs import StubLLM

    cfg.llm_enabled = True
    cfg.inbox_match = "full"
    cfg.inbox_llm_match = "when_thin"
    cfg.inbox_llm_match_min_confidence = 0.5
    cfg.inbox_llm_auto_attach_min = 0.95
    item = make_item(
        key="L1",
        doi="10.1000/l",
        title="LLM candidate paper title",
        year=2020,
        has_pdf=False,
    )
    stub = StubLLM(
        data={"match": True, "confidence": 0.6, "item_key": "L1", "reason": "maybe"}
    )
    monkeypatch.setattr("paperful.llm.get_client", lambda _cfg: stub)
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: None)
    monkeypatch.setattr(
        "paperful.inbox_match.text_from_pdf",
        lambda *_a, **_k: "LLM candidate paper title excerpt about oceans " * 4,
    )
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(b"%PDF")
    from paperful.inbox import _llm_match

    hit = _llm_match(
        cfg, pdf, "LLM candidate paper title excerpt about oceans " * 4, [item]
    )
    assert hit is not None
    assert hit.how == "llm"
    assert hit.confidence == 0.6
    assert hit.confidence < cfg.inbox_llm_auto_attach_min


def test_explicit_collection_overrides_snowball_route(cfg, tmp_path: Path, monkeypatch):
    from paperful.resolve import WorkMeta
    from paperful.zot import Collection

    root = tmp_path / "inbox"
    cfg.inbox_dir = str(root)
    cfg.state_dir = tmp_path / "state"
    cfg.out_dir = tmp_path / "out"
    cfg.state_dir.mkdir()
    cfg.min_pdf_bytes = 1000
    cfg.inbox_create = "create_auto"
    cfg.inbox_route = "auto"
    ensure_inbox_dirs(cfg)
    snow = cfg.state_dir / "snowball" / "r1"
    snow.mkdir(parents=True)
    (snow / "summary.json").write_text(
        '{"target_collection": "ocean/bbnj"}\n', encoding="utf-8"
    )
    (snow / "candidates.jsonl").write_text(
        '{"ids": {"doi": "10.1000/auto"}}\n', encoding="utf-8"
    )
    pdf = root / "auto.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"z" * 2000)
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/auto")
    created_in: list[str] = []

    class Backend:
        def supports_write(self):
            return True

        def items_in_scope(self, keys):
            return []

        def collections(self):
            return {
                "A": Collection(key="A", name="bbnj", parent=None, path="ocean/bbnj"),
                "B": Collection(key="B", name="other", parent=None, path="other"),
            }

        def ensure_collection_path(self, path):
            created_in.append(path)
            return "CK"

        def create_parent(self, payload):
            return "AUTO1"

        def attach(self, key, path, title=None, note=None):
            class R:
                ok = True
                reason = "ok"

            return R()

    work = WorkMeta(
        doi="10.1000/auto",
        title="A sufficiently long auto created title",
        year=2021,
        source="crossref",
        work_type="journal-article",
    )
    stats = process_candidates(
        cfg,
        Backend(),
        Manifest(cfg.manifest_path),
        [],
        once=True,
        settle_seconds=0.0,
        collection="other",
        resolve_work=lambda doi: work,
    )
    assert stats.created_auto == 1
    assert created_in == ["other"]


def test_route_auto_creates_into_snowball_collection(cfg, tmp_path: Path, monkeypatch):
    from paperful.resolve import WorkMeta
    from paperful.zot import Collection

    root = tmp_path / "inbox"
    cfg.inbox_dir = str(root)
    cfg.state_dir = tmp_path / "state"
    cfg.out_dir = tmp_path / "out"
    cfg.state_dir.mkdir()
    cfg.min_pdf_bytes = 1000
    cfg.inbox_create = "create_auto"
    cfg.inbox_route = "auto"
    ensure_inbox_dirs(cfg)
    snow = cfg.state_dir / "snowball" / "r1"
    snow.mkdir(parents=True)
    (snow / "summary.json").write_text(
        '{"target_collection": "ocean/bbnj"}\n', encoding="utf-8"
    )
    (snow / "candidates.jsonl").write_text(
        '{"ids": {"doi": "10.1000/auto"}}\n', encoding="utf-8"
    )
    pdf = root / "auto.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"z" * 2000)
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/auto")
    created_in: list[str] = []

    class Backend:
        def supports_write(self):
            return True

        def items_in_scope(self, keys):
            return []

        def collections(self):
            return {
                "A": Collection(key="A", name="bbnj", parent=None, path="ocean/bbnj"),
            }

        def ensure_collection_path(self, path):
            created_in.append(path)
            return "CK"

        def create_parent(self, payload):
            return "AUTO1"

        def attach(self, key, path, title=None, note=None):
            class R:
                ok = True
                reason = "ok"

            return R()

    work = WorkMeta(
        doi="10.1000/auto",
        title="A sufficiently long auto created title",
        year=2021,
        source="crossref",
        work_type="journal-article",
    )
    stats = process_candidates(
        cfg,
        Backend(),
        Manifest(cfg.manifest_path),
        [],
        once=True,
        settle_seconds=0.0,
        resolve_work=lambda doi: work,
    )
    assert stats.created_auto == 1
    assert created_in == ["ocean/bbnj"]
    assert "route:ocean/bbnj:snowball" in stats.events[0].detail


def test_route_off_unscoped_create_still_needs_collection(
    cfg, tmp_path: Path, monkeypatch
):
    from paperful.resolve import WorkMeta

    root = tmp_path / "inbox"
    cfg.inbox_dir = str(root)
    cfg.state_dir = tmp_path / "state"
    cfg.out_dir = tmp_path / "out"
    cfg.state_dir.mkdir()
    cfg.min_pdf_bytes = 1000
    cfg.inbox_create = "create_auto"
    assert cfg.inbox_route == "off"
    ensure_inbox_dirs(cfg)
    pdf = root / "auto.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"z" * 2000)
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/auto")

    class Backend:
        def supports_write(self):
            return True

        def items_in_scope(self, keys):
            return []

        def create_parent(self, payload):
            raise AssertionError("no create without collection")

        def attach(self, *a, **k):
            raise AssertionError("no attach")

    work = WorkMeta(
        doi="10.1000/auto",
        title="A sufficiently long auto created title",
        year=2021,
        source="crossref",
        work_type="journal-article",
    )
    stats = process_candidates(
        cfg,
        Backend(),
        Manifest(cfg.manifest_path),
        [],
        once=True,
        settle_seconds=0.0,
        resolve_work=lambda doi: work,
    )
    assert stats.created_auto == 0
    assert stats.unmatched == 1


def _route_backend(paths: tuple[str, ...] = ("ocean/bbnj",)):
    from paperful.zot import Collection

    class Backend:
        def supports_write(self):
            return True

        def items_in_scope(self, keys):
            return []

        def collections(self):
            return {
                f"K{i}": Collection(
                    key=f"K{i}", name=p.split("/")[-1], parent=None, path=p
                )
                for i, p in enumerate(paths)
            }

        def ensure_collection_path(self, path):
            raise AssertionError(f"no create {path}")

        def create_parent(self, payload):
            raise AssertionError("no create")

        def attach(self, *a, **k):
            raise AssertionError("no attach")

    return Backend()


def test_route_gated_proposes_instead_of_create_auto(cfg, tmp_path: Path, monkeypatch):
    from paperful.inbox_match import list_proposals
    from paperful.resolve import WorkMeta

    root = tmp_path / "inbox"
    cfg.inbox_dir = str(root)
    cfg.state_dir = tmp_path / "state"
    cfg.out_dir = tmp_path / "out"
    cfg.state_dir.mkdir()
    cfg.min_pdf_bytes = 1000
    cfg.inbox_create = "create_auto"
    cfg.inbox_route = "gated"
    ensure_inbox_dirs(cfg)
    snow = cfg.state_dir / "snowball" / "r1"
    snow.mkdir(parents=True)
    (snow / "summary.json").write_text(
        '{"target_collection": "ocean/bbnj"}\n', encoding="utf-8"
    )
    (snow / "candidates.jsonl").write_text(
        '{"ids": {"doi": "10.1000/auto"}}\n', encoding="utf-8"
    )
    pdf = root / "auto.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"z" * 2000)
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/auto")
    work = WorkMeta(
        doi="10.1000/auto",
        title="A sufficiently long auto created title",
        year=2021,
        source="crossref",
        work_type="journal-article",
    )
    stats = process_candidates(
        cfg,
        _route_backend(),
        Manifest(cfg.manifest_path),
        [],
        once=True,
        settle_seconds=0.0,
        resolve_work=lambda doi: work,
    )
    assert stats.created_gated == 1
    assert stats.created_auto == 0
    rows = list_proposals(cfg)
    assert rows[0]["collection"] == "ocean/bbnj"
    assert rows[0]["route_how"] == "snowball"
    assert "route:ocean/bbnj:snowball" in stats.events[0].detail


def test_route_auto_no_winner_files_uncategorised(cfg, tmp_path: Path, monkeypatch):
    from paperful.resolve import WorkMeta
    from paperful.zot import Collection

    root = tmp_path / "inbox"
    cfg.inbox_dir = str(root)
    cfg.state_dir = tmp_path / "state"
    cfg.out_dir = tmp_path / "out"
    cfg.state_dir.mkdir()
    cfg.min_pdf_bytes = 1000
    cfg.inbox_create = "create_auto"
    cfg.inbox_route = "auto"
    ensure_inbox_dirs(cfg)
    (cfg.state_dir / "last-run.json").write_text(
        '{"scope": "ocean/bbnj"}\n', encoding="utf-8"
    )
    pdf = root / "auto.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"z" * 2000)
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/auto")
    created_in: list[str] = []

    class Backend:
        def supports_write(self):
            return True

        def items_in_scope(self, keys):
            return []

        def collections(self):
            return {
                "A": Collection(key="A", name="bbnj", parent=None, path="ocean/bbnj"),
            }

        def ensure_collection_path(self, path):
            created_in.append(path)
            return "UNK"

        def create_parent(self, payload):
            return "AUTOU"

        def attach(self, key, path, title=None, note=None):
            class R:
                ok = True
                reason = "ok"

            return R()

    work = WorkMeta(
        doi="10.1000/auto",
        title="A sufficiently long auto created title",
        year=2021,
        source="crossref",
        work_type="journal-article",
    )
    stats = process_candidates(
        cfg,
        Backend(),
        Manifest(cfg.manifest_path),
        [],
        once=True,
        settle_seconds=0.0,
        resolve_work=lambda doi: work,
    )
    assert stats.created_auto == 1
    assert created_in == ["paperful_uncategorised"]
    assert "uncategorised" in stats.events[0].detail


def test_route_gated_disagreement_does_not_mint_uncategorised(
    cfg, tmp_path: Path, monkeypatch
):
    from paperful.inbox_match import list_proposals
    from paperful.resolve import WorkMeta

    root = tmp_path / "inbox"
    cfg.inbox_dir = str(root)
    cfg.state_dir = tmp_path / "state"
    cfg.out_dir = tmp_path / "out"
    cfg.state_dir.mkdir()
    cfg.min_pdf_bytes = 1000
    cfg.inbox_create = "create_auto"
    cfg.inbox_route = "gated"
    ensure_inbox_dirs(cfg)
    pdf = root / "auto.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"z" * 2000)
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/auto")
    work = WorkMeta(
        doi="10.1000/auto",
        title="A sufficiently long auto created title",
        year=2021,
        source="crossref",
        work_type="journal-article",
    )
    stats = process_candidates(
        cfg,
        _route_backend(),
        Manifest(cfg.manifest_path),
        [],
        once=True,
        settle_seconds=0.0,
        resolve_work=lambda doi: work,
    )
    assert stats.created_auto == 0
    assert stats.created_gated == 1
    rows = list_proposals(cfg)
    assert rows[0]["collection"] in {"", "ocean/bbnj"}
    assert "paperful_uncategorised" not in str(rows[0].get("collection") or "")


def test_llm_when_thin_writes_gated_route_proposal(cfg, tmp_path: Path, monkeypatch):
    from paperful.inbox_match import list_proposals
    from paperful.resolve import WorkMeta
    from tests.test_llm_verbs import StubLLM

    root = tmp_path / "inbox"
    cfg.inbox_dir = str(root)
    cfg.state_dir = tmp_path / "state"
    cfg.out_dir = tmp_path / "out"
    cfg.state_dir.mkdir()
    cfg.min_pdf_bytes = 1000
    cfg.llm_enabled = True
    cfg.inbox_create = "create_gated"
    cfg.inbox_route = "gated"
    cfg.inbox_llm_route = "when_thin"
    ensure_inbox_dirs(cfg)
    pdf = root / "auto.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"z" * 2000)
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/new")
    stub = StubLLM(
        data={
            "match": True,
            "confidence": 0.88,
            "collection": "ocean/bbnj",
            "reason": "topic",
        }
    )
    monkeypatch.setattr("paperful.llm.get_client", lambda _cfg: stub)
    work = WorkMeta(
        doi="10.1000/new",
        title="A sufficiently long new work title",
        year=2022,
        source="crossref",
        work_type="journal-article",
    )
    stats = process_candidates(
        cfg,
        _route_backend(),
        Manifest(cfg.manifest_path),
        [],
        once=True,
        settle_seconds=0.0,
        resolve_work=lambda doi: work,
    )
    assert stats.created_gated == 1
    rows = list_proposals(cfg)
    assert rows[0]["collection"] == "ocean/bbnj"
    assert rows[0]["route_how"] == "llm"
    assert stub.calls


def test_attach_only_ignores_route_and_stays_unmatched(
    cfg, tmp_path: Path, monkeypatch
):
    root = tmp_path / "inbox"
    cfg.inbox_dir = str(root)
    cfg.state_dir = tmp_path / "state"
    cfg.out_dir = tmp_path / "out"
    cfg.state_dir.mkdir()
    cfg.min_pdf_bytes = 1000
    cfg.inbox_create = "attach_only"
    cfg.inbox_route = "auto"
    ensure_inbox_dirs(cfg)
    snow = cfg.state_dir / "snowball" / "r1"
    snow.mkdir(parents=True)
    (snow / "summary.json").write_text(
        '{"target_collection": "ocean/bbnj"}\n', encoding="utf-8"
    )
    (snow / "candidates.jsonl").write_text(
        '{"ids": {"doi": "10.1000/new"}}\n', encoding="utf-8"
    )
    pdf = root / "drop.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"z" * 2000)
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/new")
    stats = process_candidates(
        cfg,
        _route_backend(),
        Manifest(cfg.manifest_path),
        [],
        once=True,
        settle_seconds=0.0,
    )
    assert stats.unmatched == 1
    assert stats.created_auto == 0
    assert stats.created_gated == 0
    assert (root / "unmatched" / "drop.pdf").is_file()


NDC_TEXT = (
    "Nationally determined contributions under the Paris Agreement. "
    "nationally determined contributions paris agreement mitigation ndcs"
)


def _membership_backend(items: list, paths: tuple[str, ...] = ("ocean/bbnj", "climate/unfccc")):
    from paperful.library import LibraryError
    from paperful.zot import Collection

    by_key = {it.key: it for it in items}
    cols = {
        f"K{i}": Collection(key=f"K{i}", name=p.split("/")[-1], parent=None, path=p)
        for i, p in enumerate(paths)
    }
    path_to_key = {p: f"K{i}" for i, p in enumerate(paths)}

    class Backend:
        added: list[tuple[str, str]]
        fail_add: str

        def __init__(self) -> None:
            self.added = []
            self.fail_add = ""

        def supports_write(self):
            return True

        def collections(self):
            return cols

        def items_in_scope(self, keys):
            return list(by_key.values())

        def get_item(self, key):
            return by_key.get(key)

        def raw_item(self, key):
            item = by_key.get(key)
            if item is None:
                return None
            col_keys = [
                path_to_key[p] for p in (item.collection_paths or []) if p in path_to_key
            ]
            return {
                "key": key,
                "data": {"collections": col_keys, "title": item.title},
            }

        def add_to_collection(self, item_key, collection_key):
            if self.fail_add:
                raise LibraryError(self.fail_add)
            self.added.append((item_key, collection_key))
            path = next(p for p, k in path_to_key.items() if k == collection_key)
            item = by_key[item_key]
            if path not in item.collection_paths:
                item.collection_paths.append(path)

        def attach(self, key, path, title=None, note=None):
            class R:
                ok = True
                reason = "ok"

            return R()

        def ensure_collection_path(self, path):
            raise AssertionError(f"no create {path}")

        def create_parent(self, payload):
            raise AssertionError("no create")

    return Backend()


def _inbox_cfg(cfg, tmp_path: Path):
    root = tmp_path / "inbox"
    cfg.inbox_dir = str(root)
    cfg.state_dir = tmp_path / "state"
    cfg.out_dir = tmp_path / "out"
    cfg.state_dir.mkdir()
    cfg.min_pdf_bytes = 1000
    ensure_inbox_dirs(cfg)
    return root


def test_file_existing_gated_writes_add_collection_proposal(
    cfg, tmp_path: Path, monkeypatch
):
    from paperful.inbox_match import list_proposals

    root = _inbox_cfg(cfg, tmp_path)
    cfg.inbox_create = "attach_only"
    cfg.inbox_file_existing = "gated"
    cfg.inbox_content_route = "always"
    held = make_item(
        key="EXIST",
        doi="10.1000/exist",
        has_pdf=True,
        collection_paths=["ocean/bbnj"],
        title="Old marine paper about biodiversity",
        abstract="ocean biodiversity beyond national jurisdiction high seas marine",
    )
    climate = make_item(
        key="C1",
        doi="10.1000/c1",
        has_pdf=True,
        collection_paths=["climate/unfccc"],
        title="Paris Agreement nationally determined contributions",
        abstract=NDC_TEXT,
    )
    pdf = root / "drop.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"z" * 2000)
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/exist")
    monkeypatch.setattr("paperful.inbox_match.text_from_pdf", lambda *_a, **_k: NDC_TEXT)
    stats = process_candidates(
        cfg,
        _membership_backend([held, climate]),
        Manifest(cfg.manifest_path),
        [held, climate],
        once=True,
        settle_seconds=0.0,
    )
    assert stats.proposed == 1
    assert stats.created_auto == 0
    rows = list_proposals(cfg)
    assert rows[0]["action"] == "add_collection"
    assert rows[0]["item_key"] == "EXIST"
    assert rows[0]["collection"] == "climate/unfccc"
    assert rows[0]["route_how"] == "fingerprint"


def test_file_existing_auto_adds_without_create(cfg, tmp_path: Path, monkeypatch):
    root = _inbox_cfg(cfg, tmp_path)
    cfg.inbox_file_existing = "auto"
    cfg.inbox_route = "auto"
    cfg.inbox_create = "attach_only"
    snow = cfg.state_dir / "snowball" / "r1"
    snow.mkdir(parents=True)
    (snow / "summary.json").write_text(
        '{"target_collection": "ocean/bbnj"}\n', encoding="utf-8"
    )
    (snow / "candidates.jsonl").write_text(
        '{"ids": {"doi": "10.1000/exist"}}\n', encoding="utf-8"
    )
    held = make_item(
        key="EXIST",
        doi="10.1000/exist",
        has_pdf=True,
        collection_paths=["other"],
        title="A sufficiently long test title about marine governance",
    )
    pdf = root / "drop.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"z" * 2000)
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/exist")
    backend = _membership_backend([held], paths=("ocean/bbnj", "other"))
    stats = process_candidates(
        cfg,
        backend,
        Manifest(cfg.manifest_path),
        [held],
        once=True,
        settle_seconds=0.0,
    )
    assert stats.added == 1
    assert stats.created_auto == 0
    assert backend.added == [("EXIST", "K0")]
    assert "ocean/bbnj" in held.collection_paths
    assert not pdf.exists()


def test_file_existing_auto_adds_multiple_collections(
    cfg, tmp_path: Path, monkeypatch
):
    root = _inbox_cfg(cfg, tmp_path)
    cfg.inbox_file_existing = "auto"
    cfg.inbox_content_route = "always"
    cfg.inbox_max_collections = 3
    cfg.inbox_route_auto_min = 0.50
    blob = NDC_TEXT
    held = make_item(
        key="EXIST",
        doi="10.1000/exist",
        has_pdf=True,
        collection_paths=["other"],
        title="A sufficiently long test title about governance",
    )
    climate = make_item(
        key="C1",
        doi="10.1000/c1",
        has_pdf=True,
        collection_paths=["climate/unfccc"],
        title=blob,
        abstract=blob,
    )
    ocean = make_item(
        key="O1",
        doi="10.1000/o1",
        has_pdf=True,
        collection_paths=["ocean/bbnj"],
        title=blob,
        abstract=blob,
    )
    pdf = root / "drop.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"z" * 2000)
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/exist")
    monkeypatch.setattr("paperful.inbox_match.text_from_pdf", lambda *_a, **_k: blob)
    backend = _membership_backend(
        [held, climate, ocean], paths=("ocean/bbnj", "climate/unfccc", "other")
    )
    stats = process_candidates(
        cfg,
        backend,
        Manifest(cfg.manifest_path),
        [held, climate, ocean],
        once=True,
        settle_seconds=0.0,
    )
    assert stats.added == 1
    assert set(held.collection_paths) >= {"other", "ocean/bbnj", "climate/unfccc"}
    assert not pdf.exists()


def test_file_existing_already_in_consumes_drop(cfg, tmp_path: Path, monkeypatch):
    root = _inbox_cfg(cfg, tmp_path)
    cfg.inbox_file_existing = "auto"
    held = make_item(
        key="EXIST",
        doi="10.1000/exist",
        has_pdf=True,
        collection_paths=["ocean/bbnj"],
    )
    pdf = root / "drop.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"z" * 2000)
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/exist")
    stats = process_candidates(
        cfg,
        _membership_backend([held]),
        Manifest(cfg.manifest_path),
        [held],
        once=True,
        settle_seconds=0.0,
        collection="ocean/bbnj",
    )
    assert stats.already_in == 1
    assert not pdf.exists()


def test_explicit_collection_skips_extra_after_attach(
    cfg, tmp_path: Path, monkeypatch
):
    root = _inbox_cfg(cfg, tmp_path)
    cfg.inbox_file_existing = "auto"
    cfg.inbox_content_route = "always"
    miss = make_item(
        key="MISS",
        doi="10.1000/miss",
        has_pdf=False,
        collection_paths=["ocean/bbnj"],
    )
    climate = make_item(
        key="C1",
        doi="10.1000/c1",
        has_pdf=True,
        collection_paths=["climate/unfccc"],
        title="Paris Agreement nationally determined contributions",
        abstract=NDC_TEXT,
    )
    pdf = root / "drop.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"z" * 2000)
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/miss")
    monkeypatch.setattr("paperful.inbox_match.text_from_pdf", lambda *_a, **_k: NDC_TEXT)
    backend = _membership_backend([miss, climate])
    stats = process_candidates(
        cfg,
        backend,
        Manifest(cfg.manifest_path),
        [miss, climate],
        once=True,
        settle_seconds=0.0,
        collection="ocean/bbnj",
    )
    assert stats.attached == 1
    assert backend.added == []
    assert "climate/unfccc" not in miss.collection_paths


def test_file_existing_exclude_blocks_add(cfg, tmp_path: Path, monkeypatch):
    root = _inbox_cfg(cfg, tmp_path)
    cfg.inbox_file_existing = "auto"
    cfg.inbox_route = "auto"
    snow = cfg.state_dir / "snowball" / "r1"
    snow.mkdir(parents=True)
    (snow / "summary.json").write_text(
        '{"target_collection": "ocean/bbnj"}\n', encoding="utf-8"
    )
    (snow / "candidates.jsonl").write_text(
        '{"ids": {"doi": "10.1000/exist"}}\n', encoding="utf-8"
    )
    held = make_item(
        key="EXIST",
        doi="10.1000/exist",
        has_pdf=True,
        collection_paths=["other"],
    )
    pdf = root / "drop.pdf"
    pdf.write_bytes(b"%PDF-1.4 " + b"z" * 2000)
    monkeypatch.setattr("paperful.inbox_match.doi_from_pdf", lambda _p: "10.1000/exist")
    backend = _membership_backend([held], paths=("ocean/bbnj", "other"))
    backend.fail_add = "excluded: cannot add in ocean/bbnj"
    stats = process_candidates(
        cfg,
        backend,
        Manifest(cfg.manifest_path),
        [held],
        once=True,
        settle_seconds=0.0,
    )
    assert stats.errors == 1
    assert backend.added == []
    assert pdf.exists()


def test_apply_add_collection_proposal(cfg, tmp_path: Path):
    from paperful.inbox import apply_proposal
    from paperful.inbox_match import write_proposal

    _inbox_cfg(cfg, tmp_path)
    held = make_item(
        key="EXIST",
        doi="10.1000/exist",
        has_pdf=True,
        collection_paths=["other"],
    )
    backend = _membership_backend([held], paths=("ocean/bbnj", "other"))
    dest = write_proposal(
        cfg,
        {
            "action": "add_collection",
            "item_key": "EXIST",
            "collection": "ocean/bbnj",
            "doi": "10.1000/exist",
            "title": "T",
        },
    )
    data = apply_proposal(cfg, backend, Manifest(cfg.manifest_path), dest.stem)
    assert data["status"] == "applied"
    assert backend.added == [("EXIST", "K0")]


def test_handoff_session_pins_collection_from_scope(cfg, tmp_path, monkeypatch):
    import io

    from rich.console import Console

    from paperful.inbox import WatchStats
    from paperful.run_hooks import inbox_handoff_session

    _inbox_cfg(cfg, tmp_path)
    seen: dict = {}

    def fake_process(cfg_, backend, manifest, items, **kw):
        seen.update(kw)
        return WatchStats()

    monkeypatch.setattr("paperful.inbox.process_candidates", fake_process)
    monkeypatch.setattr(
        "paperful.run_hooks.rag_auto_after_command", lambda *a, **k: None
    )

    class Backend:
        def flush_writes(self):
            return None

    inbox_handoff_session(
        Console(file=io.StringIO()),
        cfg,
        Backend(),
        Manifest(cfg.manifest_path),
        [],
        [],
        scope="ocean/bbnj, years 2021–2026",
        once=True,
        use_fifo=True,
    )
    assert seen["collection"] == "ocean/bbnj"
    assert seen["once"] is True
    assert seen["fifo_queue"] is not None


def test_list_candidate_drops_includes_bibliography(tmp_path: Path):
    pdf = tmp_path / "ok.pdf"
    pdf.write_bytes(b"%PDF")
    ris = tmp_path / "refs.ris"
    ris.write_text("TY  - JOUR\nTI  - A\nER  - \n", encoding="utf-8")
    (tmp_path / "skip.csv.crdownload").write_text("x", encoding="utf-8")
    (tmp_path / "unmatched").mkdir()
    (tmp_path / "unmatched" / "old.bib").write_text(
        "@article{a,title={x}}", encoding="utf-8"
    )
    found = list_candidate_drops(tmp_path)
    assert pdf in found and ris in found
    assert list_candidate_pdfs(tmp_path) == [pdf]


def test_biblio_create_auto_from_ris(cfg, tmp_path: Path):
    from paperful.resolve import WorkMeta

    root = _inbox_cfg(cfg, tmp_path)
    cfg.inbox_create = "create_auto"
    ris = root / "batch.ris"
    ris.write_text(
        "TY  - JOUR\nTI  - A sufficiently long auto created title\n"
        "DO  - 10.1000/auto\nPY  - 2021\nER  - \n",
        encoding="utf-8",
    )
    created: list[str] = []

    class Backend:
        def supports_write(self):
            return True

        def items_in_scope(self, keys):
            return []

        def ensure_collection_path(self, path):
            return "CK"

        def create_parent(self, payload):
            created.append(payload["DOI"])
            return "AUTO1"

        def attach(self, *a, **k):
            raise AssertionError("bibliography rows do not attach the .ris")

    work = WorkMeta(
        doi="10.1000/auto",
        title="A sufficiently long auto created title",
        year=2021,
        source="crossref",
        work_type="journal-article",
    )
    stats = process_candidates(
        cfg,
        Backend(),
        Manifest(cfg.manifest_path),
        [],
        once=True,
        settle_seconds=0.0,
        collection="BBNJ",
        resolve_work=lambda doi: work,
    )
    assert stats.created_auto == 1
    assert stats.attached == 0
    assert created == ["10.1000/auto"]
    assert not ris.exists()


def test_biblio_attach_only_writes_create_proposal(cfg, tmp_path: Path):
    from paperful.inbox_match import list_proposals

    root = _inbox_cfg(cfg, tmp_path)
    cfg.inbox_create = "attach_only"
    cfg.inbox_route = "auto"
    csv_path = root / "dois.csv"
    csv_path.write_text(
        "doi,title,year\n10.1000/new,A sufficiently long csv title,2022\n",
        encoding="utf-8",
    )

    class Backend:
        def supports_write(self):
            return True

        def collections(self):
            return {}

        def items_in_scope(self, keys):
            return []

        def ensure_collection_path(self, path):
            return "U1"

        def create_parent(self, payload):
            raise AssertionError("gated: no silent create")

    stats = process_candidates(
        cfg,
        Backend(),
        Manifest(cfg.manifest_path),
        [],
        once=True,
        settle_seconds=0.0,
    )
    assert stats.created_gated == 1
    rows = list_proposals(cfg)
    assert rows[0]["action"] == "create_parent"
    assert rows[0]["doi"] == "10.1000/new"
    assert rows[0]["collection"] == "paperful_uncategorised"
    assert not csv_path.exists()


def test_biblio_files_existing_item(cfg, tmp_path: Path):
    root = _inbox_cfg(cfg, tmp_path)
    cfg.inbox_file_existing = "auto"
    cfg.inbox_route = "auto"
    snow = cfg.state_dir / "snowball" / "r1"
    snow.mkdir(parents=True)
    (snow / "summary.json").write_text(
        '{"target_collection": "ocean/bbnj"}\n', encoding="utf-8"
    )
    (snow / "candidates.jsonl").write_text(
        '{"ids": {"doi": "10.1000/exist"}}\n', encoding="utf-8"
    )
    held = make_item(
        key="EXIST",
        doi="10.1000/exist",
        has_pdf=True,
        collection_paths=["other"],
        title="A sufficiently long test title about marine governance",
    )
    bib = root / "hit.bib"
    bib.write_text(
        "@article{x,\n  title = {A sufficiently long test title about marine governance},\n"
        "  doi = {10.1000/exist},\n  year = {2020}\n}\n",
        encoding="utf-8",
    )
    backend = _membership_backend([held], paths=("ocean/bbnj", "other"))
    stats = process_candidates(
        cfg,
        backend,
        Manifest(cfg.manifest_path),
        [held],
        once=True,
        settle_seconds=0.0,
    )
    assert stats.added == 1
    assert backend.added == [("EXIST", "K0")]
    assert "ocean/bbnj" in held.collection_paths
    assert not bib.exists()


def test_biblio_unreadable_moves_unmatched(cfg, tmp_path: Path):
    root = _inbox_cfg(cfg, tmp_path)
    xml = root / "not-endnote.xml"
    xml.write_text("<html>nope</html>", encoding="utf-8")
    stats = process_candidates(
        cfg,
        _membership_backend([]),
        Manifest(cfg.manifest_path),
        [],
        once=True,
        settle_seconds=0.0,
    )
    assert stats.unmatched == 1
    assert (root / "unmatched" / "not-endnote.xml").is_file()
