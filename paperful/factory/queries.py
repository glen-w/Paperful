"""Distill a factory writing brief into OpenAlex-ready search queries."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ..config import Config
from .schemas import QUERIES_SCHEMA

CompleteJson = Callable[[str], dict[str, Any]]

_SIMPLE_MAX_CHARS = 80
_QUERY_MAX_CHARS = 120
_OUTLINE_MARKERS = re.compile(
    r"(?i)\b("
    r"organis[ez]|sections?\s+on|around the|package[- ]deal|"
    r"add dedicated|emphasis on|narrative review|working paper|"
    r"literature review|organise the paper|organize the paper"
    r")\b|\(\s*1\s*\)|^\s*\d+[\.)]\s",
    re.M,
)
_OUTLINE_VERBS = re.compile(
    r"(?i)\b("
    r"organis[ez]|organise the paper|organize the paper|"
    r"add dedicated|write a|narrative review|literature review|"
    r"emphasis on|sections?\s+on"
    r")\b"
)


@dataclass
class QueryPack:
    prompt: str
    mode: str  # distilled | passthrough | fallback
    core: str
    queries: list[str] = field(default_factory=list)
    model: str = ""
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema": QUERIES_SCHEMA,
            "prompt": self.prompt,
            "mode": self.mode,
            "core": self.core,
            "queries": list(self.queries),
            "model": self.model,
            "notes": list(self.notes),
        }


def is_simple_prompt(prompt: str) -> bool:
    text = (prompt or "").strip()
    if not text or "\n" in text or len(text) > _SIMPLE_MAX_CHARS:
        return False
    return _OUTLINE_MARKERS.search(text) is None


def distill_queries(
    cfg: Config,
    prompt: str,
    *,
    complete_json: CompleteJson | None = None,
) -> QueryPack:
    """Turn a factory prompt into one or more short OpenAlex search strings."""
    text = (prompt or "").strip()
    if not text:
        return QueryPack(
            prompt="",
            mode="passthrough",
            core="",
            queries=[],
            notes=["empty_prompt"],
        )

    mode_cfg = (getattr(cfg, "factory_query_distill", None) or "auto").strip().lower()
    if mode_cfg not in {"auto", "on", "off"}:
        mode_cfg = "auto"
    max_q = _clamp_query_max(getattr(cfg, "factory_query_max", 6))

    if mode_cfg == "off" or (mode_cfg == "auto" and is_simple_prompt(text)):
        return _passthrough(text, max_q=max_q)

    if complete_json is None and not bool(getattr(cfg, "llm_enabled", False)):
        return _fallback(text, max_q=max_q, note="llm_disabled")

    completer = complete_json or _default_complete_json(cfg)
    try:
        payload = completer(_distill_prompt(text, max_q=max_q))
    except Exception as exc:
        return _fallback(text, max_q=max_q, note=f"queries_fallback:{exc}")

    if not isinstance(payload, dict):
        return _fallback(text, max_q=max_q, note="queries_fallback:invalid_json")

    core_raw = str(payload.get("core") or "").strip()
    raw_queries = payload.get("queries")
    if not isinstance(raw_queries, list):
        raw_queries = []
    cleaned, notes = validate_queries(
        [str(item) for item in raw_queries],
        core=core_raw,
        max_q=max_q,
    )
    if not cleaned:
        return _fallback(text, max_q=max_q, note="queries_fallback:empty_after_validate")

    core = core_raw or _fallback_core(cleaned[0])
    if core and cleaned[0].casefold() != core.casefold():
        cleaned = [core, *[q for q in cleaned if q.casefold() != core.casefold()]]
        cleaned = cleaned[:max_q]

    model = str(getattr(cfg, "llm_model", "") or "")
    return QueryPack(
        prompt=text,
        mode="distilled",
        core=core or cleaned[0],
        queries=cleaned,
        model=model,
        notes=notes,
    )


def validate_queries(
    queries: list[str],
    *,
    core: str = "",
    max_q: int = 6,
) -> tuple[list[str], list[str]]:
    """Drop long / outline-shaped lines; casefold-dedupe; clamp length."""
    notes: list[str] = []
    out: list[str] = []
    seen: set[str] = set()
    limit = _clamp_query_max(max_q)
    for raw in queries:
        line = " ".join(str(raw or "").split()).strip()
        if not line:
            continue
        if len(line) > _QUERY_MAX_CHARS:
            notes.append("dropped_long_query")
            continue
        if _OUTLINE_VERBS.search(line):
            notes.append("dropped_outline_query")
            continue
        key = line.casefold()
        if key in seen:
            continue
        seen.add(key)
        out.append(line)
        if len(out) >= limit:
            break
    if core:
        core_line = " ".join(core.split()).strip()
        if (
            core_line
            and len(core_line) <= _QUERY_MAX_CHARS
            and not _OUTLINE_VERBS.search(core_line)
            and core_line.casefold() not in seen
        ):
            out = [core_line, *out][:limit]
    return out, notes


def _passthrough(text: str, *, max_q: int) -> QueryPack:
    core = _fallback_core(text)
    queries, notes = validate_queries([text], core=core, max_q=max_q)
    if not queries:
        queries = [text[:_QUERY_MAX_CHARS]]
    return QueryPack(
        prompt=text,
        mode="passthrough",
        core=core or queries[0],
        queries=queries[:1],
        notes=notes,
    )


def _fallback(text: str, *, max_q: int, note: str) -> QueryPack:
    core = _fallback_core(text)
    seed = core or text[:_QUERY_MAX_CHARS]
    queries, notes = validate_queries([seed], core=core, max_q=max_q)
    if not queries:
        queries = [seed]
    notes = [note, *notes]
    return QueryPack(
        prompt=text,
        mode="fallback",
        core=core or queries[0],
        queries=queries[:1],
        notes=notes,
    )


def _fallback_core(text: str) -> str:
    quoted = re.search(r'"([^"]{2,80})"', text)
    if quoted:
        return quoted.group(1).strip()
    tokens = text.replace("\n", " ").split()
    return " ".join(tokens[:6]).rstrip(".,;:")


def _clamp_query_max(raw: Any) -> int:
    try:
        value = int(raw)
    except (TypeError, ValueError):
        value = 6
    return max(1, min(8, value))


def _distill_prompt(text: str, *, max_q: int) -> str:
    return (
        "Distill this academic writing brief into OpenAlex keyword searches. "
        f'Return JSON {{"core": "...", "queries": ["...", ...]}} with 1-{max_q} '
        "short queries. Prefer a short core topic plus core-anchored facet "
        'queries (for example "BBNJ" AND "marine genetic resources") when the '
        "brief lists elements or sections. No full sentences. No words like "
        "organise, narrative review, or add dedicated sections. Brief:\n"
        f"{text}"
    )


def _default_complete_json(cfg: Config) -> CompleteJson:
    from ..llm import CompletionRequest, LLMClientError, get_client
    from ..llm.client import ctx_tokens_for

    client = get_client(cfg)

    def complete(prompt: str) -> dict[str, Any]:
        try:
            payload = client.complete_json(
                CompletionRequest(
                    model=cfg.llm_model,
                    prompt=prompt,
                    json_mode=True,
                    num_ctx=ctx_tokens_for(
                        prompt, max_num_ctx=cfg.llm_max_num_ctx
                    ),
                )
            )
        except LLMClientError as exc:
            raise RuntimeError(str(exc)) from exc
        if not isinstance(payload, dict):
            raise RuntimeError("distill returned non-object JSON")
        return payload

    return complete
