"""Bibliography and in-text citation checkers."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

import httpx

from ..config import Config
from ..peer_review import Finding, make_finding
from ..peer_review_extract import ExtractedDoc, loc_of_span
from ..identity import LibraryFingerprint
from ..refs_gap import aggregate_citations
from ..resolve import DOI_RE, normalize_doi
from ..snowball.bibliography import parse_bibliography_entries
from ..zot import Item
from ._common import _AUTHOR_YEAR, _NUM_CITE, _split_body_biblio

_NARRATIVE_CITE = re.compile(
    r"\b((?:[A-Z]{2,12})|(?:[A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,4}))\s+\((\d{4}[a-z]?)"
)
_VOL_ISSUE = re.compile(r"\b\d+\s*\(\d+\)")
_VOL_WORD = re.compile(r"\b(?:vol(?:ume)?|iss(?:ue)?)\.?\s*\d+", re.I)
_PAGES = re.compile(r"(?<!\d)\d{1,4}\s*[-–]\s*\d{1,4}(?!\d)")
_STOP_WORDS = frozenset({"on", "of", "the", "for", "and", "a", "an", "in", "to"})


def _bibliography_and_cites(
    cfg: Config,
    doc: ExtractedDoc,
    item: Item | None,
    scope_items: list[Item],
    offline: bool,
    client: httpx.Client | None,
    on_status: Callable[[str], None] | None = None,
) -> list[Finding]:
    out: list[Finding] = []
    body, biblio = _split_body_biblio(doc.text)
    entries = parse_bibliography_entries(doc.text)
    dois: list[str] = []
    for entry in entries:
        doi = normalize_doi(entry.get("doi")) or ""
        if doi:
            dois.append(doi)
    for match in DOI_RE.finditer(biblio or doc.text):
        doi = normalize_doi(match.group(1))
        if doi and doi not in dois:
            dois.append(doi)
            entries.append(
                {"doi": doi, "title": "", "year": None, "raw": match.group(0)}
            )

    in_text_nums = _in_text_numbers(body)
    biblio_nums = _biblio_numbers(biblio or doc.text)
    if in_text_nums or biblio_nums:
        missing = sorted(in_text_nums - biblio_nums)
        unused = sorted(biblio_nums - in_text_nums)
        if missing:
            out.append(
                make_finding(
                    code="cite_not_in_bibliography",
                    severity="warn",
                    detail=f"In-text numeric cites with no bibliography row: {', '.join(map(str, missing[:20]))}.",
                    quote=f"[{missing[0]}]" if missing else "",
                    loc=loc_of_span(doc, f"[{missing[0]}]") if missing else "",
                    source="rule",
                )
            )
        if unused:
            out.append(
                make_finding(
                    code="bibliography_not_cited",
                    severity="info",
                    detail=f"Bibliography numbers not cited in-text: {', '.join(map(str, unused[:20]))}.",
                    source="rule",
                )
            )
    else:
        out.extend(_author_year_hygiene(doc, body, biblio))
        out.extend(_cite_author_form(doc, body, biblio))
    out.extend(_incomplete_doi_entries(doc, entries))

    years = [e.get("year") for e in entries if isinstance(e.get("year"), int)]
    item_year = getattr(item, "year", None) if item is not None else None
    if years and item_year:
        age_cut = cfg.peer_review_cite_age_years
        old = [y for y in years if item_year - int(y) >= age_cut]
        newest = max(years)
        if old:
            out.append(
                make_finding(
                    code="citation_age",
                    severity="info",
                    detail=(
                        f"{len(old)}/{len(years)} bibliography years are ≥{age_cut} years "
                        f"before the item year {item_year}."
                    ),
                    source="rule",
                )
            )
        if newest and item_year - int(newest) >= max(3, age_cut // 2):
            out.append(
                make_finding(
                    code="citation_newest_age",
                    severity="info",
                    detail=f"Newest bibliography year is {newest}; item year is {item_year}.",
                    source="rule",
                )
            )

    if scope_items:
        fp = LibraryFingerprint.from_items(scope_items)
        refs = aggregate_citations([("doc", entries)], fp)
        missing_lib = [r for r in refs if r.doi and not r.already_exists]
        if missing_lib:
            sample = ", ".join(r.doi for r in missing_lib[:8])
            out.append(
                make_finding(
                    code="cited_not_in_library",
                    severity="info",
                    detail=f"{len(missing_lib)} cited DOI(s) not in the scoped library. e.g. {sample}",
                    source="rule",
                )
            )

    if not offline and client is not None:
        out.extend(
            _cited_work_status(cfg, client, dois, entries, item, on_status=on_status)
        )
    elif dois:
        out.append(
            make_finding(
                code="doi_status_skipped_offline",
                severity="info",
                detail="Crossref/OpenAlex cite checks skipped (offline).",
                source="rule",
            )
        )
    return out


def _in_text_numbers(body: str) -> set[int]:
    found: set[int] = set()
    for m in _NUM_CITE.finditer(body or ""):
        for part in re.split(r"[,]", m.group(1)):
            part = part.strip()
            if not part:
                continue
            if "-" in part or "–" in part:
                a, b = re.split(r"[-–]", part, maxsplit=1)
                try:
                    lo, hi = int(a.strip()), int(b.strip())
                except ValueError:
                    continue
                found.update(range(lo, hi + 1))
            else:
                try:
                    found.add(int(part))
                except ValueError:
                    continue
    return found


def _author_year_hygiene(doc: ExtractedDoc, body: str, biblio: str) -> list[Finding]:
    cites = list(_AUTHOR_YEAR.finditer(body or ""))
    if not cites:
        return []
    hay = (biblio or "").lower()
    missing: list[str] = []
    for m in cites:
        surname = m.group(1).split()[0]
        year = m.group(2)
        if surname.lower() not in hay or year[:4] not in hay:
            missing.append(m.group(0))
    if not missing:
        return []
    sample = missing[0]
    return [
        make_finding(
            code="cite_not_in_bibliography",
            severity="warn",
            loc=loc_of_span(doc, sample),
            quote=sample,
            detail=f"Author-year cite(s) with no matching bibliography surname/year: {', '.join(missing[:8])}.",
            source="rule",
        )
    ]


def _corporate_initials(raw: str) -> str:
    head = (raw or "").split("(")[0].split(".")[0]
    words = re.findall(r"[A-Za-z]+", head)
    letters = [
        w[0].upper()
        for w in words
        if w.lower() not in _STOP_WORDS and w[:1].isupper()
    ]
    return "".join(letters)


def _cite_author_form(doc: ExtractedDoc, body: str, biblio: str) -> list[Finding]:
    lines = [ln.strip() for ln in (biblio or "").splitlines() if ln.strip()]
    if not lines:
        return []
    out: list[Finding] = []
    seen: set[str] = set()
    for m in _NARRATIVE_CITE.finditer(body or ""):
        token = m.group(1).strip()
        year = m.group(2)[:4]
        key = f"{token}|{year}"
        if key in seen:
            continue
        seen.add(key)
        year_lines = [ln for ln in lines if year in ln]
        if not year_lines:
            continue
        if token.isupper() and 2 <= len(token) <= 12:
            for ln in year_lines:
                head = re.split(r"https?://", ln, maxsplit=1)[0]
                initials = _corporate_initials(head)
                if initials == token and not re.search(
                    rf"\b{re.escape(token)}\b", head, re.I
                ):
                    out.append(
                        make_finding(
                            code="cite_author_form",
                            severity="info",
                            loc=loc_of_span(doc, m.group(0)),
                            quote=m.group(0),
                            detail=(
                                f"In-text {token} ({year}) matches a bibliography "
                                "corporate author by initials; align the author string."
                            ),
                            source="rule",
                        )
                    )
                    break
        elif " " in token:
            prefix = token.lower()
            for ln in year_lines:
                low = ln.lower()
                if low.startswith(prefix) and len(low) > len(prefix) + 4:
                    rest = ln[len(token) :].lstrip(" ,")
                    if rest[:1].islower() or rest[:1] in {",", "("}:
                        continue
                    if rest[:3].lower() in {"for", "of ", "on "}:
                        out.append(
                            make_finding(
                                code="cite_author_form",
                                severity="info",
                                loc=loc_of_span(doc, m.group(0)),
                                quote=m.group(0),
                                detail=(
                                    f"In-text {token!r} is a short form of a longer "
                                    "corporate author in the bibliography."
                                ),
                                source="rule",
                            )
                        )
                        break
        if len(out) >= 8:
            break
    return out


def _incomplete_doi_entries(
    doc: ExtractedDoc, entries: list[dict[str, Any]]
) -> list[Finding]:
    samples: list[str] = []
    n = 0
    for entry in entries:
        doi = str(entry.get("doi") or "").strip()
        raw = str(entry.get("raw") or "")
        if not doi or not raw:
            continue
        if _VOL_ISSUE.search(raw) or _VOL_WORD.search(raw) or _PAGES.search(raw):
            continue
        n += 1
        title = str(entry.get("title") or doi)
        if len(samples) < 8:
            samples.append(title[:80] or doi)
    if not n:
        return []
    extra = "" if n <= 8 else "+"
    return [
        make_finding(
            code="bibliography_incomplete",
            severity="info",
            detail=(
                f"{n}{extra} journal/book reference(s) with a DOI omit volume, issue, "
                f"or page numbers (e.g. {'; '.join(samples[:3])})."
            ),
            source="rule",
        )
    ]


def _biblio_numbers(biblio: str) -> set[int]:
    found: set[int] = set()
    for m in re.finditer(r"(?m)^\s*\[(\d+)\]", biblio or ""):
        found.add(int(m.group(1)))
    if not found:
        for m in re.finditer(r"(?m)^\s*(\d+)\.\s", biblio or ""):
            found.add(int(m.group(1)))
    return found


def _cited_work_status(
    cfg: Config,
    client: httpx.Client,
    dois: list[str],
    entries: list[dict[str, Any]],
    item: Item | None,
    on_status: Callable[[str], None] | None = None,
) -> list[Finding]:
    from ..screen import lookup_doi_status

    say = on_status or (lambda _msg: None)
    out: list[Finding] = []
    from ..resolve import IdentifierCache

    vor_cache = IdentifierCache()
    authors = (
        [s.lower() for s in (getattr(item, "creator_surnames", None) or [])]
        if item
        else []
    )
    self_hits = 0
    resolved = 0
    cap = min(len(dois), 80)
    if cap:
        extra = f" of {len(dois)}" if len(dois) > cap else ""
        say(f"Cited-work status: 0/{cap}{extra} DOI(s) at Crossref/OpenAlex")
    for i, doi in enumerate(dois[:80], start=1):
        if i == 1 or i % 10 == 0 or i == cap:
            say(f"Cited-work status: {i}/{cap} DOI(s)")
        codes = lookup_doi_status(client, cfg, doi, refresh=False)
        if "retracted" in codes:
            out.append(
                make_finding(
                    code="cited_retracted",
                    severity="major",
                    detail=f"Bibliography DOI {doi} has Crossref/OpenAlex status retracted.",
                    quote=doi,
                    source="crossref",
                )
            )
        elif "withdrawn" in codes:
            out.append(
                make_finding(
                    code="cited_withdrawn",
                    severity="warn",
                    detail=f"Bibliography DOI {doi} has Crossref/OpenAlex status withdrawn.",
                    quote=doi,
                    source="crossref",
                )
            )
        elif "expression_of_concern" in codes:
            out.append(
                make_finding(
                    code="cited_expression_of_concern",
                    severity="warn",
                    detail=(
                        f"Bibliography DOI {doi} has Crossref/OpenAlex status "
                        "expression_of_concern."
                    ),
                    quote=doi,
                    source="crossref",
                )
            )
        year, surnames, unresolved, print_year, online_year = _crossref_work(
            client, cfg, doi
        )
        if unresolved:
            out.append(
                make_finding(
                    code="unresolved_doi",
                    severity="warn",
                    detail=f"DOI did not resolve at Crossref: {doi}",
                    quote=doi,
                    source="crossref",
                )
            )
            continue
        resolved += 1
        if authors and surnames and any(a in surnames for a in authors):
            self_hits += 1
        if year and item is not None and item.year:
            # fill missing bibliography years for age (already handled if parsed)
            pass
        vor = _preprint_vor_finding(client, cfg, doi, cache=vor_cache)
        if vor is not None:
            out.append(vor)
        if (
            print_year
            and online_year
            and print_year != online_year
        ):
            entry_year = None
            for e in entries:
                if normalize_doi(e.get("doi")) != doi:
                    continue
                entry_year = e.get("year")
                if not isinstance(entry_year, int):
                    raw = str(e.get("raw") or "")
                    ym = re.search(r"\b((?:19|20)\d{2})\b", raw)
                    if ym:
                        entry_year = int(ym.group(1))
                break
            if entry_year in {print_year, online_year}:
                out.append(
                    make_finding(
                        code="bibliography_year_dual",
                        severity="info",
                        quote=doi,
                        detail=(
                            f"DOI {doi} has online year {online_year} and print year "
                            f"{print_year}; the bibliography year {entry_year} matches "
                            "only one of them."
                        ),
                        source="crossref",
                    )
                )
    if resolved and authors:
        rate = self_hits / max(1, resolved)
        out.append(
            make_finding(
                code="self_citation",
                severity="info",
                detail=f"Author-surname overlap on {self_hits}/{resolved} resolved cited works ({rate:.0%}).",
                source="openalex",
            )
        )
    return out


def _year_from_crossref(msg: dict[str, Any], key: str) -> int | None:
    parts = ((msg.get(key) or {}).get("date-parts") or [[]])[0]
    if not parts:
        return None
    try:
        return int(parts[0])
    except (TypeError, ValueError):
        return None


def _crossref_work(
    client: httpx.Client, cfg: Config, doi: str
) -> tuple[int | None, set[str], bool, int | None, int | None]:
    cleaned = normalize_doi(doi) or doi
    empty: set[str] = set()
    try:
        params = {"mailto": cfg.email} if cfg.email else None
        resp = client.get(
            "https://api.crossref.org/works/" + quote(cleaned, safe="/()"),
            params=params,
            timeout=20,
        )
    except httpx.HTTPError:
        return None, empty, False, None, None
    if resp.status_code == 404:
        return None, empty, True, None, None
    if resp.status_code != 200:
        return None, empty, False, None, None
    try:
        msg = resp.json().get("message") or {}
    except ValueError:
        return None, empty, False, None, None
    print_year = _year_from_crossref(msg, "published-print")
    online_year = _year_from_crossref(msg, "published-online")
    issued = _year_from_crossref(msg, "issued")
    year = print_year or online_year or issued
    surnames: set[str] = set()
    for author in msg.get("author") or []:
        if isinstance(author, dict) and author.get("family"):
            surnames.add(str(author["family"]).lower())
    return year, surnames, False, print_year, online_year


def _preprint_vor_finding(
    client: httpx.Client,
    cfg: Config,
    doi: str,
    *,
    cache: Any,
) -> Finding | None:
    from ..resolve import is_preprint_doi, normalize_doi, version_link

    key = normalize_doi(doi) or ""
    if not key or not is_preprint_doi(key):
        return None
    try:
        link = version_link(client, key, cfg.email, cache)
    except Exception:
        return None
    if link is None:
        return None
    published = normalize_doi(getattr(link, "published_doi", None)) or ""
    if not published or published == key:
        return None
    source = str(getattr(link, "source", "") or "crossref")
    return make_finding(
        code="cited_preprint_has_vor",
        severity="warn",
        detail=(
            f"Bibliography preprint {key} has a published version {published} "
            f"({source}). Flag to review; the cite key is unchanged."
        ),
        quote=key,
        source=source,
    )
