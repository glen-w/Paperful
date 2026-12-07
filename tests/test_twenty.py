"""Twenty CRM author lookup (mocked HTTP, read-only)."""

from __future__ import annotations

import json

import pytest

from paperful.snowball.authors import classify_listing_url, load_pack_file, pack_path
from paperful.twenty import (
    PersonHit,
    lookup_authors,
    names_match,
    unique_match,
    work_emails,
)
from paperful.snowball.authors import PackAuthor
from tests.conftest import make_item
from paperful.twenty import authors_from_items


def _people_payload(people: list[dict]) -> dict:
    return {"data": {"people": people}}


def test_homepage_preferred_over_linkedin():
    from paperful.twenty import parse_person

    hit = parse_person(
        {
            "id": "1",
            "name": {"firstName": "Ada", "lastName": "Lovelace"},
            "linkedinLink": {"primaryLinkUrl": "https://www.linkedin.com/in/ada"},
            "homepage": "https://lovelace.github.io/papers/",
        }
    )
    assert hit is not None
    assert "github.io" in hit.website
    assert classify_listing_url("https://www.researchgate.net/profile/Ada") == ""


def test_work_emails_prefer_institutional():
    assert work_emails(["ada@gmail.com", "ada@univ.edu"]) == ["ada@univ.edu"]


def test_unique_match_fails_closed_on_ambiguous():
    hits = [
        PersonHit(twenty_id="1", first_name="Ada", last_name="Lovelace"),
        PersonHit(twenty_id="2", first_name="Ann", last_name="Lovelace"),
    ]
    assert unique_match(hits, "Lovelace") is None
    assert unique_match(hits, "Lovelace", "Ada") is not None
    assert names_match(hits[0], "Lovelace", "Ada")


def test_lookup_apply_writes_pack_and_contact(cfg, monkeypatch):
    monkeypatch.setenv("TWENTY_API_KEY", "test-key")
    cfg.twenty_enabled = True
    cfg.twenty_base_url = "https://api.twenty.example"

    def getter(url, headers, params):
        assert "Bearer test-key" in headers.get("Authorization", "")
        return _people_payload(
            [
                {
                    "id": "abc",
                    "name": {"firstName": "Ada", "lastName": "Lovelace"},
                    "emails": {"primaryEmail": "ada@univ.edu"},
                    "website": "https://lovelace.github.io/papers/",
                }
            ]
        )

    authors = [PackAuthor(name="Ada Lovelace", fingerprint="lovelace|a")]
    rows = lookup_authors(cfg, authors, getter=getter, collection="BBNJ", apply=True)
    assert rows[0].status == "match"
    assert "github.io" in rows[0].listing_url
    pack = load_pack_file(pack_path(cfg, "bbnj", promoted=False))
    assert pack is not None
    assert any(a.source == "twenty" and a.listing_url for a in pack.authors)
    contact = next((cfg.state_dir / "author-contacts").glob("*.json"))
    body = json.loads(contact.read_text(encoding="utf-8"))
    assert body["schema"] == "paperful.author_contact.v1"
    assert body["emails"] == ["ada@univ.edu"]
    assert body["twenty_id"] == "abc"


def test_lookup_ambiguous_and_empty_do_not_write(cfg, monkeypatch):
    monkeypatch.setenv("TWENTY_API_KEY", "test-key")
    cfg.twenty_enabled = True
    cfg.twenty_base_url = "https://api.twenty.example"

    def getter(url, headers, params):
        return _people_payload(
            [
                {
                    "id": "1",
                    "name": {"firstName": "Ada", "lastName": "Lovelace"},
                },
                {
                    "id": "2",
                    "name": {"firstName": "Ann", "lastName": "Lovelace"},
                },
            ]
        )

    authors = [PackAuthor(name="Lovelace", fingerprint="lovelace|")]
    rows = lookup_authors(cfg, authors, getter=getter, collection="BBNJ", apply=True)
    assert rows[0].status == "ambiguous"
    assert not pack_path(cfg, "bbnj", promoted=False).is_file()
    assert not list((cfg.state_dir / "author-contacts").glob("*.json"))


def test_lookup_rejects_researchgate_website(cfg, monkeypatch):
    monkeypatch.setenv("TWENTY_API_KEY", "test-key")
    cfg.twenty_enabled = True
    cfg.twenty_base_url = "https://api.twenty.example"

    def getter(url, headers, params):
        return _people_payload(
            [
                {
                    "id": "abc",
                    "name": {"firstName": "Ada", "lastName": "Lovelace"},
                    "emails": {"primaryEmail": "ada@univ.edu"},
                    "website": "https://www.researchgate.net/profile/Ada-Lovelace",
                }
            ]
        )

    authors = [PackAuthor(name="Ada Lovelace", fingerprint="lovelace|a")]
    rows = lookup_authors(cfg, authors, getter=getter, collection="BBNJ", apply=True)
    assert rows[0].status == "match"
    assert rows[0].listing_url == ""
    contact = json.loads(
        next((cfg.state_dir / "author-contacts").glob("*.json")).read_text()
    )
    assert "researchgate" in contact["website"]


