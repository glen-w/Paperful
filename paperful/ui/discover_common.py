"""Shared Discover route helpers (no FastAPI registration)."""

from __future__ import annotations

import re

from pathlib import Path

from fastapi.responses import JSONResponse
from starlette.requests import Request

from . import commands
from .context import UiContext


def last_review_token(ui: UiContext, verb: str) -> str:
    for rec in commands.list_commands(ui.cfg, limit=20):
        if rec.get("verb") == verb and rec.get("review_token"):
            return str(rec["review_token"])
    return ""


_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def safe_id(raw: object) -> str:
    """A run id from a form or query string, or ``""`` when it is not one.

    Run ids become folder names under ``state/``. Anything with a path
    separator or ``..`` is treated as missing, which every caller handles.
    """
    text = str(raw or "").strip()
    return text if _ID_RE.match(text) and ".." not in text else ""


def safe_list_name(raw: object, default: str = "") -> str | None:
    """Return a validated authorwatch list name, ``default`` when blank, or
    ``None`` when the value fails ``authorwatch._NAME_RE``.

    List names are reflected into templates and used as directory names, so
    every GET/POST that reads one must go through here before rendering.
    """
    from ..authorwatch import _NAME_RE

    name = str(raw or "").strip()
    if not name:
        return default
    if not _NAME_RE.match(name):
        return None
    return name


MAX_DISCOVER_UPLOAD_BYTES = 40 * 1024 * 1024


def safe_upload_filename(raw: object) -> str | None:
    """A single path segment, or None when the name cannot be stored."""
    name = Path(str(raw or "")).name
    if not name or name in {".", ".."}:
        return None
    if "/" in name or "\\" in name:
        return None
    return name


def oversize_upload(request: Request, cap: int = MAX_DISCOVER_UPLOAD_BYTES):
    """JSON 413 when Content-Length already exceeds ``cap``."""
    raw = (request.headers.get("content-length") or "").strip()
    if raw.isdigit() and int(raw) > cap:
        return JSONResponse(
            {"ok": False, "error": "upload too large"},
            status_code=413,
        )
    return None


def bad_list_name() -> JSONResponse:
    return JSONResponse(
        {
            "ok": False,
            "error": "invalid list name (letters, digits, '.', '_', '-' only)",
        },
        status_code=400,
    )
