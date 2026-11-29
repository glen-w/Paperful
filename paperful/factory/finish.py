"""Hygiene stack on a copy of draft.md. Never silently overwrite until kept."""

from __future__ import annotations

import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field, replace as dataclass_replace
from pathlib import Path
from typing import Any

from ..config import Config
from ..fsio import atomic_write_text
from .absence import drop_absence_findings
from .lanes import resolve_factory_lanes
from .schemas import BANNER, PLAIN_SIDECAR_NOTE, factory_dir
from .write import MARKER_RE, split_draft_sentences

TELL_LOOP_PROMPT = (
    "Rewrite only sentences that contain stock AI-tell phrases or empty "
    "ornamental framing (not-X-but-Y, staged openers, load-bearing or gated "
    "metaphors, aphoristic closers) when those add no fact. Keep every "
    "placeholder unchanged. Do not merge two sentences that each contain a "
    "placeholder. Do not drop hedges, numbers, names, or conditions. Keep "
    "academic wording; do not simplify into everyday or ELI5 prose. Output "
    "only the rewritten manuscript.\n\n"
)
PLAIN_SIDECAR_PROMPT = (
    "Rewrite this working-paper draft into clearer academic English. Keep "
    "every placeholder unchanged. Keep every fact, name, number, hedge, and "
    "condition. Do not merge two sentences that each contain a placeholder. "
    "Do not add claims. Drop only restatement and ornamental framing. This is "
    "a readability copy, not a summary: keep roughly the same length and "
    "heading structure. Output only the rewritten manuscript.\n\n"
)

CRITIQUE_REVISE_CAP = 2
CRITIQUE_AREAS = ("cites", "structure", "comments")

WRITE_TAIL_STEPS: tuple[str, ...] = (
    "evidence",
    "stuff",
    "compress",
)
COMPOSE_STEPS: tuple[str, ...] = ("compose",)
CLAIM_STEPS: tuple[str, ...] = ("claim_check", "cite_support", "screen")
REVIEW_STEPS: tuple[str, ...] = ("critique_revise",)
REWRITE_STEPS: tuple[str, ...] = ("rewrite",)
POLISH_STEPS: tuple[str, ...] = ("scrub", "discourse", "tell_loop")
ASSESS_STEPS: tuple[str, ...] = ("assess",)
SIDECAR_STEPS: tuple[str, ...] = ("plain_sidecar",)

FINISH_STEP_ORDER: tuple[str, ...] = (
    *WRITE_TAIL_STEPS,
    *COMPOSE_STEPS,
    *CLAIM_STEPS,
    *REVIEW_STEPS,
    *REWRITE_STEPS,
    *POLISH_STEPS,
    *ASSESS_STEPS,
    *SIDECAR_STEPS,
)
FINISH_LIGHT_SKIP: frozenset[str] = frozenset(
    {*COMPOSE_STEPS, *REVIEW_STEPS, *REWRITE_STEPS, "tell_loop", "plain_sidecar"}
)
# Optional extras: record in notes; do not abort critique_revise.
OPTIONAL_REVIEW_SKIPS: frozenset[str] = frozenset(
    {"vale_unavailable", "ai_model_unavailable", "forensics_unavailable"}
)

HYGIENE_STAGES: frozenset[str] = frozenset(
    {"write", "review", "rewrite", "polish", "finish"}
)

StepFn = Callable[[Config, Path, dict[str, Any]], dict[str, Any]]
HygieneStepCb = Callable[[str, str, str, str], None]


def pipeline_phase(step: str) -> str:
    """Operator-facing phase: write tail, compose, review lanes, rewrite, polish."""
    if step in WRITE_TAIL_STEPS or step in CLAIM_STEPS:
        return "write"
    if step in COMPOSE_STEPS:
        return "compose"
    if step in REVIEW_STEPS:
        return "review"
    if step in REWRITE_STEPS:
        return "rewrite"
    if step in POLISH_STEPS or step in SIDECAR_STEPS:
        return "polish"
    if step in ASSESS_STEPS:
        return "assess"
    return "finish"


def finish_step_order(cfg: Config) -> list[str]:
    order = list(FINISH_STEP_ORDER)
    profile = str(getattr(cfg, "factory_finish_profile", "full") or "full").strip().lower()
    if profile in {"light", "lite", "fast"}:
        order = [name for name in order if name not in FINISH_LIGHT_SKIP]
    return order


def next_finish_step(after: str, *, order: list[str] | None = None) -> str | None:
    steps = order or list(FINISH_STEP_ORDER)
    try:
        index = steps.index(after)
    except ValueError:
        return None
    if index + 1 < len(steps):
        return steps[index + 1]
    return None


COMPOSE_PROMPT = """Rewrite this working paper for coherence. Keep placeholders intact.
Merge duplicate claims, fix dangling pronouns, and order the argument so it answers the operator prompt.
Add an introduction or close only if existing marked sentences already support it.
Do not add claims, numbers, keys, or citations. Do not pad.

Operator prompt: {prompt}
Question: {question}

"""

COMPOSE_SECTION_PROMPT = """Rewrite this section for coherence. Keep placeholders intact.
Merge duplicate claims. Target at most {cap} words.
Do not add claims, numbers, keys, or citations. Do not pad.

Heading: {heading}
Operator prompt: {prompt}
Question: {question}

"""