def test_authors_from_items_dedupes():
    items = [
        make_item(creator_surnames=["Lovelace"], first_author="Lovelace"),
        make_item(key="B", creator_surnames=["Lovelace"], first_author="Lovelace"),
    ]
    authors = authors_from_items(items)
    assert len(authors) == 1


def test_authors_from_items_includes_coauthors():
    items = [
        make_item(
            creator_surnames=["Allsopp", "Miller", "Atkins"],
            first_author="Allsopp",
        ),
    ]
    authors = authors_from_items(items)
    assert {a.name for a in authors} == {"Allsopp", "Miller", "Atkins"}


def _status(code: int, body: dict | None = None, retry_after: str = "0"):
    import httpx

    req = httpx.Request("GET", "https://api.twenty.example/rest/people")
    resp = httpx.Response(
        code,
        json=body or {},
        headers={"Retry-After": retry_after},
        request=req,
    )
    return httpx.HTTPStatusError(f"HTTP {code}", request=req, response=resp)


def test_split_display_name_keeps_given_names():
    from paperful.twenty import split_display_name

    assert split_display_name("Ada Augusta Lovelace") == ("Lovelace", "Ada Augusta")


def test_authors_from_items_uses_given_names():
    from paperful.zot import CreatorPerson

    item = make_item(
        creator_people=[
            CreatorPerson(first="Ada", last="Lovelace", display="Ada Lovelace"),
            CreatorPerson(first="Charles", last="Babbage", display="Charles Babbage"),
        ],
        creator_surnames=["Lovelace", "Babbage"],
    )
    authors = authors_from_items([item])
    assert {a.name for a in authors} == {"Ada Lovelace", "Charles Babbage"}


def test_owned_email_stays_off_coauthor(cfg):
    import json

    from paperful.twenty import owned_emails
    from paperful.snowball.authors import PackAuthor, name_fingerprint
    from paperful.zot import CreatorPerson

    item = make_item(
        extra="Correspondence: ada@univ.edu",
        creator_people=[
            CreatorPerson(first="Ada", last="Lovelace", display="Ada Lovelace"),
            CreatorPerson(first="Charles", last="Babbage", display="Charles Babbage"),
        ],
    )
    ada = PackAuthor(name="Ada Lovelace", fingerprint="lovelace|a")
    charles = PackAuthor(name="Charles Babbage", fingerprint="babbage|c")
    assert owned_emails(cfg, [item], ada) == ["ada@univ.edu"]
    assert owned_emails(cfg, [item], charles) == []

    item2 = make_item(
        key="RAGEM01",
        extra="",
        creator_people=[
            CreatorPerson(first="Ada", last="Lovelace", display="Ada Lovelace"),
            CreatorPerson(first="Charles", last="Babbage", display="Charles Babbage"),
        ],
    )
    text_dir = cfg.rag_dir / "text"
    text_dir.mkdir(parents=True, exist_ok=True)
    page = (
        "CORRESPONDENCE Ada Lovelace\n"
        "[ada.lead@univ.edu](mailto:ada.lead@univ.edu)\n"
    )
    (text_dir / "RAGEM01.json").write_text(
        json.dumps({"pages": [page]}), encoding="utf-8"
    )
    assert owned_emails(cfg, [item2], ada) == ["ada.lead@univ.edu"]
    assert owned_emails(cfg, [item2], charles) == []

    item3 = make_item(
        extra="contact@example.org",
        creator_people=[
            CreatorPerson(first="", last="Dijkstra", display="Dijkstra"),
        ],
    )
    dijk = PackAuthor(name="Dijkstra", fingerprint=name_fingerprint("Dijkstra"))
    assert owned_emails(cfg, [item3], dijk) == ["contact@example.org"]


def test_twenty_request_retries_429(cfg, monkeypatch):
    from paperful.twenty import twenty_request

    monkeypatch.setenv("TWENTY_API_KEY", "test-key")
    cfg.twenty_base_url = "https://api.twenty.example"
    cfg.twenty_retry_max = 2
    calls = {"n": 0}

    def sender(method, url, headers, params, body):
        calls["n"] += 1
        if calls["n"] == 1:
            raise _status(429)
        return {"data": {"people": []}}

    payload = twenty_request(
        cfg, "GET", "rest/people", sender=sender, sleeper=lambda _s: None
    )
    assert calls["n"] == 2
    assert payload["data"]["people"] == []


def test_twenty_request_no_retry_on_connect_failure(cfg, monkeypatch):
    import httpx

    from paperful.twenty import twenty_request

    monkeypatch.setenv("TWENTY_API_KEY", "test-key")
    cfg.twenty_base_url = "https://api.twenty.example"
    cfg.twenty_retry_max = 8
    calls = {"n": 0}

    def sender(method, url, headers, params, body):
        calls["n"] += 1
        raise httpx.ConnectError(
            "Connection refused", request=httpx.Request("GET", url)
        )

    with pytest.raises(httpx.ConnectError):
        twenty_request(
            cfg, "GET", "rest/people", sender=sender, sleeper=lambda _s: None
        )
    assert calls["n"] == 1


