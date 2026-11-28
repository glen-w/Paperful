"""HTTP requests must not open Zotero's write-authorise dialog."""

from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from ..write_policy import disable_interactive_authorize


class WritePolicyMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        with disable_interactive_authorize():
            return await call_next(request)