def mixed_date_notes(text: str) -> list[str]:
    """Flag the same legal event named with two distinct years."""
    years_re = re.compile(r"\b(?:19|20)\d{2}\b")
    events = (
        ("adoption", re.compile(r"(?i)\badopt(?:ed|ion|s)?\b")),
        ("entry into force", re.compile(r"(?i)\bentr(?:y|ed) into force\b")),
    )
    notes: list[str] = []
    blob = text or ""
    for label, rx in events:
        years: set[str] = set()
        for match in rx.finditer(blob):
            window = blob[max(0, match.start() - 90) : match.end() + 90]
            years.update(years_re.findall(window))
        if len(years) >= 2:
            notes.append(f"mixed-claim: {label} years {sorted(years)}")
    return notes


_H2 = re.compile(r"^(#{2,3}) (.+)$", re.M)


def _draft_blocks(text: str) -> tuple[str, list[tuple[str, str, str]], str]:
    """Preamble, (heading_line, heading, body) sections, references tail."""
    src = text or ""
    refs_at = re.search(r"\n## References\b", src)
    tail = src[refs_at.start() + 1 :] if refs_at else ""
    body = src[: refs_at.start()] if refs_at else src
    matches = list(_H2.finditer(body))
    if not matches:
        return body, [], tail
    preamble = body[: matches[0].start()]
    sections: list[tuple[str, str, str]] = []
    for i, match in enumerate(matches):
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        heading_line = match.group(0)
        heading = match.group(2).strip()
        sections.append((heading_line, heading, body[start:end]))
    return preamble, sections, tail


def compress_manuscript(text: str) -> tuple[str, dict[str, int]]:
    """Drop near-duplicate, factory-voice, and fragment paragraphs. Markers may shrink."""
    from .write import (
        _body_paragraphs,
        _is_factory_voice,
        _is_fragment,
        _word_count,
        near_duplicate_paragraph,
        section_word_cap,
        split_draft_sentences,
    )

    preamble, sections, tail = _draft_blocks(text)
    kept_paras: list[str] = []
    dropped_paras = 0
    dropped_sents = 0
    out_sections: list[str] = []
    for heading_line, heading, body in sections:
        paras: list[str] = []
        for para in _body_paragraphs(body):
            kept_sents: list[str] = []
            for sent in split_draft_sentences(para):
                if _is_fragment(sent) or _is_factory_voice(sent):
                    dropped_sents += 1
                    continue
                kept_sents.append(sent)
            if not kept_sents:
                dropped_paras += 1
                continue
            joined = " ".join(kept_sents)
            if near_duplicate_paragraph(joined, kept_paras):
                dropped_paras += 1
                continue
            paras.append(joined)
            kept_paras.append(joined)
        cap = section_word_cap(heading)
        while len(paras) > 1 and _word_count("\n\n".join(paras)) > cap:
            paras.pop()
            dropped_paras += 1
            if kept_paras:
                kept_paras.pop()
        block = heading_line + "\n\n" + "\n\n".join(paras) + "\n" if paras else heading_line + "\n"
        out_sections.append(block)
    rebuilt = preamble.rstrip() + "\n\n" + "\n".join(out_sections)
    if tail:
        rebuilt = rebuilt.rstrip() + "\n\n" + tail.lstrip()
    stats = {"dropped_paragraphs": dropped_paras, "dropped_sentences": dropped_sents}
    return rebuilt.strip() + "\n", stats


def compose_manuscript(
    cfg: Config,
    text: str,
    ctx: dict[str, Any],
    *,
    heading: str = "",
    word_cap: int | None = None,
) -> str | None:
    """Marker-frozen compose rewrite. None means skip/revert."""
    from ..llm.client import ChatRequest, chat, ctx_tokens_for
    from ..rewrite_grounding import freeze_preserved, freeze_tokens, thaw

    frozen, mapping = freeze_tokens(text)
    prompt = str(ctx.get("prompt") or "")
    selection = ctx.get("selection") or {}
    option = ctx.get("option") or {}
    question = str(selection.get("question") or option.get("question") or "")
    if heading:
        lead = COMPOSE_SECTION_PROMPT.format(
            cap=int(word_cap or 1200),
            heading=heading,
            prompt=prompt,
            question=question,
        )
    else:
        lead = COMPOSE_PROMPT.format(prompt=prompt, question=question)
    try:
        client = ctx.get("llm_client")
        if client is None:
            client = _factory_llm_client(cfg)
        if client is None:
            ctx["compose_skip"] = "compose_unavailable:no_llm"
            return None
        request = ChatRequest(
            model=cfg.llm_model,
            messages=(
                {
                    "role": "user",
                    "content": lead + frozen,
                },
            ),
            timeout_seconds=finish_llm_timeout(cfg),
            temperature=0.2,
            think=False,
            num_ctx=ctx_tokens_for(
                frozen, max_num_ctx=int(cfg.llm_max_num_ctx or 32768)
            ),
        )
        from ..cli_runtime import _spinner

        with _spinner("Compose…"):
            raw = chat(client, request)
    except Exception as exc:
        ctx["compose_skip"] = f"compose_unavailable:{exc}"
        return None
    if not freeze_preserved(selected_frozen=frozen, reply=raw or "", mapping=mapping):
        ctx["compose_skip"] = "compose_reverted"
        return None
    thawed = thaw(raw or "", mapping)
    if _markers(text) != _markers(thawed):
        ctx["compose_skip"] = "compose_reverted"
        return None
    allowed = set(ctx.get("allowed_keys") or [])
    if allowed and not marker_keys(thawed) <= allowed:
        ctx["compose_skip"] = "compose_reverted"
        return None
    return thawed