def test_lookup_apply_does_not_post(cfg, monkeypatch):
    monkeypatch.setenv("TWENTY_API_KEY", "test-key")
    cfg.twenty_enabled = True
    cfg.twenty_base_url = "https://api.twenty.example"
    seen: list[str] = []

    def fake_request(cfg, method, path, **kwargs):
        seen.append(method)
        return _people_payload(
            [
                {
                    "id": "abc",
                    "name": {"firstName": "Ada", "lastName": "Lovelace"},
                    "emails": {"primaryEmail": "ada@univ.edu"},
                }
            ]
        )

    monkeypatch.setattr("paperful.twenty.twenty_request", fake_request)
    rows = lookup_authors(
        cfg,
        [PackAuthor(name="Ada Lovelace", fingerprint="lovelace|a")],
        collection="BBNJ",
        apply=True,
    )
    assert rows[0].status == "match"
    assert seen == ["GET"]


def test_sync_appends_homepage_and_stamps_keywords(cfg, monkeypatch):
    from paperful.twenty import apply_sync_actions, plan_sync
    from paperful.zot import CreatorPerson

    monkeypatch.setenv("TWENTY_API_KEY", "test-key")
    cfg.twenty_enabled = True
    cfg.twenty_base_url = "https://api.twenty.example"
    calls: list[tuple[str, str, dict | None]] = []

    def sender(method, url, headers, params, body):
        calls.append((method, url, body))
        if method == "GET":
            return _people_payload(
                [
                    {
                        "id": "abc",
                        "name": {"firstName": "Ada", "lastName": "Lovelace"},
                        "homepage": {
                            "primaryLinkUrl": "https://ada.example.edu/",
                            "primaryLinkLabel": "",
                        },
                        "keywords": "ocean",
                    }
                ]
            )
        if method == "POST" and url.endswith("/notes"):
            return {"data": {"id": "note-1"}}
        return {"data": {"id": "ok"}}

    item = make_item(
        creator_people=[
            CreatorPerson(first="Ada", last="Lovelace", display="Ada Lovelace")
        ],
        extra="ada@univ.edu",
    )
    folder = cfg.state_dir / "author-contacts"
    folder.mkdir(parents=True)
    (folder / "lovelace-a.json").write_text(
        json.dumps(
            {
                "fingerprint": "lovelace|a",
                "website": "https://lovelace.github.io/papers/",
            }
        ),
        encoding="utf-8",
    )
    planned = plan_sync(
        cfg, [item], collection="ocean/BBNJ", sender=sender, sleeper=lambda _s: None
    )
    person = next(row for row in planned if row.name == "Ada Lovelace")
    assert person.action == "enrich"
    applied = apply_sync_actions(
        cfg, planned, collection="ocean/BBNJ", sender=sender, sleeper=lambda _s: None
    )
    patches = [body for method, url, body in calls if method == "PATCH" and body]
    homepage = next(body["homepage"] for body in patches if "homepage" in body)
    assert homepage["primaryLinkUrl"] == "https://ada.example.edu/"
    assert homepage["secondaryLinks"][0]["url"].startswith(
        "https://lovelace.github.io/"
    )
    keywords = next(body["keywords"] for body in patches if "keywords" in body)
    assert "paperful" in keywords and "ocean-bbnj" in keywords and "ocean" in keywords
    assert any(
        method == "POST" and url.endswith("/notes") for method, url, _body in calls
    )
    assert any(url.endswith("/noteTargets") for _method, url, _body in calls)
    assert (
        next(row for row in applied if row.fingerprint == person.fingerprint).twenty_id
        == "abc"
    )


def test_sync_fills_empty_homepage(cfg, monkeypatch):
    from paperful.twenty import PersonHit, merge_person_patch

    hit = PersonHit(
        twenty_id="abc",
        first_name="Ada",
        last_name="Lovelace",
        raw={"homepage": {}},
    )
    patch = merge_person_patch(
        hit,
        emails=[],
        urls=["https://lovelace.github.io/"],
        keywords=["paperful"],
    )
    assert patch["homepage"]["primaryLinkUrl"] == "https://lovelace.github.io/"
    assert "secondaryLinks" not in patch["homepage"]


