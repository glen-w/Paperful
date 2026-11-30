"""Deterministic readiness, bibliography identity, Vale style, CHECK resolve."""

from __future__ import annotations

import json
from pathlib import Path

import httpx

from paperful.peer_review_check_resolve import suggested_from_checks
from paperful.peer_review_checks.biblio import _bibliography_and_cites
from paperful.peer_review_checks.floats import _acronyms
from paperful.peer_review_checks.readiness import scan_readiness
from paperful.peer_review_checks.style import _mentions_and_urls
from paperful.peer_review_extract import ExtractedDoc
from paperful.peer_review_vale import vale_ini_for_run
from paperful.peer_review_verify import _LIGHT_SYSTEM, _REFINE_SYSTEM, _VERIFY_SYSTEM
from tests.conftest import make_item


def _doc(text: str) -> ExtractedDoc:
    return ExtractedDoc(
        text=text,
        format="md",
        paragraphs=text.split("\n\n"),
        finding="ok",
        loc_kind="paragraph",
    )


def test_placeholder_and_real_competing_interest(cfg):
    placeholder = _doc(
        "Declaration of competing interest: [PLACEHOLDER: disclosure of CHM work].\n"
        "The Secretariat [CHECK: exact wording] is described here.\n"
        "[Figure to be drawn.]\n"
        "Author's checklist (delete before submission)\n"
    )
    codes = {f.code for f in scan_readiness(cfg, placeholder)}
    assert "submission_placeholder" in codes
    mentions = _mentions_and_urls(placeholder)
    assert any(
        f.code == "missing_mention" and (f.extra or {}).get("mention") == "conflict"
        for f in mentions
    )
    declared = _doc(
        "Declaration of competing interests: the author works on the BBNJ CHM.\n"
        "Limitations, data availability, funding, and ethics are stated. "
        "Code is at https://github.com/example/paper.\n"
    )
    mentions2 = _mentions_and_urls(declared)
    assert not any(
        f.code == "missing_mention" and (f.extra or {}).get("mention") == "conflict"
        for f in mentions2
    )


def test_replacement_glyph_and_doubled_token(cfg):
    text = (
        "Klimašauskait\ufffd et al. (2025) and Oxford University PressOxford "
        "published the volume.\n"
    )
    codes = {f.code: f for f in scan_readiness(cfg, _doc(text))}
    assert "replacement_glyph" in codes
    assert "doubled_token" in codes
    assert "PressOxford" in (codes["doubled_token"].quote or "")


def test_truncated_url_skips_docs_un_symbol(cfg):
    text = (
        "See https://docs.un.org/A/AC.296/2026/9 and the truncated file "
        "https://www.un.org/bbnjagreement/sites/default/files/2026-05/"
        "20260504BbnjPrepComReportFinal_Advanced in the list.\n"
    )
    codes = {f.code: f for f in scan_readiness(cfg, _doc(text))}
    assert "truncated_url" in codes
    assert "Final_Advanced" in (codes["truncated_url"].quote or "")
    assert "docs.un.org/A/AC.296" not in (codes["truncated_url"].quote or "")


def test_acronym_inside_brackets_is_skipped():
    text = (
        "China described the merger as an unauthorised backroom deal "
        "(Ministry, 2026) [CHECK: exact wording against the MFA transcript].\n"
        "BBNJ is used here without an expansion.\n"
    )
    codes = {f.code: f.quote for f in _acronyms(_doc(text))}
    quotes = " ".join(str(q) for q in codes.values())
    assert "CHECK" not in quotes
    assert any("BBNJ" in (q or "") for q in codes.values()) or "acronym_undefined" in {
        f.code for f in _acronyms(_doc(text))
    }


