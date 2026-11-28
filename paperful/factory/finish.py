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
from .write import MARKER_RE, split_draft_sentences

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
        if stripped.startswith("#") or stripped.startswith("<!--") or not stripped:
            kept.append(line)
            continue
        if stripped.startswith("## References") or stripped.startswith("## Not read"):
            kept.append(line)
            continue
        parts = split_draft_sentences(stripped)
        rebuilt: list[str] = []
        for part in parts or [stripped]:
            if part in unsupported or part.strip() in unsupported:
                dropped.append(part.strip())
                continue
            rebuilt.append(part)
            if part.strip() in mixed:
                mixed_notes.append(part.strip())
        if rebuilt:
            kept.append(" ".join(rebuilt) if len(parts) > 1 else line)
    if dropped:
        extra = (
            dropped_path.read_text(encoding="utf-8") if dropped_path.is_file() else ""
        )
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


def _usable_quote(quote: str) -> bool:
    text = (quote or "").strip()
    if len(text) < 40 or len(text) > 280:
        return False
    if text.endswith("…") or text.endswith("..."):
        return False
    low = text.lower()
    if "conflicts of interest" in low or "compliance with ethical" in low:
        return False
    if "the views expressed are those of the authors" in low:
        return False
    return True


def grounded_stuff_insert(
    text: str,
    rows: list[dict[str, Any]],
    *,
    allowed_keys: set[str],
    k: int | None = None,
    unread: set[str] | None = None,
) -> str:
    extras: list[str] = []
    cap = max(1, int(k or 8))
    unread = set(unread or [])
    for row in rows:
        raw_hits = row.get("hits")
        hits: list[Any] = raw_hits if isinstance(raw_hits, list) and raw_hits else [row]
        heading_quote = str(row.get("quote") or "").strip()
        for hit in hits:
            if not isinstance(hit, dict):
                continue
            key = str(hit.get("item_key") or row.get("item_key") or "").strip()
            quote = str(hit.get("passage") or hit.get("quote") or heading_quote).strip()
            pages = str(hit.get("pages") or row.get("pages") or "abstract").strip()
            if not key or key not in allowed_keys or key in unread:
                continue
            if not _usable_quote(quote):
                continue
            if quote in text:
                continue
            loc = pages
            low = pages.lower()
            if low in {"abstract", "body"}:
                loc = low
            elif low.startswith("pp"):
                loc = pages
            elif low[0:1].isdigit() or low.startswith("p"):
                loc = pages if "p." in low or "pp." in low else f"p. {pages}"
            extras.append(f'"{quote}" [@{key}, {loc}].')
            if len(extras) >= cap:
                break
        if len(extras) >= cap:
            break
    if not extras:
        return text
    block = "\n".join(extras)
    marker = "\n## References"
    if marker in text:
        head, tail = text.split(marker, 1)
        return head.rstrip() + "\n\n" + block + "\n" + marker + tail
    return text.rstrip() + "\n\n" + block + "\n"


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
    if orig_m != edit_m:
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
    stop_after: str | None = None,
    skip_until: str | None = None,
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
    unread: set[str] = set()
    card = paper.parent / "corpus.json"
    if card.is_file():
        try:
            import json

            unread = set(
                json.loads(card.read_text(encoding="utf-8")).get("held_no_file") or []
            )
        except Exception:
            unread = set()
    allowed = set(selection.get("allowed_keys") or option.get("allowed_keys") or [])
    ctx = {
        "option": option,
        "selection": selection,
        "allowed_keys": allowed - unread,
        "unread": unread,
        "notes_path": notes_path,
        "dropped_path": dropped_path,
    }
    steps = steps if steps is not None else default_finish_steps(cfg)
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
    started = skip_until is None
    paused = False
    for name in order:
        if not started:
            if name == skip_until:
                started = True
            else:
                continue
        fn = steps.get(name)
        if fn is None:
            skipped.append(f"{name}_not_wired")
            if stop_after and name == stop_after:
                paused = True
                break
            continue
        try:
            result = fn(cfg, working, ctx) or {}
        except FileNotFoundError as exc:
            skipped.append(f"{name}_unavailable:{exc}")
            if stop_after and name == stop_after:
                paused = True
                break
            continue
        except Exception as inf:
            skipped.append(f"{name}_unavailable:{inf}")
            if stop_after and name == stop_after:
                paused = True
                break
            continue
        if result.get("skipped"):
            skipped.append(str(result["skipped"]))
            if stop_after and name == stop_after:
                paused = True
                break
            continue
        if "text" in result:
            text = str(result["text"])
            atomic_write_text(working, text)
        notes.extend(result.get("notes") or [])
        if stop_after and name == stop_after:
            paused = True
            break
    if not paused:
        from .schemas import BANNER

        if BANNER not in text:
            text = f"<!-- {BANNER} -->\n\n" + text.lstrip()
        atomic_write_text(source, text)
    if skipped:
        extra = notes_path.read_text(encoding="utf-8") if notes_path.is_file() else ""
        atomic_write_text(
            notes_path, extra + "\n".join(f"skipped: {s}" for s in skipped) + "\n"
        )
    return FinishResult(
        draft_path=source if not paused else working, notes=notes, skipped=skipped
    )


