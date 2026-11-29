"""Pipeline orchestration with stubbed sources and a mocked HTTP client."""

from __future__ import annotations

import io

import httpx
import pytest
from rich.console import Console

from paperful import pipeline as pl
from paperful.attach import AttachResult
from paperful.sources.base import Candidate, Outcome
from paperful.store import (
    STATUS_ATTACH_FAILED,
    STATUS_ATTACHED,
    STATUS_CAPTCHA,
    STATUS_ERROR,
    STATUS_NO_IDENTIFIER,
    STATUS_NOT_FOUND,
    STATUS_RETRYABLE,
    REASON_CLOSED,
    REASON_SHORT_PDF,
    REASON_STRICT_PDF_DOI,
    STATUS_OK,
    Manifest,
    Record,
    item_dirname,
    item_filename,
    record_path,
)
from tests.conftest import PDF_BYTES, make_item, mock_client


class StubSource:
    """Scripted source: `results` maps item key -> Candidate; records call order."""

    def __init__(self, name, results=None, default=Outcome.NOT_FOUND):
        self.NAME = name
        self.results = results or {}
        self.default = default
        self.calls: list[str] = []

    def find(self, item, ctx):
        self.calls.append(item.key)
        cand = self.results.get(item.key)
        if cand is None:
            return Candidate.miss(self.NAME, self.default)
        cand.source = self.NAME
        return cand


class FakeAttacher:
    def __init__(self, ok=True, by_key=None):
        self.ok = ok
        self.by_key = by_key or {}
        self.calls = []
        self.notes: list[str | None] = []
        self.zl = None

    def attach(self, key, path, title=None, note=None):
        self.calls.append((key, path))
        self.notes.append(note)
        if key in self.by_key:
            return self.by_key[key]
        return AttachResult(
            self.ok,
            attachment_key="ATT1" if self.ok else None,
            reason="success" if self.ok else "denied",
        )


class FakeZL:
    def __init__(self, pdf_parents=None, items=None):
        self._pdf_parents = set(pdf_parents or [])
        self._items = items or []

    def _pdf_parent_keys(self):
        return set(self._pdf_parents)

    def items_in_scope(self, collection_keys):
        return list(self._items)


@pytest.fixture
def pipe_factory(cfg, monkeypatch):
    def _make(registry: dict, sources: list[str], handler=None, attacher=None):
        monkeypatch.setattr(pl, "REGISTRY", registry)
        monkeypatch.setattr(pl, "prepare_identifiers", lambda *a, **k: [])
        # Preflight drops ezproxy when the campus prefix is unset. Tests that
        # pass the stub still need a prefix so the source stays in the run.
        if "ezproxy" in sources and not cfg.ezproxy_base:
            cfg.ezproxy_base = "https://ezproxy.test/login?url="
        manifest = Manifest(cfg.manifest_path)
        pipe = pl.Pipeline(
            cfg,
            manifest,
            Console(file=io.StringIO()),
            sources=sources,
            attacher=attacher,
        )
        client = mock_client(
            handler or (lambda r: httpx.Response(200, content=PDF_BYTES))
        )
        pipe.client = client
        pipe.ctx.client = client
        return pipe, manifest

    return _make


def test_found_pdf_commits_through_pipeline_save(pipe_factory, monkeypatch):
    calls: list[str] = []

    def fake_commit(pipe, item, cand, dl, attempts, *, oa_stamp, short_verdict):
        calls.append(item.key)
        return True

    monkeypatch.setattr(pl, "commit_download", fake_commit)
    src = StubSource(
        "oa",
        {"A": Candidate(url="https://x.test/a.pdf", source="oa")},
    )
    pipe, _manifest = pipe_factory({"oa": src}, ["oa"])
    pipe.run([make_item(key="A")])
    assert calls == ["A"]


def test_try_download_lives_in_pipeline_save():
    import inspect

    from paperful.pipeline import Pipeline
    from paperful.pipeline_save import try_download

    src = inspect.getsource(Pipeline._try_download)
    assert "try_download(" in src
    assert "def try_download(" not in src
    assert callable(try_download)


def test_oa_sources_run_in_order_and_scihub_only_after_all_miss(pipe_factory, cfg):
    oa1 = StubSource("oa1")
    oa2 = StubSource("oa2", {"B": Candidate(url="https://x.test/b.pdf", source="oa2")})
    sh = StubSource(
        "scihub", {"A": Candidate(url="https://m1.test/a.pdf", source="scihub")}
    )
    pipe, manifest = pipe_factory(
        {"oa1": oa1, "oa2": oa2, "scihub": sh}, ["oa1", "oa2", "scihub"]
    )
    items = [make_item(key="A"), make_item(key="B")]
    stats = pipe.run(items)

    assert stats.ok == 2 and stats.by_source == {"oa2": 1, "scihub": 1}
    assert sh.calls == ["A"]  # B was satisfied by an OA source, never reaches Sci-Hub
    assert manifest.get("B").source == "oa2" and manifest.get("A").source == "scihub"
    assert manifest.get("B").attempts == ["oa1:not_found", "oa2:found"]
    saved = make_item(key="A")
    pdf = cfg.out_dir / "Col" / item_dirname(saved) / item_filename(saved)
    assert pdf.is_file()


def test_javascript_void_url_does_not_abort_the_run(pipe_factory):
    src = StubSource(
        "scholar",
        {"A": Candidate(url="javascript:void(0)", source="scholar")},
    )
    pipe, manifest = pipe_factory({"scholar": src}, ["scholar"])
    pipe.client.cookies.set("sid", "secret")
    pipe.ctx.client = pipe.client
    pipe.run([make_item(key="A")])
    rec = manifest.get("A")
    assert rec.status != STATUS_OK
    assert "scholar:download-failed(not an http(s) URL)" in rec.attempts


def test_alternate_urls_are_tried_after_download_failure(pipe_factory):
    def handler(req):
        if req.url.host == "blocked.test":
            return httpx.Response(403)
        return httpx.Response(200, content=PDF_BYTES)

    src = StubSource(
        "oa",
        {
            "A": Candidate(
                url="https://blocked.test/a.pdf",
                source="oa",
                alternates=["https://repo.test/a.pdf"],
            )
        },
    )
    pipe, manifest = pipe_factory({"oa": src}, ["oa"], handler=handler)
    pipe.run([make_item(key="A")])
    rec = manifest.get("A")
    assert rec.status == STATUS_OK and rec.url == "https://repo.test/a.pdf"
    assert "oa:download-failed(HTTP 403)" in rec.attempts
    saved = make_item(key="A")
    card = record_path(pipe.cfg.out_dir / "Col" / item_dirname(saved))
    body = card.read_text()
    assert '"source": "oa"' in body
    assert '"fetched_url": "https://repo.test/a.pdf"' in body
    assert '"schema": "paperful.item.v1"' in body


def test_miss_classification(pipe_factory):
    err_src = StubSource("oa", default=Outcome.ERROR)
    pipe, manifest = pipe_factory({"oa": err_src}, ["oa"])
    pipe.run(
        [
            make_item(key="NOID", doi=None, url=None, arxiv_id=None),
            make_item(key="ERR"),
        ]
    )
    assert manifest.get("NOID").status == STATUS_NO_IDENTIFIER
    assert (
        manifest.get("ERR").status == STATUS_ERROR
    )  # only transient failures -> retried next run

    nf_src = StubSource("oa", default=Outcome.NOT_FOUND)
    pipe2, manifest2 = pipe_factory({"oa": nf_src}, ["oa"])
    pipe2.run([make_item(key="NF")])
    assert manifest2.get("NF").status == STATUS_NOT_FOUND
    assert manifest2.get("NF").reason == "closed"


def test_http_403_is_host_blocked(pipe_factory):
    def handler(_req):
        return httpx.Response(403)

    src = StubSource(
        "oa",
        {"A": Candidate(url="https://blocked.test/a.pdf", source="oa")},
    )
    pipe, manifest = pipe_factory({"oa": src}, ["oa"], handler=handler)
    pipe.run([make_item(key="A")])
    rec = manifest.get("A")
    assert rec is not None
    assert rec.status == STATUS_NOT_FOUND
    assert rec.reason == "host_blocked"


def test_html_body_is_not_a_pdf_miss(pipe_factory):
    def handler(_req):
        return httpx.Response(
            200,
            content=b"<html><body>tribute</body></html>",
            headers={"content-type": "text/html"},
        )

    src = StubSource(
        "oa",
        {"A": Candidate(url="https://example.test/page", source="oa")},
    )
    pipe, manifest = pipe_factory({"oa": src}, ["oa"], handler=handler)
    pipe.run([make_item(key="A")])
    rec = manifest.get("A")
    assert rec is not None
    assert rec.status == STATUS_RETRYABLE
    assert rec.reason == "html_not_pdf"


