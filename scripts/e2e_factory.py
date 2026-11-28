#!/usr/bin/env python3
"""Opt-in factory E2E. Set PAPERFUL_E2E=1. See docs/developer-factory.md."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from paperful.config import load_config
from paperful.factory.contract import verify_factory_output
from paperful.factory.e2e import collection_name, env_enabled, overlay_config
from paperful.factory.gold import GOLD_COLLECTION, write_gold_corpus
from paperful.factory.schemas import factory_dir


def main(argv: list[str] | None = None) -> int:
    if not env_enabled():
        print("set PAPERFUL_E2E=1 to run factory E2E", file=sys.stderr)
        return 2
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("fresh", "seeded"), default="fresh")
    parser.add_argument("--model", default="qwen3.8:latest")
    parser.add_argument("--topic", default="qualitative-interviews-synthesis")
    parser.add_argument("--cap", type=int, default=15)
    parser.add_argument("--seed-collection", default="methods/qualitative")
    parser.add_argument("--seed-limit", type=int, default=15)
    parser.add_argument("--config", default="")
    args = parser.parse_args(argv)
    cfg = load_config(Path(args.config) if args.config else None)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    coll = collection_name(args.mode, args.model, stamp)
    overlay = Path(cfg.state_dir) / "factory-e2e" / stamp / "config.toml"
    overlay_config(cfg, model=args.model, dest=overlay, cap=args.cap, style="apa")
    if args.mode == "seeded":
        _seed_held(cfg, source=args.seed_collection, dest=coll, limit=args.seed_limit)
    paperful = str(Path(sys.executable).parent / "paperful")
    prompt = args.topic.replace("-", " ")
    cmd = [
        paperful,
        "factory",
        prompt,
        "-C",
        coll,
        "--config",
        str(overlay),
        "--gates",
        "option",
    ]
    print("e2e factory:", " ".join(cmd), flush=True)
    proc = subprocess.run(cmd, cwd=str(ROOT), check=False)  # noqa: S603
    if proc.returncode not in (0, None):
        return int(proc.returncode or 1)
    factory_id = _latest_factory(cfg)
    if not factory_id:
        print("no factory cursor written", file=sys.stderr)
        return 1
    cont = [
        paperful,
        "factory",
        "continue",
        factory_id,
        "--option",
        "1",
        "--style",
        "apa",
        "--config",
        str(overlay),
    ]
    print("e2e factory continue:", " ".join(cont), flush=True)
    proc = subprocess.run(cont, cwd=str(ROOT), check=False)  # noqa: S603
    run_dir = factory_dir(cfg, factory_id)
    problems = verify_factory_output(run_dir)
    report = {
        "factory_id": factory_id,
        "collection": coll,
        "model": args.model,
        "mode": args.mode,
        "problems": problems,
        "continue_code": proc.returncode,
    }
    out = Path(cfg.state_dir) / "factory-e2e" / stamp / "report.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    if problems:
        return 1
    return int(proc.returncode or 0)


def _latest_factory(cfg) -> str:
    root = Path(cfg.state_dir) / "factory"
    if not root.is_dir():
        return ""
    dirs = sorted(p for p in root.iterdir() if p.is_dir())
    return dirs[-1].name if dirs else ""


def _seed_held(cfg, *, source: str, dest: str, limit: int) -> None:
    gold = write_gold_corpus()
    src = gold / "out" / GOLD_COLLECTION
    if not src.is_dir():
        return
    target = Path(cfg.out_dir) / dest
    copied = 0
    for folder in sorted(src.iterdir()):
        if copied >= limit:
            break
        if not folder.is_dir():
            continue
        shutil.copytree(folder, target / folder.name, dirs_exist_ok=True)
        copied += 1
    del source


if __name__ == "__main__":
    raise SystemExit(main())