def test_sync_creates_miss_and_skips_ambiguous(cfg, monkeypatch):
    from paperful.twenty import apply_sync_actions, plan_sync
    from paperful.zot import CreatorPerson

    monkeypatch.setenv("TWENTY_API_KEY", "test-key")
    cfg.twenty_enabled = True
    cfg.twenty_base_url = "https://api.twenty.example"
    calls: list[tuple[str, str]] = []

    def sender(method, url, headers, params, body):
        calls.append((method, url))
        filt = (params or {}).get("filter", "")
        if method == "GET" and "Babbage" in filt:
            return _people_payload(
                [
                    {
                        "id": "1",
                        "name": {"firstName": "Charles", "lastName": "Babbage"},
                    },
                    {
                        "id": "2",
                        "name": {"firstName": "Charles", "lastName": "Babbage"},
                    },
                ]
            )
        if method == "GET":
            return _people_payload([])
        if method == "POST" and url.endswith("/people"):
            assert body["name"] == {"firstName": "Ada", "lastName": "Lovelace"}
            assert "paperful" in body["keywords"]
            return {
                "data": {
                    "id": "new-ada",
                    "name": body["name"],
                    "keywords": body["keywords"],
                }
            }
        if method == "POST" and url.endswith("/notes"):
            return {"data": {"id": "note-9"}}
        return {"data": {"id": "x"}}

    items = [
        make_item(
            creator_people=[
                CreatorPerson(first="Ada", last="Lovelace", display="Ada Lovelace")
            ],
            corporate_creators=["FAO"],
        ),
        make_item(
            key="B",
            creator_people=[
                CreatorPerson(
                    first="Charles", last="Babbage", display="Charles Babbage"
                )
            ],
        ),
    ]
    planned = plan_sync(
        cfg, items, collection="BBNJ", sender=sender, sleeper=lambda _s: None
    )
    by_name = {row.name: row.action for row in planned}
    assert by_name["FAO"] == "skip-corporate"
    assert by_name["Ada Lovelace"] == "create"
    assert by_name["Charles Babbage"] == "ambiguous"
    apply_sync_actions(
        cfg, planned, collection="BBNJ", sender=sender, sleeper=lambda _s: None
    )
    posts = [
        url for method, url in calls if method == "POST" and url.endswith("/people")
    ]
    assert len(posts) == 1
    contact = json.loads(
        next((cfg.state_dir / "author-contacts").glob("*.json")).read_text()
    )
    assert contact["twenty_id"] == "new-ada"


def test_author_site_cache_and_policy_order(cfg):
    from paperful.routing import apply_fetch_order, order_run, source_applicable
    from paperful.twenty import author_site_ready, resolve_listing
    from paperful.zot import CreatorPerson

    cfg.twenty_enabled = False
    item = make_item(
        has_pdf=False,
        creator_people=[
            CreatorPerson(first="Ada", last="Lovelace", display="Ada Lovelace")
        ],
        creator_surnames=["Lovelace"],
    )
    folder = cfg.state_dir / "author-contacts"
    folder.mkdir(parents=True)
    (folder / "lovelace-a.json").write_text(
        json.dumps(
            {
                "schema": "paperful.author_contact.v1",
                "fingerprint": "lovelace|a",
                "website": "https://lovelace.github.io/papers/",
            }
        ),
        encoding="utf-8",
    )
    assert author_site_ready(item, cfg)
    assert source_applicable(item, cfg, "author_site")
    listed = resolve_listing(item, cfg, live=False)
    assert listed is not None and "github.io" in listed.listing_url
    lanes = apply_fetch_order(
        cfg, ["unpaywall", "author_site", "scholar", "scihub"], item
    )
    assert (
        lanes.index("unpaywall") < lanes.index("author_site") < lanes.index("scholar")
    )
    steps = [
        step.name for step in order_run(cfg, ["ezproxy", "author_site", "scholar"])
    ]
    assert steps.index("author_site") < steps.index("scholar")


def test_writeback_off_does_not_patch(cfg, monkeypatch):
    from paperful.twenty import writeback_author_listing

    monkeypatch.setenv("TWENTY_API_KEY", "test-key")
    cfg.twenty_enabled = True
    cfg.twenty_base_url = "https://api.twenty.example"
    cfg.twenty_writeback_listings = False
    called = {"n": 0}

    def sender(*_a, **_k):
        called["n"] += 1
        return {}

    status = writeback_author_listing(
        cfg,
        PackAuthor(name="Ada Lovelace", fingerprint="lovelace|a"),
        "https://lovelace.github.io/",
        sender=sender,
    )
    assert status == "off"
    assert called["n"] == 0


def test_writeback_appends_searx_listing(cfg, monkeypatch):
    from paperful.twenty import writeback_author_listing

    monkeypatch.setenv("TWENTY_API_KEY", "test-key")
    cfg.twenty_enabled = True
    cfg.twenty_base_url = "https://api.twenty.example"
    cfg.twenty_writeback_listings = True
    patches: list[dict] = []

    def sender(method, url, headers, params, body):
        if method == "GET":
            return _people_payload(
                [
                    {
                        "id": "abc",
                        "name": {"firstName": "Ada", "lastName": "Lovelace"},
                        "homepage": {"primaryLinkUrl": "https://ada.example.edu/"},
                    }
                ]
            )
        if method == "PATCH" and "people" in url:
            patches.append(body)
            return {"data": {"id": "abc"}}
        if method == "POST" and url.endswith("/notes"):
            return {"data": {"id": "note-1"}}
        return {"data": {"id": "t"}}

    status = writeback_author_listing(
        cfg,
        PackAuthor(name="Ada Lovelace", fingerprint="lovelace|a"),
        "https://lovelace.github.io/papers/",
        collection="ocean/BBNJ",
        source="searxng",
        sender=sender,
        sleeper=lambda _s: None,
    )
    assert status == "enrich"
    assert patches[0]["homepage"]["primaryLinkUrl"] == "https://ada.example.edu/"
    assert patches[0]["homepage"]["secondaryLinks"][0]["url"].startswith(
        "https://lovelace.github.io/"
    )
    assert "paperful" in patches[0]["keywords"]