def default_finish_steps(cfg: Config) -> dict[str, StepFn]:
    def evidence(  # pragma: no cover
        cfg: Config, working: Path, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        try:
            from ..evidence import collect_items
            from ..catalogue import open_library
            from ..library import mirrored
            from ..scope import load_scope

            backend = mirrored(cfg, open_library(cfg))
            coll = str((ctx.get("option") or {}).get("collection") or "")
            items = list(
                load_scope(backend, collections=[coll] if coll else None).items
            )
            from ..store import Manifest

            collect_items(cfg, items, Manifest(cfg.manifest_path), backend)
            notes_path = ctx["notes_path"]
            extra = (
                notes_path.read_text(encoding="utf-8") if notes_path.is_file() else ""
            )
            atomic_write_text(notes_path, extra + "evidence pack recorded\n")
        except Exception as exc:
            return {"skipped": f"evidence_unavailable:{exc}"}
        return {}

    def stuff(  # pragma: no cover
        cfg: Config, working: Path, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        from dataclasses import asdict

        from ..peer_review_extract import ExtractedDoc
        from ..stuff import collect_pack, resolve_k

        text = working.read_text(encoding="utf-8")
        doc = ExtractedDoc(
            text=text,
            format="md",
            paragraphs=[p for p in text.split("\n\n") if p.strip()],
        )
        from ..cli_runtime import _spinner

        with _spinner("Stuff"):
            rows, _skips, _ledger = collect_pack(
                cfg,
                doc,
                lane="manuscript",
                k=resolve_k(cfg, None),
                keys=ctx.get("allowed_keys") or None,
            )
        packed = [asdict(row) for row in rows]
        updated = grounded_stuff_insert(
            text,
            packed,
            allowed_keys=set(ctx.get("allowed_keys") or []),
            k=resolve_k(cfg, None),
            unread=set(ctx.get("unread") or []),
        )
        return {"text": updated}

    def claim_check(  # pragma: no cover
        cfg: Config, working: Path, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        from dataclasses import asdict

        from ..claim_check import collect_claim_check
        from ..peer_review_extract import ExtractedDoc
        from ..stuff import resolve_k

        text = working.read_text(encoding="utf-8")
        doc = ExtractedDoc(
            text=text,
            format="md",
            paragraphs=[p for p in text.split("\n\n") if p.strip()],
        )
        rows, _skips = collect_claim_check(
            cfg,
            doc,
            k=resolve_k(cfg, None),
            keys=set(ctx.get("allowed_keys") or []) or None,
        )
        payload: list[dict[str, Any]] = []
        for row in rows:
            if hasattr(row, "__dataclass_fields__"):
                payload.append(asdict(row))
            elif isinstance(row, dict):
                payload.append(row)
        updated = apply_claim_check(
            text, payload, ctx["dropped_path"], ctx["notes_path"]
        )
        return {"text": updated}

    def screen(  # pragma: no cover
        cfg: Config, working: Path, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        try:
            from ..screen import screen_items
        except Exception as exc:
            return {"skipped": f"screen_unavailable:{exc}"}
        text = working.read_text(encoding="utf-8")
        try:
            screen_fn: Any = screen_items
            flagged = screen_fn(cfg, sorted(ctx.get("allowed_keys") or []))
        except Exception as exc:
            return {"skipped": f"screen_unavailable:{exc}"}
        retracted = []
        for row in flagged or []:
            data = row if isinstance(row, dict) else getattr(row, "__dict__", {})
            status = str(
                data.get("status")
                or data.get("decision")
                or getattr(row, "status", "")
                or ""
            ).lower()
            if status in {"retracted", "withdrawn", "expression_of_concern"}:
                retracted.append(
                    str(
                        data.get("key")
                        or data.get("item_key")
                        or getattr(row, "key", "")
                        or ""
                    )
                )
        if retracted:
            return {"text": comment_retracted(text, retracted)}
        return {}

    def peer_review(  # pragma: no cover
        cfg: Config, working: Path, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        import shutil as sh

        from ..peer_review import build_peer_review
        from ..peer_review_ai_model import extra_available
        from ..peer_review_vale import resolve_vale_ini

        skipped = []
        use_vale = bool(sh.which("vale")) and resolve_vale_ini(cfg) is not None
        if not use_vale:
            skipped.append("vale_unavailable")
        use_ai = cfg.factory_ai_model != "off" and extra_available()
        if not use_ai:
            skipped.append("ai_model_unavailable")
        use_for = cfg.factory_forensics != "off" and bool(sh.which("paperguard"))
        if not use_for:
            skipped.append("forensics_unavailable")
        from ..cli_runtime import _spinner

        with _spinner("Peer review") as spin:
            pack = build_peer_review(
                cfg,
                file_path=working,
                lanes=(),
                use_vale=use_vale,
                use_ai_model=use_ai,
                use_forensics=use_for,
                on_status=spin,
            )
        findings = [
            f
            for f in (pack.get("findings") or [])
            if str(f.get("lane") or "") != "context-web"
        ]
        pack["findings"] = findings
        ctx["peer_review_pack"] = pack
        return {"skipped": ";".join(skipped)} if skipped else {}

    def rewrite(  # pragma: no cover
        cfg: Config, working: Path, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        from ..rewrite import build_rewrite
        from ..rewrite_plan import RewriteEdit
        from ..rewrite_render import apply_to_text

        pack = ctx.get("peer_review_pack")
        if not isinstance(pack, dict):
            return {"skipped": "rewrite_needs_peer_review_pack"}
        try:
            payload = build_rewrite(
                cfg,
                pack=pack,
                manuscript=working,
                areas=("style", "cites", "structure", "comments"),
                comments="substantive",
            )
        except Exception as exc:
            return {"skipped": f"rewrite_unavailable:{exc}"}
        rows = (payload.get("plan") or {}).get("edits") or []
        edits: list[RewriteEdit] = []
        text = working.read_text(encoding="utf-8")
        orig_m = _markers(text)
        for row in rows:
            if not isinstance(row, dict):
                continue
            edit = RewriteEdit(
                kind=str(row.get("kind") or "replace"),
                finding_ids=list(row.get("finding_ids") or []),
                area=str(row.get("area") or ""),
                loc=str(row.get("loc") or ""),
                quote=str(row.get("quote") or ""),
                replacement=str(row.get("replacement") or ""),
                start=int(row.get("start") or -1),
                end=int(row.get("end") or -1),
            )
            trial = apply_to_text(text, [edit])
            if _markers(trial) != orig_m:
                continue
            edits.append(edit)
        if not edits:
            return {}
        updated = apply_to_text(text, edits)
        if _markers(updated) != orig_m:
            return {"skipped": "rewrite_dropped_markers"}
        return {"text": updated}

    def scrub(cfg: Config, working: Path, ctx: dict[str, Any]) -> dict[str, Any]:
        from ..rewrite_sanitize import sanitize_plain_text

        text = working.read_text(encoding="utf-8")
        fid = str((ctx.get("option") or {}).get("option_id") or "0")
        updated, _stats = sanitize_plain_text(
            text,
            invisible=True,
            trackers=True,
            rate=0.08,
            seed=int(fid) if str(fid).isdigit() else 0,
        )
        if not _markers(text) <= _markers(updated):
            return {"skipped": "scrub_dropped_markers"}
        return {"text": updated}

    def discourse(cfg: Config, working: Path, ctx: dict[str, Any]) -> dict[str, Any]:
        try:
            from ..peer_review_checks.discourse import scan_discourse
        except Exception:
            return {"skipped": "discourse_unavailable"}
        text = working.read_text(encoding="utf-8")
        hits = scan_discourse(text)
        updated = text
        comments: list[str] = []
        for hit in hits or []:
            quote = str(getattr(hit, "quote", "") or "")
            extra = getattr(hit, "extra", None) or {}
            drop = bool(extra.get("drop")) if isinstance(extra, dict) else False
            code = str(getattr(hit, "code", "") or "")
            if drop and quote and quote in updated:
                trial = updated.replace(quote, "", 1)
                if _markers(text) <= _markers(trial):
                    updated = trial
                    continue
            if quote and code != "chatbot_residue":
                comments.append(f"<!-- discourse:{code}: {quote[:80]} -->")
        if comments:
            updated = updated.rstrip() + "\n" + "\n".join(comments) + "\n"
        return {"text": updated} if updated != text else {}

    def coherence(  # pragma: no cover
        cfg: Config, working: Path, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        from ..llm import get_client
        from ..llm.client import ChatRequest, chat, ctx_tokens_for
        from ..rewrite_grounding import freeze_preserved, freeze_tokens, thaw

        text = working.read_text(encoding="utf-8")
        frozen, mapping = freeze_tokens(text)
        try:
            client = get_client(cfg)
            request = ChatRequest(
                model=cfg.llm_model,
                messages=(
                    {
                        "role": "user",
                        "content": "Smooth transitions only. Keep placeholders intact.\n\n"
                        + frozen,
                    },
                ),
                timeout_seconds=float(cfg.llm_timeout_s or 120),
                temperature=0.2,
                think=False,
                num_ctx=ctx_tokens_for(
                    frozen, max_num_ctx=int(cfg.llm_max_num_ctx or 32768)
                ),
            )
            from ..cli_runtime import _spinner

            with _spinner("Thinking…"):
                raw = chat(client, request)
        except Exception as exc:
            return {"skipped": f"coherence_unavailable:{exc}"}
        if not freeze_preserved(
            selected_frozen=frozen, reply=raw or "", mapping=mapping
        ):
            return {"skipped": "coherence_reverted"}
        thawed = thaw(raw or "", mapping)
        if _markers(text) != _markers(thawed):
            return {"skipped": "coherence_reverted"}
        return {"text": thawed}

    def tell_loop(  # pragma: no cover
        cfg: Config, working: Path, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        from ..peer_review_ai_tells import distinctive_phrase_hits
        from ..rewrite_grounding import freeze_tokens, thaw

        text = working.read_text(encoding="utf-8")
        hits = distinctive_phrase_hits(text.lower())[:5]
        if not hits:
            return {}
        notes = [f"ai_tell:{h.get('phrase')}" for h in hits]
        binoculars_before = None
        try:
            from ..peer_review_ai_model import extra_available, run_ai_model

            if extra_available():
                scored = run_ai_model(text, timeout_s=30)
                if scored:
                    binoculars_before = float(scored.get("score") or 0)
        except Exception:
            binoculars_before = None
        try:
            from ..llm import get_client
            from ..llm.client import ChatRequest, chat, ctx_tokens_for

            client = get_client(cfg)
        except Exception as exc:
            return {"notes": notes, "skipped": f"tell_loop_unavailable:{exc}"}
        current = text
        for _attempt in range(2):
            frozen, mapping = freeze_tokens(current)
            prompt = (
                "Rewrite only sentences that contain stock AI-tell phrases. "
                "Keep every placeholder unchanged.\n\n" + frozen
            )
            try:
                request = ChatRequest(
                    model=cfg.llm_model,
                    messages=({"role": "user", "content": prompt},),
                    timeout_seconds=float(cfg.llm_timeout_s or 120),
                    temperature=0.2,
                    think=False,
                    num_ctx=ctx_tokens_for(
                        prompt, max_num_ctx=int(cfg.llm_max_num_ctx or 32768)
                    ),
                )
                from ..cli_runtime import _spinner

                with _spinner("Thinking…"):
                    raw = chat(client, request)
            except Exception:
                break
            edited = thaw(raw or "", mapping)
            binoculars_after = None
            if binoculars_before is not None:
                try:
                    scored = run_ai_model(edited, timeout_s=30)
                    if scored:
                        binoculars_after = float(scored.get("score") or 0)
                except Exception:
                    binoculars_after = None
            after_hits = distinctive_phrase_hits(edited.lower())
            keep = tell_loop_keep(
                current,
                edited,
                binoculars_before=binoculars_before,
                binoculars_after=binoculars_after,
                new_unsupported=False,
            )
            if binoculars_before is None and len(after_hits) > len(hits):
                keep = False
            allowed = set(ctx.get("allowed_keys") or [])
            if allowed:
                for match in MARKER_RE.finditer(edited):
                    if match.group("key") not in allowed:
                        keep = False
                        break
            if keep:
                current = edited
                hits = after_hits[:5]
                if binoculars_after is not None:
                    binoculars_before = binoculars_after
        if current != text:
            return {"text": current, "notes": notes}
        return {"notes": notes}

    return {
        "evidence": evidence,
        "stuff": stuff,
        "claim_check": claim_check,
        "screen": screen,
        "peer_review": peer_review,
        "rewrite": rewrite,
        "scrub": scrub,
        "discourse": discourse,
        "coherence": coherence,
        "tell_loop": tell_loop,
    }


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
