"""Optional model-backed AI-text score for peer-review.

Not a core dependency. Tries Binoculars (Hans et al., ICML 2024) if
installed (git overlay, not a locked extra); otherwise returns None so the
pack can record ``ai_model_unavailable``. Never used as proof of authorship.
"""

from __future__ import annotations

import gc
import importlib.util
import multiprocessing
import os
import sys
import time
from dataclasses import dataclass
from typing import Any

_OFFLINE_ENV = ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE")
# Cached Falcon load is usually seconds. A Hugging Face download of the
# performer checkpoint can stall for tens of minutes and must not block
# reviewers / MARG.
DEFAULT_TIMEOUT_S = 90.0
# Falcon-7B context window is 2,048 tokens (~8k-10k chars); cap input to avoid
# wasted tokenization and unified-memory thrashing on 15,000-word drafts.
MAX_AI_MODEL_CHARS = 12000
BINOCULARS_MODELS = ("tiiuae/falcon-7b", "tiiuae/falcon-7b-instruct")

_LAST_STATUS: dict[str, Any] = {"status": "idle"}


@dataclass(frozen=True)
class AiModelResult:
    status: str  # "ok" | "not_installed" | "timeout" | "error"
    score: float | None = None
    backend: str = "binoculars"
    elapsed_s: float = 0.0
    detail: str = ""

    def as_dict(self) -> dict[str, Any] | None:
        if self.status == "ok" and self.score is not None:
            return {"backend": self.backend, "score": self.score}
        return None


def last_ai_model_status() -> dict[str, Any]:
    return dict(_LAST_STATUS)


def sample_for_ai_model(text: str, *, max_chars: int = MAX_AI_MODEL_CHARS) -> str:
    """Bounded head+middle+tail sample within Falcon-7B's effective window."""
    src = (text or "").strip()
    if len(src) <= max_chars:
        return src
    third = max_chars // 3
    mid_start = max(third, (len(src) - third) // 2)
    return (
        src[:third].rstrip()
        + "\n\n"
        + src[mid_start : mid_start + third].strip()
        + "\n\n"
        + src[-third:].lstrip()
    )


def prefetch_models() -> list[str]:
    """Download Falcon observer/performer weights into the Hugging Face cache."""
    from huggingface_hub import snapshot_download

    return [snapshot_download(repo_id=repo) for repo in BINOCULARS_MODELS]


def extra_available() -> bool:
    """True when the Binoculars extra can be imported. Does not load torch."""
    if "binoculars" in sys.modules:
        return True
    try:
        return importlib.util.find_spec("binoculars") is not None
    except ValueError:
        return False


def _compute_score(text: str) -> dict[str, Any] | None:
    """Run Binoculars in-process. Hugging Face stays offline."""
    try:
        mod = importlib.import_module("binoculars")
        bino_cls = getattr(mod, "Binoculars")
    except (ImportError, AttributeError):
        _LAST_STATUS.clear()
        _LAST_STATUS.update({"status": "not_installed"})
        return None
    prev = {key: os.environ.get(key) for key in _OFFLINE_ENV}
    for key in _OFFLINE_ENV:
        os.environ[key] = "1"
    bino = None
    sample = sample_for_ai_model(text)
    try:
        bino = bino_cls()
        raw = bino.compute_score(sample)
    except Exception as exc:
        _LAST_STATUS.clear()
        _LAST_STATUS.update({"status": "error", "detail": str(exc)[:200]})
        return None
    finally:
        if bino is not None:
            del bino
            gc.collect()
        for key, value in prev.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    if isinstance(raw, (list, tuple)):
        if not raw:
            _LAST_STATUS.clear()
            _LAST_STATUS.update({"status": "error", "detail": "empty_score"})
            return None
        raw = raw[0]
    try:
        score = float(raw)
    except (TypeError, ValueError):
        _LAST_STATUS.clear()
        _LAST_STATUS.update({"status": "error", "detail": "invalid_score"})
        return None
    _LAST_STATUS.clear()
    _LAST_STATUS.update({"status": "ok", "score": score})
    return {"backend": "binoculars", "score": score}


def _worker(text: str, conn: Any) -> None:
    # Prevent HuggingFace tokenizers and OpenMP from leaking POSIX semaphores on exit.
    os.environ["TOKENIZERS_PARALLELISM"] = "false"
    os.environ.setdefault("OMP_NUM_THREADS", "2")
    try:
        res = _compute_score(text)
        conn.send(res)
    except Exception:
        conn.send(None)
    finally:
        gc.collect()
        conn.close()


def run_ai_model_detailed(
    text: str, timeout_s: float = DEFAULT_TIMEOUT_S
) -> AiModelResult:
    """Structured Binoculars runner separating not_installed, timeout, and error."""
    t0 = time.monotonic()
    res = run_ai_model(text, timeout_s=timeout_s)
    elapsed = round(time.monotonic() - t0, 3)
    if isinstance(res, dict) and res.get("score") is not None:
        return AiModelResult(
            status="ok",
            score=float(res["score"]),
            backend=str(res.get("backend") or "binoculars"),
            elapsed_s=elapsed,
        )
    st = str(_LAST_STATUS.get("status") or "not_installed")
    if st not in {"not_installed", "timeout", "error"}:
        st = "not_installed"
    return AiModelResult(
        status=st,
        score=None,
        elapsed_s=elapsed,
        detail=str(_LAST_STATUS.get("detail") or ""),
    )


def run_ai_model(
    text: str, timeout_s: float = DEFAULT_TIMEOUT_S
) -> dict[str, Any] | None:
    """Return ``{backend, score}`` or None if the extra is missing / fails.

    Loads Binoculars in a child process and kills it if it exceeds
    ``timeout_s`` so a weight download cannot stall the peer-review pack.
    ``timeout_s <= 0`` runs in-process (tests).
    """
    t0 = time.monotonic()
    _LAST_STATUS.clear()
    _LAST_STATUS.update({"status": "idle"})
    if not extra_available():
        _LAST_STATUS.update({"status": "not_installed"})
        return None
    sample = sample_for_ai_model(text)
    if timeout_s <= 0:
        return _compute_score(sample)
    ctx = multiprocessing.get_context("spawn")
    parent, child = ctx.Pipe(duplex=False)
    proc = ctx.Process(target=_worker, args=(sample, child), daemon=True)
    proc.start()
    child.close()
    try:
        if parent.poll(timeout_s):
            try:
                payload = parent.recv()
            except EOFError:
                _LAST_STATUS.update({"status": "error", "detail": "worker_eof"})
                return None
            proc.join(2)
            if isinstance(payload, dict) and payload.get("score") is not None:
                _LAST_STATUS.update(
                    {
                        "status": "ok",
                        "score": payload["score"],
                        "elapsed_s": round(time.monotonic() - t0, 3),
                    }
                )
                return payload
            _LAST_STATUS.update({"status": "error", "detail": "worker_returned_none"})
            return None
        _LAST_STATUS.update(
            {
                "status": "timeout",
                "timeout_s": timeout_s,
                "elapsed_s": round(time.monotonic() - t0, 3),
                "detail": f"timed out after {timeout_s:g}s",
            }
        )
        proc.terminate()
        proc.join(5)
        if proc.is_alive():
            proc.kill()
            proc.join(2)
        return None
    finally:
        parent.close()
        if proc.is_alive():
            proc.terminate()
            proc.join(2)
            if proc.is_alive():
                proc.kill()
                proc.join(2)
