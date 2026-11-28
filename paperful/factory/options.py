"""Propose grounded options and validate locators against retrieval."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..config import Config
from ..fsio import atomic_write_json, atomic_write_text
from .schemas import (
    ABSENCE_FORBIDDEN,
    APPROACHES,
    OPTION_SCHEMA,
    SELECTION_SCHEMA,
    factory_dir,
    utc_now,
)

ProposeFn = Callable[[dict[str, Any]], list[dict[str, Any]]]
RetrieveFn = Callable[[str, list[str]], list[dict[str, Any]]]


class FactoryOptionsError(ValueError):
    def __init__(self, message: str, *, code: int = 1):
        super().__init__(message)
        self.code = code


@dataclass
class OptionResult:
    survivors: list[dict[str, Any]] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)
    needs_human: bool = True


_KEY_RE = re.compile(r"^[A-Z0-9]{8}$")


def _has_absence_claim(text: str) -> bool:
    low = (text or "").lower()
    return any(phrase in low for phrase in ABSENCE_FORBIDDEN)


def _section_keys(section: dict[str, Any]) -> list[str]:
    keys: list[str] = []
    for raw in section.get("item_keys") or section.get("keys") or []:
        key = str(raw).strip()
        if key:
            keys.append(key)
    for loc in section.get("locators") or []:
        if isinstance(loc, dict) and loc.get("item_key"):
            keys.append(str(loc["item_key"]).strip())
        elif isinstance(loc, str) and loc.strip():
            keys.append(loc.strip().split()[0])
    return list(dict.fromkeys(keys))


def cover_passages(
    retrieve_fn: RetrieveFn,
    prompt: str,
    keys: list[str],
    *,
    cap: int = 24,
    per_key: int = 2,
) -> list[dict[str, Any]]:
    """Round-robin hits across keys so one paper cannot fill the proposer window."""
    pool = [k for k in keys if k]
    if not pool:
        return []
    buckets: dict[str, list[dict[str, Any]]] = {k: [] for k in pool}
    order: list[str] = []

    def _take(hits: list[dict[str, Any]]) -> None:
        for hit in hits:
            key = str(hit.get("item_key") or "").strip()
            if key not in buckets:
                continue
            if len(buckets[key]) >= per_key:
                continue
            buckets[key].append(hit)
            if key not in order:
                order.append(key)

    _take(list(retrieve_fn(prompt, pool) or []))
    for key in pool:
        if len(order) >= cap:
            break
        if buckets[key]:
            continue
        _take(list(retrieve_fn(prompt, [key]) or []))
    out: list[dict[str, Any]] = []
    depth = 0
    while len(out) < cap:
        progressed = False
        for key in order:
            bucket = buckets[key]
            if depth < len(bucket):
                out.append(bucket[depth])
                progressed = True
                if len(out) >= cap:
                    break
        if not progressed:
            break
        depth += 1
    return out


def validate_option(
    option: dict[str, Any],
    *,
    retrieved_keys: set[str],
    methods_passages: bool,
    locator_index: dict[str, set[str]] | None = None,
    held_pdfs: set[str] | None = None,
    unread: set[str] | None = None,
) -> str | None:
    """Return a drop reason, or None if the option may be shown."""
    approach = str(option.get("approach") or "review").strip().lower()
    if approach not in APPROACHES:
        return "unknown_approach"
    if approach == "methods" and not methods_passages:
        return "methods_without_passages"
    blob = json.dumps(option, ensure_ascii=False)
    if _has_absence_claim(blob):
        return "absence_claim"
    sections = list(option.get("sections") or [])
    if not sections:
        return "no_sections"
    for section in sections:
        keys = _section_keys(section)
        if not keys:
            return "section_without_passage"
        for key in keys:
            if not _KEY_RE.match(key) or key not in retrieved_keys:
                return "free_text_key"
        if locator_index is not None:
            locators = section.get("locators") or []
            resolved = 0
            for loc in locators:
                if isinstance(loc, dict):
                    item_key = str(loc.get("item_key") or "")
                    pages = str(loc.get("pages") or loc.get("page") or "abstract")
                else:
                    item_key = str(loc).strip()
                    pages = "abstract"
                allowed = locator_index.get(item_key) or set()
                if item_key in retrieved_keys and (
                    not allowed or pages in allowed or pages in {"abstract", "body"}
                ):
                    resolved += 1
            if locators and resolved == 0:
                return "section_without_passage"
        if section.get("thin") and not keys:
            return "section_without_passage"
    unread_set = set(unread or [])
    held = set(held_pdfs or ())
    pool = (held & retrieved_keys) if held else (retrieved_keys - unread_set)
    used = {k for section in sections for k in _section_keys(section)}
    used_held = used & pool if pool else used
    if len(pool) >= 4 and len(used_held) < min(4, len(pool)):
        return "thin_keyset"
    return None


def _normalize(
    option: dict[str, Any],
    index: int,
    *,
    unread: set[str] | None = None,
) -> dict[str, Any]:
    unread = set(unread or [])
    sections_out = []
    allowed: list[str] = []
    for section in option.get("sections") or []:
        keys = _section_keys(section)
        held_only = [k for k in keys if k not in unread]
        if held_only:
            keys = held_only
        locators = []
        for loc in section.get("locators") or []:
            if isinstance(loc, dict):
                item_key = str(loc.get("item_key") or "")
                pages = str(loc.get("pages") or loc.get("page") or "abstract")
            else:
                item_key = str(loc)
                pages = "abstract"
            if item_key in unread:
                continue
            locators.append({"item_key": item_key, "pages": pages})
        if not locators:
            locators = [{"item_key": k, "pages": "abstract"} for k in keys]
        allowed.extend(keys)
        sections_out.append(
            {
                "heading": str(section.get("heading") or section.get("title") or ""),
                "job": str(section.get("job") or ""),
                "item_keys": keys,
                "locators": locators,
                "thin": bool(section.get("thin")) or not keys,
            }
        )
    return {
        "schema": OPTION_SCHEMA,
        "option_id": int(option.get("option_id") or index),
        "title": str(option.get("title") or f"Option {index}"),
        "approach": str(option.get("approach") or "review").strip().lower(),
        "question": str(option.get("question") or ""),
        "sections": sections_out,
        "will_not_claim": list(option.get("will_not_claim") or []),
        "thin": any(s.get("thin") for s in sections_out),
        "allowed_keys": sorted(set(allowed)),
    }


def default_proposer(
    cfg: Config,
    *,
    prompt: str,
    retrieve_fn: RetrieveFn,
    retrieved_keys: set[str],
) -> ProposeFn:
    def propose(corpus: dict[str, Any]) -> list[dict[str, Any]]:
        from ..llm import get_client
        from ..llm.client import ChatRequest, ctx_tokens_for
        from ..peer_review_llm import chat_with_json_retry, parse_llm_json

        unread = set(corpus.get("held_no_file") or [])
        held = [k for k in sorted(retrieved_keys) if k not in unread]
        pool = held or sorted(retrieved_keys)
        passages = cover_passages(retrieve_fn, prompt, pool)
        lines = []
        for hit in passages:
            lines.append(
                f"- {hit.get('item_key')} {hit.get('pages') or 'abstract'}: "
                f"{str(hit.get('text') or hit.get('passage') or '')[:400]}"
            )
        listed = ", ".join(
            sorted(
                {str(h.get("item_key") or "") for h in passages if h.get("item_key")}
            )
        )
        n_keys = max(
            1,
            len({str(h.get("item_key") or "") for h in passages if h.get("item_key")}),
        )
        spread = min(4, n_keys)
        user = (
            "Propose 2-4 working-paper options as JSON "
            '{"options":[{"option_id":1,"title":"...","approach":"review|argument|'
            'methods|policy","question":"...","sections":[{"heading":"...","job":"...",'
            '"item_keys":["KEY8CHR"],"locators":[{"item_key":"KEY8CHR","pages":"p. N"}]}],'
            '"will_not_claim":["..."]}]}. Use only listed keys and locators. '
            f"Each option must use at least {spread} distinct listed keys across "
            "3 or more sections. Do not rest a whole option on one paper. "
            "No absence claims.\n\nPrompt:\n"
            f"{prompt}\n\nListed keys: {listed}\n\nPassages:\n" + "\n".join(lines)
        )
        blob = json.dumps(corpus.get("counts") or {}, ensure_ascii=False) + user
        client = get_client(cfg)
        request = ChatRequest(
            model=cfg.llm_model,
            messages=({"role": "user", "content": user},),
            timeout_seconds=float(getattr(cfg, "llm_timeout_s", 120) or 120),
            temperature=0.2,
            json_mode=True,
            think=False,
            num_ctx=ctx_tokens_for(blob, max_num_ctx=int(cfg.llm_max_num_ctx or 32768)),
        )
        raw = chat_with_json_retry(client, request, label="factory options")
        data = parse_llm_json(raw) or {}
        options = data.get("options") or data.get("choices") or []
        return [row for row in options if isinstance(row, dict)]

    return propose


def propose_options(
    cfg: Config,
    *,
    factory_id: str,
    corpus: dict[str, Any],
    retrieved_keys: set[str],
    methods_passages: bool = False,
    propose: ProposeFn | None = None,
    retrieve_fn: RetrieveFn | None = None,
    prompt: str = "",
    locator_index: dict[str, set[str]] | None = None,
) -> OptionResult:
    n = max(2, int(cfg.factory_options))
    if not retrieved_keys:
        raise FactoryOptionsError("empty index; refuse options", code=1)
    if propose is None:
        if retrieve_fn is None:
            raise FactoryOptionsError(
                "factory options need a proposer (LLM or fixture)"
            )
        propose = default_proposer(
            cfg,
            prompt=prompt or str(corpus.get("collection") or ""),
            retrieve_fn=retrieve_fn,
            retrieved_keys=retrieved_keys,
        )
    raw_list = propose(corpus) or []
    survivors: list[dict[str, Any]] = []
    dropped: list[str] = []
    dest = factory_dir(cfg, factory_id) / "options"
    dest.mkdir(parents=True, exist_ok=True)
    for i, raw in enumerate(raw_list, start=1):
        if not isinstance(raw, dict):
            dropped.append(f"{i}:not_object")
            continue
        unread = set(corpus.get("held_no_file") or []) | set(
            corpus.get("public_metadata_dois") or []
        )
        held_pdfs = {
            str(k).strip() for k in (corpus.get("held_pdfs") or []) if str(k).strip()
        }
        reason = validate_option(
            raw,
            retrieved_keys=retrieved_keys,
            methods_passages=methods_passages,
            locator_index=locator_index,
            held_pdfs=held_pdfs or None,
            unread=unread,
        )
        if reason:
            dropped.append(f"{i}:{reason}")
            continue
        option = _normalize(raw, i, unread=unread)
        option_id = option["option_id"]
        atomic_write_json(dest / f"{option_id}.json", option)
        atomic_write_text(dest / f"{option_id}.md", render_option_md(option))
        survivors.append(option)
        if len(survivors) >= n:
            break
    return OptionResult(
        survivors=survivors,
        dropped=dropped,
        needs_human=True,
    )


def render_option_md(option: dict[str, Any]) -> str:
    lines = [
        f"# {option.get('title')}",
        "",
        f"Approach: {option.get('approach')}",
        "",
        str(option.get("question") or ""),
        "",
        "## Sections",
        "",
    ]
    for section in option.get("sections") or []:
        lines.append(f"### {section.get('heading')}")
        lines.append(str(section.get("job") or ""))
        keys = ", ".join(section.get("item_keys") or [])
        lines.append(f"Keys: {keys}")
        lines.append("")
    will_not = option.get("will_not_claim") or []
    if will_not:
        lines.append("## Will not claim")
        lines.extend(f"- {row}" for row in will_not)
        lines.append("")
    return "\n".join(lines)


def write_selection(
    cfg: Config,
    *,
    factory_id: str,
    option: dict[str, Any],
    fingerprint: str,
    public_metadata_dois: list[str] | None = None,
) -> Path:
    dest = factory_dir(cfg, factory_id)
    payload = {
        "schema": SELECTION_SCHEMA,
        "created_at": utc_now(),
        "option_id": option["option_id"],
        "file_hash": _file_hash(dest / "options" / f"{option['option_id']}.json"),
        "allowed_keys": list(option.get("allowed_keys") or []),
        "public_metadata_dois": list(public_metadata_dois or []),
        "authorizes_prose": True,
        "fingerprint": fingerprint,
        "question": option.get("question"),
        "approach": option.get("approach"),
        "outline_revised": False,
    }
    path = dest / "selection.json"
    atomic_write_json(path, payload)
    return path


def load_option(cfg: Config, factory_id: str, option_id: int) -> dict[str, Any]:
    path = factory_dir(cfg, factory_id) / "options" / f"{option_id}.json"
    if not path.is_file():
        raise FactoryOptionsError(f"no option {option_id}")
    return json.loads(path.read_text(encoding="utf-8"))


def _file_hash(path: Path) -> str:
    import hashlib

    if not path.is_file():
        return ""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]
