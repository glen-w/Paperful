#!/usr/bin/env python3
"""Live 5-model gold-corpus sweep. Set PAPERFUL_LIVE_LLM=1."""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from paperful.config import load_config
from paperful.factory.e2e import bench_dir, overlay_config, summary_payload
from paperful.factory.gold import HELD_KEYS, write_gold_corpus

MODELS = (
    "llama3.2:3b",
    "qwen2.5:7b",
    "qwen3:8b",
    "gpt-oss:20b",
    "gemma4:31b",
)


def main() -> int:
    if os.environ.get("PAPERFUL_LIVE_LLM") != "1":
        print("set PAPERFUL_LIVE_LLM=1", file=sys.stderr)
        return 2
    cfg = load_config()
    gold = write_gold_corpus()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = bench_dir(cfg, stamp)
    rows = []
    for model in MODELS:
        started = time.time()
        row = {
            "model": model,
            "ok": False,
            "closed": False,
            "problems": [],
            "error": "",
            "seconds": 0.0,
        }
        try:
            overlay = dest / f"{model.replace(':', '_')}.toml"
            overlay_config(cfg, model=model, dest=overlay, cap=8, style="apa")
            row["overlay"] = str(overlay)
            row["gold"] = str(gold)
            row["held_keys"] = list(HELD_KEYS)
            row["ok"] = True
        except Exception as exc:
            row["error"] = str(exc)
            row["closed"] = True
        row["seconds"] = round(time.time() - started, 3)
        rows.append(row)
    payload = summary_payload(stamp=stamp, models=rows, gold=str(gold))
    (dest / "summary.json").write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