def test_circuit_breaker_skips_source_after_repeated_blocks(pipe_factory, cfg):
    blocked = StubSource("blocked", default=Outcome.CAPTCHA)
    oa = StubSource("oa", default=Outcome.NOT_FOUND)
    pipe, manifest = pipe_factory({"oa": oa, "blocked": blocked}, ["oa", "blocked"])
    pipe.cfg.concurrency_oa = 1
    items = [make_item(key=f"I{i}") for i in range(5)]
    pipe.run(items)

    assert blocked.calls == ["I0", "I1", "I2"]
    assert "blocked:skipped(circuit open)" in manifest.get("I3").attempts
    assert "blocked:skipped(circuit open)" in manifest.get("I4").attempts
    assert manifest.get("I3").status == STATUS_RETRYABLE
    assert manifest.get("I4").reason == "source paused"


def test_paused_source_does_not_retry_an_inapplicable_item(pipe_factory):
    sh = StubSource("scihub", default=Outcome.CAPTCHA)
    pipe, manifest = pipe_factory({"scihub": sh}, ["scihub"])
    pipe.run(
        [
            make_item(key="S0"),
            make_item(key="S1"),
            make_item(key="S2"),
            make_item(key="NEW", year=2024),
        ]
    )
    assert manifest.get("NEW").status == STATUS_NOT_FOUND
    assert manifest.get("NEW").reason == REASON_CLOSED
    assert "scihub:skipped(circuit open)" not in manifest.get("NEW").attempts
    assert set(sh.calls) == {"S0", "S1", "S2"}


def test_rate_limit_does_not_open_the_circuit(pipe_factory):
    limited = StubSource("oa", default=Outcome.ERROR)
    limited.find = lambda item, ctx, _src=limited: (
        _src.calls.append(item.key) or Candidate.miss("oa", Outcome.ERROR, "HTTP 429")
    )
    pipe, manifest = pipe_factory({"oa": limited}, ["oa"])
    pipe.cfg.concurrency_oa = 1
    pipe.run([make_item(key=f"I{i}") for i in range(4)])
    assert limited.calls == ["I0", "I1", "I2", "I3"]
    assert "oa:skipped(circuit open)" not in manifest.get("I3").attempts


def test_browser_agent_bot_wall_skips_the_rest_of_the_run(pipe_factory):
    agent = StubSource(
        "browser_agent",
        {"A": Candidate.miss("browser_agent", Outcome.CAPTCHA, "cloudflare")},
    )
    scihub = StubSource("scihub", default=Outcome.NOT_FOUND)
    pipe, manifest = pipe_factory(
        {"browser_agent": agent, "scihub": scihub},
        ["browser_agent", "scihub"],
    )
    pipe.try_all = True
    pipe.run([make_item(key="A"), make_item(key="B")])
    assert agent.calls == ["A"]
    assert scihub.calls == ["A", "B"]
    assert manifest.get("A").status == STATUS_CAPTCHA
    assert "browser_agent:skipped(bot wall)" in manifest.get("B").attempts
    assert manifest.get("B").status == STATUS_RETRYABLE
    assert manifest.get("B").reason == "bot wall"


@pytest.mark.parametrize(
    "first",
    [
        Candidate.miss("scholar", Outcome.ERROR, "HTTP 429"),
        Candidate.miss("scholar", Outcome.ERROR, "HTTP 503"),
        Candidate.miss("scholar", Outcome.CAPTCHA, "scholar blocked/captcha"),
    ],
)
def test_scholar_block_skips_scholar_for_the_rest_of_the_run(pipe_factory, first):
    scholar = StubSource("scholar", {"A": first})
    scihub = StubSource("scihub", default=Outcome.NOT_FOUND)
    pipe, manifest = pipe_factory(
        {"scholar": scholar, "scihub": scihub}, ["scholar", "scihub"]
    )
    pipe.try_all = True
    pipe.run([make_item(key=k) for k in ("A", "B", "C")], batch_size=1)
    assert scholar.calls == ["A"]
    assert scihub.calls == ["A", "B", "C"]
    for key in ("B", "C"):
        rec = manifest.get(key)
        assert "scholar:skipped(blocked)" in rec.attempts
        assert rec.status == STATUS_RETRYABLE
        assert rec.reason == "source paused"


def test_scholar_latch_ignores_items_scholar_would_not_try(pipe_factory):
    scholar = StubSource(
        "scholar", {"A": Candidate.miss("scholar", Outcome.ERROR, "HTTP 429")}
    )
    scihub = StubSource("scihub", default=Outcome.NOT_FOUND)
    pipe, manifest = pipe_factory(
        {"scholar": scholar, "scihub": scihub}, ["scholar", "scihub"]
    )
    pipe.try_all = False
    short = make_item(key="SHORT", doi=None, title="Short", url="https://x.test/p")
    pipe.run([make_item(key="A"), short])
    assert scholar.calls == ["A"]
    assert "scholar:skipped(blocked)" not in manifest.get("SHORT").attempts
    assert manifest.get("SHORT").status != STATUS_RETRYABLE


def test_scholar_plain_error_does_not_latch(pipe_factory):
    scholar = StubSource(
        "scholar", {"A": Candidate.miss("scholar", Outcome.ERROR, "HTTP 500")}
    )
    pipe, manifest = pipe_factory({"scholar": scholar}, ["scholar"])
    pipe.try_all = True
    pipe.run([make_item(key="A"), make_item(key="B")])
    assert scholar.calls == ["A", "B"]


def test_session_expired_items_ignores_other_rows(cfg):
    manifest = Manifest(cfg.manifest_path)
    manifest.write(
        Record(itemKey="A", status=STATUS_RETRYABLE, reason="session expired")
    )
    manifest.write(Record(itemKey="B", status=STATUS_RETRYABLE, reason="source paused"))
    manifest.write(
        Record(itemKey="C", status=STATUS_NOT_FOUND, reason="session expired")
    )
    items = [
        make_item(key="A"),
        make_item(key="B"),
        make_item(key="C"),
        make_item(key="D"),
    ]
    picked = pl.session_expired_items(manifest, items)
    assert [it.key for it in picked] == ["A"]


def test_ezproxy_second_pass_retries_skipped_keys(pipe_factory):
    from paperful.runreport import ItemOutcome

    ez = StubSource(
        "ezproxy",
        {
            "A": Candidate.miss(
                "ezproxy", Outcome.ERROR, "ezproxy session expired - re-login"
            )
        },
    )
    pipe, manifest = pipe_factory({"ezproxy": ez}, ["ezproxy"])
    pipe.try_all = True
    items = [make_item(key="A"), make_item(key="B"), make_item(key="C")]
    pipe.run(items)
    assert ez.calls == ["A"]
    assert pipe.stats.retryable == 3
    pipe.stats.add_item(
        ItemOutcome(itemKey="Z", title="kept", status=STATUS_NOT_FOUND, reason="closed")
    )
    pipe.stats.bump(STATUS_NOT_FOUND)
    pipe.stats.drop_outcomes({it.key for it in items})
    assert pipe.stats.retryable == 0
    assert pipe.stats.not_found == 1
    assert [row.itemKey for row in pipe.stats.items] == ["Z"]

    ez.results = {
        key: Candidate(url=f"https://pub.test/{key}.pdf", source="ezproxy")
        for key in ("A", "B", "C")
    }
    ez.calls.clear()
    pipe._ezproxy_down = False
    pipe.sources = ["ezproxy"]
    pipe.run(items)
    assert set(ez.calls) == {"A", "B", "C"}
    assert manifest.get("A").status == STATUS_OK
    assert pipe.stats.retryable == 0
    assert pipe.stats.ok == 3


def test_refresh_session_clears_ezproxy_down(pipe_factory, monkeypatch):
    pipe, _manifest = pipe_factory({"ezproxy": StubSource("ezproxy")}, ["ezproxy"])
    pipe._ezproxy_down = True
    old_client = pipe.client
    sentinel = mock_client(lambda r: httpx.Response(200, content=PDF_BYTES))

    class DummyBrowser:
        def close(self):
            self.closed = True

    monkeypatch.setattr(pl, "make_client", lambda cfg: sentinel)
    monkeypatch.setattr(pl, "BrowserSession", lambda cfg: DummyBrowser())
    pipe.refresh_session()
    assert pipe._ezproxy_down is False
    assert pipe._vault_sso_misses == 0
    assert pipe.client is sentinel
    assert pipe.client is not old_client
    assert pipe.ctx.client is sentinel
    assert pipe.ctx.browser is pipe.browser


def test_release_browser_replaces_closed_session(pipe_factory, monkeypatch):
    pipe, _manifest = pipe_factory({"ezproxy": StubSource("ezproxy")}, ["ezproxy"])

    class DummyBrowser:
        def __init__(self):
            self.closed = False

        def close(self):
            self.closed = True

    old = DummyBrowser()
    pipe.browser = old
    pipe.ctx = pl.Context(config=pipe.cfg, client=pipe.client, browser=old)
    monkeypatch.setattr(pl, "BrowserSession", lambda cfg: DummyBrowser())
    pipe.release_browser()
    assert old.closed is True
    assert pipe.browser is not old
    assert pipe.ctx.browser is pipe.browser
    assert pipe.browser.closed is False


