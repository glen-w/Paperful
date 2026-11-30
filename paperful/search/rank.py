"""Build a SearXNG query and rank/filter web hits for grey PDFs."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any
from urllib.parse import urlparse

from ..greyid import registrable_host
from ..playbooks import (
    GreyPlaybook,
    apply_rewrite,
    host_matches,
    looks_like_pdf_url,
    rewrite_playbook_name,
)
from ..snowball.authors import host_of, is_blocked_host

_YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")
_DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+")
_SKIP_TERMS = {"or", "and", "the", "of", "a", "an"}
_DOC_TYPES = (
    "workshop",
    "briefing",
    "report",
    '"policy brief"',
    "submission",
    "statement",
)
_TOPICS = ("BBNJ", '"high seas"', "ABNJ", "ABMT", "PrepCom", "DOALOS")
_FANOUT_MAX = 16
_CLUSTER = 4
_CLUSTER_MAX = 6
_BLOG_PATHS = (
    "/blog",
    "/billet-de-blog",
    "/blog-post",
    "/news",
    "/insight",
    "/commentary",
    "/analysis",
)
_PDF_FILETYPES = frozenset({"pdf", "true", "on", "1"})
_HTML_FILETYPES = frozenset({"none", "both", "html", "off"})


def parse_hosts(raw: str | Sequence[str] | None) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        parts = [p.strip().lower() for p in raw.replace(";", ",").split(",")]
    else:
        parts = [str(p).strip().lower() for p in raw]
    out: list[str] = []
    for part in parts:
        host = part.removeprefix("www.")
        if host and host not in out:
            out.append(host)
    return out


def _person_names(terms: list[str]) -> list[str]:
    bits = [str(t).strip().strip('"') for t in terms if str(t).strip()]
    return [
        b
        for b in bits
        if b[:1].isupper()
        and b.lower() not in _SKIP_TERMS
        and ":" not in b
        and len(b) > 1
    ]


def _host_clusters(
    hosts: list[str], *, size: int = _CLUSTER, limit: int = _CLUSTER_MAX
) -> list[list[str]]:
    clean: list[str] = []
    for host in hosts:
        h = str(host).strip().lower().removeprefix("www.")
        if h and h not in clean:
            clean.append(h)
    groups = [clean[i : i + size] for i in range(0, len(clean), size)]
    return groups[:limit]


def _add_query(out: list[str], query: str) -> None:
    q = (query or "").strip()
    if q and q not in out and len(out) < _FANOUT_MAX:
        out.append(q)


def normalize_filetype(raw: str | None) -> str:
    kind = (raw or "pdf").strip().lower() or "pdf"
    if kind in _PDF_FILETYPES:
        return "pdf"
    if kind in {"both", "all"}:
        return "both"
    if kind in _HTML_FILETYPES:
        return "none"
    return "pdf"


def wants_html(filetype: str | None) -> bool:
    return normalize_filetype(filetype) in {"none", "both"}


def fanout_queries(
    terms: list[str],
    *,
    filetype: str = "pdf",
    hosts: list[str] | None = None,
    playbook_hosts: list[str] | None = None,
) -> list[str]:
    """Primary query plus recall variants (quoted name, grey types, playbook sites)."""
    allow = list(hosts or [])
    kind = normalize_filetype(filetype)
    out: list[str] = []
    primary = "pdf" if kind in {"pdf", "both"} else "none"
    _add_query(out, build_query(terms, filetype=primary, hosts=allow or None))
    if kind == "both":
        _add_query(out, build_query(terms, filetype="none", hosts=allow or None))
    names = _person_names(terms)
    quoted = f'"{names[0]} {names[1]}"' if len(names) >= 2 else ""
    if quoted:
        last = names[1]
        _add_query(out, build_query([quoted], filetype=primary, hosts=None))
        types = "(" + " OR ".join(_DOC_TYPES) + ")"
        _add_query(out, build_query([quoted, types], filetype=primary, hosts=None))
        topics = "(" + " OR ".join(_TOPICS) + ")"
        _add_query(out, build_query([quoted, topics], filetype=primary, hosts=None))
        _add_query(out, build_query([last, types], filetype=primary, hosts=None))
        _add_query(out, build_query([last, topics], filetype=primary, hosts=None))
    if allow:
        _add_query(out, build_query(terms, filetype=primary, hosts=None))
    if kind == "pdf":
        _add_query(out, build_query(terms, filetype="none", hosts=None))
    cluster_src = list(allow)
    for host in playbook_hosts or []:
        h = str(host).strip().lower().removeprefix("www.")
        if h and h not in cluster_src:
            cluster_src.append(h)
    seed = [quoted] if quoted else [str(t).strip() for t in terms if str(t).strip()]
    if seed and cluster_src:
        for group in _host_clusters(cluster_src):
            _add_query(out, build_query(seed, filetype=primary, hosts=group))
            if kind == "both":
                _add_query(out, build_query(seed, filetype="none", hosts=group))
    return out


def build_query(
    terms: list[str], *, filetype: str = "pdf", hosts: list[str] | None = None
) -> str:
    bits = [str(t).strip() for t in terms if str(t).strip()]
    q = " ".join(bits).strip()
    kind = normalize_filetype(filetype)
    if kind == "pdf" and "filetype:" not in q.lower():
        q = f"{q} filetype:pdf".strip()
    if hosts:
        sites = " OR ".join(f"site:{h}" for h in hosts)
        q = f"{q} ({sites})".strip()
    return q


def year_from_text(*parts: str) -> int | None:
    for part in parts:
        match = _YEAR_RE.search(part or "")
        if match:
            year = int(match.group(1))
            if 1900 <= year <= 2100:
                return year
    return None


def doi_from_text(*parts: str) -> str:
    for part in parts:
        match = _DOI_RE.search(part or "")
        if match:
            return match.group(0).rstrip(").,;")
    return ""


def _author_token(query: str) -> str:
    words = [w.strip("\"'") for w in (query or "").split() if w.strip("\"'")]
    skip = {"or", "and", "the", "of", "filetype:pdf", "site:"}
    names = [
        w for w in words if w.lower() not in skip and w[:1].isupper() and len(w) > 2
    ]
    return names[-1] if names else ""


def score_hit(
    url: str,
    *,
    title: str = "",
    query: str = "",
    playbooks: list[GreyPlaybook] | None = None,
) -> tuple[int, str, str]:
    """Return (score, playbook name, rewritten url). Negative score means drop."""
    host = host_of(url)
    if is_blocked_host(host) or not registrable_host(url):
        return -1, "", url
    books = list(playbooks or [])
    rewritten = apply_rewrite(url, books) or url
    playbook = rewrite_playbook_name(url, books) or ""
    if not playbook:
        for pb in books:
            if host_matches(host, pb.hosts):
                playbook = pb.name
                break
    score = 0
    if looks_like_pdf_url(rewritten) or looks_like_pdf_url(url):
        score += 40
    if rewritten != url and looks_like_pdf_url(rewritten):
        score += 20
    if playbook:
        score += 25
    token = _author_token(query)
    if token and token.lower() in (url + " " + title).lower():
        score += 10
    path = (urlparse(url).path or "").lower()
    if "/publications/" in path or "/documents/" in path or "/resources/" in path:
        score += 5
    if looks_like_blog_path(path):
        score += 8
    return score, playbook, rewritten


def looks_like_blog_path(path: str) -> bool:
    low = (path or "").lower()
    return any(tok in low for tok in _BLOG_PATHS)


def item_type_for_hit(*, kind: str, url: str) -> str:
    if looks_like_pdf_url(url) or kind == "pdf":
        return "report"
    path = (urlparse(url).path or "").lower()
    if looks_like_blog_path(path):
        return "blogPost"
    return "webpage"


def playbook_hosts(cfg: Any) -> list[str]:
    out: list[str] = []
    for pb in getattr(cfg, "grey_playbooks", None) or []:
        for host in getattr(pb, "hosts", ()) or ():
            h = str(host).strip().lower().removeprefix("www.")
            if h and h not in out:
                out.append(h)
    return out


def auto_hosts_for(cfg: Any) -> list[str]:
    extra = parse_hosts(getattr(cfg, "search_auto_hosts", None) or ())
    out = playbook_hosts(cfg)
    for host in extra:
        if host not in out:
            out.append(host)
    return out


def host_is_auto(url: str, auto: list[str]) -> bool:
    return host_allowed(url, auto) if auto else False


def keep_landing(
    *,
    playbook: str,
    allow: list[str],
    filetype: str,
    auto: bool,
) -> bool:
    if playbook or allow or auto:
        return True
    return wants_html(filetype)


def host_allowed(url: str, allow: list[str]) -> bool:
    if not allow:
        return True
    host = (host_of(url) or "").lower()
    return any(host == a or host.endswith("." + a) or a in host for a in allow)
