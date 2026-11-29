"""Passage-bound manuscript factory. Off until ``[factory].enabled``."""

from __future__ import annotations

from .schemas import (
    BANNER,
    CORPUS_KEYS,
    CORPUS_SCHEMA,
    CURSOR_KEYS,
    CURSOR_SCHEMA,
    OPTION_KEYS,
    OPTION_SCHEMA,
    QUERIES_SCHEMA,
    SELECTION_KEYS,
    SELECTION_SCHEMA,
    factory_dir,
    factory_search_window,
    parse_admit,
    parse_gates,
)

__all__ = [
    "BANNER",
    "CORPUS_KEYS",
    "CORPUS_SCHEMA",
    "CURSOR_KEYS",
    "CURSOR_SCHEMA",
    "OPTION_KEYS",
    "OPTION_SCHEMA",
    "QUERIES_SCHEMA",
    "SELECTION_KEYS",
    "SELECTION_SCHEMA",
    "factory_dir",
    "factory_search_window",
    "parse_admit",
    "parse_gates",
]