def test_ezproxy_expiry_marks_the_rest_retryable(pipe_factory):
    from paperful.store import STATUS_RETRYABLE

    ez = StubSource(
        "ezproxy",
        {
            "A": Candidate.miss(
                "ezproxy", Outcome.ERROR, "ezproxy session expired - re-login"
            )
        },
    )
    pipe, manifest = pipe_factory({"ezproxy": ez}, ["ezproxy"])
    pipe.try_all = True
    pipe.run([make_item(key="A"), make_item(key="B"), make_item(key="C")])
    assert ez.calls == ["A"]
    assert manifest.get("A").status == STATUS_RETRYABLE
    assert manifest.get("B").status == STATUS_RETRYABLE
    assert "ezproxy:skipped(session expired)" in manifest.get("C").attempts
    assert ez.calls == ["A"]


def test_urls_to_fetch_prefers_direct_pdfs():
    urls = [f"https://pub.test/land/{i}" for i in range(8)]
    urls += [f"https://pub.test/file{i}.pdf" for i in range(8)]
    picked = pl.urls_to_fetch(urls)
    assert picked[:8] == [f"https://pub.test/file{i}.pdf" for i in range(8)]
    assert len([u for u in picked if "/land/" in u]) == 6


def test_preprint_oa_retry_keeps_the_library_doi(pipe_factory, monkeypatch):
    from types import SimpleNamespace

    seen: list[str | None] = []

    def find(item, ctx):
        seen.append(item.doi)
        if item.doi == "10.1038/published":
            return Candidate(url="https://repo.test/v.pdf", source="oa")
        return Candidate.miss("oa", Outcome.NOT_FOUND)

    src = StubSource("oa")
    src.find = find
    pipe, manifest = pipe_factory({"oa": src}, ["oa"])
    pipe.try_all = True
    monkeypatch.setattr(
        pl,
        "version_link",
        lambda *a, **k: SimpleNamespace(published_doi="10.1038/published"),
    )
    pipe.run([make_item(key="P", doi="10.1101/2020.01.01.123456")])
    rec = manifest.get("P")
    assert rec.status == STATUS_OK
    assert rec.doi == "10.1101/2020.01.01.123456"
    assert "version:10.1038/published" in rec.attempts
    assert seen == ["10.1101/2020.01.01.123456", "10.1038/published"]


def test_source_routing_skips_inapplicable_sources(pipe_factory, cfg):
    oa = StubSource("unpaywall", default=Outcome.NOT_FOUND)
    scholar = StubSource("scholar", default=Outcome.NOT_FOUND)
    pipe, manifest = pipe_factory(
        {"unpaywall": oa, "scholar": scholar}, ["unpaywall", "scholar"]
    )
    pipe.try_all = False
    item = make_item(
        key="N",
        doi=None,
        url="https://www.npr.org/story",
        title="A long enough title for scholar routing",
    )
    pipe.run([item])

    assert oa.calls == []
    assert scholar.calls == ["N"]
    assert "unpaywall:skipped(not applicable)" in manifest.get("N").attempts


def test_make_client_loads_scholar_cookies(cfg, tmp_path):
    cookie_file = tmp_path / "scholar-cookies.txt"
    cookie_file.write_text(".google.com\tTRUE\t/\tTRUE\t0\tSID\ttest\n")
    cfg.scholar_cookies = cookie_file
    client = pl.make_client(cfg)
    assert any(c.name == "SID" and c.value == "test" for c in client.cookies.jar)


def test_scholar_is_serial_source():
    assert "scholar" in pl.SERIAL_SOURCES


def test_circuit_breaker_trips_serial_scihub(pipe_factory):
    sh = StubSource("scihub", default=Outcome.CAPTCHA)
    pipe, manifest = pipe_factory({"scihub": sh}, ["scihub"])
    items = [make_item(key=f"S{i}") for i in range(4)]
    pipe.run(items)
    assert len(sh.calls) == 3
    skipped = [k for k in ("S0", "S1", "S2", "S3") if k not in sh.calls]
    assert len(skipped) == 1
    assert "scihub:skipped(circuit open)" in manifest.get(skipped[0]).attempts


def test_try_all_runs_inapplicable_sources(pipe_factory):
    oa = StubSource("unpaywall", default=Outcome.NOT_FOUND)
    pipe, manifest = pipe_factory({"unpaywall": oa}, ["unpaywall"])
    pipe.try_all = True
    pipe.run([make_item(key="N", doi=None, url="https://www.npr.org/story")])
    assert oa.calls == ["N"]


def test_scihub_captcha_and_error_statuses(pipe_factory):
    sh = StubSource(
        "scihub",
        {
            "C": Candidate.miss("scihub", Outcome.CAPTCHA, "m1=captcha unsolved"),
            "E": Candidate.miss("scihub", Outcome.ERROR, "m1=HTTP 502"),
        },
    )
    pipe, manifest = pipe_factory({"scihub": sh}, ["scihub"])
    pipe.run([make_item(key="C"), make_item(key="E"), make_item(key="N")])
    assert manifest.get("C").status == STATUS_CAPTCHA
    assert manifest.get("E").status == STATUS_ERROR
    assert manifest.get("N").status == STATUS_NOT_FOUND
    assert manifest.get("C").attempts[-1].startswith("scihub:captcha(")


def test_scihub_skipped_for_items_without_doi(pipe_factory):
    sh = StubSource("scihub")
    pipe, manifest = pipe_factory({"scihub": sh}, ["scihub"])
    pipe.run([make_item(key="U", doi=None, url="https://x.test/p")])
    assert sh.calls == []
    assert manifest.get("U").status == STATUS_NOT_FOUND


def test_scihub_skipped_for_items_after_coverage_year(pipe_factory):
    sh = StubSource("scihub")
    pipe, manifest = pipe_factory({"scihub": sh}, ["scihub"])
    pipe.run([make_item(key="Y", year=2024)])
    assert sh.calls == []
    assert manifest.get("Y").status == STATUS_NOT_FOUND


def test_attach_after_download_success_and_failure(pipe_factory):
    src = StubSource("oa", {"A": Candidate(url="https://x.test/a.pdf", source="oa")})
    ok_attacher = FakeAttacher(ok=True)
    pipe, manifest = pipe_factory({"oa": src}, ["oa"], attacher=ok_attacher)
    stats = pipe.run([make_item(key="A")])
    assert manifest.get("A").status == STATUS_ATTACHED and stats.attached == 1
    assert ok_attacher.calls[0][0] == "A"

    src2 = StubSource("oa", {"B": Candidate(url="https://x.test/b.pdf", source="oa")})
    pipe2, manifest2 = pipe_factory(
        {"oa": src2}, ["oa"], attacher=FakeAttacher(ok=False)
    )
    pipe2.run([make_item(key="B")])
    assert manifest2.get("B").status == STATUS_ATTACH_FAILED
    assert manifest2.pending_attach()[0].itemKey == "B"


def test_attach_remaps_when_parent_key_missing(pipe_factory, tmp_path):
    from paperful.store import Record

    pdf = tmp_path / "paper.pdf"
    pdf.write_bytes(b"%PDF-1.4 remapped")
    attacher = FakeAttacher(
        by_key={
            "OLDKEY": AttachResult(
                False,
                reason="{'key': '', 'code': 400, 'message': 'Parent item 1/OLDKEY not found'}",
                code="parent_missing",
            ),
            "NEWKEY": AttachResult(
                True, attachment_key="ATT9", reason="success", code="success"
            ),
        }
    )
    attacher.zl = FakeZL(
        items=[make_item(key="NEWKEY", doi="10.1000/xyz", title="Remapped Title")]
    )
    pipe, manifest = pipe_factory({"oa": StubSource("oa")}, ["oa"], attacher=attacher)
    rec = Record(
        itemKey="OLDKEY",
        status=STATUS_OK,
        title="Remapped Title",
        doi="10.1000/xyz",
        path=str(pdf),
    )
    assert pipe.attach_record(rec) is True
    assert [c[0] for c in attacher.calls] == ["OLDKEY", "NEWKEY"]
    assert manifest.get("NEWKEY").status == STATUS_ATTACHED
    assert manifest.get("OLDKEY").status == STATUS_ATTACHED
    assert "remapped to NEWKEY" in manifest.get("OLDKEY").reason


def test_batches_and_stop_flag(pipe_factory):
    src = StubSource("oa")
    pipe, manifest = pipe_factory({"oa": src}, ["oa"])
    items = [make_item(key=f"K{i}") for i in range(7)]
    pipe.run(items, batch_size=3)
    assert len(manifest.records) == 7

    pipe2, manifest2 = pipe_factory({"oa": StubSource("oa")}, ["oa"])
    pipe2.stop()
    pipe2.run([make_item(key="Z")])
    assert manifest2.get("Z") is None  # nothing processed once stopped


