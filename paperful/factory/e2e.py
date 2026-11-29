"""Opt-in live factory E2E helper (isolated overlay config)."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..config import Config
from ..fsio import atomic_write_text


def overlay_config(
    cfg: Config,
    *,
    model: str,
    dest: Path,
    cap: int = 15,
    style: str = "apa",
    finish_profile: str = "full",
) -> str:
    """TOML overlay inheriting paths from ``cfg``, pinning one LLM and factory on."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    body = f"""email = {cfg.email!r}
out_dir = {str(cfg.out_dir)!r}
state_dir = {str(cfg.state_dir)!r}

[llm]
enabled = true
model = {model!r}

[rag]
enabled = true

[snowball]
enabled = true

[factory]
enabled = true
preset = "oa"
cap = {int(cap)}
style = {style!r}
gates = "option"
hygiene = true
resume = true
finish_profile = {finish_profile!r}

[peer_review]
reviewers = []
"""
    atomic_write_text(dest, body)
    return body


def collection_name(mode: str, model: str, stamp: str | None = None) -> str:
    stamp = stamp or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    slug = model.replace(":", "").replace(".", "")
    if mode == "seeded":
        return f"e2e/factory-held-{slug}-{stamp}"
    return f"e2e/factory-{slug}-{stamp}"


def env_enabled() -> bool:
    return os.environ.get("PAPERFUL_E2E") == "1"


def bench_dir(cfg: Config, stamp: str) -> Path:
    path = Path(cfg.state_dir) / "factory-bench" / stamp
    path.mkdir(parents=True, exist_ok=True)
    return path


def summary_payload(**rows: Any) -> dict[str, Any]:
    return {"schema": "paperful.factory.bench.v1", **rows}
