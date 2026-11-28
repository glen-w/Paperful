"""GUI command ledger and review tokens."""

from __future__ import annotations

import json
import re
import secrets
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

import logging

from ..config import Config

log = logging.getLogger(__name__)

TERMINAL_STATUSES = frozenset({"done", "failed"})


def _envelope_failed(rec: dict[str, Any]) -> tuple[bool, str]:
    result = rec.get("result")
    if not isinstance(result, dict):
        return False, ""
    if result.get("ok") is False:
        return True, str(result.get("error") or result.get("message") or "")
    exit_code = result.get("exit")
    if exit_code is None:
        return False, ""
    try:
        if int(exit_code) != 0:
            return True, str(result.get("error") or f"exit {exit_code}")
    except (TypeError, ValueError):
        return False, ""
    return False, ""


# secrets.token_urlsafe charset; reject path separators / traversal.
_REVIEW_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{8,128}$")

MAX_QUEUED_JOBS = 20

# Held FileLock objects so the OS lock lasts for this process.
_serve_locks: dict[str, object] = {}


class QueueBusyError(RuntimeError):
    """The in-memory GUI queue is full; nothing was recorded."""

# Called with the terminal record after every job (done or failed). Used to
# drop page caches that the job may have invalidated.
_finish_hooks: list[Callable[[dict[str, Any]], None]] = []


def register_finish_hook(fn: Callable[[dict[str, Any]], None]) -> None:
    if fn not in _finish_hooks:
        _finish_hooks.append(fn)


def _run_finish_hooks(rec: dict[str, Any]) -> None:
    for fn in list(_finish_hooks):
        try:
            fn(rec)
        except Exception:  # pragma: no cover - hooks must never break a job
            log.exception("GUI finish hook failed")


_watch_lock = threading.Lock()
_watch_cond = threading.Condition(_watch_lock)

_worker_lock = threading.Lock()
_worker_started = False
_queue: list[tuple[str, Callable[[], None]]] = []
_queue_cond = threading.Condition(_worker_lock)


def _commands_dir(cfg: Config) -> Path:
    d = cfg.state_dir / "gui" / "commands"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _reviews_dir(cfg: Config) -> Path:
    d = cfg.state_dir / "gui" / "reviews"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _atomic_write(path: Path, data: dict[str, Any]) -> None:
    from ..fsio import atomic_write_text

    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def write_command(cfg: Config, record: dict[str, Any]) -> None:
    path = _commands_dir(cfg) / f"{record['id']}.json"
    _atomic_write(path, record)
    with _watch_cond:
        _watch_cond.notify_all()


def wait_command_change(*, timeout: float) -> bool:
    """Block until any command record is written, or timeout. Returns False on timeout."""
    with _watch_cond:
        return _watch_cond.wait(timeout=timeout)


def iter_command_status_events(cfg: Config, cmd_id: str):
    """Yield SSE frames for command status until terminal or missing record."""

    def frame(rec: dict[str, Any]) -> str:
        payload = json.dumps({"ok": True, **rec}, ensure_ascii=False)
        return f"event: status\ndata: {payload}\n\n"

    last_payload: str | None = None
    while True:
        rec = read_command(cfg, cmd_id)
        if rec is None:
            return
        payload = json.dumps({"ok": True, **rec}, ensure_ascii=False)
        if payload != last_payload:
            last_payload = payload
            yield frame(rec)
            if rec.get("status") in TERMINAL_STATUSES:
                return
        if not wait_command_change(timeout=15.0):
            yield ": ping\n\n"


_COMMAND_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def read_command(cfg: Config, cmd_id: str) -> dict[str, Any] | None:
    # Ids arrive from ``?run=`` on every page: never let one name a path.
    if not _COMMAND_ID_RE.match(cmd_id or ""):
        return None
    path = _commands_dir(cfg) / f"{cmd_id}.json"
    try:
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def list_commands(cfg: Config, limit: int = 50) -> list[dict[str, Any]]:
    """Newest first. Prefer the record's ``created`` time over file mtime.

    Several commands written in the same second share an mtime, so mtime
    order is not a reliable "latest job" order.
    """
    d = _commands_dir(cfg)
    loaded: list[tuple[float, float, dict[str, Any]]] = []
    for path in d.glob("*.json"):
        try:
            rec = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if not isinstance(rec, dict):
            continue
        try:
            created = float(rec.get("created"))
        except (TypeError, ValueError):
            created = path.stat().st_mtime
        loaded.append((created, path.stat().st_mtime, rec))
    loaded.sort(key=lambda row: (row[0], row[1]), reverse=True)
    return [row[2] for row in loaded[:limit]]


ORPHAN_ERROR = "server restarted before this job finished"


def claim_serve_lock(cfg: Config) -> bool:
    """True when this process owns the workbench for ``cfg.state_dir``.

    A second process that shares ``state/`` must not mark the first's jobs
    failed or start another worker.
    """
    from filelock import FileLock, Timeout

    from ..fsio import lock_path

    key = str(cfg.state_dir.resolve())
    if key in _serve_locks:
        return True
    lock = FileLock(str(lock_path(cfg.state_dir, "gui-serve")), timeout=0)
    try:
        lock.acquire()
    except Timeout:
        return False
    _serve_locks[key] = lock
    return True


