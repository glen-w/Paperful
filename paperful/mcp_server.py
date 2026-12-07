"""Thin MCP stdio server over the same JSON channel as ``--format json``.

Read-only tools: ``refs_gap``, ``gaps``, ``snowball_search``, ``snowball_trends``,
``export``, ``proposal_export``, ``ask``, ``precedent``, ``stuff``, ``sr_status``,
``sr_prisma``, ``metrics_show``, ``wiki_list``, and ``wiki_get``. ``collections add`` is CLI-only. Prefer CLI
``--format json``. Refreshing counts is CLI/workbench only.
"""

from __future__ import annotations

import json
import sys
from typing import Any, BinaryIO, TextIO

from .agent_json import dumps
from .agent_ops import (
    run_ask,
    run_export,
    run_gaps,
    run_precedent,
    run_proposal_export,
    run_stuff,
    run_refs_gap,
    run_snowball_search,
    run_snowball_trends,
)
from .config import Config
from . import __version__

PROTOCOL = "2024-11-05"

TOOLS = [
    {
        "name": "refs_gap",
        "description": (
            "Cited works inside collection PDFs that are not in the library. "
            "Always dry-run. Never creates parents."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "collection": {
                    "type": "string",
                    "description": "Collection path, name, or key.",
                }
            },
            "required": ["collection"],
        },
    },
    {
        "name": "gaps",
        "description": (
            "Gap counts for a collection or whole library (missing PDF, DOI, etc.). "
            "Read-only."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "collection": {
                    "type": "string",
                    "description": "Collection path, name, or key.",
                },
                "library": {
                    "type": "boolean",
                    "description": "Use whole library instead of collection.",
                },
            },
        },
    },
    {
        "name": "snowball_search",
        "description": (
            "OpenAlex keyword search dry-run. Writes candidate queue on disk only; "
            "never creates library parents."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "depth": {"type": "integer"},
                "year_from": {"type": "integer"},
                "year_to": {"type": "integer"},
                "prioritize": {
                    "type": "string",
                    "enum": ["popular", "recency", "historical"],
                    "description": (
                        "Hop-0 order. popular is citation count (default). "
                        "Not topical relevance."
                    ),
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "snowball_trends",
        "description": (
            "OpenAlex publication-year counts for a search query or snowball profile. "
            "Read-only; no library writes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "profile": {"type": "string"},
                "year_from": {"type": "integer"},
                "year_to": {"type": "integer"},
            },
        },
    },
    {
        "name": "export",
        "description": (
            "Export scoped library metadata as BibTeX or RIS text in the JSON "
            "envelope. Read-only."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "collection": {"type": "string"},
                "library": {"type": "boolean"},
                "format": {
                    "type": "string",
                    "enum": ["bibtex", "ris"],
                    "description": "Default bibtex.",
                },
            },
        },
    },
    {
        "name": "proposal_export",
        "description": (
            "BibTeX or RIS from a snowball run, watch inbox, or authorwatch inbox "
            "pack under state/."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "pack": {
                    "type": "string",
                    "description": "Run dir, watch dir, authorwatch dir, or .jsonl path.",
                },
                "format": {
                    "type": "string",
                    "enum": ["bibtex", "ris"],
                },
            },
            "required": ["pack"],
        },
    },
    {
        "name": "ask",
        "description": (
            "Answer a question from the on-disk RAG index. Optional ask_mode "
            "simple (default) or advanced (score then answer). Read-only for "
            "the reference manager. Needs rag ingest first."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {"type": "string"},
                "collection": {
                    "type": "string",
                    "description": "Optional mirror collection path.",
                },
                "ask_mode": {
                    "type": "string",
                    "description": "simple or advanced. Omitted uses [rag].ask_mode.",
                },
            },
            "required": ["question"],
        },
    },
    {
        "name": "precedent",
        "description": (
            "Held PDF passages plus OpenAlex works for a phrase. Always dry-run. "
            "Stamps held vs public-metadata-only. Never claims the idea is new."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "collection": {
                    "type": "string",
                    "description": "Optional collection path, name, or key.",
                },
                "year_from": {"type": "integer"},
                "year_to": {"type": "integer"},
                "seed_doi": {
                    "type": "string",
                    "description": "DOI whose similar neighbours join the public list.",
                },
                "held_k": {"type": "integer"},
                "public_k": {"type": "integer"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "stuff",
        "description": (
            "Extra library citations per sentence or outline section from a "
            "mirrored item or local file. Always disk-only. Needs a built RAG "
            "index. Never invents BibTeX or writes the library."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "item": {
                    "type": "string",
                    "description": "Library item key already in the mirror.",
                },
                "file": {
                    "type": "string",
                    "description": "Draft path on disk (mutually exclusive with item).",
                },
                "collection": {
                    "type": "string",
                    "description": "Optional collection path, name, or key.",
                },
                "lane": {
                    "type": "string",
                    "description": "manuscript or outline. Omitted uses [stuff].lane.",
                },
                "k": {
                    "type": "integer",
                    "description": "Extra sources per claim. Omitted uses [stuff].k.",
                },
            },
        },
    },
    {
        "name": "sr_status",
        "description": (
            "Systematic-review counts for one local protocol. Read-only. "
            "No recall percentage and no library write."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"slug": {"type": "string"}},
            "required": ["slug"],
        },
    },
    {
        "name": "sr_prisma",
        "description": (
            "PRISMA 2020 counts and SVG for one local review. Exact counts only."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"slug": {"type": "string"}},
            "required": ["slug"],
        },
    },
    {
        "name": "metrics_show",
        "description": (
            "Cached citation count for one library item key. Read-only; no network. "
            "Refresh with CLI paperful metrics refresh."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "item_key": {
                    "type": "string",
                    "description": "Library item key.",
                }
            },
            "required": ["item_key"],
        },
    },
    {
        "name": "wiki_list",
        "description": (
            "List markdown pages in a collection wiki under state/wiki/. Read-only."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "collection": {
                    "type": "string",
                    "description": "Collection path, name, or key.",
                }
            },
            "required": ["collection"],
        },
    },
    {
        "name": "wiki_get",
        "description": "Read one wiki page body. Read-only. Never writes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "collection": {
                    "type": "string",
                    "description": "Collection path, name, or key.",
                },
                "page": {
                    "type": "string",
                    "description": "Page path such as sources/KEY.md.",
                },
            },
            "required": ["collection", "page"],
        },
    },
]


