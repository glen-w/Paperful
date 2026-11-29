"""Refuse before any crawl when the factory is not allowed to run."""

from __future__ import annotations

from ..config import Config
from .schemas import AdmitError, parse_admit, parse_gates


class FactoryPreflightError(ValueError):
    """Operator-facing refusal. Exit 1."""

    def __init__(self, message: str, *, code: int = 1):
        super().__init__(message)
        self.code = code


def preflight(
    cfg: Config,
    *,
    collection: str,
    prompt: str,
    gates: str | None = None,
    admit: str | None = None,
    style: str | None = None,
    csl: str | None = None,
) -> None:
    if not (prompt or "").strip():
        raise FactoryPreflightError("factory needs a prompt")
    if not (collection or "").strip():
        raise FactoryPreflightError(
            "factory needs -C (a collection name). It will create that shelf if missing."
        )
    if not cfg.factory_enabled:
        raise FactoryPreflightError(
            "[factory].enabled is false. A prompt cannot turn it on."
        )
    if not cfg.snowball_enabled:
        raise FactoryPreflightError("[snowball].enabled is required")
    if not cfg.rag_enabled:
        raise FactoryPreflightError("[rag].enabled is required")
    if not cfg.llm_enabled:
        raise FactoryPreflightError("[llm].enabled is required")
    if cfg.factory_plots:
        raise FactoryPreflightError("[factory].plots true is a config error")
    if int(cfg.factory_cap) <= 0:
        raise FactoryPreflightError("[factory].cap 0 is a config error")
    preset = (cfg.factory_preset or "oa").strip().lower()
    try:
        admit_set = parse_admit(admit if admit is not None else cfg.factory_admit)
    except AdmitError as exc:
        raise FactoryPreflightError(str(exc)) from exc
    if preset == "eoi" and "campus" not in admit_set:
        raise FactoryPreflightError(
            "[factory].preset eoi needs campus admit (admit campus or all) "
            "and is refused unattended without it"
        )
    if preset not in {"oa", "eoi"}:
        raise FactoryPreflightError("[factory].preset must be oa or eoi")
    parse_gates(gates if gates is not None else cfg.factory_gates)
    for raw in (csl, style):
        text = str(raw or "").strip().lower()
        if text.startswith("http://") or text.startswith("https://"):
            raise FactoryPreflightError("factory will not download a style URL")
