"""Grey-lit playbook pack load, merge, and custom user rules."""

from __future__ import annotations

from pathlib import Path

from paperful.config import load_config
import pytest

from paperful.playbooks import (
    GreyPlaybook,
    _symbol_from_undocs_url,
    apply_rewrite,
    apply_synthesize,
    host_matches,
    is_author_site_skip_host,
    load_builtin_pack,
    load_pack_dir,
    looks_like_pdf_url,
    merge_playbooks,
    playbook_from_dict,
    rewrite_playbook_name,
    scrape_playbooks_for_host,
    url_is_direct_skip,
)
from paperful.sources.landing import (
    extract_pdf_urls,
    grey_playbook_name,
    grey_target,
    rewrite_known_pdf_url,
)
from tests.conftest import make_item

_EXAMPLES = (
    Path(__file__).resolve().parents[1]
    / "paperful"
    / "data"
    / "grey_playbooks_examples"
)

_NAMED_PACKS = (
    "undocs-unga-vme",
    "bbnj-doalos-prepcom",
    "isa-deepdata",
)


@pytest.mark.parametrize(
    "url,want",
    [
        ("https://ex.org/a.pdf", True),
        ("https://ex.org/pdf/123", True),
        ("https://ex.org/article/123", False),
    ],
)
def test_looks_like_pdf_url_cases(url, want):
    assert looks_like_pdf_url(url) is want


def test_host_matches_empty_and_substring():
    assert host_matches("", ("fao.org",)) is False
    assert host_matches("www.fao.org", ("", "fao.org")) is True
    assert host_matches("docs.example.org", ("example.org",)) is True
    assert host_matches("other.org", ("example.org",)) is False


def test_playbook_from_dict_hosts_string_and_invalid_kind():
    pb = playbook_from_dict(
        {"name": "solo", "kind": "rewrite", "hosts": "undocs.org", "url_re": "x"}
    )
    assert pb is not None and pb.hosts == ("undocs.org",)
    assert playbook_from_dict({"name": "x", "kind": "nope"}) is None
    assert playbook_from_dict({"name": "", "kind": "rewrite"}) is None


def test_daccess_ods_symbol_from_query():
    assert (
        _symbol_from_undocs_url(
            "https://daccess-ods.un.org/access.nsf/Get?Open&DS=A/RES/61/105&Lang=E",
            None,
        )
        == "A/RES/61/105"
    )
    assert _symbol_from_undocs_url("https://undocs.org/pdf", None) is None
    assert (
        _symbol_from_undocs_url("https://undocs.org/pdf?symbol=A/75/157", None)
        == "A/75/157"
    )


def test_merge_playbooks_extra_before_user_same_name():
    extra = [
        GreyPlaybook(name="fao", kind="rewrite", hosts=("fao.org",), url_re="e"),
    ]
    user = [
        GreyPlaybook(name="fao", kind="rewrite", hosts=("fao.org",), url_re="u"),
        GreyPlaybook(name="custom", kind="rewrite", hosts=("x.org",), url_re="c"),
    ]
    merged = merge_playbooks(False, user, extra=extra)
    by_name = {p.name: p for p in merged}
    assert by_name["fao"].url_re == "u"
    assert "custom" in by_name
    assert [p.name for p in merged] == ["fao", "custom"]


def test_builtin_ocean_pack_loads():
    load_builtin_pack.cache_clear()
    pack = load_builtin_pack()
    names = {p.name for p in pack}
    for name in _NAMED_PACKS:
        assert name in names
    assert "undocs-unga-vme-symbol" in names
    assert "fao" in names
    assert "rfmo-docs" in names
    assert "iucn-dosi" in names
    assert "thinktank-ocean" in names
    # Energy and intl-orgs live in grey_playbooks_examples/, not the builtin.
    for moved in ("oecd_scrape", "who_scrape", "iea_scrape", "irena_scrape"):
        assert moved not in names


def test_undocs_unga_vme_rewrite_and_synthesize():
    """Pack 1: undocs URL rewrite + Extra A/RES|A/N/N synthesize."""
    assert (
        rewrite_known_pdf_url("https://undocs.org/A/RES/61/105")
        == "https://undocs.org/pdf?symbol=A/RES/61/105"
    )
    assert (
        rewrite_known_pdf_url("https://undocs.org/en/A/75/157")
        == "https://undocs.org/pdf?symbol=A/75/157"
    )
    item = make_item(url=None, extra="UNGA A/RES/61/105", doi=None, title="VME")
    assert grey_target(item) == "https://undocs.org/pdf?symbol=A/RES/61/105"
    assert rewrite_playbook_name("https://undocs.org/A/RES/61/105") == "undocs-unga-vme"
    assert grey_playbook_name(item) == "undocs-unga-vme-symbol"
    assert (
        apply_synthesize("See also A/75/157 (SG report)")
        == "https://undocs.org/pdf?symbol=A/75/157"
    )


