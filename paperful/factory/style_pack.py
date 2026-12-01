"""Map factory ``--style`` tokens onto bundled Vale packs and CSL slugs."""

from __future__ import annotations

import json
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]


def bundled_styles_root() -> Path:
    return _ROOT / "styles"


def style_pack_dir(slug: str) -> Path | None:
    token = (slug or "").strip()
    if not token:
        return None
    root = bundled_styles_root()
    if not root.is_dir():
        return None
    want = token.replace("_", "-").casefold()
    for child in root.iterdir():
        if not child.is_dir():
            continue
        name = child.name.replace("_", "-").casefold()
        if name == want or name.replace("-", "") == want.replace("-", ""):
            return child
    return None


def pack_csl_slug(style: str) -> str | None:
    pack = style_pack_dir(style)
    if pack is None:
        return None
    meta = pack / "meta.json"
    if not meta.is_file():
        return None
    try:
        blob = json.loads(meta.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    csl = str((blob or {}).get("csl") or "").strip()
    return csl or None
