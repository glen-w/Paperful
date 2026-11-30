"""EZProxy + Google Scholar source unit tests (offline)."""

from __future__ import annotations

import httpx

from paperful.cookies import apply_netscape_cookies, load_netscape_cookies
from paperful.sources import ezproxy, scholar
from paperful.sources.base import Outcome
from tests.conftest import make_item


def test_proxify_and_login_detection():
    base = "https://lib.idm.oclc.org/login?url="
    assert ezproxy.proxify("https://doi.org/10.1/x", base).startswith(base)
    # Already-proxied / blank base / slash forms stay idempotent.
    proxied = "https://www-nature-com.lib.idm.oclc.org/articles/x"
    assert ezproxy.proxify(proxied, base) == proxied
    assert ezproxy.proxify("https://doi.org/10.1/x", "") == "https://doi.org/10.1/x"
    assert (
        ezproxy.proxify("https://doi.org/10.1/x", "https://lib.idm.oclc.org/")
        == "https://lib.idm.oclc.org/https://doi.org/10.1/x"
    )
    assert ezproxy.looks_like_login(
        httpx.Response(
            200,
            text="<html>Central Authentication Service</html>",
            request=httpx.Request("GET", "https://sso.example.edu/cas/login"),
        )
    )
    assert not ezproxy.looks_like_login(
        httpx.Response(
            200,
            text="<html><meta name='citation_pdf_url' content='https://x/a.pdf'></html>",
            request=httpx.Request(
                "GET",
                "https://www-sciencedirect-com.lib.idm.oclc.org/science/article/pii/S1",
            ),
        )
    )


def test_ensure_proxied_rewrites_publisher_host_onto_landing_proxy():
    landing = "https://www-sciencedirect-com.lib.idm.oclc.org/science/article/pii/S1"
    bare = "https://www.sciencedirect.com/science/article/pii/S1/pdfft"
    out = ezproxy._ensure_proxied(bare, "https://lib.idm.oclc.org/login?url=", landing)
    assert out.startswith("https://www-sciencedirect-com.lib.idm.oclc.org/")
    assert "pdfft" in out
    already = "https://www-sciencedirect-com.lib.idm.oclc.org/pdfft"
    assert (
        ezproxy._ensure_proxied(already, "https://lib.idm.oclc.org/login?url=", landing)
        == already
    )


def test_ezproxy_finds_direct_pdf_bytes(ctx_factory, cfg, tmp_path):
    cfg.ezproxy_base = "https://lib.idm.oclc.org/login?url="
    cookie_file = tmp_path / "ezproxy-cookies.txt"
    cookie_file.write_text(".lib.idm.oclc.org\tTRUE\t/\tTRUE\t0\tsession\tabc\n")
    cfg.ezproxy_cookies = cookie_file

    def handler(req):
        return httpx.Response(
            200,
            content=b"%PDF-1.4 direct",
            headers={"content-type": "application/pdf"},
            request=httpx.Request(
                "GET",
                "https://www-nature-com.lib.idm.oclc.org/articles/x.pdf",
            ),
        )

    ctx = ctx_factory(handler)
    for c in load_netscape_cookies(cookie_file).jar:
        ctx.client.cookies.set(c.name, c.value, domain=c.domain, path=c.path)
    cand = ezproxy.find(make_item(), ctx)
    assert cand.outcome is Outcome.FOUND
    assert cand.note == "direct pdf via proxy"


def test_extract_pdf_urls_sciencedirect():
    html = """
    <html><head><meta name="citation_pdf_url" content="/science/article/pii/S0964569126000761/pdfft"></head>
    <body><a href="/science/article/pii/S0964569126000761/pdfft?download=true">Download PDF</a></body></html>
    """
    base = "https://www-sciencedirect-com.lib.idm.oclc.org/science/article/pii/S0964569126000761"
    urls = ezproxy.extract_pdf_urls(html, base)
    assert any("pdfft" in u for u in urls)
    assert any("S0964569126000761" in u for u in urls)