def test_enrich_resolution_feeds_sources(pipe_factory, monkeypatch):
    def fake_prepare(client, item, **kwargs):
        item.doi = "10.9/found"
        item.doi_source = "crossref"
        item.doi_verified = "ok"
        return ["crossref:matched(0.97)"]

    src = StubSource("oa")
    pipe, manifest = pipe_factory({"oa": src}, ["oa"])
    monkeypatch.setattr(pl, "prepare_identifiers", fake_prepare)
    pipe.run([make_item(key="X", doi=None)])
    rec = manifest.get("X")
    assert rec.doi == "10.9/found" and rec.doi_source == "crossref"
    assert rec.attempts[0] == "crossref:matched(0.97)"


def test_verify_runs_when_doi_present(pipe_factory, monkeypatch):
    seen = []

    def fake_prepare(client, item, **kwargs):
        seen.append(item.doi)
        item.doi_verified = "ok"
        return ["verify:ok(0.99)"]

    monkeypatch.setattr(pl, "prepare_identifiers", fake_prepare)
    pipe, _ = pipe_factory({"oa": StubSource("oa")}, ["oa"])
    monkeypatch.setattr(pl, "prepare_identifiers", fake_prepare)
    pipe.run([make_item(key="W", doi="10.1/x")])
    assert seen == ["10.1/x"]


def test_suspect_doi_swap_feeds_sources(pipe_factory, monkeypatch):
    def fake_prepare(client, item, **kwargs):
        item.library_doi = "10.1/wrong"
        item.doi = "10.9/right"
        item.doi_source = "crossref"
        item.doi_verified = "swapped"
        return ["verify:suspect(0.20)", "swap:10.1/wrong->10.9/right"]

    src = StubSource("oa")
    pipe, manifest = pipe_factory({"oa": src}, ["oa"])
    monkeypatch.setattr(pl, "prepare_identifiers", fake_prepare)
    pipe.run([make_item(key="S", doi="10.1/wrong")])
    rec = manifest.get("S")
    assert rec.doi == "10.9/right"
    assert rec.library_doi == "10.1/wrong"
    assert rec.doi_verified == "swapped"
    assert src.calls == ["S"]


def test_verify_api_down_keeps_original_doi(pipe_factory, monkeypatch):
    from paperful.resolve import prepare_identifiers

    src = StubSource("oa")
    pipe, manifest = pipe_factory(
        {"oa": src},
        ["oa"],
        handler=lambda r: httpx.Response(500),
    )
    monkeypatch.setattr(pl, "prepare_identifiers", prepare_identifiers)
    pipe.run([make_item(key="U", doi="10.1/original", url=None)])
    rec = manifest.get("U")
    assert rec.doi == "10.1/original"
    assert rec.library_doi == "10.1/original"
    assert rec.doi_verified == "unknown"


def test_enrich_skipped_for_webpages_via_enrich_fn(pipe_factory, monkeypatch):
    """Pipeline still calls prepare; prepare_identifiers itself skips web types."""
    from paperful.resolve import prepare_identifiers

    monkeypatch.setattr(pl, "prepare_identifiers", prepare_identifiers)
    pipe, manifest = pipe_factory({"oa": StubSource("oa")}, ["oa"])
    pipe.run([make_item(key="W", doi=None, item_type="webpage")])
    assert not any(
        "crossref:" in a or "openalex:" in a for a in (manifest.get("W").attempts or [])
    )


def test_embedded_pdf_content_skips_http_download(pipe_factory):
    src = StubSource(
        "htmlpdf",
        {
            "A": Candidate(
                url="https://news.test/a", source="htmlpdf", content=PDF_BYTES
            )
        },
    )
    pipe, manifest = pipe_factory({"htmlpdf": src}, ["htmlpdf"])
    pipe.run(
        [make_item(key="A", item_type="webpage", doi=None, url="https://news.test/a")]
    )
    rec = manifest.get("A")
    assert rec.status in {STATUS_OK, STATUS_ATTACHED}
    assert rec.source == "htmlpdf"
    assert rec.url == "https://news.test/a"


def test_htmlpdf_runs_after_ezproxy_in_serial_chain(pipe_factory):
    ez = StubSource("ezproxy", default=Outcome.NOT_FOUND)
    hp = StubSource(
        "htmlpdf",
        {
            "W": Candidate(
                url="https://news.test/w", source="htmlpdf", content=PDF_BYTES
            )
        },
    )
    pipe, manifest = pipe_factory(
        {"ezproxy": ez, "htmlpdf": hp}, ["ezproxy", "htmlpdf"]
    )
    pipe.try_all = True
    pipe.run(
        [make_item(key="W", item_type="webpage", doi=None, url="https://news.test/w")]
    )
    assert ez.calls == ["W"]
    assert hp.calls == ["W"]
    assert manifest.get("W").source == "htmlpdf"


def test_invalid_embedded_pdf_content_fails(pipe_factory):
    src = StubSource(
        "htmlpdf",
        {
            "A": Candidate(
                url="https://news.test/a", source="htmlpdf", content=b"not-a-pdf"
            )
        },
    )
    pipe, manifest = pipe_factory({"htmlpdf": src}, ["htmlpdf"])
    pipe.run(
        [make_item(key="A", item_type="webpage", doi=None, url="https://news.test/a")]
    )
    rec = manifest.get("A")
    # download-failed without a not_found → error (retried next run)
    assert rec.status == STATUS_ERROR
    assert any("invalid embedded PDF" in a for a in rec.attempts)


def test_serial_chain_ezproxy_htmlpdf_then_scihub(pipe_factory):
    ez = StubSource("ezproxy", default=Outcome.NOT_FOUND)
    hp = StubSource("htmlpdf", default=Outcome.SKIPPED)
    sh = StubSource(
        "scihub", {"J": Candidate(url="https://m.test/j.pdf", source="scihub")}
    )
    pipe, manifest = pipe_factory(
        {"ezproxy": ez, "htmlpdf": hp, "scihub": sh},
        ["ezproxy", "htmlpdf", "scihub"],
    )
    pipe.try_all = True
    pipe.run([make_item(key="J", doi="10.1000/j", item_type="journalArticle")])
    assert ez.calls == ["J"]
    assert "J" in hp.calls
    assert sh.calls == ["J"]
    assert manifest.get("J").source == "scihub"


def test_scihub_miss_still_tries_later_serial(pipe_factory):
    """Policy puts htmlpdf before Sci-Hub, so a print can attach without Sci-Hub."""
    sh = StubSource("scihub", default=Outcome.NOT_FOUND)
    hp = StubSource(
        "htmlpdf",
        {
            "J": Candidate(
                url="https://news.test/j", source="htmlpdf", content=PDF_BYTES
            )
        },
    )
    pipe, manifest = pipe_factory(
        {"scihub": sh, "htmlpdf": hp},
        ["scihub", "htmlpdf"],
    )
    pipe.try_all = True
    pipe.run([make_item(key="J", doi="10.1000/j", item_type="journalArticle")])
    assert hp.calls == ["J"]
    assert sh.calls == []
    assert manifest.get("J").source == "htmlpdf"


def test_scihub_captcha_does_not_fall_through(pipe_factory, cfg):
    cfg.fetch_order = "list"
    sh = StubSource(
        "scihub",
        {"J": Candidate.miss("scihub", Outcome.CAPTCHA, "captcha")},
    )
    hp = StubSource("htmlpdf")
    pipe, manifest = pipe_factory(
        {"scihub": sh, "htmlpdf": hp},
        ["scihub", "htmlpdf"],
    )
    pipe.try_all = True
    pipe.run([make_item(key="J", doi="10.1000/j", item_type="journalArticle")])
    assert sh.calls == ["J"]
    assert hp.calls == []
    assert manifest.get("J").status == STATUS_CAPTCHA


def test_scihub_error_does_not_fall_through(pipe_factory, cfg):
    cfg.fetch_order = "list"
    sh = StubSource(
        "scihub",
        {"J": Candidate.miss("scihub", Outcome.ERROR, "HTTP 502")},
    )
    hp = StubSource("htmlpdf")
    pipe, manifest = pipe_factory(
        {"scihub": sh, "htmlpdf": hp},
        ["scihub", "htmlpdf"],
    )
    pipe.try_all = True
    pipe.run([make_item(key="J", doi="10.1000/j", item_type="journalArticle")])
    assert sh.calls == ["J"]
    assert hp.calls == []
    assert manifest.get("J").status == STATUS_ERROR


class _StubBrowser:
    def __init__(self, pdf=PDF_BYTES):
        self.pdf = pdf
        self.urls: list[str] = []

    def available(self) -> bool:
        return True

    def fetch_pdf(self, url, timeout_ms=60_000):
        self.urls.append(url)
        return self.pdf, url, "body"

    def close(self) -> None:
        return