def test_sync_resume_skips_finished_fingerprint(cfg, monkeypatch):
    from paperful.twenty import plan_sync
    from paperful.zot import CreatorPerson

    monkeypatch.setenv("TWENTY_API_KEY", "test-key")
    cfg.twenty_base_url = "https://api.twenty.example"
    progress = cfg.state_dir / "twenty-sync" / "bbnj.jsonl"
    progress.parent.mkdir(parents=True)
    progress.write_text(
        json.dumps(
            {"fingerprint": "lovelace|a", "action": "create", "twenty_id": "abc"}
        )
        + "\n",
        encoding="utf-8",
    )

    def sender(*_args, **_kwargs):
        raise AssertionError("resume should not call Twenty")

    item = make_item(
        creator_people=[
            CreatorPerson(first="Ada", last="Lovelace", display="Ada Lovelace")
        ]
    )
    rows = plan_sync(
        cfg, [item], collection="BBNJ", sender=sender, sleeper=lambda _s: None
    )
    assert rows[0].action == "unchanged"
    assert rows[0].note == "already synced"


def test_preflight_twenty_listing_before_searx(cfg, monkeypatch):
    from paperful.snowball.candidate import Candidate
    from paperful.snowball.preflight import run_author_site_preflight
    from rich.console import Console
    from io import StringIO

    monkeypatch.setenv("TWENTY_API_KEY", "test-key")
    cfg.twenty_enabled = True
    cfg.twenty_base_url = "https://api.twenty.example"
    cfg.searxng_base_url = "http://127.0.0.1:9"

    def listing(*_args, **_kwargs):
        return "https://ada.github.io/"

    def searx(_query):
        raise AssertionError("SearXNG should wait until Twenty has no listing")

    monkeypatch.setattr("paperful.twenty.listing_for_author", listing)
    row = Candidate(
        run_id="r",
        seed={"type": "doi", "value": "10.1000/a"},
        hop=0,
        direction="refs",
        ids={"openalex": "A1"},
        biblio={
            "authors": ["Ada Lovelace"],
            "author_records": [
                {
                    "openalex": "A1",
                    "display_name": "Ada Lovelace",
                    "fingerprint": "lovelace|a",
                }
            ],
        },
        why="w",
        status="new",
        provenance={},
        gate="dry-run",
    )
    path = run_author_site_preflight(
        cfg,
        [row],
        dest=cfg.state_dir / "snowball" / "run1",
        collection="BBNJ",
        console=Console(file=StringIO(), highlight=False),
        searx_getter=searx,
    )
    assert path is not None
    text = path.read_text(encoding="utf-8")
    assert "https://ada.github.io/" in text
    assert 'source = "twenty"' in text


def test_preflight_searx_writeback_when_flag_on(cfg, monkeypatch):
    from paperful.snowball.candidate import Candidate
    from paperful.snowball.preflight import run_author_site_preflight
    from rich.console import Console
    from io import StringIO

    monkeypatch.setenv("TWENTY_API_KEY", "test-key")
    cfg.twenty_enabled = True
    cfg.twenty_base_url = "https://api.twenty.example"
    cfg.searxng_base_url = "http://searx.local"
    cfg.twenty_writeback_listings = True
    seen: list[str] = []

    monkeypatch.setattr("paperful.twenty.listing_for_author", lambda *_a, **_k: "")

    def writeback(_cfg, author, url, **_kwargs):
        seen.append(url)
        assert author.name == "Ada Lovelace"
        return "enrich"

    monkeypatch.setattr("paperful.twenty.writeback_author_listing", writeback)
    row = Candidate(
        run_id="r",
        seed={"type": "doi", "value": "10.1000/a"},
        hop=0,
        direction="refs",
        ids={"openalex": "A1"},
        biblio={
            "authors": ["Ada Lovelace"],
            "author_records": [
                {
                    "openalex": "A1",
                    "display_name": "Ada Lovelace",
                    "fingerprint": "lovelace|a",
                }
            ],
        },
        why="w",
        status="new",
        provenance={},
        gate="dry-run",
    )

    def searx(_query):
        return {
            "results": [
                {
                    "url": "https://lovelace.github.io/papers/a.pdf",
                    "title": "A",
                }
            ]
        }

    run_author_site_preflight(
        cfg,
        [row],
        dest=cfg.state_dir / "snowball" / "run2",
        collection="BBNJ",
        console=Console(file=StringIO(), highlight=False),
        searx_getter=searx,
    )
    assert seen == ["https://lovelace.github.io/papers/a.pdf"]