def test_cite_author_form_and_incomplete_doi(cfg, tmp_path):
    text = (
        "The COP follows CBD (1995) and the Preparatory Commission (2025) draft.\n\n"
        "References\n"
        "Convention on Biological Diversity, 1995. Report of the first meeting. "
        "https://doi.org/10.1000/cbd.1995\n"
        "Preparatory Commission for the BBNJ Agreement, 2025. Note. "
        "https://doi.org/10.1000/prep.2025\n"
        "Abbott, K., Snidal, D., 2010. International regulation. "
        "Global Environmental Politics. https://doi.org/10.1000/abbott.2010\n"
        "Bauer, M., 2006. The EU. Journal of European Public Policy 13(4), 500-518. "
        "https://doi.org/10.1000/bauer.2006\n"
    )
    findings = _bibliography_and_cites(
        cfg,
        _doc(text),
        None,
        [],
        offline=True,
        client=None,
    )
    codes = {f.code for f in findings}
    assert "cite_author_form" in codes
    assert "bibliography_incomplete" in codes
    incomplete = next(f for f in findings if f.code == "bibliography_incomplete")
    assert "Abbott" in incomplete.detail or "abbott" in incomplete.detail.lower()


def test_bibliography_year_dual_from_crossref(cfg):
    def handler(req: httpx.Request):
        return httpx.Response(
            200,
            json={
                "message": {
                    "published-online": {"date-parts": [[2019]]},
                    "published-print": {"date-parts": [[2020]]},
                    "author": [{"family": "Badache"}],
                }
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    text = (
        "See the administration study (Badache, 2019).\n\n"
        "References\n"
        "Badache, F., 2019. Public Administration. https://doi.org/10.1111/padm.12629\n"
    )
    try:
        findings = _bibliography_and_cites(
            cfg,
            _doc(text),
            None,
            [],
            offline=False,
            client=client,
        )
    finally:
        client.close()
    assert any(f.code == "bibliography_year_dual" for f in findings)


def test_vale_ini_for_run_replaces_global_with_marine_policy(cfg, tmp_path: Path):
    global_ini = tmp_path / ".vale.ini"
    global_ini.write_text(
        "StylesPath = styles\n[*]\nBasedOnStyles = HSA_briefs\n",
        encoding="utf-8",
    )
    cfg.config_path = tmp_path / "config.toml"
    cfg.peer_review_vale_config = global_ini
    dest = tmp_path / "paper"
    ini = vale_ini_for_run(cfg, style_slug="marine-policy", dest=dest)
    assert ini is not None
    body = ini.read_text(encoding="utf-8")
    assert "MarinePolicy" in body
    assert "HSA_briefs" not in body
    other = vale_ini_for_run(cfg, style_slug="briefing", dest=dest)
    assert other == global_ini


def test_verify_prompts_ask_for_count_and_forbid_placeholders():
    blob = _VERIFY_SYSTEM + _LIGHT_SYSTEM + _REFINE_SYSTEM
    assert "channels, propositions, or scenarios" in blob
    assert "bracketed placeholder" in blob
    assert "precedent" in blob


def test_check_without_held_text_skips_llm(cfg, tmp_path: Path):
    item = make_item(key="ABCD1234", first_author="Lam", year=2026)
    text = (
        "Belgium's offer covers office costs [CHECK: Belgian figures against "
        "the offer text] (Lam, 2026).\n"
    )
    called = {"n": 0}

    class Boom:
        provider = "stub"

        def chat(self, *_a, **_k):
            called["n"] += 1
            raise AssertionError("LLM must not run when held text is missing")

    extra, meta = suggested_from_checks(
        cfg,
        _doc(text),
        client=Boom(),
        scope_items=[item],
    )
    assert called["n"] == 0
    assert extra == []
    assert meta.get("candidates") == 0
    ready = scan_readiness(cfg, _doc(text), scope_items=[item])
    assert any(f.code == "check_no_held_text" for f in ready)


def test_check_numeric_mismatch_without_llm(cfg):
    item = make_item(key="UNFCC001", first_author="Secretariat", year=2025)
    (cfg.rag_dir / "text").mkdir(parents=True, exist_ok=True)
    (cfg.rag_dir / "text" / "UNFCC001.json").write_text(
        json.dumps({"pages": ["Core budget unpaid was EUR 2 million in 2024."]}),
        encoding="utf-8",
    )
    text = (
        "The UNFCCC core budget left EUR 10.5 million unpaid "
        "[CHECK: UNFCCC arrears figures] [@UNFCC001, p. 1].\n"
    )
    extra, meta = suggested_from_checks(
        cfg,
        _doc(text),
        client=None,
        scope_items=[item],
    )
    assert meta.get("candidates") == 1
    assert any(f.code == "check_mismatch" for f in extra)
    assert all(f.extra.get("trace") == "numeric_mismatch" for f in extra)