def test_soft_blocked_non_publisher_url_retries_via_browser(pipe_factory):
    """Empty OA body on a non-allowlisted host still forces vault browser."""
    browser = _StubBrowser()
    url = "https://oa.example.edu/bitstream/handle/1/paper.pdf"
    src = StubSource(
        "unpaywall",
        {"A": Candidate(url=url, source="unpaywall")},
    )

    def handler(req):
        return httpx.Response(202, content=b"", headers={"content-type": "text/html"})

    pipe, manifest = pipe_factory({"unpaywall": src}, ["unpaywall"], handler=handler)
    pipe.browser = browser
    pipe.ctx.browser = browser
    pipe.run([make_item(key="A", url=url)])
    rec = manifest.get("A")
    assert rec.status == STATUS_OK
    assert any("download-failed(too small" in a for a in rec.attempts)
    assert "unpaywall:browser" in rec.attempts
    assert browser.urls == [url]


def test_soft_block_without_browser_is_retryable(pipe_factory):
    url = "https://oa.example.edu/bitstream/handle/1/paper.pdf"
    src = StubSource(
        "unpaywall",
        {"A": Candidate(url=url, source="unpaywall")},
    )

    def handler(req):
        return httpx.Response(202, content=b"", headers={"content-type": "text/html"})

    pipe, manifest = pipe_factory({"unpaywall": src}, ["unpaywall"], handler=handler)
    # No vault browser → soft block stays retryable for the next run.
    pipe.browser = None
    pipe.ctx.browser = None
    pipe.run([make_item(key="A", url=url)])
    rec = manifest.get("A")
    assert rec.status == STATUS_RETRYABLE
    assert rec.reason == "soft block"


def test_publisher_403_retries_via_browser_and_proxifies(pipe_factory, cfg):
    cfg.ezproxy_base = "https://lib.idm.oclc.org/login?url="
    browser = _StubBrowser()
    src = StubSource(
        "unpaywall",
        {
            "A": Candidate(
                url="https://www.sciencedirect.com/science/article/pii/S1/pdfft",
                source="unpaywall",
            )
        },
    )
    pipe, manifest = pipe_factory(
        {"unpaywall": src},
        ["unpaywall", "ezproxy"],
        handler=lambda r: httpx.Response(403),
    )
    pipe.browser = browser
    pipe.ctx.browser = browser
    pipe.run([make_item(key="A")])
    rec = manifest.get("A")
    assert rec.status == STATUS_OK
    assert "unpaywall:browser" in rec.attempts
    assert browser.urls[0].startswith("https://lib.idm.oclc.org/login?url=")


def test_ezproxy_uses_browser_before_httpx(pipe_factory):
    browser = _StubBrowser()
    src = StubSource(
        "ezproxy",
        {
            "A": Candidate(
                url="https://www-sciencedirect-com.lib.idm.oclc.org/pdfft",
                source="ezproxy",
            )
        },
    )
    calls = []

    def handler(req):
        calls.append(str(req.url))
        return httpx.Response(403)

    pipe, manifest = pipe_factory({"ezproxy": src}, ["ezproxy"], handler=handler)
    pipe.try_all = True
    pipe.browser = browser
    pipe.ctx.browser = browser
    pipe.run([make_item(key="A")])
    assert manifest.get("A").status == STATUS_OK
    assert calls == []
    assert "ezproxy:browser" in manifest.get("A").attempts


def test_oa_skips_same_publisher_host_after_403(pipe_factory):
    calls = []

    def handler(req):
        calls.append(str(req.url))
        return httpx.Response(403)

    up = StubSource(
        "unpaywall",
        {
            "A": Candidate(
                url="https://www.sciencedirect.com/science/article/pii/S1/pdfft",
                source="unpaywall",
            )
        },
    )
    oa = StubSource(
        "openalex",
        {
            "A": Candidate(
                url="https://www.sciencedirect.com/science/article/pii/S1/pdfft?alt=1",
                source="openalex",
            )
        },
    )
    pipe, manifest = pipe_factory(
        {"unpaywall": up, "openalex": oa},
        ["unpaywall", "openalex"],
        handler=handler,
    )
    pipe.run([make_item(key="A")])
    assert len(calls) == 1
    rec = manifest.get("A")
    assert any("host already blocked" in a for a in rec.attempts)


def test_grey_direct_403_does_not_kill_host_immediately(pipe_factory):
    calls = []

    def handler(req):
        calls.append(str(req.url))
        return httpx.Response(403)

    src = StubSource(
        "direct",
        {
            "A": Candidate(
                url="https://iucn.org/sites/default/files/a.pdf",
                source="direct",
            ),
            "B": Candidate(
                url="https://iucn.org/sites/default/files/b.pdf",
                source="direct",
            ),
        },
    )
    pipe, _manifest = pipe_factory({"direct": src}, ["direct"], handler=handler)
    pipe.cfg.concurrency_oa = 1
    pipe.run([make_item(key="A"), make_item(key="B")])
    assert len(calls) == 2


def test_oa_skips_publisher_host_across_items(pipe_factory):
    calls = []

    def handler(req):
        calls.append(str(req.url))
        return httpx.Response(403)

    up = StubSource(
        "unpaywall",
        {
            "A": Candidate(
                url="https://www.sciencedirect.com/science/article/pii/S1/pdfft",
                source="unpaywall",
            ),
            "B": Candidate(
                url="https://www.sciencedirect.com/science/article/pii/S2/pdfft",
                source="unpaywall",
            ),
        },
    )
    pipe, manifest = pipe_factory({"unpaywall": up}, ["unpaywall"], handler=handler)
    pipe.cfg.concurrency_oa = 1
    pipe.run([make_item(key="A"), make_item(key="B")])
    assert len(calls) == 1
    assert any("host already blocked" in a for a in manifest.get("B").attempts)


def test_vault_sso_misses_trip_ezproxy_and_skip_proxify(pipe_factory, cfg):
    from paperful.session import SessionError

    cfg.ezproxy_base = "https://lib.idm.oclc.org/login?url="
    pubs = {
        "A": "https://www.sciencedirect.com/science/article/pii/S1/pdfft",
        "B": "https://www.wiley.com/doi/pdf/10.1002/x",
        "C": "https://link.springer.com/content/pdf/10.1007/x.pdf",
    }

    class LoginBrowser:
        def __init__(self):
            self.urls: list[str] = []

        def available(self) -> bool:
            return True

        def fetch_pdf(self, url, timeout_ms=60_000):
            self.urls.append(url)
            raise SessionError("no download control @sso.example.edu")

        def close(self) -> None:
            return

    browser = LoginBrowser()
    src = StubSource(
        "unpaywall",
        {key: Candidate(url=url, source="unpaywall") for key, url in pubs.items()},
    )
    pipe, manifest = pipe_factory(
        {"unpaywall": src},
        ["unpaywall", "ezproxy"],
        handler=lambda r: httpx.Response(403),
    )
    pipe.cfg.concurrency_oa = 1
    pipe.browser = browser
    pipe.ctx.browser = browser
    pipe.run([make_item(key="A"), make_item(key="B"), make_item(key="C")])
    assert pipe._ezproxy_down is True
    wraps = [u for u in browser.urls if "idm.oclc.org" in u]
    assert len(wraps) == 1
    assert any("session expired" in a for a in manifest.get("A").attempts)
    assert any(
        "skipped(ezproxy wrap, session expired)" in a
        for a in manifest.get("B").attempts
    )


def test_publisher_login_on_proxy_host_does_not_kill_ezproxy(pipe_factory, cfg):
    """Springer login on a rewritten proxy host silences Springer, not Wiley."""
    from paperful.session import SessionError

    cfg.ezproxy_base = "https://scpo.idm.oclc.org/login?url="
    pubs = {
        "A": "https://link.springer.com/content/pdf/10.1007/a.pdf",
        "B": "https://link.springer.com/content/pdf/10.1007/b.pdf",
        "C": "https://www.wiley.com/doi/pdf/10.1002/x",
    }

    class SpringerLoginBrowser:
        def __init__(self):
            self.urls: list[str] = []

        def available(self) -> bool:
            return True

        def fetch_pdf(self, url, timeout_ms=60_000):
            self.urls.append(url)
            if "wiley.com" in url:
                return PDF_BYTES, url, "body"
            raise SessionError("login @link-springer-com.scpo.idm.oclc.org")

        def close(self) -> None:
            return

    browser = SpringerLoginBrowser()
    src = StubSource(
        "unpaywall",
        {key: Candidate(url=url, source="unpaywall") for key, url in pubs.items()},
    )
    pipe, manifest = pipe_factory(
        {"unpaywall": src},
        ["unpaywall", "ezproxy"],
        handler=lambda r: httpx.Response(403),
    )
    pipe.cfg.concurrency_oa = 1
    pipe.browser = browser
    pipe.ctx.browser = browser
    pipe.run([make_item(key="A"), make_item(key="B"), make_item(key="C")])
    assert pipe._ezproxy_down is False
    assert pipe._vault_sso_misses == 0
    wraps = [u for u in browser.urls if "idm.oclc.org" in u]
    assert any("wiley.com" in u for u in wraps)
    assert any("host already blocked" in a for a in manifest.get("B").attempts)
    rec_c = manifest.get("C")
    assert rec_c.status == STATUS_OK
    assert "unpaywall:browser" in rec_c.attempts