def compose_by_section(
    cfg: Config, text: str, ctx: dict[str, Any]
) -> tuple[str, dict[str, int]]:
    from .write import section_word_cap

    preamble, sections, tail = _draft_blocks(text)
    rewritten = 0
    reverted = 0
    chunks: list[str] = [preamble.rstrip()]
    for heading_line, heading, body in sections:
        piece = heading_line + body
        cap = section_word_cap(heading)
        trial = compose_manuscript(cfg, piece, ctx, heading=heading, word_cap=cap)
        if trial is None:
            reverted += 1
            chunks.append(piece.rstrip())
        else:
            rewritten += 1
            chunks.append(trial.rstrip())
    rebuilt = "\n\n".join(part for part in chunks if part is not None)
    if tail:
        rebuilt = rebuilt.rstrip() + "\n\n" + tail.lstrip()
    return rebuilt.strip() + "\n", {"rewritten": rewritten, "reverted": reverted}


def finish_llm_timeout(cfg: Config) -> float:
    explicit = float(getattr(cfg, "factory_finish_timeout_s", 0) or 0)
    if explicit > 0:
        return explicit
    base = float(getattr(cfg, "llm_timeout_s", 120) or 120)
    return max(base, 600.0)


@dataclass
class FinishResult:
    draft_path: Path
    notes: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def _vale_manuscript(text: str) -> str:
    """Banner and unread-key dump are not journal copy."""
    out = (text or "").replace(f"<!-- {BANNER} -->", "")
    while "<!--" in out and "-->" in out:
        start = out.find("<!--")
        end = out.find("-->", start)
        if end < 0:
            break
        out = out[:start] + out[end + 3 :]
    if "\n## Not read" in out:
        out = out.split("\n## Not read", 1)[0]
    return out.strip() + "\n"


def _copy_draft(src: Path, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)
    return dest


def _markers(text: str) -> set[str]:
    return {m.group(0).strip() for m in MARKER_RE.finditer(text or "")}


def marker_seq(text: str) -> tuple[str, ...]:
    """Citation markers in document order (repeats kept)."""
    return tuple(m.group(0).strip() for m in MARKER_RE.finditer(text or ""))


def cited_sentence_count(text: str) -> int:
    """How many sentences still carry a citation marker."""
    return sum(1 for sent in split_draft_sentences(text or "") if MARKER_RE.search(sent))


def marker_keys(text: str) -> set[str]:
    return {m.group("key") for m in MARKER_RE.finditer(text or "") if m.group("key")}


def revise_keeps(original: str, edited: str, allowed: set[str] | None) -> bool:
    """Keep a critique-revise pass only when markers and keys are unchanged."""
    if _markers(original) != _markers(edited):
        return False
    pool = set(allowed or [])
    if pool:
        return marker_keys(edited) <= pool
    return True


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
    date_notes = mixed_date_notes(text)
    if date_notes:
        extra = notes_path.read_text(encoding="utf-8") if notes_path.is_file() else ""
        atomic_write_text(notes_path, extra + "\n".join(date_notes) + "\n")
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
    stripped = text.lstrip("\"'")
    if stripped and stripped[0].islower():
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
    updated = text
    for extra in extras:
        key = ""
        found = MARKER_RE.search(extra)
        if found:
            key = found.group("key").strip()
        placed = _insert_quote_in_citing_section(updated, extra, key=key)
        if placed is None:
            continue
        updated = placed
    return updated


def _insert_quote_in_citing_section(
    text: str, extra: str, *, key: str
) -> str | None:
    """Insert a quote into a heading that already cites ``key``. Skip otherwise."""
    if extra in text:
        return None
    head, refs = text, ""
    marker = "\n## References"
    if marker in text:
        head, tail = text.split(marker, 1)
        refs = marker + tail
    cite = f"[@{key}" if key else ""
    matches = list(re.finditer(r"^(#{2,3})\s+(.+)$", head, re.M))
    if not matches:
        if cite and cite not in head:
            return None
        return head.rstrip() + "\n\n" + extra + "\n" + refs
    for i, match in enumerate(matches):
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(head)
        body = head[start:end]
        heading = match.group(2).strip()
        if heading.casefold() == "references":
            continue
        if cite and cite not in body and cite not in match.group(0):
            continue
        insert_at = start + len(body.rstrip())
        return head[:insert_at] + "\n\n" + extra + "\n" + head[insert_at:] + refs
    return None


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
    if marker_seq(original) != marker_seq(edited):
        return False
    if cited_sentence_count(edited) < cited_sentence_count(original):
        return False
    if binoculars_before is not None and binoculars_after is not None:
        # Lower scores are treated as more human-like when the backend uses that scale.
        if binoculars_after > binoculars_before:
            return False
    return True


def sidecar_keep(original: str, edited: str, *, allowed: set[str] | None) -> bool:
    """Keep a readability sidecar only when the marker sequence is intact."""
    if not (edited or "").strip():
        return False
    if marker_seq(original) != marker_seq(edited):
        return False
    if cited_sentence_count(edited) < cited_sentence_count(original):
        return False
    pool = set(allowed or [])
    if pool and not marker_keys(edited) <= pool:
        return False
    return True


