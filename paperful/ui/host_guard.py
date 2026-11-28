"""Reject requests whose Host is not loopback (stops DNS rebinding)."""

from __future__ import annotations

import os
from collections.abc import Sequence

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

ALLOWED_HOSTS_ENV = "PAPERFUL_ALLOWED_HOSTS"
EXEMPT_PATHS = frozenset({"/health"})
LOOPBACK_NAMES = frozenset({"localhost", "127.0.0.1", "::1"})


def hostname_of(header: str) -> str:
    """Host header without port. ``[::1]:8765`` → ``::1``."""
    raw = (header or "").strip().lower()
    if not raw:
        return ""
    if raw.startswith("["):
        end = raw.find("]")
        if end != -1:
            return raw[1:end]
        return raw.strip("[]")
    if raw.count(":") == 1:
        return raw.rsplit(":", 1)[0]
    return raw


def extra_hosts_from_env() -> tuple[str, ...]:
    raw = (os.environ.get(ALLOWED_HOSTS_ENV) or "").strip()
    if not raw:
        return ()
    return tuple(part.strip().lower() for part in raw.split(",") if part.strip())


def host_allowed(header: str, extra: Sequence[str] = ()) -> bool:
    """True when Host is loopback or on the explicit extra list."""
    name = hostname_of(header)
    if name in LOOPBACK_NAMES:
        return True
    extras = {item.strip().lower() for item in extra if str(item).strip()}
    if not extras:
        return False
    full = (header or "").strip().lower()
    return name in extras or full in extras


class HostGuardMiddleware(BaseHTTPMiddleware):
    """400 unless Host is loopback or an explicit extra name."""

    def __init__(
        self,
        app,  # noqa: ANN001 - Starlette app type
        extra_hosts: Sequence[str] = (),
    ) -> None:
        super().__init__(app)
        self._extra = tuple(
            h.strip().lower() for h in extra_hosts if str(h).strip()
        )

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path in EXEMPT_PATHS:
            return await call_next(request)
        extra = self._extra or extra_hosts_from_env()
        if host_allowed(request.headers.get("host") or "", extra):
            return await call_next(request)
        return JSONResponse(
            {"ok": False, "error": "unknown host"},
            status_code=400,
        )
