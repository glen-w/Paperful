#!/usr/bin/env python3
"""Score factory one-shot drafts; optional live skip-collect sweep.

Offline: pass --draft and --prompt.
Live: set PAPERFUL_LIVE_LLM=1 and --live (library-only, no OA crawl).
"""

from __future__ import annotations

import argparse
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
from paperful.factory.oneshot_score import score_draft_path
from paperful.factory.schemas import factory_dir

DEFAULT_PROMPT = (
    "concise briefing on proven technique/approaches for managing bipolar II"
)
MODELS = (
    "llama3.2:3b",
    "qwen2.5:7b",
    "qwen3:8b",
    "gpt-oss:20b",
    "gemma4:31b",
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--draft", type=Path, default=None)
    parser.add_argument("--prompt", default=DEFAULT_PROMPT)
    parser.add_argument("--factory-id", default="")
    parser.add_argument("--config", default="")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("-C", "--collection", default="interesting/Bipolar II")
    parser.add_argument("--model", action="append", default=[])
    parser.add_argument("--finish-profile", default="light")
    args = parser.parse_args(argv)
    cfg = load_config(Path(args.config) if args.config else None)

    if args.draft:
        payload = score_draft_path(args.draft, prompt=args.prompt)
        print(json.dumps(payload, indent=2))
        return 0 if payload.get("ok") else 1

    if args.factory_id:
        draft = factory_dir(cfg, args.factory_id) / "paper" / "draft.md"
        payload = score_draft_path(draft, prompt=args.prompt)
        print(json.dumps(payload, indent=2))
        return 0 if payload.get("ok") else 1

    if not args.live:
        print("pass --draft PATH, --factory-id ID, or --live", file=sys.stderr)
        return 2
    if os.environ.get("PAPERFUL_LIVE_LLM") != "1":
        print("set PAPERFUL_LIVE_LLM=1 for --live", file=sys.stderr)
        return 2

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dest = bench_dir(cfg, stamp)
    models = args.model or [str(cfg.llm_model or MODELS[1])]
    rows = []
    for model in models:
        row: dict = {"model": model, "ok": False, "seconds": 0.0, "error": ""}
        started = time.time()
        try:
            overlay = dest / f"{model.replace(':', '_')}.toml"
            overlay_config(
                cfg,
                model=model,
                dest=overlay,
                cap=8,
                style="apa",
                finish_profile=args.finish_profile,
            )
            paperful = str(Path(sys.executable).parent / "paperful")
            import subprocess

            cmd = [
                paperful,
                "factory",
                "run",
                "--prompt",
                args.prompt,
                "-C",
                args.collection,
                "--gates",
                "none",
                "--skip-collect",
                "--config",
                str(overlay),
            ]
            proc = subprocess.run(cmd, cwd=str(ROOT), check=False)  # noqa: S603
            row["returncode"] = proc.returncode
            factory_id = _latest_factory(cfg)
            row["factory_id"] = factory_id
            if factory_id:
                scored = score_draft_path(
                    factory_dir(cfg, factory_id) / "paper" / "draft.md",
                    prompt=args.prompt,
                )
                row.update(scored)
        except Exception as exc:
            row["error"] = str(exc)
        row["seconds"] = round(time.time() - started, 3)
        rows.append(row)
    payload = summary_payload(stamp=stamp, prompt=args.prompt, runs=rows)
    (dest / "summary.json").write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(payload, indent=2))
    return 0 if any(r.get("ok") for r in rows) else 1


def _latest_factory(cfg) -> str:
    root = Path(cfg.state_dir) / "factory"
    if not root.is_dir():
        return ""
    dirs = sorted((p for p in root.iterdir() if p.is_dir()), reverse=True)
    return dirs[0].name if dirs else ""


if __name__ == "__main__":
    raise SystemExit(main())