def assemble_plain_sidecar(canonical: str, edited: str) -> str:
    """Banner + sidecar note on a keep-safe rewrite. Canonical is unused as body."""
    del canonical
    body = (edited or "").lstrip()
    if BANNER not in body:
        body = f"<!-- {BANNER} -->\n\n" + body
    if PLAIN_SIDECAR_NOTE not in body:
        body = body.replace(
            f"<!-- {BANNER} -->",
            f"<!-- {BANNER} -->\n<!-- {PLAIN_SIDECAR_NOTE} -->",
            1,
        )
    if not body.endswith("\n"):
        body += "\n"
    return body


def write_plain_sidecar(
    dest: Path,
    canonical: str,
    edited: str,
    *,
    allowed: set[str] | None,
) -> bool:
    """Write ``draft.plain.md`` or remove a stale copy. Never touches canonical."""
    if dest.is_file():
        dest.unlink()
    if not sidecar_keep(canonical, edited, allowed=allowed):
        return False
    atomic_write_text(dest, assemble_plain_sidecar(canonical, edited))
    return True


def apply_marker_safe_edits(
    text: str,
    rows: list[dict[str, Any]],
    *,
    allowed: set[str] | None,
) -> tuple[str, bool]:
    """Apply replace/insert/delete edits that keep citation markers. Else revert."""
    from ..rewrite_plan import RewriteEdit
    from ..rewrite_render import apply_to_text

    orig = text or ""
    edits: list[RewriteEdit] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        kind = str(row.get("kind") or "replace")
        if kind not in {"replace", "insert", "delete"}:
            continue
        edit = RewriteEdit(
            kind=kind,
            finding_ids=list(row.get("finding_ids") or []),
            area=str(row.get("area") or ""),
            loc=str(row.get("loc") or ""),
            quote=str(row.get("quote") or ""),
            replacement=str(row.get("replacement") or ""),
            start=int(row.get("start") or -1),
            end=int(row.get("end") or -1),
        )
        trial = apply_to_text(orig, [edit])
        if not revise_keeps(orig, trial, allowed):
            continue
        edits.append(edit)
    if not edits:
        return orig, False
    updated = apply_to_text(orig, edits)
    if not revise_keeps(orig, updated, allowed) or updated == orig:
        return orig, False
    return updated, True


def _strip_context_web(pack: dict[str, Any]) -> dict[str, Any]:
    findings = [
        f
        for f in (pack.get("findings") or [])
        if str(f.get("lane") or "") != "context-web"
    ]
    pack["findings"] = findings
    return pack


def _review_scope(
    cfg: Config, ctx: dict[str, Any]
) -> tuple[list[str] | None, list[Any]]:
    """Allowed keys as scope items so context RAG stays on the option set.

    Keys only — do not open Zotero here (finish already has allowed_keys).
    """
    from ..zot import Item

    coll = str(ctx.get("collection") or (ctx.get("option") or {}).get("collection") or "")
    allowed = {str(k) for k in (ctx.get("allowed_keys") or []) if str(k)}
    collections = [coll] if coll else None
    items = [
        Item(
            key=key,
            item_type="journalArticle",
            title="",
            doi=None,
            arxiv_id=None,
            url=None,
            year=None,
            first_author=None,
        )
        for key in sorted(allowed)
    ]
    return collections, items


def _copy_context_log(pack: dict[str, Any], paper: Path, notes_path: Path) -> None:
    llm = pack.get("llm")
    ctx_meta = llm.get("context") if isinstance(llm, dict) else None
    log_path = None
    if isinstance(ctx_meta, dict):
        raw = ctx_meta.get("log_path") or ""
        if raw:
            log_path = Path(str(raw))
    if log_path is None or not log_path.is_file():
        return
    dest = paper / "context.json"
    try:
        shutil.copyfile(log_path, dest)
    except OSError:
        return
    _append_notes(notes_path, [f"context_log: {dest}"])


def _suggested_finding_notes(findings: list[Any]) -> list[str]:
    lines: list[str] = []
    for row in findings:
        if not isinstance(row, dict):
            continue
        lane = str(row.get("lane") or "")
        if lane in {"checked", "context-web"}:
            continue
        code = str(row.get("code") or "").strip()
        detail = str(row.get("detail") or "").strip().replace("\n", " ")[:200]
        if not code and not detail:
            continue
        lines.append(f"critique: {code} {detail}".strip())
    return lines


def _append_notes(notes_path: Path, lines: list[str]) -> None:
    if not lines:
        return
    extra = notes_path.read_text(encoding="utf-8") if notes_path.is_file() else ""
    atomic_write_text(notes_path, extra + "\n".join(lines) + "\n")


def _factory_llm_client(cfg: Config) -> Any:
    if not bool(getattr(cfg, "llm_enabled", False)):
        return None
    try:
        from ..llm import get_client

        return get_client(cfg)
    except Exception:
        return None


