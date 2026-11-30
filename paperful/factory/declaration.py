"""Deterministic generative-AI declaration for factory runs."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from ..config import Config
from ..fsio import atomic_write_json, atomic_write_text
from .schemas import LLM_LEDGER_SCHEMA, factory_dir

Detail = Literal["simple", "complete"]
Scope = Literal["", "generative", "all"]

SECTION_TITLE = (
    "Declaration of generative AI and AI-assisted technologies "
    "in the manuscript preparation process"
)
STEM = (
    "During the preparation of this work the author used Paperful "
    "in the production of this manuscript."
)
RESPONSIBILITY = (
    "After using this tool, the author reviewed and edited the content as needed "
    "and takes full responsibility for the content of the published article."
)


@dataclass(frozen=True)
class FeatureSpec:
    id: str
    generative: Literal["yes", "no", "depends"]
    llm_involved: bool
    descriptor: str


# Catalog order is declaration order. Cautious frame: depends ≡ yes when filtering.
FEATURE_CATALOG: tuple[FeatureSpec, ...] = (
    FeatureSpec(
        "query_distill",
        "depends",
        True,
        "distill search queries with a language model",
    ),
    FeatureSpec(
        "options",
        "yes",
        True,
        "propose passage-grounded outlines",
    ),
    FeatureSpec(
        "strengthen",
        "yes",
        True,
        "revise the working outline",
    ),
    FeatureSpec(
        "write",
        "yes",
        True,
        "draft passage-grounded working-paper prose",
    ),
    FeatureSpec(
        "compose",
        "yes",
        True,
        "tighten section prose with a language model",
    ),
    FeatureSpec(
        "critique_revise",
        "yes",
        True,
        "generate suggested peer-review comments",
    ),
    FeatureSpec(
        "rewrite",
        "yes",
        True,
        "propose locatable edits from a peer-review pack",
    ),
    FeatureSpec(
        "tell_loop",
        "yes",
        True,
        "rewrite stock AI phrasing",
    ),
    FeatureSpec(
        "plain_sidecar",
        "depends",
        True,
        "produce a readability sidecar",
    ),
    FeatureSpec(
        "ai_model",
        "no",
        True,
        "run an optional AI-prose detector",
    ),
)

_CATALOG_BY_ID = {f.id: f for f in FEATURE_CATALOG}

# Hygiene step name → catalog id (when the step implies LLM use).
_HYGIENE_TO_FEATURE = {
    "compose": "compose",
    "critique_revise": "critique_revise",
    "rewrite": "rewrite",
    "tell_loop": "tell_loop",
    "plain_sidecar": "plain_sidecar",
}


class DeclarationFlagError(ValueError):
    """Invalid combination of declaration CLI flags."""


def resolve_declaration_mode(
    *,
    simple: bool = False,
    complete: bool = False,
    generative: bool = False,
    all_llm: bool = False,
    default_detail: str = "simple",
    default_scope: str = "",
) -> tuple[Detail, Scope]:
    """Resolve CLI/config into ``(detail, scope)``.

    Defaults: detail ``simple``, scope empty. ``--complete`` alone implies
    scope ``generative``. Config defaults apply only when no CLI detail/scope
    flags are set.
    """
    if simple and complete:
        raise DeclarationFlagError("--simple and --complete are mutually exclusive")
    if generative and all_llm:
        raise DeclarationFlagError("--generative and --all are mutually exclusive")

    cli_detail = simple or complete
    cli_scope = generative or all_llm

    if simple:
        detail: Detail = "simple"
    elif complete:
        detail = "complete"
    else:
        raw = str(default_detail or "simple").strip().lower() or "simple"
        if raw not in {"simple", "complete"}:
            raise DeclarationFlagError(
                f"declaration_detail must be simple or complete, got {default_detail!r}"
            )
        detail = raw  # type: ignore[assignment]

    if generative:
        scope: Scope = "generative"
    elif all_llm:
        scope = "all"
    elif cli_detail and complete:
        # --complete alone → generative
        scope = "generative"
    elif cli_detail and simple:
        scope = ""
    elif not cli_scope:
        raw_s = str(default_scope or "").strip().lower()
        if raw_s in {"", "none", "off"}:
            scope = "generative" if detail == "complete" else ""
        elif raw_s in {"generative", "all"}:
            scope = raw_s  # type: ignore[assignment]
        else:
            raise DeclarationFlagError(
                "declaration_scope must be empty, generative, or all, "
                f"got {default_scope!r}"
            )
    else:
        scope = ""

    if detail == "complete" and scope == "":
        scope = "generative"
    return detail, scope


def _status_rank(status: str) -> int:
    order = {"ran": 3, "degraded": 2, "skipped": 1, "absent": 0}
    return order.get(status, 0)


def _merge_status(prev: str, new: str) -> str:
    return new if _status_rank(new) >= _status_rank(prev) else prev


def _hygiene_status_map(
    hygiene_steps: list[dict[str, Any]] | None,
    skipped: list[str] | None,
    degraded: list[str] | None,
) -> dict[str, str]:
    out: dict[str, str] = {}
    for row in hygiene_steps or []:
        if not isinstance(row, dict):
            continue
        step = str(row.get("step") or "").strip()
        feat = _HYGIENE_TO_FEATURE.get(step)
        if not feat:
            continue
        status = str(row.get("status") or "").strip().lower()
        if status in {"done", "ok", "ran", "success"}:
            mapped = "ran"
        elif status in {"degraded"}:
            mapped = "degraded"
        elif status in {"skipped", "skip"}:
            mapped = "skipped"
        else:
            mapped = "ran" if status else "absent"
        out[feat] = _merge_status(out.get(feat, "absent"), mapped)

    skip_blob = " ".join(str(x) for x in (skipped or []))
    deg_blob = " ".join(str(x) for x in (degraded or []))
    if "ai_model" in skip_blob or "ai_model" in deg_blob:
        if "ai_model_unavailable" in skip_blob or "ai_model_unavailable" in deg_blob:
            out["ai_model"] = _merge_status(out.get("ai_model", "absent"), "skipped")
        elif "ai_model_timeout" in skip_blob or "ai_model_timeout" in deg_blob:
            out["ai_model"] = _merge_status(out.get("ai_model", "absent"), "degraded")
        else:
            out["ai_model"] = _merge_status(out.get("ai_model", "absent"), "ran")
    return out


def build_llm_ledger(
    cfg: Config,
    factory_id: str,
    *,
    telemetry: dict[str, Any] | None = None,
    cursor: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a ledger from on-disk artifacts + telemetry (no live model calls)."""
    root = factory_dir(cfg, factory_id)
    paper = root / "paper"
    telemetry = dict(telemetry or {})
    if not telemetry and (paper / "telemetry.json").is_file():
        try:
            telemetry = json.loads((paper / "telemetry.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            telemetry = {}

    cursor = dict(cursor or {})
    if not cursor and (root / "cursor.json").is_file():
        try:
            cursor = json.loads((root / "cursor.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            cursor = {}

    queries: dict[str, Any] = {}
    if (root / "queries.json").is_file():
        try:
            queries = json.loads((root / "queries.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            queries = {}

    selection: dict[str, Any] = {}
    if (root / "selection.json").is_file():
        try:
            selection = json.loads((root / "selection.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            selection = {}

    stage_timings = telemetry.get("stage_timings") or cursor.get("stage_timings") or {}
    if not isinstance(stage_timings, dict):
        stage_timings = {}
    hygiene_steps = telemetry.get("hygiene_steps") or []
    if not isinstance(hygiene_steps, list):
        hygiene_steps = []
    skipped = list(telemetry.get("skipped") or [])
    degraded = list(telemetry.get("degraded") or [])
    hyg = _hygiene_status_map(hygiene_steps, skipped, degraded)

    provider = str(getattr(cfg, "llm_provider", "") or "")
    model = str(getattr(cfg, "llm_model", "") or "")
    query_model = str(queries.get("model") or model or "")

    statuses: dict[str, str] = {f.id: "absent" for f in FEATURE_CATALOG}

    q_mode = str(queries.get("mode") or "").strip().lower()
    if q_mode == "distilled":
        statuses["query_distill"] = "ran"
    elif q_mode in {"passthrough", "fallback"}:
        statuses["query_distill"] = "skipped"
    elif (root / "queries.json").is_file():
        statuses["query_distill"] = "skipped"

    if float(stage_timings.get("options_s") or 0) > 0 or (root / "options").is_dir():
        statuses["options"] = "ran"
    if float(stage_timings.get("strengthen_s") or 0) > 0 or bool(
        selection.get("outline_revised")
    ):
        statuses["strengthen"] = "ran"
    if float(stage_timings.get("write_s") or 0) > 0 or (paper / "draft.md").is_file():
        statuses["write"] = "ran"

    for feat_id, status in hyg.items():
        statuses[feat_id] = _merge_status(statuses.get(feat_id, "absent"), status)

    # Detector: if critique ran and ai_model not already set, infer from config.
    if statuses.get("critique_revise") == "ran" and statuses.get("ai_model") == "absent":
        ai_mode = str(getattr(cfg, "factory_ai_model", "if_available") or "").lower()
        if ai_mode == "off":
            statuses["ai_model"] = "skipped"
        elif "ai_model_unavailable" in " ".join(str(x) for x in skipped):
            statuses["ai_model"] = "skipped"
        # Leave absent unless we have positive evidence — do not invent detector use.

    features: list[dict[str, Any]] = []
    for spec in FEATURE_CATALOG:
        status = statuses.get(spec.id, "absent")
        row: dict[str, Any] = {
            "id": spec.id,
            "status": status,
            "generative": spec.generative,
            "llm_involved": spec.llm_involved,
            "descriptor": spec.descriptor,
        }
        if status in {"ran", "degraded"} and spec.llm_involved:
            row["model"] = query_model if spec.id == "query_distill" else model
            row["provider"] = provider
        features.append(row)

    return {
        "schema": LLM_LEDGER_SCHEMA,
        "factory_id": factory_id,
        "provider": provider,
        "model": model,
        "features": features,
        "declaration_detail": str(cursor.get("declaration_detail") or "simple"),
        "declaration_scope": str(cursor.get("declaration_scope") or ""),
    }


def _disclosable(feature: dict[str, Any], *, scope: Scope) -> bool:
    status = str(feature.get("status") or "")
    if status not in {"ran", "degraded"}:
        return False
    if scope == "all":
        return bool(feature.get("llm_involved"))
    if scope == "generative":
        gen = str(feature.get("generative") or "no")
        # Cautious frame: depends counts as generative.
        return gen in {"yes", "depends"}
    return False


def _join_descriptors(descriptors: list[str]) -> str:
    if not descriptors:
        return ""
    if len(descriptors) == 1:
        return descriptors[0]
    if len(descriptors) == 2:
        return f"{descriptors[0]} and {descriptors[1]}"
    return ", ".join(descriptors[:-1]) + f", and {descriptors[-1]}"


def render_declaration(
    ledger: dict[str, Any],
    *,
    detail: Detail | str = "simple",
    scope: Scope | str = "",
) -> str:
    """Render declaration text. Empty generative scope falls back to bare stem."""
    detail_n: Detail = "complete" if str(detail).strip().lower() == "complete" else "simple"
    scope_raw = str(scope or "").strip().lower()
    scope_n: Scope
    if scope_raw in {"generative", "all"}:
        scope_n = scope_raw  # type: ignore[assignment]
    else:
        scope_n = "generative" if detail_n == "complete" else ""

    features = [
        f
        for f in (ledger.get("features") or [])
        if isinstance(f, dict) and _disclosable(f, scope=scope_n)
    ]

    def _wrap(body: str) -> str:
        return f"## {SECTION_TITLE}\n\n{body.rstrip()}\n"

    if detail_n == "simple" and scope_n == "":
        return _wrap(f"{STEM} {RESPONSIBILITY}")

    if not features:
        return _wrap(f"{STEM} {RESPONSIBILITY}")

    if detail_n == "simple":
        desc = _join_descriptors(
            [str(f.get("descriptor") or "").strip() for f in features if f.get("descriptor")]
        )
        if not desc:
            return _wrap(f"{STEM} {RESPONSIBILITY}")
        return _wrap(f"{STEM.rstrip('.')} to {desc}. {RESPONSIBILITY}")

    lines = [STEM, "", "Paperful features used:"]
    models: list[str] = []
    for feat in features:
        bit = f"- {feat.get('descriptor') or feat.get('id')}"
        model = str(feat.get("model") or "").strip()
        provider = str(feat.get("provider") or "").strip()
        if model or provider:
            tag = model or provider
            if provider and model:
                tag = f"{provider}/{model}" if not model.startswith(provider) else model
            bit += f" (model: {tag})"
            if tag not in models:
                models.append(tag)
        lines.append(bit)
    if models:
        lines.append("")
        lines.append("Models: " + "; ".join(models))
    lines.append("")
    lines.append(RESPONSIBILITY)
    return _wrap("\n".join(lines))


def write_declaration_artifacts(
    cfg: Config,
    factory_id: str,
    *,
    detail: Detail | str,
    scope: Scope | str,
    telemetry: dict[str, Any] | None = None,
    cursor: dict[str, Any] | None = None,
) -> tuple[Path, Path]:
    """Write ``llm_ledger.json`` and ``declaration.md``; append notes pointer."""
    paper = factory_dir(cfg, factory_id) / "paper"
    paper.mkdir(parents=True, exist_ok=True)
    ledger = build_llm_ledger(
        cfg, factory_id, telemetry=telemetry, cursor=cursor
    )
    ledger["declaration_detail"] = str(detail)
    ledger["declaration_scope"] = str(scope or "")
    ledger_path = paper / "llm_ledger.json"
    atomic_write_json(ledger_path, ledger)
    text = render_declaration(ledger, detail=detail, scope=scope)
    decl_path = paper / "declaration.md"
    atomic_write_text(decl_path, text)
    notes_path = paper / "notes.md"
    prev = notes_path.read_text(encoding="utf-8") if notes_path.is_file() else ""
    pointer = "declaration: paper/declaration.md\n"
    if pointer not in prev:
        atomic_write_text(notes_path, prev + pointer)
    return ledger_path, decl_path