def prepare_gui_runtime(cfg: Config, *, owned: bool | None = None) -> bool:
    """Claim the serve lock and reconcile leftovers when this process owns it."""
    if owned is None:
        owned = claim_serve_lock(cfg)
    if owned:
        reconcile_orphans(cfg)
    return owned


def reconcile_orphans(cfg: Config) -> int:
    """Mark records left ``queued``/``running`` by a previous process as failed.

    The work queue is in-memory; after a restart nothing will ever pick those
    jobs up, and the workbench would otherwise poll them forever. Call once at
    mount time, before the worker thread accepts new work.
    """
    fixed = 0
    for path in _commands_dir(cfg).glob("*.json"):
        try:
            rec = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(rec, dict) or rec.get("status") in TERMINAL_STATUSES:
            continue
        rec["status"] = "failed"
        rec["error"] = ORPHAN_ERROR
        rec["finished"] = time.time()
        _atomic_write(path, rec)
        fixed += 1
    if fixed:
        log.warning("GUI: marked %d orphaned job(s) as failed", fixed)
    return fixed


def _ensure_worker() -> None:
    global _worker_started
    with _worker_lock:
        if _worker_started:
            return
        _worker_started = True
        thread = threading.Thread(
            target=_worker_loop, name="paperful-gui-worker", daemon=True
        )
        thread.start()


def _worker_loop() -> None:
    while True:
        with _queue_cond:
            while not _queue:
                _queue_cond.wait()
            cmd_id, fn = _queue.pop(0)
        try:
            fn()
        except Exception:
            log.exception("GUI job worker failed for %s", cmd_id)


def enqueue(
    cfg: Config,
    verb: str,
    fn: Callable[[str], None],
    *,
    args: dict[str, Any] | None = None,
) -> str:
    """Enqueue work; fn receives command id and must update the command record."""
    _ensure_worker()
    cmd_id = uuid.uuid4().hex[:12]
    record = {
        "id": cmd_id,
        "verb": verb,
        "status": "queued",
        "review_token": "",
        "error": "",
        "report_path": "",
        "created": time.time(),
    }
    if args:
        record["args"] = args

    def _run() -> None:
        rec = read_command(cfg, cmd_id) or record
        rec["status"] = "running"
        rec["started"] = time.time()
        write_command(cfg, rec)
        try:
            fn(cmd_id)
            rec = read_command(cfg, cmd_id) or rec
            failed, why = _envelope_failed(rec)
            if rec.get("status") == "running":
                if failed:
                    rec["status"] = "failed"
                    if why and not rec.get("error"):
                        rec["error"] = why
                else:
                    rec["status"] = "done"
            rec["finished"] = time.time()
            write_command(cfg, rec)
        except Exception as exc:
            rec = read_command(cfg, cmd_id) or rec
            rec["status"] = "failed"
            rec["error"] = str(exc)
            rec["finished"] = time.time()
            write_command(cfg, rec)
        _run_finish_hooks(rec)

    with _queue_cond:
        if len(_queue) >= MAX_QUEUED_JOBS:
            raise QueueBusyError(f"too many queued jobs (max {MAX_QUEUED_JOBS})")
        write_command(cfg, record)
        _queue.append((cmd_id, _run))
        _queue_cond.notify()
    return cmd_id


def create_review_token(
    cfg: Config,
    *,
    verb: str,
    collection: str,
    preset: str,
    keys: list[str],
    fingerprint: str,
    command_id: str,
    flags: dict[str, Any] | None = None,
) -> str:
    token = secrets.token_urlsafe(16)
    data = {
        "token": token,
        "verb": verb,
        "collection": collection,
        "preset": preset,
        "keys": sorted(keys),
        "fingerprint": fingerprint,
        "command_id": command_id,
        "consumed": False,
        "flags": dict(flags or {}),
    }
    _atomic_write(_reviews_dir(cfg) / f"{token}.json", data)
    rec = read_command(cfg, command_id)
    if rec:
        rec["review_token"] = token
        write_command(cfg, rec)
    return token


def _review_path(cfg: Config, token: str) -> Path | None:
    """Resolve ``reviews/<token>.json`` only for a safe token charset."""
    if not _REVIEW_TOKEN_RE.fullmatch(token or ""):
        return None
    root = _reviews_dir(cfg)
    try:
        base = root.resolve()
        path = (base / f"{token}.json").resolve()
        path.relative_to(base)
    except (OSError, ValueError):
        return None
    return path


def load_review(cfg: Config, token: str) -> dict[str, Any] | None:
    path = _review_path(cfg, token)
    if path is None or not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None


def consume_review(
    cfg: Config,
    token: str,
    *,
    fingerprint: str,
    keys: list[str] | None,
) -> tuple[bool, str]:
    from ..fsio import file_lock

    with file_lock(cfg.state_dir, "review-consume", timeout=30.0):
        data = load_review(cfg, token)
        if data is None:
            return False, "unknown token"
        if data.get("consumed"):
            return False, "token already used"
        if data.get("fingerprint") != fingerprint:
            return False, "library changed since preview"
        if keys is not None:
            allowed = set(data.get("keys") or [])
            if not set(keys).issubset(allowed):
                return False, "keys not in preview"
        path = _review_path(cfg, token)
        if path is None:
            return False, "unknown token"
        data["consumed"] = True
        _atomic_write(path, data)
        return True, ""