def test_ezproxy_skips_non_publisher_url(ctx_factory, cfg, tmp_path):
    cfg.ezproxy_base = "https://lib.idm.oclc.org/login?url="
    cookie_file = tmp_path / "ezproxy-cookies.txt"
    cookie_file.write_text(".lib.idm.oclc.org\tTRUE\t/\tTRUE\t0\tsession\tabc\n")
    cfg.ezproxy_cookies = cookie_file
    ctx = ctx_factory(lambda r: httpx.Response(200, text="should not be fetched"))
    for c in load_netscape_cookies(cookie_file).jar:
        ctx.client.cookies.set(c.name, c.value, domain=c.domain, path=c.path)
    cand = ezproxy.find(
        make_item(doi=None, url="https://www.youtube.com/watch?v=Zv4vNEFf_qE"), ctx
    )
    assert cand.outcome is Outcome.SKIPPED
    assert "publisher" in cand.note


def test_ezproxy_skips_without_cookies_in_jar(ctx_factory, cfg):
    cfg.ezproxy_base = "https://lib.idm.oclc.org/login?url="
    cand = ezproxy.find(make_item(), ctx_factory(lambda r: httpx.Response(200)))
    assert cand.outcome is Outcome.SKIPPED
    assert "session" in cand.note


def test_ezproxy_skips_without_config(ctx_factory, cfg):
    cfg.ezproxy_base = ""
    assert (
        ezproxy.find(make_item(), ctx_factory(lambda r: httpx.Response(200))).outcome
        is Outcome.SKIPPED
    )


def test_ezproxy_finds_pdf_via_browser_html(ctx_factory, cfg, tmp_path):
    cfg.ezproxy_base = "https://lib.idm.oclc.org/login?url="
    html = (
        '<html><head><meta name="citation_pdf_url" '
        'content="https://www-sciencedirect-com.lib.idm.oclc.org/science/article/pii/S1/pdfft">'
        "</head></html>"
    )

    class StubBrowser:
        def available(self) -> bool:
            return True

        def fetch_html(self, url, timeout_ms=45_000):
            return (
                html,
                "https://www-sciencedirect-com.lib.idm.oclc.org/science/article/pii/S1",
            )

    ctx = ctx_factory(lambda r: httpx.Response(500, text="should not be used"))
    ctx.browser = StubBrowser()
    cand = ezproxy.find(make_item(), ctx)
    assert cand.outcome is Outcome.FOUND
    assert "pdfft" in cand.url


def test_ezproxy_finds_pdf_via_proxy(ctx_factory, cfg, tmp_path):
    cfg.ezproxy_base = "https://lib.idm.oclc.org/login?url="
    cookie_file = tmp_path / "ezproxy-cookies.txt"
    cookie_file.write_text(
        "# Netscape HTTP Cookie File\n"
        ".lib.idm.oclc.org\tTRUE\t/\tTRUE\t0\tsession\tabc\n"
    )
    cfg.ezproxy_cookies = cookie_file
    html = '<html><head><meta name="citation_pdf_url" content="https://www-sciencedirect-com.lib.idm.oclc.org/science/article/pii/S1/pdfft"></head></html>'

    def handler(req):
        return httpx.Response(200, text=html, headers={"content-type": "text/html"})

    ctx = ctx_factory(handler)
    # inject cookies into client like make_client does
    for c in load_netscape_cookies(cookie_file).jar:
        ctx.client.cookies.set(c.name, c.value, domain=c.domain, path=c.path)
    cand = ezproxy.find(make_item(), ctx)
    assert cand.outcome is Outcome.FOUND
    assert "pdfft" in cand.url


def test_ezproxy_session_ok_httpx(ctx_factory, cfg, tmp_path):
    cfg.ezproxy_base = "https://lib.idm.oclc.org/login?url="
    cookie_file = tmp_path / "ezproxy-cookies.txt"
    cookie_file.write_text(".lib.idm.oclc.org\tTRUE\t/\tTRUE\t0\tsession\tabc\n")
    cfg.ezproxy_cookies = cookie_file

    def handler(req):
        return httpx.Response(
            200,
            text="<html>publisher</html>",
            request=httpx.Request(
                "GET",
                "https://www-nature-com.lib.idm.oclc.org/articles/nature",
            ),
        )

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
    apply_netscape_cookies(client, cookie_file)
    ctx = ctx_factory(handler)
    ctx.client = client
    ctx.config = cfg
    ok, detail = ezproxy.session_ok(ctx)
    assert ok and "ok" in detail