def test_bbnj_doalos_prepcom_scrape_and_symbol():
    """Pack 2: BBNJ/DOALOS landing scrape + Extra A/AC.296 → undocs."""
    html = """
    <html><body>
      <a href="/bbnjagreement/sites/default/files/2024-04/chm-study.pdf">Download</a>
      <a href="https://obis.org/api/v1/foo">OBIS API</a>
    </body></html>
    """
    urls = extract_pdf_urls(
        html, "https://www.un.org/bbnjagreement/en/content/clearing-house"
    )
    assert any("chm-study.pdf" in u for u in urls)
    assert not any("obis.org" in u for u in urls)

    hsa = """
    <html><body>
      <a href="/wp-content/uploads/2024/04/prepcom-report.pdf">PDF</a>
    </body></html>
    """
    urls2 = extract_pdf_urls(hsa, "https://www.highseasalliance.org/resources/prepcom/")
    assert any(u.endswith("prepcom-report.pdf") for u in urls2)

    # Direct PDF under bbnjagreement is already a grey target (no rewrite needed)
    pdf = "https://www.un.org/bbnjagreement/sites/default/files/2024-04/report.pdf"
    assert grey_target(make_item(url=pdf, doi=None)) == pdf

    item = make_item(
        url=None,
        extra="Symbol A/AC.296/2024/3",
        doi=None,
        title="PrepCom consolidated draft",
    )
    assert grey_target(item) == "https://undocs.org/pdf?symbol=A/AC.296/2024/3"


def test_isa_deepdata_scrape_and_isba_symbol():
    """Pack 3: isa.org.jm landing scrape + Extra ISBA symbol → undocs."""
    html = """
    <html><body>
      <a href="/documents/2024/council-decision.pdf">Council decision</a>
      <a href="https://odis.org/api/datasets">ODIS datasets</a>
    </body></html>
    """
    urls = extract_pdf_urls(html, "https://www.isa.org.jm/news/deep-data-update")
    assert any(u.endswith("council-decision.pdf") for u in urls)
    assert not any("odis.org" in u for u in urls)

    item = make_item(
        url=None,
        extra="ISBA/27/C/15",
        doi=None,
        title="Council decision",
        item_type="report",
    )
    assert grey_target(item) == "https://undocs.org/pdf?symbol=ISBA/27/C/15"


def test_merge_user_overrides_and_appends():
    user = [
        GreyPlaybook(
            name="fao",
            kind="rewrite",
            hosts=("fao.org",),
            url_re=r"(?i)fao\.org/3/(?P<code>[a-z0-9]+)/",
            pdf_template="https://cdn.example/fao/{code}.pdf",
        ),
        GreyPlaybook(
            name="my_org",
            kind="rewrite",
            hosts=("example.org",),
            url_re=r"(?i)example\.org/d/(?P<id>\d+)",
            pdf_template="https://example.org/d/{id}.pdf",
        ),
    ]
    merged = merge_playbooks(True, user)
    by_name = {p.name: p for p in merged}
    assert "https://cdn.example/fao/{code}.pdf" == by_name["fao"].pdf_template
    assert "my_org" in by_name
    assert (
        apply_rewrite("https://example.org/d/42", merged)
        == "https://example.org/d/42.pdf"
    )


def test_custom_playbook_via_config_toml(tmp_path):
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text(
        """
email = "t@example.org"
out_dir = "out"
state_dir = "state"
grey_playbooks_builtin = false

[[grey_playbooks]]
name = "acme"
kind = "rewrite"
hosts = ["acme.test"]
url_re = '(?i)acme\\.test/pub/(?P<code>[a-z0-9]+)'
pdf_template = "https://acme.test/pub/{code}.pdf"

[[grey_playbooks]]
name = "acme_id"
kind = "synthesize"
match_re = '\\b(ACME-\\d+)\\b'
pdf_template = "https://acme.test/pdf/{0}"
""",
        encoding="utf-8",
    )
    cfg = load_config(cfg_path)
    assert len(cfg.grey_playbooks) == 2
    assert "undocs-unga-vme" not in {p.name for p in cfg.grey_playbooks}
    assert (
        rewrite_known_pdf_url("https://acme.test/pub/ab12", cfg.grey_playbooks)
        == "https://acme.test/pub/ab12.pdf"
    )
    item = make_item(url=None, extra="See ACME-99", doi=None)
    assert grey_target(item, cfg.grey_playbooks) == "https://acme.test/pdf/ACME-99"
    # Builtin FAO off when pack disabled
    assert (
        rewrite_known_pdf_url(
            "https://www.fao.org/3/ca1234en/ca1234en.htm", cfg.grey_playbooks
        )
        is None
    )