def test_dead_vault_landing_skips_browser_across_items(pipe_factory):
    from paperful.session import SessionError

    class HalBrowser:
        def __init__(self):
            self.urls: list[str] = []

        def available(self) -> bool:
            return True

        def fetch_pdf(self, url, timeout_ms=60_000):
            self.urls.append(url)
            raise SessionError("no download control @hal.science")

        def close(self) -> None:
            return

    browser = HalBrowser()
    src = StubSource(
        "unpaywall",
        {
            "A": Candidate(
                url="https://hal.science/hal-0001/document",
                source="unpaywall",
            ),
            "B": Candidate(
                url="https://hal.science/hal-0002/document",
                source="unpaywall",
            ),
        },
    )

    def handler(req):
        return httpx.Response(
            200,
            content=b"<html>landing</html>" * 40,
            headers={"content-type": "text/html"},
        )

    pipe, manifest = pipe_factory(
        {"unpaywall": src},
        ["unpaywall"],
        handler=handler,
    )
    pipe.cfg.concurrency_oa = 1
    pipe.browser = browser
    pipe.ctx.browser = browser
    pipe.run([make_item(key="A"), make_item(key="B")])
    assert browser.urls == ["https://hal.science/hal-0001/document"]
    assert any("host already blocked" in a for a in manifest.get("B").attempts)


def test_connect_timeout_does_not_block_publisher_until_threshold(pipe_factory):
    calls = []

    def handler(req):
        calls.append(str(req.url))
        raise httpx.ConnectTimeout("slow", request=req)

    up = StubSource(
        "unpaywall",
        {
            "A": Candidate(
                url="https://www.sciencedirect.com/science/article/pii/S1/pdfft",
                source="unpaywall",
            ),
            "B": Candidate(
                url="https://www.sciencedirect.com/science/article/pii/S2/pdfft",
                source="unpaywall",
            ),
            "C": Candidate(
                url="https://www.sciencedirect.com/science/article/pii/S3/pdfft",
                source="unpaywall",
            ),
            "D": Candidate(
                url="https://www.sciencedirect.com/science/article/pii/S4/pdfft",
                source="unpaywall",
            ),
        },
    )
    pipe, _manifest = pipe_factory({"unpaywall": up}, ["unpaywall"], handler=handler)
    pipe.cfg.concurrency_oa = 1
    pipe.browser = None
    pipe.ctx.browser = None
    pipe._use_browser = False
    items = [make_item(key=k) for k in ("A", "B", "C", "D")]
    pipe.run(items)
    # Each fetch_pdf does 2 transport attempts; host dies after 3 item fails.
    assert len(calls) == 6  # A+B+C × 2 attempts, D skipped
    assert any("host already blocked" in a for a in pipe.manifest.get("D").attempts)


def test_ezproxy_down_hook_fires_between_batches(pipe_factory, cfg):
    from paperful.session import SessionError

    cfg.ezproxy_base = "https://lib.idm.oclc.org/login?url="
    cfg.concurrency_oa = 1
    pubs = {
        "A": "https://www.sciencedirect.com/science/article/pii/S1/pdfft",
        "B": "https://www.wiley.com/doi/pdf/10.1002/x",
    }
    hooks: list[bool] = []

    class LoginBrowser:
        def available(self) -> bool:
            return True

        def fetch_pdf(self, url, timeout_ms=60_000):
            raise SessionError("login @sso.example.edu")

        def close(self) -> None:
            return

    def on_down() -> bool:
        hooks.append(True)
        return False

    src = StubSource(
        "unpaywall",
        {key: Candidate(url=url, source="unpaywall") for key, url in pubs.items()},
    )
    pipe, manifest = pipe_factory(
        {"unpaywall": src},
        ["unpaywall", "ezproxy"],
        handler=lambda r: httpx.Response(403),
    )
    pipe.on_ezproxy_down = on_down
    pipe.browser = LoginBrowser()
    pipe.ctx.browser = pipe.browser
    pipe.run(
        [make_item(key="A"), make_item(key="B")],
        batch_size=1,
    )
    assert pipe._ezproxy_down is True
    assert hooks == [True]
    assert any("session expired" in a for a in manifest.get("A").attempts)
    assert any(
        "skipped(ezproxy wrap, session expired)" in a
        for a in manifest.get("B").attempts
    )


def test_ezproxy_down_hook_recovery_clears_skip(pipe_factory, cfg):
    from paperful.session import SessionError

    cfg.ezproxy_base = "https://lib.idm.oclc.org/login?url="
    cfg.concurrency_oa = 1
    state = {"n": 0}

    class ToggleBrowser:
        def available(self) -> bool:
            return True

        def fetch_pdf(self, url, timeout_ms=60_000):
            state["n"] += 1
            if state["n"] <= 2:
                raise SessionError("login @sso.example.edu")
            return PDF_BYTES, url, "body"

        def close(self) -> None:
            return

    def on_down() -> bool:
        pipe.refresh_session()
        pipe.browser = ToggleBrowser()
        pipe.ctx.browser = pipe.browser
        return True

    src = StubSource(
        "unpaywall",
        {
            "A": Candidate(
                url="https://www.sciencedirect.com/science/article/pii/S1/pdfft",
                source="unpaywall",
            ),
            "B": Candidate(
                url="https://www.wiley.com/doi/pdf/10.1002/x",
                source="unpaywall",
            ),
        },
    )
    pipe, manifest = pipe_factory(
        {"unpaywall": src},
        ["unpaywall", "ezproxy"],
        handler=lambda r: httpx.Response(403),
    )
    pipe.on_ezproxy_down = on_down
    pipe.browser = ToggleBrowser()
    pipe.ctx.browser = pipe.browser
    pipe.run(
        [make_item(key="A"), make_item(key="B")],
        batch_size=1,
    )
    assert pipe._ezproxy_down is False
    assert manifest.get("B").status == STATUS_OK


def test_attach_operator_lines_for_quota_and_auth():
    assert "out/" in pl._attach_operator_line("quota")
    assert "paperful attach" in pl._attach_operator_line("quota")
    assert "Always Allow" in pl._attach_operator_line("auth")
    assert pl._attach_operator_line("other") == ""


def test_strict_pdf_doi_saves_without_attach(cfg, monkeypatch):
    src = StubSource(
        "unpaywall",
        {"A": Candidate(url="https://x.test/a.pdf", source="unpaywall")},
    )
    monkeypatch.setattr(pl, "REGISTRY", {"unpaywall": src})
    monkeypatch.setattr(pl, "prepare_identifiers", lambda *a, **k: [])
    monkeypatch.setattr(pl, "doi_from_pdf", lambda path: "10.9999/other")
    att = FakeAttacher()
    manifest = Manifest(cfg.manifest_path)
    pipe = pl.Pipeline(
        cfg,
        manifest,
        Console(file=io.StringIO()),
        sources=["unpaywall"],
        attacher=att,
        strict_pdf_doi=True,
    )
    pipe.client = mock_client(lambda r: httpx.Response(200, content=PDF_BYTES))
    pipe.ctx.client = pipe.client
    pipe.run([make_item(key="A")])
    assert att.calls == []
    rec = manifest.get("A")
    assert rec.status == STATUS_OK
    assert rec.reason == REASON_STRICT_PDF_DOI
    assert manifest.pending_attach() == []
    assert [
        r.itemKey for r in manifest.pending_attach(allow_pdf_doi_mismatch=True)
    ] == ["A"]


def test_pdf_doi_mismatch_attaches_with_warning_by_default(cfg, monkeypatch):
    src = StubSource(
        "unpaywall",
        {"A": Candidate(url="https://x.test/a.pdf", source="unpaywall")},
    )
    monkeypatch.setattr(pl, "REGISTRY", {"unpaywall": src})
    monkeypatch.setattr(pl, "prepare_identifiers", lambda *a, **k: [])
    monkeypatch.setattr(pl, "doi_from_pdf", lambda path: "10.9999/other")
    att = FakeAttacher()
    manifest = Manifest(cfg.manifest_path)
    pipe = pl.Pipeline(
        cfg,
        manifest,
        Console(file=io.StringIO()),
        sources=["unpaywall"],
        attacher=att,
    )
    pipe.client = mock_client(lambda r: httpx.Response(200, content=PDF_BYTES))
    pipe.ctx.client = pipe.client
    pipe.run([make_item(key="A")])
    assert len(att.calls) == 1
    assert att.notes[0] == "paperful oa:unpaywall warn:pdf_doi_mismatch"


