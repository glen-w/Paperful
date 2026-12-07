"""Doctor remediations and check helpers (no CLI)."""

from __future__ import annotations

from paperful.doctor import Check, actionable_checks, remediation_text


def test_remediation_zotero_branches_on_code(cfg, monkeypatch):
    down = remediation_text(
        Check("Zotero :23119", "red", "refused", code="zotero_down"), cfg, docker=False
    )
    assert down and "local mirror does not need Zotero" in down
    unresolved = remediation_text(
        Check("Zotero :23119", "red", "nodename", code="zotero_host_unresolved"),
        cfg,
        docker=False,
    )
    assert unresolved and "does not resolve" in unresolved
    assert "Start Zotero" not in unresolved
    assert "Allow other applications" in down or "enable the local API" in down

    api_off = remediation_text(
        Check("Zotero :23119", "red", "403", code="zotero_api_off"), cfg, docker=False
    )
    assert api_off and "Allow other applications" in api_off
    assert "Start Zotero" not in api_off

    bad = remediation_text(
        Check("Zotero :23119", "red", "400", code="zotero_bad_host"), cfg, docker=False
    )
    assert bad and "PAPERFUL_ZOTERO_HOST" in bad and "Host header" in bad

    monkeypatch.setenv("PAPERFUL_ZOTERO_HOST", "host.docker.internal")
    down_host = remediation_text(
        Check("Zotero :23119", "red", "refused", code="zotero_down"), cfg, docker=True
    )
    assert down_host and "not inside this container" in down_host
    assert "PAPERFUL_ZOTERO_HOST" in down_host


def test_remediation_scholar_host_vs_docker(cfg):
    ch = Check("Scholar session", "amber", "missing")
    host = remediation_text(ch, cfg, docker=False)
    dock = remediation_text(ch, cfg, docker=True)
    assert host and "uv run paperful session login scholar" in host
    assert "not inside this container" not in host
    assert dock and "not inside this container" in dock
    assert "PAPERFUL_DATA" in dock
    assert "uv run paperful session login scholar" in dock


def test_remediation_write_api_names_dedupe(cfg):
    text = remediation_text(Check("Write API", "amber", "no"), cfg)
    assert text and "dedupe --apply" in text
    assert "fix-metadata --apply" in text


def test_remediation_mendeley_and_endnote(cfg):
    men = remediation_text(Check("Mendeley API", "red", "missing"), cfg)
    assert men and "dev.mendeley.com" in men and "session login mendeley" in men
    en = remediation_text(Check("EndNote library", "red", "missing"), cfg)
    assert en and ".enl" in en and "sdb.eni" in en


def test_remediation_skips_green(cfg):
    assert remediation_text(Check("email", "green", "x@y.z"), cfg) is None


def test_remediation_camofox_protocol_pin(cfg):
    text = remediation_text(
        Check("Camofox", "amber", "tabs fail", code="camofox_protocol"),
        cfg,
    )
    assert text and "playwright-core@1.64.1" in text
    assert "legacyInterceptor" in text


def test_actionable_checks_order(cfg):
    checks = [
        Check("email", "amber", "empty"),
        Check("Scholar session", "amber", "missing"),
        Check("out_dir", "green", "/tmp/out"),
    ]
    names = [c.name for c, _ in actionable_checks(checks, cfg, docker=False)]
    assert names == ["email", "Scholar session"]


def test_remediation_rg_and_twenty(cfg):
    rg = remediation_text(
        Check("ResearchGate request", "amber", "handoff-only", code="rg_handoff"),
        cfg,
    )
    assert rg and "vault click" in rg.lower()
    tw = remediation_text(
        Check("Twenty", "amber", "no key", code="twenty_key"),
        cfg,
    )
    assert tw and "TWENTY_API_KEY" in tw and "twenty lookup" in tw


def test_wiki_check_auto_needs_llm(cfg):
    from paperful.doctor import _wiki_check

    cfg.wiki_auto_ingest = True
    cfg.llm_enabled = False
    check = _wiki_check(cfg)
    assert check is not None and check.status == "amber"
    assert "llm" in check.detail.lower()


