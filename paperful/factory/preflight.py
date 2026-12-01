"""Refuse before any crawl when the factory is not allowed to run."""

from __future__ import annotations

from typing import Any

from ..config import Config
from .schemas import AdmitError, parse_admit, parse_gates


class FactoryPreflightError(ValueError):
    """Operator-facing refusal. Exit 1."""

    def __init__(self, message: str, *, code: int = 1):
        super().__init__(message)
        self.code = code


def empty_skip_collect_message(backend: Any, collection: str) -> str:
    """Operator text when ``--skip-collect`` points at a collection with no items."""
    key = ""
    parent_n: int | None = None
    siblings: list[str] = []
    try:
        col = backend.resolve_collection(collection) if backend is not None else None
        key = str(getattr(col, "key", "") or "")
        counts = backend.collection_counts() if backend is not None else {}
        parent_path = str(collection).rsplit("/", 1)[0] if "/" in collection else ""
        if parent_path and hasattr(backend, "resolve_collection"):
            parent = backend.resolve_collection(parent_path)
            pk = str(getattr(parent, "key", "") or "")
            if pk and pk in counts:
                parent_n = int(counts[pk][0])
        tree = backend.collections() if backend is not None else {}
        for item in (tree or {}).values():
            path = str(getattr(item, "path", "") or getattr(item, "name", "") or "")
            ik = str(getattr(item, "key", "") or "")
            n = int((counts.get(ik) or (0, 0))[0]) if ik else 0
            if n <= 0 or path == collection:
                continue
            if parent_path and not (
                path.startswith(parent_path + "/") or path == parent_path
            ):
                continue
            siblings.append(f"{path} ({n})")
            if len(siblings) >= 3:
                break
    except Exception:
        pass
    bits = [f"collection {collection!r} is empty; library-only collect refused"]
    if key:
        bits.append(f"key {key}")
    if parent_n is not None:
        bits.append(f"parent has {parent_n} items")
    msg = " · ".join(bits)
    if siblings:
        msg += ". Non-empty nearby: " + "; ".join(siblings)
    msg += f". Fill it (`uv run paperful run -C {collection}`) or drop --skip-collect."
    return msg


def _library_backend(cfg: Config, backend: Any) -> Any:
    if backend is not None:
        return backend
    from ..catalogue import open_library
    from ..library import mirrored

    try:
        lib = open_library(cfg, read_only=True)
    except TypeError:
        lib = open_library(cfg)
    return mirrored(cfg, lib)


def _refuse_empty_skip_collect(
    cfg: Config, *, collection: str, backend: Any = None
) -> None:
    from ..scope import ScopeError, load_scope

    be = _library_backend(cfg, backend)
    try:
        items = load_scope(be, collections=[collection]).items
    except (ScopeError, LookupError) as exc:
        raise FactoryPreflightError(str(exc)) from exc
    if items:
        return
    raise FactoryPreflightError(empty_skip_collect_message(be, collection))


def preflight(
    cfg: Config,
    *,
    collection: str,
    prompt: str,
    gates: str | None = None,
    admit: str | None = None,
    style: str | None = None,
    csl: str | None = None,
    library_only: bool = False,
    backend: Any = None,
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
    _preflight_style(cfg, style=style, csl=csl)
    if library_only:
        _refuse_empty_skip_collect(cfg, collection=collection, backend=backend)


def _preflight_style(
    cfg: Config, *, style: str | None, csl: str | None
) -> None:
    """Refuse unknown ``--style`` tokens that are neither a file nor a pack/CSL slug."""
    from pathlib import Path

    from .style_pack import pack_csl_slug

    if csl:
        path = Path(str(csl)).expanduser()
        if not path.is_file():
            raise FactoryPreflightError(f"--csl {csl!r} is not a file")
        return
    slug = (style or cfg.factory_style or "").strip()
    if not slug:
        return
    if Path(slug).is_file():
        return
    if pack_csl_slug(slug):
        return
    if (Path(cfg.state_dir) / "csl" / f"{slug}.csl").is_file():
        return
    from .cite_render import _SLUG_RE

    if not _SLUG_RE.match(slug):
        raise FactoryPreflightError(
            f"--style {slug!r} is not a CSL slug, a .csl file, or a styles/ pack"
        )
