"""Cross-stage cursor under ``state/factory/<id>/cursor.json``."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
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
    if payload.get("status") == "running":
        payload["pid"] = int(payload["pid"]) if payload.get("pid") else os.getpid()
    else:
        payload.pop("pid", None)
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
        raise FactoryCursorError(f"cursor missing keys: {', '.join(sorted(missing))}")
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
        if status == "running":
            payload["pid"] = os.getpid()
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


def is_pid_alive(pid: int) -> bool:
    if int(pid) <= 0:
        return False
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _iso_age_seconds(raw: str) -> float | None:
    txt = (raw or "").strip()
    if not txt:
        return None
    if txt.endswith("Z"):
        txt = txt[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(txt)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return max(0.0, (datetime.now(timezone.utc) - dt).total_seconds())


def reconcile_stale_cursor(
    cfg: Config,
    payload: dict[str, Any],
    *,
    stale_after_s: float = 21600.0,
) -> dict[str, Any]:
    """Transition dead-PID or abandoned legacy ``running`` cursors to ``aborted``."""
    if str(payload.get("status") or "") != "running":
        return payload
    raw_pid = payload.get("pid")
    stale = False
    if raw_pid is not None:
        try:
            stale = not is_pid_alive(int(raw_pid))
        except (TypeError, ValueError):
            stale = True
    else:
        age = _iso_age_seconds(
            str(payload.get("updated_at") or payload.get("created_at") or "")
        )
        stale = age is not None and age >= stale_after_s
    if not stale:
        return payload
    updated = dict(payload)
    updated["status"] = "aborted"
    updated.pop("pid", None)
    notes = list(updated.get("notes") or [])
    if "stale_running_cursor_reconciled" not in notes:
        notes.append("stale_running_cursor_reconciled")
    updated["notes"] = notes
    write_cursor(cfg, updated)
    return updated


def list_factory_runs(
    cfg: Config, *, reconcile: bool = True, limit: int = 50
) -> list[dict[str, Any]]:
    """Return recent factory runs under ``state/factory/`` newest-first."""
    import re as _re

    base = Path(cfg.state_dir) / "factory"
    if not base.is_dir():
        return []
    rows: list[dict[str, Any]] = []
    for sub in sorted(base.iterdir(), key=lambda p: p.name, reverse=True):
        if not sub.is_dir() or not (sub / "cursor.json").is_file():
            continue
        try:
            cur = load_cursor(cfg, sub.name)
        except FactoryCursorError:
            continue
        before_status = str(cur.get("status") or "")
        if reconcile:
            cur = reconcile_stale_cursor(cfg, cur)
        stale_reconciled = (
            before_status == "running" and str(cur.get("status") or "") == "aborted"
        )
        draft_p = sub / "paper" / "draft.md"
        words = 0
        if draft_p.is_file():
            try:
                words = len(
                    _re.findall(
                        r"[A-Za-z0-9']+", draft_p.read_text(encoding="utf-8")
                    )
                )
            except OSError:
                words = 0
        tel_p = sub / "paper" / "telemetry.json"
        elapsed_s: float | None = None
        if tel_p.is_file():
            try:
                tel = json.loads(tel_p.read_text(encoding="utf-8"))
                raw_el = tel.get("total_elapsed_s")
                if raw_el is None:
                    raw_el = tel.get("continue_elapsed_s")
                if raw_el is not None:
                    elapsed_s = float(raw_el)
            except Exception:
                elapsed_s = None
        rows.append(
            {
                "factory_id": str(cur.get("factory_id") or sub.name),
                "status": str(cur.get("status") or ""),
                "stage": str(cur.get("stage") or ""),
                "collection": str(cur.get("collection") or ""),
                "prompt": str(cur.get("prompt") or ""),
                "words": words,
                "elapsed_s": elapsed_s,
                "updated_at": str(cur.get("updated_at") or ""),
                "stale_reconciled": stale_reconciled,
            }
        )
        if limit > 0 and len(rows) >= limit:
            break
    return rows