def _as_binary(stream: TextIO | BinaryIO) -> BinaryIO:
    buf = getattr(stream, "buffer", None)
    if buf is not None:
        return buf
    return stream  # type: ignore[return-value]


def _read_message(stdin: TextIO | BinaryIO) -> dict[str, Any] | None:
    buf = _as_binary(stdin)
    headers: dict[str, str] = {}
    while True:
        line = buf.readline()
        if line == b"" or line == "":
            return None
        if line in (b"\r\n", b"\n", "\r\n", "\n"):
            break
        text = line.decode("utf-8") if isinstance(line, (bytes, bytearray)) else line
        stripped = text.strip()
        if stripped.startswith("{"):
            try:
                return json.loads(stripped)
            except json.JSONDecodeError:
                return None
        if ":" not in text:
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return None
        key, value = text.split(":", 1)
        headers[key.strip().lower()] = value.strip()
    n = int(headers.get("content-length") or "0")
    if n < 1:
        return None
    body = buf.read(n)
    if isinstance(body, str):
        return json.loads(body)
    return json.loads(body.decode("utf-8"))


def _write_message(stdout: TextIO | BinaryIO, payload: dict[str, Any]) -> None:
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    header = f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii")
    buf = _as_binary(stdout)
    buf.write(header + raw)
    buf.flush()