def _books_with_examples() -> list:
    load_builtin_pack.cache_clear()
    return merge_playbooks(True, extra=load_pack_dir(_EXAMPLES))


def test_example_packs_are_separate_from_builtin():
    """Energy and intl-orgs load only from the examples directory."""
    books = load_pack_dir(_EXAMPLES)
    names = {p.name for p in books}
    assert names == {
        "iea_scrape",
        "irena_scrape",
        "oecd_scrape",
        "who_scrape",
        "unep_scrape",
        "undp_scrape",
    }
    builtin = {p.name for p in load_builtin_pack()}
    assert names.isdisjoint(builtin)


def test_example_pack_host_ownership():
    """Contested hosts stay on one playbook after the examples are merged."""
    books = _books_with_examples()

    def names(host: str) -> list[str]:
        return [p.name for p in scrape_playbooks_for_host(host, books)]

    assert names("www.un.org") == ["bbnj-doalos-prepcom"]
    assert names("www.highseasalliance.org") == ["bbnj-doalos-prepcom"]
    assert names("enb.iisd.org") == ["bbnj-doalos-prepcom"]
    assert names("www.fao.org") == []
    assert names("www.iea.org") == ["iea_scrape"]
    assert names("www.irena.org") == ["irena_scrape"]
    assert names("www.unep.org") == ["unep_scrape"]
    assert names("wedocs.unep.org") == ["unep_scrape"]
    assert names("www.undp.org") == ["undp_scrape"]
    assert names("www.who.int") == ["who_scrape"]
    assert names("www.oecd.org") == ["oecd_scrape"]
    assert names("www.oecd-ilibrary.org") == ["oecd_scrape"]
    assert names("www.sprfmo.int") == ["rfmo-docs"]
    assert names("www.neafc.org") == ["rfmo-docs"]
    assert names("www.ccamlr.org") == ["rfmo-docs"]
    assert names("portals.iucn.org") == ["iucn-dosi"]
    assert names("www.dosi-project.org") == ["iucn-dosi"]
    assert names("www.iddri.org") == ["thinktank-ocean"]
    assert names("www.pewtrusts.org") == ["thinktank-ocean"]
    assert names("www.pew.org") == ["thinktank-ocean"]

    builtin = load_builtin_pack()
    assert scrape_playbooks_for_host("www.iea.org", builtin) == []
    assert scrape_playbooks_for_host("www.who.int", builtin) == []
    assert scrape_playbooks_for_host("www.unep.org", builtin) == []


def test_new_ocean_scrape_playbooks():
    """One landing fixture per playbook added to the ocean builtin."""
    books = load_builtin_pack()
    cases = (
        (
            "https://www.sprfmo.int/meetings/comm/12",
            "/meetings/2024/comm12-report",
            "https://www.sprfmo.int/meetings/2024/comm12-report",
        ),
        (
            "https://www.iucn.org/resources",
            "/resources/marine-brief",
            "https://www.iucn.org/resources/marine-brief",
        ),
        (
            "https://www.iddri.org/en/publications",
            "/en/publications/ocean-brief",
            "https://www.iddri.org/en/publications/ocean-brief",
        ),
    )
    for base, href, expected in cases:
        html = f'<html><body><a href="{href}">Annex</a><a href="/about/team">About</a></body></html>'
        urls = extract_pdf_urls(html, base, books)
        assert expected in urls
        assert not any(u.endswith("/about/team") for u in urls)

    # High Seas Alliance stays on bbnj; the think-tank path is not a bbnj hint.
    hsa = extract_pdf_urls(
        '<html><body><a href="/en/publications/ocean-brief">Annex</a></body></html>',
        "https://www.highseasalliance.org/resources/",
        books,
    )
    assert hsa == []
    # FAO stays on the rewrite playbook; RFMO meeting paths do not apply.
    fao = extract_pdf_urls(
        '<html><body><a href="/meetings/2024/comm12-report">Annex</a></body></html>',
        "https://www.fao.org/fishery/",
        books,
    )
    assert fao == []


