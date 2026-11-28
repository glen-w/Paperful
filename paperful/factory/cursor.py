"""Cross-stage cursor under ``state/factory/<id>/cursor.json``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..config import Config
from ..fsio import atomic_write_json
from .schemas import (
    CURSOR_KEYS,
    CURSOR_SCHEMA,
    empty_cursor,
    factory_dir,
    new_factory_id,
    utc_now,
)


class FactoryCursorError(ValueError):
    """Unreadable or stale factory cursor."""


def cursor_path(cfg: Config, factory_id: str) -> Path:
    return factory_dir(cfg, factory_id) / "cursor.json"


def create_run(cfg: Config, *, prompt: str, collection: str) -> dict[str, Any]:
    factory_id = new_factory_id()
    payload = empty_cursor(factory_id=factory_id, prompt=prompt, collection=collection)
    write_cursor(cfg, payload)
    return payload


def write_cursor(cfg: Config, payload: dict[str, Any]) -> Path:
    factory_id = str(payload.get("factory_id") or "")
    if not factory_id:
        raise FactoryCursorError("cursor is missing factory_id")
    payload = dict(payload)
    payload["schema"] = CURSOR_SCHEMA
    payload["updated_at"] = utc_now()
    path = cursor_path(cfg, factory_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(path, payload)
    return path


def load_cursor(cfg: Config, factory_id: str) -> dict[str, Any]:
    path = cursor_path(cfg, factory_id)
    if not path.is_file():
        raise FactoryCursorError(f"no factory run {factory_id}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise FactoryCursorError(f"corrupt cursor {path}") from exc
    if not isinstance(payload, dict):
        raise FactoryCursorError(f"corrupt cursor {path}")
    missing = CURSOR_KEYS - payload.keys()
    if missing:
        raise FactoryCursorError(
            f"cursor missing keys: {', '.join(sorted(missing))}"
        )
    return payload


def set_stage(
    cfg: Config,
    payload: dict[str, Any],
    *,
    stage: str,
    status: str | None = None,
    note: str | None = None,
    paths: dict[str, str] | None = None,
    skipped: str | None = None,
    fingerprint: str | None = None,
) -> dict[str, Any]:
    payload = dict(payload)
    payload["stage"] = stage
    if status is not None:
        payload["status"] = status
    if fingerprint is not None:
        payload["fingerprint"] = fingerprint
    if note:
        notes = list(payload.get("notes") or [])
        notes.append(note)
        payload["notes"] = notes
    if paths:
        merged = dict(payload.get("paths") or {})
        merged.update(paths)
        payload["paths"] = merged
    if skipped:
        skips = list(payload.get("skipped") or [])
        skips.append(skipped)
        payload["skipped"] = skips
    write_cursor(cfg, payload)
    return payload