def test_sparse_one_page_soft_rejects_and_later_source_wins(cfg, monkeypatch):
    from paperful.pdfid import PdfProbe

    sparse = StubSource(
        "unpaywall",
        {"A": Candidate(url="https://x.test/sparse.pdf", source="unpaywall")},
    )
    real = StubSource(
        "openalex",
        {"A": Candidate(url="https://x.test/real.pdf", source="openalex")},
    )
    monkeypatch.setattr(pl, "REGISTRY", {"unpaywall": sparse, "openalex": real})
    monkeypatch.setattr(pl, "prepare_identifiers", lambda *a, **k: [])
    monkeypatch.setattr(pl, "doi_from_pdf", lambda path: None)

    probes = iter(
        [
            PdfProbe(pages=1, words=12),
            PdfProbe(pages=0, words=0),
        ]
    )
    monkeypatch.setattr(pl, "probe_pdf_bytes", lambda content: next(probes))

    att = FakeAttacher()
    manifest = Manifest(cfg.manifest_path)
    pipe = pl.Pipeline(
        cfg,
        manifest,
        Console(file=io.StringIO()),
        sources=["unpaywall", "openalex"],
        attacher=att,
    )
    pipe.client = mock_client(lambda r: httpx.Response(200, content=PDF_BYTES))
    pipe.ctx.client = pipe.client
    pipe.run([make_item(key="A")])
    assert len(att.calls) == 1
    rec = manifest.get("A")
    assert rec.status == STATUS_ATTACHED
    assert rec.source == "openalex"
    assert rec.reason != REASON_SHORT_PDF


def test_dense_one_page_saves_without_attach(cfg, monkeypatch):
    from paperful.pdfid import PdfProbe

    src = StubSource(
        "unpaywall",
        {"A": Candidate(url="https://x.test/letter.pdf", source="unpaywall")},
    )
    monkeypatch.setattr(pl, "REGISTRY", {"unpaywall": src})
    monkeypatch.setattr(pl, "prepare_identifiers", lambda *a, **k: [])
    monkeypatch.setattr(pl, "doi_from_pdf", lambda path: None)
    monkeypatch.setattr(
        pl, "probe_pdf_bytes", lambda content: PdfProbe(pages=1, words=350)
    )
    att = FakeAttacher()
    manifest = Manifest(cfg.manifest_path)
    pipe = pl.Pipeline(
        cfg,
        manifest,
        Console(file=io.StringIO()),
        sources=["unpaywall"],
        attacher=att,
    )
    pipe.client = mock_client(lambda r: httpx.Response(200, content=PDF_BYTES))
    pipe.ctx.client = pipe.client
    pipe.run([make_item(key="A")])
    assert att.calls == []
    rec = manifest.get("A")
    assert rec.status == STATUS_OK
    assert rec.reason == REASON_SHORT_PDF
    assert manifest.pending_attach() == []
    assert [r.itemKey for r in manifest.pending_attach(allow_short_pdf=True)] == ["A"]


def test_gate_short_pdfs_off_attaches_dense_one_page(cfg, monkeypatch):
    from paperful.pdfid import PdfProbe

    cfg.gate_short_pdfs = False
    src = StubSource(
        "unpaywall",
        {"A": Candidate(url="https://x.test/letter.pdf", source="unpaywall")},
    )
    monkeypatch.setattr(pl, "REGISTRY", {"unpaywall": src})
    monkeypatch.setattr(pl, "prepare_identifiers", lambda *a, **k: [])
    monkeypatch.setattr(pl, "doi_from_pdf", lambda path: None)
    monkeypatch.setattr(
        pl, "probe_pdf_bytes", lambda content: PdfProbe(pages=1, words=350)
    )
    att = FakeAttacher()
    manifest = Manifest(cfg.manifest_path)
    pipe = pl.Pipeline(
        cfg,
        manifest,
        Console(file=io.StringIO()),
        sources=["unpaywall"],
        attacher=att,
    )
    pipe.client = mock_client(lambda r: httpx.Response(200, content=PDF_BYTES))
    pipe.ctx.client = pipe.client
    pipe.run([make_item(key="A")])
    assert len(att.calls) == 1
    rec = manifest.get("A")
    assert rec.status == STATUS_ATTACHED
    assert rec.reason != REASON_SHORT_PDF


def test_sparse_embedded_content_soft_rejects(cfg, monkeypatch):
    from paperful.pdfid import PdfProbe

    src = StubSource(
        "htmlpdf",
        {
            "A": Candidate(
                url="https://news.test/a",
                source="htmlpdf",
                content=PDF_BYTES,
            )
        },
    )
    monkeypatch.setattr(pl, "REGISTRY", {"htmlpdf": src})
    monkeypatch.setattr(pl, "prepare_identifiers", lambda *a, **k: [])
    monkeypatch.setattr(
        pl, "probe_pdf_bytes", lambda content: PdfProbe(pages=1, words=5)
    )
    att = FakeAttacher()
    manifest = Manifest(cfg.manifest_path)
    pipe = pl.Pipeline(
        cfg,
        manifest,
        Console(file=io.StringIO()),
        sources=["htmlpdf"],
        attacher=att,
        use_browser=False,
    )
    pipe.client = mock_client(lambda r: httpx.Response(500))
    pipe.ctx.client = pipe.client
    pipe.run([make_item(key="A", item_type="webpage", doi=None)])
    assert att.calls == []
    assert manifest.get("A") is None or manifest.get("A").status != STATUS_OK


def test_strict_pdf_doi_precedes_short_pdf_hold(cfg, monkeypatch):
    from paperful.pdfid import PdfProbe

    src = StubSource(
        "unpaywall",
        {"A": Candidate(url="https://x.test/a.pdf", source="unpaywall")},
    )
    monkeypatch.setattr(pl, "REGISTRY", {"unpaywall": src})
    monkeypatch.setattr(pl, "prepare_identifiers", lambda *a, **k: [])
    monkeypatch.setattr(pl, "doi_from_pdf", lambda path: "10.9999/other")
    monkeypatch.setattr(
        pl, "probe_pdf_bytes", lambda content: PdfProbe(pages=1, words=400)
    )
    att = FakeAttacher()
    manifest = Manifest(cfg.manifest_path)
    pipe = pl.Pipeline(
        cfg,
        manifest,
        Console(file=io.StringIO()),
        sources=["unpaywall"],
        attacher=att,
        strict_pdf_doi=True,
    )
    pipe.client = mock_client(lambda r: httpx.Response(200, content=PDF_BYTES))
    pipe.ctx.client = pipe.client
    pipe.run([make_item(key="A")])
    assert att.calls == []
    rec = manifest.get("A")
    assert rec.reason == REASON_STRICT_PDF_DOI
    assert manifest.pending_attach(allow_short_pdf=True) == []
    assert [
        r.itemKey for r in manifest.pending_attach(allow_pdf_doi_mismatch=True)
    ] == ["A"]


# ---- vault browser download fallback ------------------------------------------

_PUB = "https://www.sciencedirect.com/science/article/pii/S1"
_PROXY = "https://login.ezproxy.uni.test/login?url="


class _VaultBrowser:
    """Scripted vault: url -> bytes or an exception to raise."""

    def __init__(self, script: dict, up: bool = True):
        self.script = script
        self.up = up
        self.calls: list[str] = []

    def available(self) -> bool:
        return self.up

    def fetch_pdf(self, url: str):
        self.calls.append(url)
        got = self.script.get(url)
        if isinstance(got, BaseException):
            raise got
        if got is None:
            raise RuntimeError("no script")
        return got, url, None

    def close(self) -> None:
        pass


def _vault_pipe(pipe_factory, browser, **cfg_overrides):
    pipe, manifest = pipe_factory({}, [])
    for key, value in cfg_overrides.items():
        setattr(pipe.cfg, key, value)
    if pipe.cfg.ezproxy_base and "ezproxy" not in pipe.sources:
        pipe.sources = [*pipe.sources, "ezproxy"]
    pipe.browser = browser
    return pipe, manifest


def _cand(source="unpaywall"):
    return Candidate(url=_PUB, source=source)


def test_browser_pdf_ignores_non_publisher_urls_unless_forced(pipe_factory):
    url = "https://repo.example.org/a.pdf"
    browser = _VaultBrowser({url: PDF_BYTES})
    pipe, _ = _vault_pipe(pipe_factory, browser)
    attempts: list[str] = []
    assert pipe._browser_pdf(make_item(), _cand(), url, attempts) is None
    assert browser.calls == []
    got = pipe._browser_pdf(make_item(), _cand(), url, attempts, force=True)
    assert got is not None and got.content == PDF_BYTES
    assert attempts == ["unpaywall:browser"]


def test_browser_pdf_is_a_no_op_when_the_vault_is_unavailable(pipe_factory):
    browser = _VaultBrowser({_PUB: PDF_BYTES}, up=False)
    pipe, _ = _vault_pipe(pipe_factory, browser)
    assert pipe._browser_pdf(make_item(), _cand(), _PUB, []) is None
    assert browser.calls == []