def test_energy_and_intl_scrape_playbooks():
    """One landing fixture per playbook in the optional example packs."""
    books = _books_with_examples()
    cases = (
        (
            "https://www.iea.org/reports/renewables",
            "/files/renewables-2024",
            "https://www.iea.org/files/renewables-2024",
        ),
        (
            "https://www.who.int/publications/i/item/9789240099999",
            "/iris/handle/10665/345678",
            "https://www.who.int/iris/handle/10665/345678",
        ),
        (
            "https://www.unep.org/resources",
            "/publications/frontiers-2024",
            "https://www.unep.org/publications/frontiers-2024",
        ),
        (
            "https://www.undp.org/publications",
            "/publications/hdr2024",
            "https://www.undp.org/publications/hdr2024",
        ),
        (
            "https://www.oecd.org/en/publications/outlook.html",
            "/download/outlook-2024",
            "https://www.oecd.org/download/outlook-2024",
        ),
    )
    for base, href, expected in cases:
        html = f'<html><body><a href="{href}">Annex</a><a href="/about/team">About</a></body></html>'
        urls = extract_pdf_urls(html, base, books)
        assert expected in urls
        assert not any(u.endswith("/about/team") for u in urls)

    # IRENA is PDF-only: a publications path is not a scrape hit.
    irena = extract_pdf_urls(
        '<html><body><a href="/publications/2024/Jan/report">Annex</a>'
        '<a href="/media/Files/IRENA/report.pdf">PDF</a></body></html>',
        "https://www.irena.org/Publications/2024/Jan/Report",
        books,
    )
    assert any(u.endswith("report.pdf") for u in irena)
    assert not any("/publications/2024/Jan/report" in u for u in irena)

    # These hosts do nothing until the example packs are loaded.
    builtin = load_builtin_pack()
    bare = extract_pdf_urls(
        '<html><body><a href="/files/renewables-2024">Annex</a></body></html>',
        "https://www.iea.org/reports/renewables",
        builtin,
    )
    assert bare == []


def test_documents_fao_rewrite():
    assert (
        rewrite_known_pdf_url("https://documents.fao.org/3/ca9999en/index.html")
        == "https://www.fao.org/3/ca9999en/ca9999en.pdf"
    )


def test_core_oa_rewrites_without_builtin_pack():
    empty: list = []
    assert (
        rewrite_known_pdf_url(
            "https://www.ncbi.nlm.nih.gov/pmc/articles/PMC1817752/", empty
        )
        == "https://www.ncbi.nlm.nih.gov/pmc/articles/PMC1817752/pdf/"
    )
    assert (
        rewrite_known_pdf_url("https://www.fao.org/3/ca1234en/ca1234en.htm", empty)
        is None
    )


def test_pack_dir_missing_is_empty(tmp_path):
    from paperful.playbooks import load_pack_dir

    missing = tmp_path / "no-such-packs"
    assert load_pack_dir(missing) == []


def test_pack_dir_skips_non_toml_and_nested_files(tmp_path):
    packs = tmp_path / "packs"
    nested = packs / "nested"
    nested.mkdir(parents=True)
    (packs / "keep.toml").write_text(
        """
[[grey_playbooks]]
name = "keep"
kind = "rewrite"
hosts = ["keep.test"]
url_re = '(?i)keep\\.test/(?P<id>\\d+)'
pdf_template = "https://keep.test/{id}.pdf"
""",
        encoding="utf-8",
    )
    (packs / "notes.md").write_text("not a pack\n", encoding="utf-8")
    (packs / "learned.json").write_text("[]\n", encoding="utf-8")
    (nested / "hidden.toml").write_text(
        """
[[grey_playbooks]]
name = "nested"
kind = "rewrite"
hosts = ["nested.test"]
url_re = '(?i)nested\\.test/(?P<id>\\d+)'
pdf_template = "https://nested.test/{id}.pdf"
""",
        encoding="utf-8",
    )
    books = load_pack_dir(packs)
    assert [p.name for p in books] == ["keep"]
    assert (
        apply_rewrite("https://keep.test/9", books) == "https://keep.test/9.pdf"
    )
    assert apply_rewrite("https://nested.test/9", books) is None


