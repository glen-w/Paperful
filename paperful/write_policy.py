"""Whether Zotero may pop its write-authorise dialog.

CLI may prompt. HTTP requests must not: a workbench call would otherwise
open Zotero's permission window for whoever is at the keyboard.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_interactive_authorize: ContextVar[bool] = ContextVar(
    "paperful_interactive_authorize", default=True
)


def interactive_authorize_allowed() -> bool:
    return _interactive_authorize.get()


@contextmanager
def disable_interactive_authorize() -> Iterator[None]:
    token = _interactive_authorize.set(False)
    try:
        yield
    finally:
        _interactive_authorize.reset(token)