def _result(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _text(payload: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": dumps(payload)}]}


def handle_initialize(req_id: Any) -> dict[str, Any]:
    return _result(
        req_id,
        {
            "protocolVersion": PROTOCOL,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "paperful", "version": __version__},
        },
    )


def handle_tools_list(req_id: Any) -> dict[str, Any]:
    return _result(req_id, {"tools": TOOLS})


def call_refs_gap(cfg: Config, collection: str) -> dict[str, Any]:
    return run_refs_gap(cfg, collection)


def call_ask(
    cfg: Config, question: str, collection: str = "", ask_mode: str | None = None
) -> dict[str, Any]:
    return run_ask(cfg, question, collection, ask_mode=ask_mode)


def call_precedent(cfg: Config, args: dict[str, Any]) -> dict[str, Any]:
    return run_precedent(
        cfg,
        str(args.get("query") or ""),
        collection=str(args.get("collection") or ""),
        year_from=args.get("year_from"),
        year_to=args.get("year_to"),
        seed_doi=str(args.get("seed_doi") or ""),
        held_k=args.get("held_k"),
        public_k=args.get("public_k"),
    )


def call_stuff(cfg: Config, args: dict[str, Any]) -> dict[str, Any]:
    k_raw = args.get("k")
    k = int(k_raw) if k_raw is not None and str(k_raw).strip() != "" else None
    return run_stuff(
        cfg,
        item=str(args.get("item") or ""),
        file_path=str(args.get("file") or ""),
        collection=str(args.get("collection") or ""),
        lane=str(args["lane"]) if args.get("lane") else None,
        k=k,
    )


def call_gaps(
    cfg: Config, collection: str = "", library: bool = False
) -> dict[str, Any]:
    return run_gaps(cfg, collection=collection or None, library=library)


def call_snowball_search(cfg: Config, args: dict[str, Any]) -> dict[str, Any]:
    return run_snowball_search(
        cfg,
        str(args.get("query") or ""),
        depth=args.get("depth"),
        year_from=args.get("year_from"),
        year_to=args.get("year_to"),
        prioritize=args.get("prioritize"),
    )


def call_snowball_trends(cfg: Config, args: dict[str, Any]) -> dict[str, Any]:
    return run_snowball_trends(
        cfg,
        str(args.get("query") or "") or None,
        profile=str(args.get("profile") or "") or None,
        year_from=args.get("year_from"),
        year_to=args.get("year_to"),
    )


def call_sr_status(cfg: Config, slug: str) -> dict[str, Any]:
    from .sr_cmd import review_counts

    return {"slug": slug, "counts": review_counts(cfg, slug)}


def call_wiki_list(cfg: Config, collection: str) -> dict[str, Any]:
    from .agent_json import envelope
    from .wiki.pages import list_pages
    from .wiki.paths import wiki_dir

    coll = collection.strip()
    root = wiki_dir(cfg, coll)
    pages = list_pages(root) if root.is_dir() else []
    return envelope(
        command="wiki status",
        summary={"pages": len(pages), "found": 1 if root.is_dir() else 0},
        items=[{"page": rel} for rel in pages],
        paths={"wiki": str(root)},
        flags={"collection": coll},
        exit_code=0 if root.is_dir() else 1,
    )


def call_wiki_get(cfg: Config, collection: str, page: str) -> dict[str, Any]:
    from .agent_json import envelope
    from .wiki.pages import read_page
    from .wiki.paths import wiki_dir

    coll = collection.strip()
    found = read_page(wiki_dir(cfg, coll), page)
    if found is None:
        return envelope(
            command="wiki show",
            summary={"found": 0},
            items=[],
            flags={"collection": coll, "page": page},
            exit_code=1,
        )
    return envelope(
        command="wiki show",
        summary={"found": 1, "locked": found.locked},
        items=[{"page": found.rel, "body": found.body, "meta": found.meta}],
        flags={"collection": coll, "page": page},
    )


def call_metrics_show(cfg: Config, item_key: str) -> dict[str, Any]:
    from .agent_json import envelope
    from .metrics import cache_path, show_cached

    row = show_cached(cfg, item_key.strip())
    if row is None:
        return envelope(
            command="metrics show",
            summary={"found": 0},
            items=[],
            paths={"cache": str(cache_path(cfg))},
            flags={"item_key": item_key},
            exit_code=1,
        )
    return envelope(
        command="metrics show",
        summary={"found": 1, "cited_by_count": row.get("cited_by_count")},
        items=[row],
        paths={"cache": str(cache_path(cfg))},
        flags={"item_key": item_key},
    )


def call_sr_prisma(cfg: Config, slug: str) -> dict[str, Any]:
    from .sr.prisma import prisma_svg
    from .sr.protocol import load_protocol
    from .sr_cmd import review_counts

    counts = review_counts(cfg, slug)
    protocol = load_protocol(cfg.state_dir, slug)
    return {
        "slug": slug,
        "counts": counts,
        "svg": prisma_svg(counts, title=str(protocol.get("title") or slug)),
    }


def call_export(cfg: Config, args: dict[str, Any]) -> dict[str, Any]:
    return run_export(
        cfg,
        collection=str(args.get("collection") or "") or None,
        library=bool(args.get("library")),
        kind=str(args.get("format") or "bibtex"),
    )


def call_proposal_export(
    cfg: Config, pack: str, kind: str = "bibtex"
) -> dict[str, Any]:
    return run_proposal_export(cfg, pack, kind=kind)


def handle_tools_call(
    cfg: Config, req_id: Any, params: dict[str, Any]
) -> dict[str, Any]:
    name = str(params.get("name") or "")
    args = params.get("arguments") or {}
    if not isinstance(args, dict):
        args = {}
    if name == "refs_gap":
        body = call_refs_gap(cfg, str(args.get("collection") or ""))
    elif name == "gaps":
        body = call_gaps(
            cfg,
            str(args.get("collection") or ""),
            library=bool(args.get("library")),
        )
    elif name == "snowball_search":
        body = call_snowball_search(cfg, args)
    elif name == "snowball_trends":
        body = call_snowball_trends(cfg, args)
    elif name == "export":
        body = call_export(cfg, args)
    elif name == "proposal_export":
        body = call_proposal_export(
            cfg,
            str(args.get("pack") or ""),
            kind=str(args.get("format") or "bibtex"),
        )
    elif name == "ask":
        body = call_ask(
            cfg,
            str(args.get("question") or ""),
            str(args.get("collection") or ""),
            ask_mode=str(args["ask_mode"]) if args.get("ask_mode") else None,
        )
    elif name == "precedent":
        body = call_precedent(cfg, args)
    elif name == "stuff":
        body = call_stuff(cfg, args)
    elif name == "sr_status":
        body = call_sr_status(cfg, str(args.get("slug") or ""))
    elif name == "sr_prisma":
        body = call_sr_prisma(cfg, str(args.get("slug") or ""))
    elif name == "metrics_show":
        body = call_metrics_show(cfg, str(args.get("item_key") or ""))
    elif name == "wiki_list":
        body = call_wiki_list(cfg, str(args.get("collection") or ""))
    elif name == "wiki_get":
        body = call_wiki_get(
            cfg,
            str(args.get("collection") or ""),
            str(args.get("page") or ""),
        )
    else:
        return _error(req_id, -32601, f"unknown tool {name}")
    return _result(req_id, _text(body))


def dispatch(cfg: Config, message: dict[str, Any]) -> dict[str, Any] | None:
    method = str(message.get("method") or "")
    req_id = message.get("id")
    if method == "initialize":
        return handle_initialize(req_id)
    if method == "notifications/initialized":
        return None
    if method == "tools/list":
        return handle_tools_list(req_id)
    if method == "tools/call":
        return handle_tools_call(cfg, req_id, message.get("params") or {})
    if method in {"shutdown", "exit"}:
        return _result(req_id, {}) if req_id is not None else None
    if req_id is None:
        return None
    return _error(req_id, -32601, f"unknown method {method}")


def serve_stdio(
    cfg: Config,
    stdin: TextIO | BinaryIO | None = None,
    stdout: TextIO | BinaryIO | None = None,
) -> None:
    """MCP JSON-RPC over stdio (Content-Length framing, or one JSON object per line)."""
    inn = stdin if stdin is not None else sys.stdin
    out = stdout if stdout is not None else sys.stdout
    while True:
        try:
            message = _read_message(inn)
        except json.JSONDecodeError:
            continue
        if message is None:
            return
        reply = dispatch(cfg, message)
        if reply is not None:
            _write_message(out, reply)
        if str(message.get("method") or "") == "exit":
            return