def test_format_recent_activity_top_three():
    from paperful.twenty import authors_with_works, format_recent_activity
    from paperful.zot import CreatorPerson

    person = CreatorPerson(first="Ada", last="Lovelace", display="Ada Lovelace")
    items = [
        make_item(
            key="A",
            year=2020,
            date="2020-01",
            title="Old paper",
            doi="10.1/old",
            first_author="Lovelace",
            creator_people=[person],
        ),
        make_item(
            key="B",
            year=2024,
            date="2024-06",
            title="Newest paper",
            doi="10.1/new",
            first_author="Lovelace",
            creator_people=[person],
        ),
        make_item(
            key="C",
            year=2023,
            date="2023-03",
            title="Middle paper",
            doi="10.1/mid",
            first_author="Lovelace",
            creator_people=[person],
        ),
        make_item(
            key="D",
            year=2019,
            date="2019-01",
            title="Oldest paper",
            doi="10.1/oldest",
            first_author="Lovelace",
            creator_people=[person],
        ),
    ]
    works = authors_with_works(items)
    ada = next(iter(works.values()))
    text = format_recent_activity(ada.items, limit=3)
    assert text.startswith("Paperful ocean-sync")
    assert "Newest paper" in text
    assert "Middle paper" in text
    assert "Old paper" in text
    assert "Oldest paper" not in text


def test_ocean_tokens_include_zotero_slug(cfg):
    from paperful.twenty import _ocean_tokens

    tokens = _ocean_tokens(cfg, "ocean/BBNJ")
    assert "paperful" in tokens
    assert "ocean-bbnj" in tokens
    assert "zotero:ocean-bbnj" in tokens


def test_merge_person_patch_recent_activity_fill_empty():
    from paperful.twenty import PersonHit, merge_person_patch

    hit = PersonHit(twenty_id="abc", raw={"recentActivity": ""})
    pubs = "Paperful ocean-sync\n- Lovelace et al. (2024) Newest — 10.1/new"
    patch = merge_person_patch(
        hit,
        emails=[],
        urls=[],
        keywords=["paperful", "zotero:ocean-bbnj"],
        recent_activity=pubs,
        enrichment_stamp="paperful-ocean-sync/2026-12-02",
    )
    assert patch["recentActivity"].startswith("Paperful ocean-sync")
    assert "zotero:ocean-bbnj" in patch["keywords"]
    assert "paperful-ocean-sync/2026-12-02" in patch["enrichmentModel"]
    assert "enrichmentStatus" not in patch


def test_merge_person_patch_does_not_clobber_foreign_recent_activity():
    from paperful.twenty import PersonHit, merge_person_patch

    hit = PersonHit(
        twenty_id="abc",
        raw={"recentActivity": "Posted on LinkedIn yesterday"},
    )
    patch = merge_person_patch(
        hit,
        emails=[],
        urls=[],
        keywords=[],
        recent_activity="Paperful ocean-sync\n- x",
        enrichment_stamp="paperful-ocean-sync/2026-12-02",
    )
    assert "recentActivity" not in patch


