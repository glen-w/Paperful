"""Localhost HTTP: JSON capability API plus the server-rendered workbench.

JSON routes (health, doctor, collections, last-run, dry-run refs-gap / ask)
do not write the library. Grab, Attach, and Apply wait for a review token.
Citation-map Add / Find PDF / annotate / Remove are JSON posts: Remove only
trashes items this map created. Optional extra: ``paperful[serve]``.

Trust model: bind loopback only unless ``--allow-remote-bind``. Host must be
loopback (or ``PAPERFUL_ALLOWED_HOSTS``). Same-origin writes only. By default
there is no HTTP auth — anyone who can reach the port can drive
Grab/Attach/Settings. ``PAPERFUL_UI_TOKEN`` / ``--ui-token`` is a bearer
header for API clients, not a browser address bar. Reach a remote machine
through an SSH tunnel or Tailscale to the loopback port. See SECURITY.md.
"""

from __future__ import annotations

import ipaddress
from typing import Any

from . import __version__
from .config import Config

SERVE_HINT = "paperful serve needs FastAPI. Install with: uv sync --extra serve"
REMOTE_BIND_HINT = (
    "Refusing to bind {host!r} (not loopback). "
    "Pass --allow-remote-bind if you intentionally expose the workbench "
    "(no auth by default). PAPERFUL_UI_TOKEN / --ui-token is a bearer header "
    "for clients that can send Authorization or X-Paperful-Token; a browser "
    "address bar cannot. Tunnel to the loopback port (SSH or Tailscale) "
    "instead of pasting a token into a URL."
)


def fastapi_available() -> bool:
    try:
        import fastapi  # noqa: F401
    except ImportError:
        return False
    return True


def create_app(
    cfg: Config,
    *,
    ui_token: str | None = None,
    allowed_hosts: list[str] | None = None,
    test_hooks: bool | None = None,
) -> Any:
    """ASGI app. Import FastAPI only when the extra is installed."""
    import os

    from fastapi import FastAPI

    from .agent_ops import (
        collections_tree,
        doctor_payload,
        last_run,
        run_ask,
        run_refs_gap,
    )

    app = FastAPI(
        title="paperful",
        version=__version__,
        docs_url=None,
        redoc_url=None,
    )

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "version": __version__}

    @app.get("/v1/doctor")
    def doctor() -> list[dict[str, Any]]:
        return doctor_payload(cfg)

    @app.get("/v1/collections")
    def collections() -> dict[str, Any]:
        return collections_tree(cfg)

    @app.get("/v1/runs/last")
    def runs_last() -> dict[str, Any]:
        return {"ok": True, "report": last_run(cfg)}

    @app.post("/v1/refs-gap")
    def refs_gap(body: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = body or {}
        return run_refs_gap(cfg, str(payload.get("collection") or ""))

    @app.post("/v1/ask")
    def ask(body: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = body or {}
        return run_ask(
            cfg,
            str(payload.get("question") or ""),
            str(payload.get("collection") or ""),
            ask_mode=str(payload["ask_mode"]) if payload.get("ask_mode") else None,
        )

    from .ui.app import mount_ui
    from .ui.host_guard import HostGuardMiddleware, extra_hosts_from_env
    from .ui.origin_guard import OriginGuardMiddleware
    from .ui.security_headers import SecurityHeadersMiddleware
    from .ui.token_guard import TokenGuardMiddleware, ui_token_from_env
    from .ui.write_guard import WritePolicyMiddleware

    extras = tuple(allowed_hosts) if allowed_hosts is not None else extra_hosts_from_env()
    if test_hooks is None:
        test_hooks = (os.environ.get("PAPERFUL_TEST_HOOKS") or "").strip() in {
            "1",
            "true",
            "yes",
        }
    app.state.test_hooks = bool(test_hooks)

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(OriginGuardMiddleware)
    app.add_middleware(HostGuardMiddleware, extra_hosts=extras)
    app.add_middleware(WritePolicyMiddleware)
    token = ui_token_from_env() if ui_token is None else ui_token.strip()
    if token:
        # Added last so it runs first: reject unauthenticated requests
        # before any origin or route handling.
        app.add_middleware(TokenGuardMiddleware, token=token)

    mount_ui(app, cfg)

    return app


def is_loopback_bind_host(host: str) -> bool:
    """True for addresses that only accept connections from this machine."""
    raw = (host or "").strip().lower()
    if raw in {"127.0.0.1", "::1", "localhost"}:
        return True
    try:
        return bool(ipaddress.ip_address(raw).is_loopback)
    except ValueError:
        return False


def run_server(
    cfg: Config,
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
    allow_remote_bind: bool = False,
    ui_token: str | None = None,
) -> None:
    if not fastapi_available():
        raise RuntimeError(SERVE_HINT)
    if not is_loopback_bind_host(host) and not allow_remote_bind:
        raise RuntimeError(REMOTE_BIND_HINT.format(host=host))
    import contextlib
    import threading

    import uvicorn

    app = create_app(cfg, ui_token=ui_token)
    from .ui import commands as gui_commands

    if not gui_commands.claim_serve_lock(cfg):
        raise RuntimeError(
            "A workbench is already running in this folder. Stop it, or use "
            "another state directory."
        )

    def warm(fill: Any) -> None:
        with contextlib.suppress(Exception):  # the page itself reports errors
            fill()

    def start_warm() -> None:
        for fill in app.state.warmers:
            threading.Thread(target=warm, args=(fill,), daemon=True).start()

    # On server start, not here: nothing is probed unless the server runs.
    app.router.add_event_handler("startup", start_warm)
    uvicorn.run(app, host=host, port=port)