def test_wiki_check_ambers_needs_ocr(cfg, tmp_path):
    from paperful.doctor import _wiki_check
    from paperful.wiki.health import SCHEMA
    from paperful.wiki.paths import collection_slug

    cfg.wiki_auto_ingest = False
    cfg.llm_enabled = True
    dest = cfg.state_dir / "wiki" / collection_slug("ocean") / "health" / "20260101T000000Z"
    dest.mkdir(parents=True)
    dest.joinpath("pack.json").write_text(
        '{"schema":"%s","findings":[{"kind":"needs_ocr","page":"sources/AAAA1111.md"}]}'
        % SCHEMA,
        encoding="utf-8",
    )
    check = _wiki_check(cfg)
    assert check is not None and check.status == "amber"
    assert check.code == "wiki_needs_ocr"


def test_remediation_rewrite(cfg):
    from paperful.doctor import _rewrite_check

    cfg.llm_enabled = False
    cfg.rewrite_areas = ("style",)
    assert _rewrite_check(cfg) is None
    cfg.rewrite_areas = ("style", "cites")
    check = _rewrite_check(cfg)
    assert check is not None and check.status == "amber"
    text = remediation_text(check, cfg)
    assert text and "llm" in text.lower()


def test_openxml_audit_check(cfg, monkeypatch):
    from paperful.doctor import _openxml_audit_check, remediation_text

    cfg.rewrite_openxml_audit = False
    assert _openxml_audit_check(cfg) is None
    cfg.rewrite_openxml_audit = True
    monkeypatch.setattr("paperful.rewrite_openxml.extra_available", lambda: False)
    check = _openxml_audit_check(cfg)
    assert check is not None and check.status == "amber"
    text = remediation_text(check, cfg)
    assert text and "--extra openxml" in text
    monkeypatch.setattr("paperful.rewrite_openxml.extra_available", lambda: True)
    ok = _openxml_audit_check(cfg)
    assert ok is not None and ok.status == "green"


def test_cite_nli_check(cfg, monkeypatch):
    from paperful.doctor import _cite_nli_check, remediation_text

    cfg.cite_support_nli = False
    assert _cite_nli_check(cfg) is None
    cfg.cite_support_nli = True
    monkeypatch.setattr("paperful.cite_support.extra_available", lambda: False)
    check = _cite_nli_check(cfg)
    assert check is not None and check.status == "amber"
    text = remediation_text(check, cfg)
    assert text and "cite-nli" in text
    monkeypatch.setattr("paperful.cite_support.extra_available", lambda: True)
    ok = _cite_nli_check(cfg)
    assert ok is not None and ok.status == "green"


def test_binoculars_check(cfg, monkeypatch):
    from paperful.doctor import _binoculars_check, remediation_text

    cfg.peer_review_ai_model = False
    assert _binoculars_check(cfg) is None
    cfg.peer_review_ai_model = True
    monkeypatch.setattr("paperful.peer_review_ai_model.extra_available", lambda: False)
    check = _binoculars_check(cfg)
    assert check is not None and check.status == "amber"
    text = remediation_text(check, cfg)
    assert text and "ahans30/Binoculars" in text
    monkeypatch.setattr("paperful.peer_review_ai_model.extra_available", lambda: True)
    ok = _binoculars_check(cfg)
    assert ok is not None and ok.status == "green"


def test_remediation_vale(cfg):
    text = remediation_text(
        Check("vale", "amber", "missing — optional for peer-review house style"),
        cfg,
    )
    assert text and "vale.sh" in text
    assert "vale sync" in text
    assert remediation_text(Check("vale", "green", "on PATH"), cfg) is None


def test_remediation_paperguard(cfg):
    text = remediation_text(
        Check(
            "paperguard",
            "amber",
            "missing — optional for peer-review --forensics",
        ),
        cfg,
    )
    assert text and "PaperGuard" in text
    assert "paperguard" in text.lower()
    assert remediation_text(Check("paperguard", "green", "on PATH"), cfg) is None


def test_remediation_playwright(cfg):
    missing = Check("Playwright", "amber", "missing — run: uv sync")
    text = remediation_text(missing, cfg, docker=False)
    assert text and "uv sync" in text
    browsers = Check("Playwright", "amber", "package ok — Chromium installs")
    text2 = remediation_text(browsers, cfg, docker=False)
    assert text2 and "session login" in text2


def test_core_check_green_optional_or_keyed(cfg):
    from paperful.doctor import run_checks

    cfg.core_api_key = ""
    by_name = {c.name: c for c in run_checks(cfg, zl=None)}
    assert by_name["CORE"].status == "green"
    assert "optional" in by_name["CORE"].detail.lower()

    cfg.core_api_key = "test-key"
    by_name = {c.name: c for c in run_checks(cfg, zl=None)}
    assert by_name["CORE"].status == "green"
    assert "set" in by_name["CORE"].detail.lower()
    assert remediation_text(by_name["CORE"], cfg) is None