def test_pack_dir_loads_and_merges(tmp_path):
    packs = tmp_path / "packs"
    packs.mkdir()
    (packs / "acme.toml").write_text(
        """
[[grey_playbooks]]
name = "acme_pack"
kind = "rewrite"
hosts = ["acme.test"]
url_re = '(?i)acme\\.test/p/(?P<code>[a-z0-9]+)'
pdf_template = "https://acme.test/p/{code}.pdf"

[[grey_playbooks]]
name = "fao"
kind = "rewrite"
hosts = ["fao.org"]
url_re = '(?i)fao\\.org/3/(?P<code>[a-z0-9]+)/'
pdf_template = "https://cdn.example/fao/{code}.pdf"
""",
        encoding="utf-8",
    )
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text(
        """
email = "t@example.org"
out_dir = "out"
state_dir = "state"
grey_playbooks_dir = "packs"

[[grey_playbooks]]
name = "inline_only"
kind = "synthesize"
match_re = '\\b(INLINE-\\d+)\\b'
pdf_template = "https://inline.test/{0}"
""",
        encoding="utf-8",
    )
    cfg = load_config(cfg_path)
    assert cfg.grey_playbooks_dir == packs.resolve()
    by_name = {p.name: p for p in cfg.grey_playbooks}
    assert "acme_pack" in by_name
    assert "inline_only" in by_name
    assert "undocs-unga-vme" in by_name  # builtin still on
    # Dir pack overrides builtin fao; inline does not touch fao.
    assert by_name["fao"].pdf_template == "https://cdn.example/fao/{code}.pdf"
    assert (
        apply_rewrite("https://acme.test/p/ab12", cfg.grey_playbooks)
        == "https://acme.test/p/ab12.pdf"
    )


def test_pack_dir_before_inline_override(tmp_path):
    packs = tmp_path / "packs"
    packs.mkdir()
    (packs / "one.toml").write_text(
        """
[[grey_playbooks]]
name = "shared"
kind = "rewrite"
hosts = ["shared.test"]
url_re = '(?i)shared\\.test/(?P<id>\\d+)'
pdf_template = "https://packs.test/{id}.pdf"
""",
        encoding="utf-8",
    )
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text(
        """
email = "t@example.org"
out_dir = "out"
state_dir = "state"
grey_playbooks_builtin = false
grey_playbooks_dir = "packs"

[[grey_playbooks]]
name = "shared"
kind = "rewrite"
hosts = ["shared.test"]
url_re = '(?i)shared\\.test/(?P<id>\\d+)'
pdf_template = "https://inline.test/{id}.pdf"
""",
        encoding="utf-8",
    )
    cfg = load_config(cfg_path)
    assert (
        apply_rewrite("https://shared.test/9", cfg.grey_playbooks)
        == "https://inline.test/9.pdf"
    )


def test_pack_dir_later_filename_overrides_same_name(tmp_path):
    packs = tmp_path / "packs"
    packs.mkdir()
    (packs / "a.toml").write_text(
        """
[[grey_playbooks]]
name = "shared"
kind = "rewrite"
hosts = ["shared.test"]
url_re = '(?i)shared\\.test/(?P<id>\\d+)'
pdf_template = "https://early.test/{id}.pdf"
""",
        encoding="utf-8",
    )
    (packs / "b.toml").write_text(
        """
[[grey_playbooks]]
name = "shared"
kind = "rewrite"
hosts = ["shared.test"]
url_re = '(?i)shared\\.test/(?P<id>\\d+)'
pdf_template = "https://late.test/{id}.pdf"
""",
        encoding="utf-8",
    )
    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text(
        """
email = "t@example.org"
out_dir = "out"
state_dir = "state"
grey_playbooks_builtin = false
grey_playbooks_dir = "packs"
""",
        encoding="utf-8",
    )
    cfg = load_config(cfg_path)
    assert (
        apply_rewrite("https://shared.test/9", cfg.grey_playbooks)
        == "https://late.test/9.pdf"
    )


def test_invalid_playbook_rows_warn(tmp_path):
    import warnings

    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text(
        """
email = "t@example.org"
out_dir = "out"
state_dir = "state"
grey_playbooks_builtin = false

[[grey_playbooks]]
name = "bad"
kind = "nope"
""",
        encoding="utf-8",
    )
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        cfg = load_config(cfg_path)
    assert cfg.grey_playbooks == []
    assert any("ignored" in str(w.message) for w in caught)


def test_shared_skip_hosts_cover_direct_and_author_site():
    assert url_is_direct_skip("https://doi.org/10.1/x")
    assert url_is_direct_skip("https://scholar.google.com/scholar?q=x")
    assert not url_is_direct_skip("https://iucn.org/resources/paper.pdf")
    assert is_author_site_skip_host("orcid.org")
    assert is_author_site_skip_host("www.linkedin.com")
    assert is_author_site_skip_host("scholar.google.com")
    assert not is_author_site_skip_host("x.computer")
    assert not is_author_site_skip_host("iucn.org")