def finish_draft(
    cfg: Config,
    *,
    factory_id: str,
    option: dict[str, Any],
    selection: dict[str, Any],
    steps: dict[str, StepFn] | None = None,
    stop_after: str | None = None,
    skip_until: str | None = None,
    style: str | None = None,
    prompt: str = "",
    retrieve: Any = None,
    complete: Any = None,
    records: dict[str, Any] | None = None,
    on_step: HygieneStepCb | None = None,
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
    collection = str(option.get("collection") or "")
    card = paper.parent / "corpus.json"
    if card.is_file():
        try:
            import json

            blob = json.loads(card.read_text(encoding="utf-8"))
            unread = set(blob.get("held_no_file") or [])
            collection = collection or str(blob.get("collection") or "")
        except Exception:
            unread = set()
    allowed = set(selection.get("allowed_keys") or option.get("allowed_keys") or [])
    ctx = {
        "option": option,
        "selection": selection,
        "allowed_keys": allowed - unread,
        "unread": unread,
        "collection": collection,
        "notes_path": notes_path,
        "dropped_path": dropped_path,
        "style": (style or cfg.factory_style or "").strip(),
        "prompt": prompt
        or str(selection.get("question") or option.get("question") or ""),
        "factory_id": factory_id,
        "retrieve": retrieve,
        "complete": complete,
        "records": records or {},
        "already_deepened": False,
    }
    steps = steps if steps is not None else default_finish_steps(cfg)
    order = finish_step_order(cfg)
    text = working.read_text(encoding="utf-8")
    started = skip_until is None
    paused = False
    for name in order:
        if not started:
            if name == skip_until:
                started = True
            else:
                continue
        phase = pipeline_phase(name)
        fn = steps.get(name)
        if on_step is not None:
            on_step(name, phase, "start", "")
        if fn is None:
            skipped.append(f"{name}_not_wired")
            if on_step is not None:
                on_step(name, phase, "skipped", "not_wired")
            if stop_after and name == stop_after:
                paused = True
                break
            continue
        try:
            result = fn(cfg, working, ctx) or {}
        except FileNotFoundError as exc:
            skipped.append(f"{name}_unavailable:{exc}")
            if on_step is not None:
                on_step(name, phase, "skipped", str(exc))
            if stop_after and name == stop_after:
                paused = True
                break
            continue
        except Exception as inf:
            skipped.append(f"{name}_unavailable:{inf}")
            if on_step is not None:
                on_step(name, phase, "skipped", str(inf))
            if stop_after and name == stop_after:
                paused = True
                break
            continue
        if "text" in result:
            text = str(result["text"])
            atomic_write_text(working, text)
            if result.get("skipped"):
                extra = (
                    notes_path.read_text(encoding="utf-8")
                    if notes_path.is_file()
                    else ""
                )
                atomic_write_text(
                    notes_path,
                    extra
                    + f"hygiene {phase} note: {name} ({result['skipped']})\n",
                )
                skipped.append(str(result["skipped"]))
        elif result.get("skipped"):
            skipped.append(str(result["skipped"]))
            skip_detail = str(result["skipped"])
            if on_step is not None:
                on_step(name, phase, "skipped", skip_detail)
            extra = (
                notes_path.read_text(encoding="utf-8") if notes_path.is_file() else ""
            )
            atomic_write_text(
                notes_path,
                extra + f"hygiene {phase} skipped: {name} ({skip_detail})\n",
            )
            if stop_after and name == stop_after:
                paused = True
                break
            continue
        notes.extend(result.get("notes") or [])
        note_bits = []
        if result.get("text") is not None:
            note_bits.append("updated")
        for note in result.get("notes") or []:
            note_bits.append(str(note)[:60])
        detail = ", ".join(note_bits) if note_bits else "ok"
        if on_step is not None:
            on_step(name, phase, "done", detail)
        extra = notes_path.read_text(encoding="utf-8") if notes_path.is_file() else ""
        atomic_write_text(notes_path, extra + f"hygiene {phase} done: {name}\n")
        if stop_after and name == stop_after:
            paused = True
            break
    if not paused:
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

    def cite_support(  # pragma: no cover
        cfg: Config, working: Path, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        from ..cite_support import (
            collect_cite_support,
            comment_cite_support,
            pack_payload,
            write_pack,
        )
        from ..peer_review_extract import ExtractedDoc

        text = working.read_text(encoding="utf-8")
        doc = ExtractedDoc(
            text=text,
            format="md",
            paragraphs=[p for p in text.split("\n\n") if p.strip()],
        )
        allowed = set(ctx.get("allowed_keys") or [])
        rows, _skips, nli_skip = collect_cite_support(
            cfg,
            doc,
            allowed_keys=allowed or None,
        )
        payload = pack_payload(
            cid=str(ctx.get("factory_id") or "factory"),
            scope=str(ctx.get("collection") or "factory"),
            inp={"kind": "factory", "path": str(working)},
            rows=rows,
            skips=_skips,
            nli={
                "enabled": bool(cfg.cite_support_nli) and not nli_skip,
                "skipped": nli_skip,
            },
        )
        write_pack(cfg, payload)
        notes: list[str] = []
        if nli_skip:
            notes.append(nli_skip)
            extra = (
                ctx["notes_path"].read_text(encoding="utf-8")
                if ctx["notes_path"].is_file()
                else ""
            )
            atomic_write_text(ctx["notes_path"], extra + nli_skip + "\n")
        updated = comment_cite_support(text, rows)
        result: dict[str, Any] = {"text": updated}
        if notes:
            result["notes"] = notes
        return result

    def screen(  # pragma: no cover
        cfg: Config, working: Path, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        try:
            from ..catalogue import open_library
            from ..library import mirrored
            from ..pipeline import make_client
            from ..screen import ScreenFinding, screen_items
            from ..store import Manifest
        except Exception as exc:
            return {"skipped": f"screen_unavailable:{exc}"}
        text = working.read_text(encoding="utf-8")
        keys = sorted(ctx.get("allowed_keys") or [])
        if not keys:
            return {}
        try:
            backend = mirrored(cfg, open_library(cfg))
            items = [it for k in keys if (it := backend.get_item(k)) is not None]
            client = make_client(cfg)
            try:
                flagged = screen_items(
                    client,
                    cfg,
                    items,
                    backend=backend,
                    manifest=Manifest(cfg.manifest_path),
                )
                vor = _cited_preprint_vor_map(cfg, items, client=client)
            finally:
                client.close()
        except Exception as exc:
            return {"skipped": f"screen_unavailable:{exc}"}
        concern = frozenset({"retracted", "withdrawn", "expression_of_concern"})
        retracted: list[str] = []
        for row in flagged or []:
            if isinstance(row, ScreenFinding):
                code = (row.code or "").lower()
                key = row.itemKey or ""
            elif isinstance(row, dict):
                code = str(row.get("code") or row.get("status") or "").lower()
                key = str(
                    row.get("itemKey") or row.get("key") or row.get("item_key") or ""
                )
            else:
                code = str(
                    getattr(row, "code", None)
                    or getattr(row, "status", "")
                    or ""
                ).lower()
                key = str(
                    getattr(row, "itemKey", None)
                    or getattr(row, "key", "")
                    or getattr(row, "item_key", "")
                    or ""
                )
            if code in concern and key:
                retracted.append(key)
        if retracted:
            text = comment_retracted(text, retracted)
        cited_keys = {
            (m.group("key") or "").strip()
            for m in MARKER_RE.finditer(text)
            if m.group("key")
        }
        mapping = {k: doi for k, doi in (vor or {}).items() if k in cited_keys}
        if mapping:
            from ..cite_support import comment_preprint_vor

            text = comment_preprint_vor(text, mapping)
        if retracted or mapping:
            return {"text": text}
        return {}

    def _peer_review_once(  # pragma: no cover
        cfg: Config, working: Path, ctx: dict[str, Any], *, lanes: tuple[str, ...]
    ) -> tuple[dict[str, Any] | None, list[str]]:
        import shutil as sh

        from ..peer_review import build_peer_review
        from ..peer_review_ai_model import extra_available
        from ..peer_review_vale import marine_policy_vale_ini, resolve_vale_ini

        skipped: list[str] = []
        slug = str(ctx.get("style") or cfg.factory_style or "").strip().lower()
        ini = resolve_vale_ini(cfg)
        if ini is None and slug.replace("_", "-") in {"marine-policy", "marinepolicy"}:
            ini = marine_policy_vale_ini(working.parent)
            if ini is not None:
                cfg.peer_review_vale_config = ini
        use_vale = bool(sh.which("vale")) and (
            ini is not None or resolve_vale_ini(cfg) is not None
        )
        if not use_vale:
            skipped.append("vale_unavailable")
        use_ai = cfg.factory_ai_model != "off" and extra_available()
        if not use_ai:
            skipped.append("ai_model_unavailable")
        use_for = cfg.factory_forensics != "off" and bool(sh.which("paperguard"))
        if not use_for:
            skipped.append("forensics_unavailable")
        from ..cli_runtime import _spinner

        review_path = working
        if use_vale:
            review_path = working.parent / "manuscript.txt"
            atomic_write_text(
                review_path, _vale_manuscript(working.read_text(encoding="utf-8"))
            )
        client = ctx.get("llm_client")
        if "llm_client" not in ctx:
            client = _factory_llm_client(cfg)
            ctx["llm_client"] = client
        collections, scope_items = _review_scope(cfg, ctx)
        with _spinner("Peer review") as spin:
            pack = build_peer_review(
                cfg,
                file_path=review_path,
                lanes=lanes,
                llm_client=client,
                use_vale=use_vale,
                use_ai_model=use_ai,
                use_forensics=use_for,
                collections=collections,
                scope_items=scope_items,
                on_status=spin,
            )
        pack = _strip_context_web(pack)
        if isinstance(pack, dict):
            pack["findings"] = drop_absence_findings(pack.get("findings") or [])
            _copy_context_log(pack, working.parent, ctx["notes_path"])
        return pack, skipped

    def critique_revise(  # pragma: no cover
        cfg: Config, working: Path, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        from ..rewrite import build_rewrite

        try:
            lanes = resolve_factory_lanes(cfg)
        except ValueError as exc:
            return {"skipped": f"lanes_invalid:{exc}"}
        skipped: list[str] = []
        notes: list[str] = []
        original = working.read_text(encoding="utf-8")
        current = original
        allowed = set(ctx.get("allowed_keys") or [])
        client = ctx.get("llm_client")
        if "llm_client" not in ctx:
            client = _factory_llm_client(cfg)
            ctx["llm_client"] = client
        rewrite_cfg = dataclass_replace(
            cfg, rewrite_critic=bool(getattr(cfg, "factory_critic", True))
        )
        applied_pass = False
        for attempt in range(CRITIQUE_REVISE_CAP):
            try:
                pack, extra_skip = _peer_review_once(cfg, working, ctx, lanes=lanes)
            except Exception as exc:
                skipped.append(f"peer_review_unavailable:{exc}")
                break
            skipped.extend(
                s for s in extra_skip if s not in OPTIONAL_REVIEW_SKIPS
            )
            optional = [s for s in extra_skip if s in OPTIONAL_REVIEW_SKIPS]
            if optional:
                _append_notes(
                    ctx["notes_path"],
                    [f"optional extra: {s}" for s in optional],
                )
            if not isinstance(pack, dict):
                skipped.append("peer_review_unavailable")
                break
            ctx["peer_review_pack"] = pack
            vale_notes = []
            for row in pack.get("findings") or []:
                if not isinstance(row, dict):
                    continue
                code = str(row.get("code") or "")
                detail = str(row.get("detail") or "")
                if code.startswith("vale_") or "MarinePolicy" in detail:
                    vale_notes.append(f"vale: {code} {detail}".strip())
            _append_notes(ctx["notes_path"], vale_notes)
            try:
                payload = build_rewrite(
                    rewrite_cfg,
                    pack=pack,
                    manuscript=working,
                    areas=CRITIQUE_AREAS,
                    comments="substantive",
                    llm_client=client,
                )
            except Exception as exc:
                skipped.append(f"revise_unavailable:{exc}")
                break
            rows = (payload.get("plan") or {}).get("edits") or []
            updated, applied = apply_marker_safe_edits(current, rows, allowed=allowed)
            if not applied:
                notes.extend(_suggested_finding_notes(pack.get("findings") or []))
                break
            current = updated
            applied_pass = True
            atomic_write_text(working, current)
            if attempt + 1 >= CRITIQUE_REVISE_CAP:
                notes.extend(_suggested_finding_notes(pack.get("findings") or []))
        _append_notes(ctx["notes_path"], notes)
        out: dict[str, Any] = {}
        if skipped:
            out["skipped"] = ";".join(dict.fromkeys(skipped))
        if notes:
            out["notes"] = notes
        if applied_pass and current != original:
            out["text"] = current
        return out

    def rewrite(  # pragma: no cover
        cfg: Config, working: Path, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        from ..rewrite import build_rewrite

        pack = ctx.get("peer_review_pack")
        if not isinstance(pack, dict):
            return {"skipped": "rewrite_needs_peer_review_pack"}
        try:
            payload = build_rewrite(
                cfg,
                pack=pack,
                manuscript=working,
                areas=("style",),
                comments="substantive",
            )
        except Exception as exc:
            return {"skipped": f"rewrite_unavailable:{exc}"}
        rows = (payload.get("plan") or {}).get("edits") or []
        text = working.read_text(encoding="utf-8")
        updated, applied = apply_marker_safe_edits(
            text, rows, allowed=set(ctx.get("allowed_keys") or [])
        )
        if not applied:
            return {}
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

    def compress(  # pragma: no cover
        cfg: Config, working: Path, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        text = working.read_text(encoding="utf-8")
        updated, stats = compress_manuscript(text)
        dropped = int(stats.get("dropped_paragraphs") or 0) + int(
            stats.get("dropped_sentences") or 0
        )
        notes_path = ctx.get("notes_path")
        if dropped and isinstance(notes_path, Path):
            extra = notes_path.read_text(encoding="utf-8") if notes_path.is_file() else ""
            atomic_write_text(
                notes_path,
                extra
                + f"compress: dropped {stats.get('dropped_paragraphs', 0)} paragraphs, "
                f"{stats.get('dropped_sentences', 0)} sentences\n",
            )
        if updated == text:
            return {}
        return {"text": updated}

    def compose(  # pragma: no cover
        cfg: Config, working: Path, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        text = working.read_text(encoding="utf-8")
        sectional, stats = compose_by_section(cfg, text, ctx)
        glued = compose_manuscript(cfg, sectional, ctx)
        updated = glued if glued is not None else sectional
        if glued is None:
            skip = str(ctx.get("compose_skip") or "compose_unavailable")
            if updated != text:
                return {"text": updated, "skipped": skip}
            return {"skipped": skip}
        if updated == text:
            return {}
        return {"text": updated}

    def assess(  # pragma: no cover
        cfg: Config, working: Path, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        from .assess import (
            assess_draft,
            load_write_meta,
            write_assess,
        )
        from .write import deepen_draft

        text = working.read_text(encoding="utf-8")
        factory_id = str(ctx.get("factory_id") or "")
        meta = load_write_meta(
            factory_dir(cfg, factory_id) / "paper" / "write_meta.json"
        )
        unused = list(meta.get("unused_snippets") or [])
        option = ctx.get("option") or {}
        selection = ctx.get("selection") or {}
        prompt = str(ctx.get("prompt") or selection.get("question") or "")
        payload = assess_draft(
            text,
            prompt=prompt,
            question=str(selection.get("question") or option.get("question") or ""),
            approach=str(selection.get("approach") or option.get("approach") or ""),
            unused_snippets=unused,
            option=option,
        )
        mode = str(getattr(cfg, "factory_deepen", "unused") or "unused")
        payload["deepen"] = bool(payload.get("deepen")) and mode not in {
            "off",
            "false",
            "0",
            "no",
        }
        if factory_id:
            write_assess(cfg, factory_id, payload)
        notes = list(payload.get("notes") or [])
        retrieve = ctx.get("retrieve")
        complete = ctx.get("complete")
        if (
            payload.get("deepen")
            and not ctx.get("already_deepened")
            and retrieve is not None
            and complete is not None
            and factory_id
        ):
            headings = {
                str(h)
                for h in (payload.get("thin_headings") or [])
                if h
            }
            if not headings:
                headings = {
                    str(row.get("heading") or "")
                    for row in unused
                    if row.get("heading")
                }
            deepened = deepen_draft(
                cfg,
                factory_id=factory_id,
                option=option,
                selection=selection,
                retrieve=retrieve,
                complete=complete,
                headings=headings,
                unused_snippets=unused,
                unread=set(ctx.get("unread") or []),
                records=ctx.get("records") or {},
                text=text,
            )
            ctx["already_deepened"] = True
            composed = compose_manuscript(cfg, deepened, ctx)
            text = composed if composed is not None else deepened
            notes.append("deepened once from unused passages")
            payload = assess_draft(
                text,
                prompt=prompt,
                question=str(selection.get("question") or option.get("question") or ""),
                approach=str(
                    selection.get("approach") or option.get("approach") or ""
                ),
                unused_snippets=[],
                option=option,
            )
            payload["deepen"] = False
            payload["deepened"] = True
            write_assess(cfg, factory_id, payload)
            return {"text": text, "notes": notes}
        return {"notes": notes}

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
            prompt = TELL_LOOP_PROMPT + frozen
            try:
                request = ChatRequest(
                    model=cfg.llm_model,
                    messages=({"role": "user", "content": prompt},),
                    timeout_seconds=finish_llm_timeout(cfg),
                    temperature=0.2,
                    think=False,
                    num_ctx=ctx_tokens_for(
                        prompt, max_num_ctx=int(cfg.llm_max_num_ctx or 32768)
                    ),
                )
                from ..cli_runtime import _spinner

                with _spinner("Tell-loop…"):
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

    def plain_sidecar(  # pragma: no cover
        cfg: Config, working: Path, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        from ..rewrite_grounding import freeze_tokens, thaw

        text = working.read_text(encoding="utf-8")
        dest = working.parent / "draft.plain.md"
        allowed = set(ctx.get("allowed_keys") or [])
        client = ctx.get("llm_client")
        if "llm_client" not in ctx:
            client = _factory_llm_client(cfg)
            ctx["llm_client"] = client
        if client is None:
            write_plain_sidecar(dest, text, "", allowed=allowed)
            return {"skipped": "plain_sidecar_unavailable"}
        try:
            from ..llm.client import ChatRequest, chat, ctx_tokens_for
        except Exception as exc:
            write_plain_sidecar(dest, text, "", allowed=allowed)
            return {"skipped": f"plain_sidecar_unavailable:{exc}"}
        frozen, mapping = freeze_tokens(text)
        prompt = PLAIN_SIDECAR_PROMPT + frozen
        try:
            request = ChatRequest(
                model=cfg.llm_model,
                messages=({"role": "user", "content": prompt},),
                timeout_seconds=finish_llm_timeout(cfg),
                temperature=0.2,
                think=False,
                num_ctx=ctx_tokens_for(
                    prompt, max_num_ctx=int(cfg.llm_max_num_ctx or 32768)
                ),
            )
            from ..cli_runtime import _spinner

            with _spinner("Plain sidecar…"):
                raw = chat(client, request)
        except Exception as exc:
            write_plain_sidecar(dest, text, "", allowed=allowed)
            return {"skipped": f"plain_sidecar_unavailable:{exc}"}
        edited = thaw(raw or "", mapping)
        if write_plain_sidecar(dest, text, edited, allowed=allowed):
            return {"notes": ["plain_sidecar: draft.plain.md"]}
        return {"skipped": "plain_sidecar_reverted"}

    return {
        "evidence": evidence,
        "stuff": stuff,
        "compress": compress,
        "claim_check": claim_check,
        "cite_support": cite_support,
        "screen": screen,
        "critique_revise": critique_revise,
        "rewrite": rewrite,
        "compose": compose,
        "scrub": scrub,
        "discourse": discourse,
        "tell_loop": tell_loop,
        "assess": assess,
        "plain_sidecar": plain_sidecar,
    }


def _cited_preprint_vor_map(
    cfg: Config, items: list[Any], *, client: Any
) -> dict[str, str]:
    """item_key → published DOI for cited preprints. Empty when offline."""
    if client is None:
        return {}
    from ..resolve import (
        IdentifierCache,
        VersionLink,
        is_preprint_doi,
        normalize_doi,
        version_link,
    )

    cache = IdentifierCache()
    out: dict[str, str] = {}
    for item in items:
        doi = normalize_doi(getattr(item, "doi", None))
        key = str(getattr(item, "key", "") or "")
        if not key or not doi or not is_preprint_doi(doi):
            continue
        try:
            link = version_link(client, doi, cfg.email, cache)
        except Exception:
            link = None
        if not isinstance(link, VersionLink):
            continue
        published = normalize_doi(link.published_doi) or ""
        if published and published != doi:
            out[key] = published
    return out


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