def test_osf_signal_counts_recent_misses_only(tmp_path):
    import time

    from paperful.osf_signal import MIN_OSF_MISSES, osf_signal
    from paperful.store import Manifest, Record, STATUS_NOT_FOUND, STATUS_OK

    manifest = Manifest(tmp_path / "manifest.jsonl")
    for i in range(MIN_OSF_MISSES):
        manifest.write(
            Record(
                itemKey=f"O{i}",
                status=STATUS_NOT_FOUND,
                url=f"https://osf.io/preprints/x{i}",
            )
        )
    manifest.write(
        Record(itemKey="OLD", status=STATUS_NOT_FOUND, url="https://osf.io/old")
    )
    manifest.records["OLD"].ts = (
        time.time() - 200 * 86400
    )  # write() stamps now; age it after
    manifest.write(Record(itemKey="HAVE", status=STATUS_OK, url="https://osf.io/have"))
    manifest.write(
        Record(
            itemKey="ELSE", status=STATUS_NOT_FOUND, attempts=["unpaywall:not_found"]
        )
    )
    sig = osf_signal(manifest)
    assert (sig.misses, sig.osf) == (MIN_OSF_MISSES + 1, MIN_OSF_MISSES)
    assert sig.meaningful


def test_osf_check_quiet_without_a_manifest_and_green_below_the_bar(tmp_path):
    from paperful.config import Config
    from paperful.doctor import _osf_check
    from paperful.store import Manifest, Record, STATUS_NOT_FOUND

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    assert _osf_check(cfg) is None
    manifest = Manifest(cfg.manifest_path)
    manifest.write(Record(itemKey="A", status=STATUS_NOT_FOUND, url="https://osf.io/a"))
    check = _osf_check(cfg)
    assert check.status == "green" and "no OSF source needed" in check.detail


def test_run_checks_offline_builder_names(cfg, tmp_path, monkeypatch):
    from paperful.doctor import run_checks

    monkeypatch.setattr("paperful.doctor.in_docker", lambda: False)
    cfg.out_dir = tmp_path / "out"
    cfg.state_dir = tmp_path / "state"
    cfg.out_dir.mkdir()
    cfg.state_dir.mkdir()
    cfg.sources = ["unpaywall"]
    cfg.email = ""
    names = [c.name for c in run_checks(cfg, None)]
    assert names[0] == "Zotero :23119"
    assert "email" in names
    assert "out_dir" in names
    assert "state_dir" in names
    assert "Mirror" in names
    assert "Playwright" in names
    assert "EZProxy" in names
    assert "Scholar" in names
    assert "CORE" in names
    assert "SearXNG" in names
    assert "pdftotext" in names
    email = next(c for c in run_checks(cfg, None) if c.name == "email")
    assert email.status == "red" and email.code == "unpaywall_email"


def test_osf_check_amber_when_the_demand_bar_is_met(tmp_path):
    from paperful.config import Config
    from paperful.doctor import _osf_check
    from paperful.osf_signal import MIN_OSF_MISSES
    from paperful.store import Manifest, Record, STATUS_NOT_FOUND

    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.state_dir.mkdir(parents=True)
    manifest = Manifest(cfg.manifest_path)
    for i in range(MIN_OSF_MISSES):
        manifest.write(
            Record(
                itemKey=f"O{i}",
                status=STATUS_NOT_FOUND,
                url=f"https://psyarxiv.com/x{i}",
            )
        )
    check = _osf_check(cfg)
    assert check is not None
    assert check.status == "amber"
    assert "enough signal to build a thin OSF source" in check.detail
    assert f"{MIN_OSF_MISSES} of {MIN_OSF_MISSES}" in check.detail


def test_count_item_dirs_skips_walk_errors(tmp_path, monkeypatch):
    import os

    from paperful.snapshot import count_item_dirs

    out = tmp_path / "out"
    item = out / "Ada - 2020 - Title -- ABCD1234"
    item.mkdir(parents=True)
    (item / "paper.pdf").write_bytes(b"%PDF")
    real_walk = os.walk

    def walk_with_error(root, onerror=None, **kwargs):
        if onerror is not None:
            onerror(OSError(22, "Invalid argument", f"{root}/broken"))
        yield from real_walk(root, onerror=onerror, **kwargs)

    monkeypatch.setattr("paperful.snapshot.os.walk", walk_with_error)
    assert count_item_dirs(out) == 1
