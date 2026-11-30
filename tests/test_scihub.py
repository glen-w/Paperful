import base64
import hashlib
import json
from pathlib import Path

from paperful.sources.base import Outcome
from paperful.sources.scihub import (
    extract_altcha_urls,
    is_captcha_page,
    parse_page,
    solve_altcha,
)

FIX = Path(__file__).parent / "fixtures"
BASE = "https://sci-hub.ru/10.1016/j.marpol.2017.05.011"


def test_parse_found_page_gives_absolute_pdf_url():
    res = parse_page((FIX / "scihub_found.html").read_text(), BASE)
    assert res.outcome is Outcome.FOUND
    assert (
        res.pdf_url
        == "https://sci-hub.ru/storage/zero/6364/41ab8ffb30f3383b52e955640fd17dc4/ding2017.pdf"
    )


def test_parse_not_found_page():
    res = parse_page((FIX / "scihub_not_found.html").read_text(), BASE)
    assert res.outcome is Outcome.NOT_FOUND


def test_parse_captcha_page():
    html = (FIX / "scihub_captcha.html").read_text()
    assert is_captcha_page(html)
    assert parse_page(html, BASE).outcome is Outcome.CAPTCHA
    assert extract_altcha_urls(html) == (
        "/captcha/challenge/91226685",
        "/captcha/solution/91226685",
    )


def test_parse_turnstile_page():
    html = (FIX / "scihub_turnstile.html").read_text()
    assert is_captcha_page(html)
    assert parse_page(html, BASE).outcome is Outcome.CAPTCHA


def test_parse_legacy_embed_layout():
    html = (
        '<html><body><div id="article"><embed id="pdf" src="//moscow.sci-hub.ru/1/abc.pdf#navpanes=0"></div>'
        "<button onclick=\"location.href='//moscow.sci-hub.ru/1/abc.pdf?download=true'\">save</button></body></html>"
    )
    res = parse_page(html, BASE)
    assert res.outcome is Outcome.FOUND
    assert res.pdf_url == "https://moscow.sci-hub.ru/1/abc.pdf"


def test_parse_unknown_layout_is_error_not_not_found():
    res = parse_page(
        "<html><head><title>Sci-Hub</title></head><body>hello</body></html>", BASE
    )
    assert res.outcome is Outcome.ERROR


def test_solve_altcha_roundtrip():
    salt, number = "abc?expires=1&", 4242
    challenge = {
        "algorithm": "SHA-256",
        "salt": salt,
        "challenge": hashlib.sha256(f"{salt}{number}".encode()).hexdigest(),
        "maxNumber": 10000,
        "signature": "sig",
    }
    payload = json.loads(base64.b64decode(solve_altcha(challenge)))
    assert payload["number"] == number
    assert payload["salt"] == salt and payload["signature"] == "sig"


def test_solve_altcha_sha1():
    salt, number = "s?", 7
    challenge = {
        "algorithm": "SHA-1",
        "salt": salt,
        "challenge": hashlib.sha1(f"{salt}{number}".encode()).hexdigest(),
        "maxNumber": 20,
        "signature": "sig",
    }
    payload = json.loads(base64.b64decode(solve_altcha(challenge)))
    assert payload["number"] == number
    assert payload["algorithm"] == "SHA-1"


def test_solve_altcha_raises_when_unsolvable():
    import pytest

    with pytest.raises(ValueError, match="not solvable"):
        solve_altcha(
            {
                "algorithm": "SHA-256",
                "salt": "x",
                "challenge": "deadbeef" * 8,
                "maxNumber": 3,
                "signature": "sig",
            }
        )


def test_parse_not_in_database_layout():
    res = parse_page(
        (FIX / "scihub_not_in_db.html").read_text(),
        "https://sci-hub.ru/10.18623/rvd.v14i28.1038",
    )
    assert res.outcome is Outcome.NOT_FOUND


def test_parse_object_pdf_and_ignores_javascript_href():
    html = (
        "<html><body>"
        '<a href="javascript:void(0)">save</a>'
        '<object type="application/pdf" data="//sci-hub.ru/storage/x.pdf"></object>'
        "</body></html>"
    )
    res = parse_page(html, BASE)
    assert res.outcome is Outcome.FOUND
    assert res.pdf_url == "https://sci-hub.ru/storage/x.pdf"


def test_javascript_only_page_is_not_a_pdf_hit():
    res = parse_page(
        '<html><body><a href="javascript:void(0)">save</a></body></html>',
        BASE,
    )
    assert res.outcome is Outcome.ERROR
    assert res.pdf_url is None


def test_article_with_robot_strings_is_not_captcha_when_citation_pdf_present():
    html = (
        "<html><head>"
        '<meta name="citation_pdf_url" content="//sci-hub.ru/storage/x.pdf">'
        "</head><body>Are you a robot? verification - sci-hub</body></html>"
    )
    assert not is_captcha_page(html)
    res = parse_page(html, BASE)
    assert res.outcome is Outcome.FOUND
    assert res.pdf_url == "https://sci-hub.ru/storage/x.pdf"


def test_parse_not_found_from_title_marker_only():
    res = parse_page(
        "<html><head><title>статья отсутствует в базе</title></head>"
        "<body></body></html>",
        BASE,
    )
    assert res.outcome is Outcome.NOT_FOUND


def test_captcha_beats_not_found_when_there_is_no_pdf():
    html = (
        "<html><head><title>Sci-Hub</title></head>"
        "<body>Unfortunately, Sci-Hub doesn't have the requested document. "
        "Are you a robot?</body></html>"
    )
    assert is_captcha_page(html)
    assert parse_page(html, BASE).outcome is Outcome.CAPTCHA


def test_parse_not_found_from_body_marker_only():
    res = parse_page(
        "<html><head><title>Sci-Hub</title></head>"
        "<body>Unfortunately, Sci-Hub doesn't have the requested document</body></html>",
        BASE,
    )
    assert res.outcome is Outcome.NOT_FOUND


def test_parse_block_rounded_message_is_not_found():
    res = parse_page(
        '<html><body><block-rounded class="message">gone</block-rounded></body></html>',
        BASE,
    )
    assert res.outcome is Outcome.NOT_FOUND


def test_absolutise_rejects_data_and_non_http_schemes():
    from paperful.sources.scihub import _absolutise

    assert _absolutise("data:application/pdf;base64,AAA", BASE) is None
    assert _absolutise("javascript:void(0)", BASE) is None
    assert _absolutise("file:///tmp/x.pdf", BASE) is None
    assert _absolutise("//sci-hub.ru/a.pdf", BASE) == "https://sci-hub.ru/a.pdf"


def test_pass_robot_check_needs_both_altcha_urls(ctx_factory):
    import httpx

    from paperful.sources.scihub import _pass_robot_check

    ctx = ctx_factory(lambda r: httpx.Response(500))
    assert not _pass_robot_check(
        ctx,
        "https://m1.test/",
        "https://m1.test/10.1/x",
        "<html><body>Are you a robot?</body></html>",
    )