def test_browser_pdf_tries_the_proxied_url_then_the_raw_one(pipe_factory):
    proxied = _PROXY + _PUB
    browser = _VaultBrowser({proxied: RuntimeError("timeout"), _PUB: PDF_BYTES})
    pipe, _ = _vault_pipe(pipe_factory, browser, ezproxy_base=_PROXY)
    attempts: list[str] = []
    got = pipe._browser_pdf(make_item(), _cand(), _PUB, attempts)
    assert browser.calls == [proxied, _PUB]
    assert got is not None and got.final_url == _PUB
    assert attempts == ["unpaywall:browser-failed(timeout)", "unpaywall:browser"]


def test_browser_pdf_skips_the_proxy_lane_while_the_campus_session_is_down(
    pipe_factory,
):
    browser = _VaultBrowser({_PUB: PDF_BYTES})
    pipe, _ = _vault_pipe(pipe_factory, browser, ezproxy_base=_PROXY)
    pipe._ezproxy_down = True
    attempts: list[str] = []
    got = pipe._browser_pdf(make_item(), _cand(), _PUB, attempts)
    assert browser.calls == [_PUB]
    assert got is not None and got.content == PDF_BYTES
    assert attempts[0] == "unpaywall:skipped(ezproxy wrap, session expired)"
    assert attempts[-1] == "unpaywall:browser"


def test_browser_pdf_skips_vault_for_oa_publisher_when_ezproxy_not_on_run(
    pipe_factory,
):
    browser = _VaultBrowser({_PUB: PDF_BYTES})
    pipe, _ = _vault_pipe(pipe_factory, browser, ezproxy_base=_PROXY)
    pipe.sources = [name for name in pipe.sources if name != "ezproxy"]
    attempts: list[str] = []
    assert pipe._browser_pdf(make_item(), _cand(), _PUB, attempts) is None
    assert browser.calls == []
    assert attempts == []


def test_browser_pdf_skips_a_host_already_marked_dead(pipe_factory):
    browser = _VaultBrowser({_PUB: PDF_BYTES})
    pipe, _ = _vault_pipe(pipe_factory, browser, ezproxy_base=_PROXY)
    pipe._mark_host_dead(*pipe._host_keys(_PUB))
    attempts: list[str] = []
    assert pipe._browser_pdf(make_item(), _cand(), _PUB, attempts) is None
    assert browser.calls == []
    assert attempts == ["unpaywall:skipped(host already blocked)"]


@pytest.mark.parametrize(
    "body", [b"<html>paywall</html>" * 200, b"%PDF-1.4 tiny"], ids=["html", "too-small"]
)
def test_browser_pdf_rejects_bytes_that_are_not_a_usable_pdf(pipe_factory, body):
    browser = _VaultBrowser({_PUB: body})
    pipe, _ = _vault_pipe(pipe_factory, browser, ezproxy_base=_PROXY)
    attempts: list[str] = []
    assert pipe._browser_pdf(make_item(), _cand(), _PUB, attempts) is None
    assert attempts[-1] == "unpaywall:browser-failed(not a PDF)"


def test_attach_record_with_a_missing_file_is_an_attach_failure(pipe_factory):
    from paperful.store import Record

    attacher = FakeAttacher()
    pipe, manifest = pipe_factory({}, [], attacher=attacher)
    rec = Record(
        itemKey="GONE", status=STATUS_OK, path=str(pipe.cfg.out_dir / "gone.pdf")
    )
    assert pipe.attach_record(rec) is False
    assert attacher.calls == []
    saved = manifest.get("GONE")
    assert saved.status == STATUS_ATTACH_FAILED
    assert saved.reason.startswith("file missing")
    assert pipe.stats.attach_failed_by_code == {"other": 1}


def test_pipeline_policy_runs_ezproxy_before_scholar(pipe_factory):
    ez = StubSource("ezproxy", default=Outcome.NOT_FOUND)
    gs = StubSource(
        "scholar", {"A": Candidate(url="https://open.test/a.pdf", source="scholar")}
    )
    pipe, manifest = pipe_factory(
        {"ezproxy": ez, "scholar": gs}, ["scholar", "ezproxy"]
    )
    pipe.try_all = True
    pipe.run([make_item(key="A")])
    assert ez.calls == ["A"]
    assert gs.calls == ["A"]
    assert manifest.get("A").source == "scholar"


def test_pipeline_interleave_skips_agent_on_scholar_hit(pipe_factory, cfg):
    cfg.llm_enabled = True
    gs = StubSource(
        "scholar", {"A": Candidate(url="https://open.test/a.pdf", source="scholar")}
    )
    agent = StubSource(
        "browser_agent",
        {"A": Candidate(url="https://agent.test/a.pdf", source="browser_agent")},
    )
    pipe, manifest = pipe_factory(
        {"scholar": gs, "browser_agent": agent},
        ["scholar", "browser_agent"],
    )
    pipe.try_all = True
    pipe.run([make_item(key="A")])
    assert gs.calls == ["A"]
    assert agent.calls == []
    assert manifest.get("A").source == "scholar"


def test_pipeline_interleave_agent_after_scholar_miss(pipe_factory, cfg):
    cfg.llm_enabled = True
    gs = StubSource("scholar", default=Outcome.NOT_FOUND)
    agent = StubSource(
        "browser_agent",
        {"A": Candidate(url="", source="browser_agent", content=PDF_BYTES)},
    )
    pipe, manifest = pipe_factory(
        {"scholar": gs, "browser_agent": agent},
        ["scholar", "browser_agent"],
    )
    pipe.try_all = True
    pipe.run([make_item(key="A")])
    assert gs.calls == ["A"]
    assert agent.calls == ["A"]
    assert manifest.get("A").source == "browser_agent"


def test_pipeline_scholar_latch_still_runs_agent(pipe_factory, cfg):
    cfg.llm_enabled = True
    gs = StubSource(
        "scholar",
        {"A": Candidate.miss("scholar", Outcome.CAPTCHA, "scholar blocked/captcha")},
    )
    agent = StubSource(
        "browser_agent",
        {
            "A": Candidate(url="", source="browser_agent", content=PDF_BYTES),
            "B": Candidate(url="", source="browser_agent", content=PDF_BYTES),
        },
    )
    pipe, manifest = pipe_factory(
        {"scholar": gs, "browser_agent": agent},
        ["scholar", "browser_agent"],
    )
    pipe.try_all = True
    pipe.run([make_item(key="A"), make_item(key="B")])
    assert gs.calls == ["A"]
    assert agent.calls == ["A", "B"]
    assert "scholar:skipped(blocked)" in manifest.get("B").attempts
    assert manifest.get("B").source == "browser_agent"


def test_pipeline_serpapi_after_scholar_before_scihub(pipe_factory, cfg, monkeypatch):
    cfg.serpapi_enabled = True
    monkeypatch.setenv("SERPAPI_API_KEY", "sk-test")
    gs = StubSource("scholar", default=Outcome.NOT_FOUND)
    sp = StubSource(
        "serpapi", {"A": Candidate(url="https://repo.test/a.pdf", source="serpapi")}
    )
    sh = StubSource(
        "scihub", {"A": Candidate(url="https://m.test/a.pdf", source="scihub")}
    )
    pipe, manifest = pipe_factory(
        {"scholar": gs, "serpapi": sp, "scihub": sh},
        ["scholar", "scihub"],
    )
    pipe.try_all = True
    pipe.run([make_item(key="A")])
    assert gs.calls == ["A"]
    assert sp.calls == ["A"]
    assert sh.calls == []
    assert manifest.get("A").source == "serpapi"


def test_pipeline_serpapi_max_calls_skips_rest(pipe_factory, cfg, monkeypatch):
    cfg.serpapi_enabled = True
    cfg.serpapi_max_calls = 1
    monkeypatch.setenv("SERPAPI_API_KEY", "sk-test")
    gs = StubSource("scholar", default=Outcome.NOT_FOUND)
    sp = StubSource("serpapi", default=Outcome.NOT_FOUND)
    pipe, manifest = pipe_factory(
        {"scholar": gs, "serpapi": sp},
        ["scholar"],
    )
    pipe.try_all = True
    pipe.run([make_item(key="A"), make_item(key="B")])
    assert sp.calls == ["A"]
    assert "serpapi:skipped(max_calls)" in manifest.get("B").attempts


def test_pipeline_serpapi_max_calls_zero_is_unlimited(pipe_factory, cfg, monkeypatch):
    cfg.serpapi_enabled = True
    cfg.serpapi_max_calls = 0
    monkeypatch.setenv("SERPAPI_API_KEY", "sk-test")
    gs = StubSource("scholar", default=Outcome.NOT_FOUND)
    sp = StubSource("serpapi", default=Outcome.NOT_FOUND)
    pipe, _manifest = pipe_factory(
        {"scholar": gs, "serpapi": sp},
        ["scholar"],
    )
    pipe.try_all = True
    pipe.run([make_item(key="A"), make_item(key="B")])
    assert sp.calls == ["A", "B"]