def test_ezproxy_session_ok_httpx_cas_bounce(ctx_factory, cfg, tmp_path):
    cfg.ezproxy_base = "https://lib.idm.oclc.org/login?url="
    cookie_file = tmp_path / "ezproxy-cookies.txt"
    cookie_file.write_text(".lib.idm.oclc.org\tTRUE\t/\tTRUE\t0\tsession\tabc\n")
    cfg.ezproxy_cookies = cookie_file

    def handler(req):
        return httpx.Response(
            200,
            text="<html>Central Authentication Service</html>",
            request=httpx.Request("GET", "https://sso.example.edu/cas/login"),
        )

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
    apply_netscape_cookies(client, cookie_file)
    ctx = ctx_factory(handler)
    ctx.client = client
    ctx.config = cfg
    ok, detail = ezproxy.session_ok(ctx)
    assert not ok
    assert "session expired" in detail


def test_ezproxy_session_ok_prefers_browser(ctx_factory, cfg, tmp_path):
    cfg.ezproxy_base = "https://lib.idm.oclc.org/login?url="
    cookie_file = tmp_path / "ezproxy-cookies.txt"
    cookie_file.write_text(".lib.idm.oclc.org\tTRUE\t/\tTRUE\t0\tsession\tabc\n")
    cfg.ezproxy_cookies = cookie_file

    class LoginBrowser:
        def available(self) -> bool:
            return True

        def fetch_html(self, url, timeout_ms=45_000):
            return (
                "<html>Central Authentication Service</html>",
                "https://sso.example.edu/cas/login",
            )

    ctx = ctx_factory(
        lambda r: httpx.Response(
            200,
            text="<html>would look ok to httpx</html>",
            request=httpx.Request(
                "GET", "https://www-nature-com.lib.idm.oclc.org/articles/nature"
            ),
        )
    )
    ctx.browser = LoginBrowser()
    ok, detail = ezproxy.session_ok(ctx)
    assert not ok
    assert "session expired" in detail


def test_ezproxy_session_ok_browser_pass(ctx_factory, cfg, tmp_path):
    cfg.ezproxy_base = "https://lib.idm.oclc.org/login?url="
    (tmp_path / "sessions").mkdir(parents=True, exist_ok=True)
    cookie_file = tmp_path / "ezproxy-cookies.txt"
    cookie_file.write_text(".lib.idm.oclc.org\tTRUE\t/\tTRUE\t0\tsession\tabc\n")
    cfg.ezproxy_cookies = cookie_file

    class OkBrowser:
        def available(self) -> bool:
            return True

        def fetch_html(self, url, timeout_ms=45_000):
            return (
                "<html>article</html>",
                "https://www-nature-com.lib.idm.oclc.org/articles/nature",
            )

    ctx = ctx_factory(lambda r: httpx.Response(500))
    ctx.browser = OkBrowser()
    ok, detail = ezproxy.session_ok(ctx)
    assert ok and "browser" in detail


def test_ezproxy_session_expired(ctx_factory, cfg, tmp_path):
    cfg.ezproxy_base = "https://lib.idm.oclc.org/login?url="
    cookie_file = tmp_path / "c.txt"
    cookie_file.write_text(".lib.idm.oclc.org\tTRUE\t/\tFALSE\t0\tx\ty\n")
    cfg.ezproxy_cookies = cookie_file

    def handler(req):
        return httpx.Response(
            200,
            text="Entrez votre identifiant et votre mot de passe.",
            request=httpx.Request("GET", "https://sso.example.edu/cas/login"),
        )

    ctx = ctx_factory(handler)
    for c in load_netscape_cookies(cookie_file).jar:
        ctx.client.cookies.set(c.name, c.value, domain=c.domain, path=c.path)
    cand = ezproxy.find(make_item(), ctx)
    assert cand.outcome is Outcome.ERROR and "session expired" in cand.note


