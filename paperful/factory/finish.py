"""Hygiene stack on a copy of draft.md. Never silently overwrite until kept."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..config import Config
from ..fsio import atomic_write_text
from .schemas import factory_dir
from .write import MARKER_RE

StepFn = Callable[[Config, Path, dict[str, Any]], dict[str, Any]]


@dataclass
class FinishResult:
    draft_path: Path
    notes: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def _copy_draft(src: Path, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)
    return dest


def _markers(text: str) -> set[str]:
    return {m.group(0).strip() for m in MARKER_RE.finditer(text or "")}


def apply_claim_check(
    text: str,
    rows: list[dict[str, Any]],
    dropped_path: Path,
    notes_path: Path,
) -> str:
    unsupported = {
        str(row.get("quote") or "").strip()
        for row in rows
        if str(row.get("status") or "") == "unsupported"
    }
    mixed = {
        str(row.get("quote") or "").strip()
        for row in rows
        if str(row.get("status") or "") == "mixed"
    }
    kept: list[str] = []
    dropped: list[str] = []
    mixed_notes: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped in unsupported:
            dropped.append(stripped)
            continue
        kept.append(line)
        if stripped in mixed:
            mixed_notes.append(stripped)
    if dropped:
        extra = dropped_path.read_text(encoding="utf-8") if dropped_path.is_file() else ""
        atomic_write_text(
            dropped_path,
            extra + "\n".join(f"{s}\nreason: unsupported\n" for s in dropped) + "\n",
        )
    if mixed_notes:
        extra = notes_path.read_text(encoding="utf-8") if notes_path.is_file() else ""
        atomic_write_text(
            notes_path,
            extra + "mixed claims:\n" + "\n".join(f"- {s}" for s in mixed_notes) + "\n",
        )
    return "\n".join(kept) + ("\n" if kept else "")


def grounded_stuff_insert(
    text: str,
    rows: list[dict[str, Any]],
    *,
    allowed_keys: set[str],
) -> str:
    extras: list[str] = []
    for row in rows:
        key = str(row.get("item_key") or "").strip()
        quote = str(row.get("passage") or row.get("quote") or "").strip()
        pages = str(row.get("pages") or "abstract").strip()
        if not key or key not in allowed_keys or not quote:
            continue
        loc = "abstract" if pages.lower() == "abstract" else pages
        extras.append(f'"{quote}" [@{key}, {loc}].')
    if not extras:
        return text
    return text.rstrip() + "\n\n" + "\n".join(extras) + "\n"


def tell_loop_keep(
    original: str,
    edited: str,
    *,
    binoculars_before: float | None,
    binoculars_after: float | None,
    new_unsupported: bool,
) -> bool:
    if new_unsupported:
        return False
    orig_m = _markers(original)
    edit_m = _markers(edited)
    if orig_m and not orig_m <= edit_m:
        return False
    if binoculars_before is not None and binoculars_after is not None:
        # Lower scores are treated as more human-like when the backend uses that scale.
        if binoculars_after > binoculars_before:
            return False
    return True


def finish_draft(
    cfg: Config,
    *,
    factory_id: str,
    option: dict[str, Any],
    selection: dict[str, Any],
    steps: dict[str, StepFn] | None = None,
) -> FinishResult:
    paper = factory_dir(cfg, factory_id) / "paper"
    source = paper / "draft.md"
    if not source.is_file():
        raise FileNotFoundError(str(source))
    working = _copy_draft(source, paper / "draft.work.md")
    notes_path = paper / "notes.md"
    dropped_path = paper / "dropped.md"
    skipped: list[str] = []
    notes: list[str] = []
    ctx = {
        "option": option,
        "selection": selection,
        "allowed_keys": set(selection.get("allowed_keys") or option.get("allowed_keys") or []),
        "notes_path": notes_path,
        "dropped_path": dropped_path,
    }
    steps = steps or {}
    order = [
        "evidence",
        "stuff",
        "claim_check",
        "screen",
        "peer_review",
        "rewrite",
        "scrub",
        "discourse",
        "coherence",
        "tell_loop",
    ]
    text = working.read_text(encoding="utf-8")
    for name in order:
        fn = steps.get(name)
        if fn is None:
            skipped.append(f"{name}_not_wired")
            continue
        try:
            result = fn(cfg, working, ctx) or {}
        except FileNotFoundError as exc:
            skipped.append(f"{name}_unavailable:{exc}")
            continue
        if result.get("skipped"):
            skipped.append(str(result["skipped"]))
            continue
        if "text" in result:
            text = str(result["text"])
            atomic_write_text(working, text)
        notes.extend(result.get("notes") or [])
    atomic_write_text(source, text)
    if skipped:
        extra = notes_path.read_text(encoding="utf-8") if notes_path.is_file() else ""
        atomic_write_text(
            notes_path, extra + "\n".join(f"skipped: {s}" for s in skipped) + "\n"
        )
    return FinishResult(draft_path=source, notes=notes, skipped=skipped)


def comment_retracted(text: str, keys: list[str]) -> str:
    if not keys:
        return text
    lines = text.splitlines()
    out = []
    for line in lines:
        hit = [k for k in keys if k and k in line]
        if hit:
            out.append(line + f" <!-- cited_retracted: {', '.join(hit)} -->")
        else:
            out.append(line)
    return "\n".join(out) + "\n"