def test_plan_ocean_sync_refresh_skips_same_hash(cfg, monkeypatch):
    from paperful.twenty import (
        format_recent_activity,
        plan_ocean_sync,
        recent_activity_hash,
    )
    from paperful.zot import CreatorPerson

    monkeypatch.setenv("TWENTY_API_KEY", "test-key")
    cfg.twenty_enabled = True
    cfg.twenty_base_url = "https://api.twenty.example"
    person = CreatorPerson(first="Ada", last="Lovelace", display="Ada Lovelace")
    item = make_item(
        creator_people=[person],
        year=2024,
        title="Newest paper",
        doi="10.1/new",
        first_author="Lovelace",
    )
    pubs = format_recent_activity([item])
    hashed = recent_activity_hash(pubs)
    progress = cfg.state_dir / "twenty-sync" / "ocean-bbnj.jsonl"
    progress.parent.mkdir(parents=True)
    progress.write_text(
        json.dumps(
            {
                "fingerprint": "lovelace|a",
                "action": "enrich",
                "recent_activity_hash": hashed,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    called = []

    def sender(method, url, headers, params, body):
        called.append(method)
        return {"data": {"people": []}}

    rows = plan_ocean_sync(
        cfg,
        [item],
        collection="ocean/BBNJ",
        refresh=True,
        sender=sender,
        sleeper=lambda _s: None,
    )
    ada = next(row for row in rows if row.name == "Ada Lovelace")
    assert ada.action == "unchanged"
    assert ada.note == "pubs unchanged"
    assert called == []


def test_plan_ocean_sync_refresh_enriches_email_when_hash_unchanged(cfg, monkeypatch):
    import json

    from paperful.twenty import (
        format_recent_activity,
        plan_ocean_sync,
        recent_activity_hash,
    )
    from paperful.zot import CreatorPerson

    monkeypatch.setenv("TWENTY_API_KEY", "test-key")
    cfg.twenty_enabled = True
    cfg.twenty_base_url = "https://api.twenty.example"
    person = CreatorPerson(first="Ada", last="Lovelace", display="Ada Lovelace")
    item = make_item(
        key="RAGEM02",
        creator_people=[person],
        year=2024,
        title="Newest paper",
        doi="10.1/new",
        first_author="Lovelace",
    )
    text_dir = cfg.rag_dir / "text"
    text_dir.mkdir(parents=True, exist_ok=True)
    (text_dir / "RAGEM02.json").write_text(
        json.dumps(
            {
                "pages": [
                    "CORRESPONDENCE Ada Lovelace\n"
                    "[ada.lead@univ.edu](mailto:ada.lead@univ.edu)\n"
                ]
            }
        ),
        encoding="utf-8",
    )
    pubs = format_recent_activity([item])
    hashed = recent_activity_hash(pubs)
    progress = cfg.state_dir / "twenty-sync" / "ocean-bbnj.jsonl"
    progress.parent.mkdir(parents=True)
    progress.write_text(
        json.dumps(
            {
                "fingerprint": "lovelace|a",
                "action": "enrich",
                "recent_activity_hash": hashed,
            }
        )
        + "\n",
        encoding="utf-8",
    )

    def sender(method, url, headers, params, body):
        if method == "GET" and "people" in url:
            return {
                "data": {
                    "people": [
                        {
                            "id": "p1",
                            "name": {"firstName": "Ada", "lastName": "Lovelace"},
                            "emails": {"primaryEmail": ""},
                            "keywords": "",
                        }
                    ]
                }
            }
        return {"data": {}}

    rows = plan_ocean_sync(
        cfg,
        [item],
        collection="ocean/BBNJ",
        refresh=True,
        sender=sender,
        sleeper=lambda _s: None,
    )
    ada = next(row for row in rows if row.name == "Ada Lovelace")
    assert ada.action == "enrich"


def test_ocean_cursor_advances_and_rebuilds(cfg):
    from paperful.twenty import (
        advance_ocean_cursor,
        current_ocean_path,
        load_ocean_cursor,
        ocean_descendant_paths,
    )
    from paperful.zot import Collection

    class Backend:
        def collections(self):
            return {
                "a": Collection(key="a", name="ocean", parent=None, path="ocean"),
                "b": Collection(key="b", name="BBNJ", parent="a", path="ocean/BBNJ"),
                "c": Collection(
                    key="c", name="fisheries", parent="a", path="ocean/fisheries"
                ),
                "d": Collection(
                    key="d", name="my pubs", parent="a", path="ocean/my pubs"
                ),
            }

        def resolve_collection(self, spec):
            return self.collections()["a"]

    paths = ocean_descendant_paths(Backend())
    assert paths == ["ocean/BBNJ", "ocean/fisheries"]
    body = load_ocean_cursor(cfg, paths)
    assert current_ocean_path(body) == "ocean/BBNJ"
    body = advance_ocean_cursor(cfg, body)
    assert current_ocean_path(body) == "ocean/fisheries"
    body = advance_ocean_cursor(cfg, body)
    assert current_ocean_path(body) == "ocean/BBNJ"
    rebuilt = load_ocean_cursor(cfg, ["ocean/BBNJ", "ocean/meso", "ocean/fisheries"])
    assert current_ocean_path(rebuilt) == "ocean/BBNJ"


def test_ocean_cursor_migrates_legacy_filename(cfg):
    import json

    from paperful.twenty import current_ocean_path, load_ocean_cursor

    legacy = cfg.state_dir / "nightshift-ocean-twenty-cursor.json"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_text(
        json.dumps(
            {
                "schema": "paperful.ocean_twenty_cursor.v1",
                "parent": "ocean",
                "paths": ["ocean/BBNJ", "ocean/fisheries"],
                "index": 1,
                "tree_hash": "abc",
                "updated": "2026-01-01",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    paths = ["ocean/BBNJ", "ocean/fisheries"]
    body = load_ocean_cursor(cfg, paths)
    assert current_ocean_path(body) == "ocean/fisheries"
    assert (cfg.state_dir / "ocean-twenty-cursor.json").is_file()
    assert not legacy.is_file()


def test_plan_ocean_sync_creates_with_recent_activity(cfg, monkeypatch):
    from paperful.twenty import apply_sync_actions, ocean_sync_stamp, plan_ocean_sync
    from paperful.zot import CreatorPerson

    monkeypatch.setenv("TWENTY_API_KEY", "test-key")
    cfg.twenty_enabled = True
    cfg.twenty_base_url = "https://api.twenty.example"
    bodies = []

    def sender(method, url, headers, params, body):
        if method == "GET":
            return {"data": {"people": []}}
        if method == "POST" and url.endswith("/people"):
            bodies.append(body)
            return {
                "data": {
                    "id": "new-1",
                    "name": body["name"],
                    "keywords": body["keywords"],
                }
            }
        if method == "POST" and url.endswith("/notes"):
            return {"data": {"id": "note-1"}}
        return {"data": {"id": "x"}}

    item = make_item(
        creator_people=[
            CreatorPerson(first="Ada", last="Lovelace", display="Ada Lovelace")
        ],
        year=2024,
        title="Newest paper",
        doi="10.1/new",
        first_author="Lovelace",
    )
    planned = plan_ocean_sync(
        cfg, [item], collection="ocean/BBNJ", sender=sender, sleeper=lambda _s: None
    )
    ada = next(row for row in planned if row.name == "Ada Lovelace")
    assert ada.action == "create"
    assert "Newest paper" in ada.recent_activity
    stamp = ocean_sync_stamp()
    apply_sync_actions(
        cfg,
        planned,
        collection="ocean/BBNJ",
        sender=sender,
        sleeper=lambda _s: None,
        tokens=["paperful", "ocean-bbnj", "zotero:ocean-bbnj"],
        stamp=stamp,
        source="paperful-ocean-sync",
    )
    assert bodies[0]["recentActivity"].startswith("Paperful ocean-sync")
    assert "zotero:ocean-bbnj" in bodies[0]["keywords"]
    assert "enrichmentStatus" not in bodies[0]
    assert stamp in bodies[0]["enrichmentModel"]


def test_run_ocean_sync_error_does_not_abort_next_author(cfg, monkeypatch):
    import csv

    from paperful import twenty as twenty_mod
    from paperful.twenty import run_ocean_sync
    from paperful.zot import CreatorPerson

    monkeypatch.setenv("TWENTY_API_KEY", "test-key")
    cfg.twenty_enabled = True
    cfg.twenty_base_url = "https://api.twenty.example"
    real_owned = twenty_mod.owned_emails

    def boom(cfg_inner, items, author):
        if author.name == "Broken Author":
            raise RuntimeError("extract failed")
        return real_owned(cfg_inner, items, author)

    monkeypatch.setattr(twenty_mod, "owned_emails", boom)

    def sender(method, url, headers, params, body):
        if method == "GET":
            return {"data": {"people": []}}
        if method == "POST" and str(url).endswith("/people"):
            return {
                "data": {
                    "id": "new-2",
                    "name": (body or {}).get("name") or {},
                    "keywords": (body or {}).get("keywords") or "",
                }
            }
        return {"data": {"id": "x"}}

    broken = make_item(
        key="BROKEN1",
        creator_people=[
            CreatorPerson(first="Broken", last="Author", display="Broken Author")
        ],
        year=2024,
        title="Bad paper",
        doi="10.1/bad",
        first_author="Author",
    )
    ada = make_item(
        key="ADAOK1",
        creator_people=[
            CreatorPerson(first="Ada", last="Lovelace", display="Ada Lovelace")
        ],
        year=2024,
        title="Newest paper",
        doi="10.1/new",
        first_author="Lovelace",
    )
    rows = run_ocean_sync(
        cfg,
        [broken, ada],
        collection="ocean/BBNJ",
        apply=True,
        sender=sender,
        sleeper=lambda _s: None,
        source="paperful-ocean-sync",
    )
    by_name = {row.name: row for row in rows}
    assert by_name["Broken Author"].action == "error"
    assert "extract failed" in (by_name["Broken Author"].note or "")
    assert by_name["Ada Lovelace"].action == "create"
    assert by_name["Ada Lovelace"].note == "wrote"
    csv_path = cfg.state_dir / "twenty-sync" / "ocean-bbnj.csv"
    with csv_path.open(encoding="utf-8", newline="") as fh:
        table = list(csv.DictReader(fh))
    names = [row["name"] for row in table]
    assert "Broken Author" in names
    assert "Ada Lovelace" in names
    ledger = (cfg.state_dir / "twenty-sync" / "ocean-bbnj.jsonl").read_text(
        encoding="utf-8"
    )
    assert "lovelace" in ledger
    assert "Broken Author" not in ledger


def test_run_ocean_sync_calls_track_and_on_row(cfg, monkeypatch):
    from paperful.twenty import run_ocean_sync
    from paperful.zot import CreatorPerson

    monkeypatch.setenv("TWENTY_API_KEY", "test-key")
    cfg.twenty_enabled = True
    cfg.twenty_base_url = "https://api.twenty.example"

    def sender(method, url, headers, params, body):
        if method == "GET":
            return {"data": {"people": []}}
        return {"data": {"id": "x"}}

    seen: list[str] = []
    ticks: list[tuple[str, int, int]] = []

    def track(rows):
        for row in rows:
            seen.append(row.name)
            yield row

    def on_row(action, n, total):
        ticks.append((action.name, n, total))

    item = make_item(
        creator_people=[
            CreatorPerson(first="Ada", last="Lovelace", display="Ada Lovelace")
        ],
        year=2024,
        title="Newest paper",
        doi="10.1/new",
        first_author="Lovelace",
    )
    run_ocean_sync(
        cfg,
        [item],
        collection="ocean/BBNJ",
        apply=False,
        sender=sender,
        sleeper=lambda _s: None,
        track=track,
        on_row=on_row,
    )
    assert seen == ["Ada Lovelace"]
    assert ticks == [("Ada Lovelace", 1, 1)]