def test_ezproxy_publisher_404_and_http_error(ctx_factory, cfg, tmp_path):
    cfg.ezproxy_base = "https://lib.idm.oclc.org/login?url="
    cookie_file = tmp_path / "c.txt"
    cookie_file.write_text(".lib.idm.oclc.org\tTRUE\t/\tFALSE\t0\tx\ty\n")
    cfg.ezproxy_cookies = cookie_file

    def not_found(req):
        return httpx.Response(404, text="gone")

    ctx = ctx_factory(not_found)
    for c in load_netscape_cookies(cookie_file).jar:
        ctx.client.cookies.set(c.name, c.value, domain=c.domain, path=c.path)
    miss = ezproxy.find(make_item(), ctx)
    assert miss.outcome is Outcome.NOT_FOUND
    assert "404" in miss.note

    def boom(req):
        raise httpx.ConnectError("down", request=req)

    ctx_err = ctx_factory(boom)
    for c in load_netscape_cookies(cookie_file).jar:
        ctx_err.client.cookies.set(c.name, c.value, domain=c.domain, path=c.path)
    err = ezproxy.find(make_item(), ctx_err)
    assert err.outcome is Outcome.ERROR
    assert "proxy request failed" in err.note


def test_netscape_cookie_loader(tmp_path):
    p = tmp_path / "c.txt"
    p.write_text("#HttpOnly_.lib.idm.oclc.org\tTRUE\t/\tTRUE\t0\tsid\tsecret\n")
    cookies = load_netscape_cookies(p)
    assert any(c.name == "sid" and c.value == "secret" for c in cookies.jar)


def test_scholar_playwright_find(ctx_factory):
    html = """
    <div class="gs_r"><div class="gs_or_ggsm"><a href="https://repo.test/a.pdf">[PDF]</a></div></div>
    """

    class StubBrowser:
        def available(self) -> bool:
            return True

        def fetch_html(self, url, timeout_ms=45_000):
            return html, "https://scholar.google.com/scholar"

    ctx = ctx_factory(lambda r: httpx.Response(500, text="should not be used"))
    ctx.browser = StubBrowser()
    cand = scholar.find(make_item(), ctx)
    assert cand.outcome is Outcome.FOUND
    assert cand.url == "https://repo.test/a.pdf"


def test_scholar_skips_javascript_void_links():
    html = """
    <div class="gs_or_ggsm"><a href="javascript:void(0)">[PDF]</a></div>
    <a href="https://repo.test/ok.pdf">[PDF]</a>
    <a href="https://scholar.google.com/scholar_url?url=javascript%3Avoid%280%29">[PDF]</a>
    """
    urls = scholar.extract_pdf_links(html, "https://scholar.google.com/scholar")
    assert urls == ["https://repo.test/ok.pdf"]


def test_scholar_skips_direct_hosts_and_abs_landings():
    html = """
    <a href="https://doi.org/10.1/x">[PDF]</a>
    <a href="https://www.sciencedirect.com/science/article/abs/pii/S000">[PDF]</a>
    <a href="https://repo.test/ok.pdf">[PDF]</a>
    """
    urls = scholar.extract_pdf_links(html, "https://scholar.google.com/scholar")
    assert urls == ["https://repo.test/ok.pdf"]


def test_scholar_extracts_pdf_sidebar():
    html = """
    <div class="gs_r"><div class="gs_or_ggsm"><a href="https://repository.example.edu/paper.pdf">[PDF]</a></div></div>
    <a href="https://scholar.google.com/scholar_url?url=https%3A%2F%2Fopen.example.org%2Fa.pdf&hl=en">[PDF]</a>
    """
    urls = scholar.extract_pdf_links(html, "https://scholar.google.com/scholar")
    assert "https://repository.example.edu/paper.pdf" in urls
    assert any("open.example.org" in u for u in urls)


def test_scholar_captcha_is_captcha(ctx_factory):
    def handler(req):
        return httpx.Response(
            200,
            text="<html>captcha</html>",
            request=httpx.Request("GET", "https://www.google.com/sorry/index"),
        )

    assert scholar.find(make_item(), ctx_factory(handler)).outcome is Outcome.CAPTCHA


def test_scholar_not_found(ctx_factory):
    def handler(req):
        return httpx.Response(200, text='<div class="gs_r">no pdfs here</div>')

    assert scholar.find(make_item(), ctx_factory(handler)).outcome is Outcome.NOT_FOUND


def test_scholar_session_ok(cfg, tmp_path, ctx_factory):
    cookie_file = tmp_path / "scholar-cookies.txt"
    cookie_file.write_text(".google.com\tTRUE\t/\tTRUE\t0\tSID\ttest\n")
    cfg.scholar_cookies = cookie_file

    def handler(req):
        return httpx.Response(200, text='<div class="gs_r">results</div>', request=req)

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
    apply_netscape_cookies(client, cookie_file)
    ctx = ctx_factory(
        lambda r: httpx.Response(200, text='<div class="gs_r">results</div>')
    )
    ctx.client = client
    ctx.config = cfg
    assert scholar.session_ok(ctx) == (True, "ok (200)")


def test_scholar_session_blocked(cfg, tmp_path, ctx_factory):
    cookie_file = tmp_path / "scholar-cookies.txt"
    cookie_file.write_text(".google.com\tTRUE\t/\tTRUE\t0\tSID\ttest\n")
    cfg.scholar_cookies = cookie_file

    def handler(req):
        return httpx.Response(
            200,
            text="<html>captcha</html>",
            request=httpx.Request("GET", "https://www.google.com/sorry/index"),
        )

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
    apply_netscape_cookies(client, cookie_file)
    ctx = ctx_factory(handler)
    ctx.client = client
    ctx.config = cfg
    ok, detail = scholar.session_ok(ctx)
    assert not ok and "CAPTCHA" in detail
    assert "HTTP" in detail


def test_scholar_session_cookies_file_not_loaded_into_client(
    cfg, tmp_path, ctx_factory
):
    cookie_file = tmp_path / "scholar-cookies.txt"
    cookie_file.write_text(".google.com\tTRUE\t/\tTRUE\t0\tSID\ttest\n")
    cfg.scholar_cookies = cookie_file
    ctx = ctx_factory(lambda r: httpx.Response(200, text='<div class="gs_r">ok</div>'))
    ctx.config = cfg
    ok, detail = scholar.session_ok(ctx)
    assert not ok
    assert "not loaded" in detail


def test_ezproxy_session_ok_needs_base(cfg, ctx_factory):
    cfg.ezproxy_base = ""
    ctx = ctx_factory(lambda r: httpx.Response(200))
    ctx.config = cfg
    ok, detail = ezproxy.session_ok(ctx)
    assert not ok
    assert "not set" in detail


def test_scholar_session_missing_cookies_file(cfg, tmp_path, ctx_factory):
    cfg.scholar_cookies = tmp_path / "missing.txt"
    ctx = ctx_factory(lambda r: httpx.Response(200))
    ctx.config = cfg
    ok, detail = scholar.session_ok(ctx)
    assert not ok and "missing" in detail


def test_scholar_search_url_skips_short_titles_without_doi():
    assert scholar.search_url(make_item(doi=None, title="too short")) is None
    assert scholar.search_url(make_item(doi="10.1/x", title="x")) is not None
    long_title = "A sufficiently long title for a Google Scholar query"
    url = scholar.search_url(make_item(doi=None, title=long_title))
    assert url and "scholar.google.com" in url


def test_scholar_session_ok_browser_profile(cfg, tmp_path, ctx_factory):
    cookie_file = tmp_path / "scholar-cookies.txt"
    cookie_file.write_text(".google.com\tTRUE\t/\tTRUE\t0\tSID\ttest\n")
    cfg.scholar_cookies = cookie_file

    class OkBrowser:
        def available(self) -> bool:
            return True

        def fetch_html(self, url, timeout_ms=45_000):
            return (
                '<div class="gs_r">results</div>',
                "https://scholar.google.com/scholar",
            )

    class CaptchaBrowser:
        def available(self) -> bool:
            return True

        def fetch_html(self, url, timeout_ms=45_000):
            return "<html>captcha</html>", "https://www.google.com/sorry/index"

    ctx = ctx_factory(lambda r: httpx.Response(500))
    ctx.config = cfg
    ctx.browser = OkBrowser()
    assert scholar.session_ok(ctx) == (True, "ok (browser profile)")
    ctx.browser = CaptchaBrowser()
    ok, detail = scholar.session_ok(ctx)
    assert not ok and "CAPTCHA" in detail


def test_scholar_find_http_error_and_sorry_captcha(ctx_factory):
    def handler_429(req):
        return httpx.Response(429, text="rate limited", request=req)

    assert scholar.find(make_item(), ctx_factory(handler_429)).outcome is Outcome.ERROR

    def handler_sorry(req):
        return httpx.Response(
            200,
            text="<html>captcha</html>",
            request=httpx.Request("GET", "https://www.google.com/sorry/index"),
        )

    cand = scholar.find(make_item(), ctx_factory(handler_sorry))
    assert cand.outcome is Outcome.CAPTCHA
