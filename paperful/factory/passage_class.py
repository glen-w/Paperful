"""Skip PDF boilerplate and prefer mapping-paper spines for review drafts."""

from __future__ import annotations

import re
from typing import Any

_BOILER_HEAD = re.compile(
    r"(?is)^\s*(acknowledg(?:e)?ments?|funding|competing interests?|"
    r"declaration of (?:competing|interest)|conflicts? of interest|"
    r"author contributions?|data availability|supplementary (?:data|material)|"
    r"keywords?\s*:|this work was supported|the author\(s\) declares? that|"
    r"we thank .{0,80}anonymous reviewers|the usual disclaimer applies|"
    r"published by elsevier|this is an open access article under the cc|"
    r"references\b|bibliography\b|literature cited\b)"
)
_BOILER_ANYWHERE = re.compile(
    r"(?is)\b(?:conceptualization|methodology|investigation|supervision|validation|"
    r"formal\s+analysis)\s*,\s*(?:[a-z][a-z\s&;-]{1,35},\s*)*"
    r"writing\s*[-–—]\s*(?:original\s+draft|review\s*(?:&|and)\s*editing)\b|"
    r"\boriginal\s+contributions\s+presented\s+in\s+the\s+study\s+are\s+included\s+in\s+the\s+article|"
    r"\bfurther\s+inquiries\s+can\s+be\s+directed\s+to\s+the\s+corresponding\s+author|"
    r"\ball\s+claims\s+expressed\s+in\s+this\s+article\s+are\s+solely\s+those\s+of\s+the\s+authors|"
    r"\bpublisher['’]s\s+note:\s*springer\s+nature\s+remains\s+neutral"
)
_LICENSE = re.compile(
    r"(?i)\bcreativecommons\.org/licenses\b|\bCC[\s-]?BY(?:-NC)?(?:-ND)?\b"
)
_KEYWORDS_ONLY = re.compile(r"(?is)^\s*keywords?\s*:.{0,400}$")
_SPINE = re.compile(
    r"(?i)\bsystematic mapping\b|\bpolicy proposals?\b|\bROSES\b|\bPRISMA\b|"
    r"\bthematic synthesis\b|\bpolicy agenda\b|\bpolicy toolbox\b|"
    r"\binventor(?:y|ies) of\b"
)
_REF_YEAR_RE = re.compile(r"\b(?:19|20)\d{2}[a-z]?\b")
_REF_CITE_CUE_RE = re.compile(
    r"(?i)\bdoi(?:\.org/|\s*:)|\b10\.\d{4,}/|\bet\s+al\.|\b\d{1,4}\s*\(\d{1,3}\)\s*[,:]\s*\d+|\bpp?\.\s*\d+\s*[-–]\s*\d+"
)


def is_reference_list_passage(text: str) -> bool:
    blob = (text or "").strip()
    if len(blob) < 220:
        return False
    years = len(_REF_YEAR_RE.findall(blob))
    cues = len(_REF_CITE_CUE_RE.findall(blob))
    per_kb = (years * 1000.0) / max(220, len(blob))
    return years >= 6 and cues >= 4 and per_kb >= 10.0


def is_boilerplate_passage(text: str) -> bool:
    blob = (text or "").strip()
    if not blob:
        return False
    if _KEYWORDS_ONLY.match(blob) and len(blob) < 500:
        return True
    if _BOILER_HEAD.search(blob[:800]):
        return True
    if _BOILER_ANYWHERE.search(blob):
        return True
    if _LICENSE.search(blob) and len(blob) < 700:
        return True
    if is_reference_list_passage(blob):
        return True
    return False


def is_spine_blob(text: str) -> bool:
    return bool(_SPINE.search(text or ""))


def prioritize_spine_keys(
    keys: list[str],
    *,
    cover_snippets: dict[str, list[dict[str, Any]]] | None = None,
    key_cards: dict[str, str] | None = None,
) -> list[str]:
    spine: list[str] = []
    rest: list[str] = []
    for key in keys:
        snips = (cover_snippets or {}).get(key) or []
        blob = " ".join(
            [
                (key_cards or {}).get(key, ""),
                *(str(h.get("text") or h.get("passage") or "") for h in snips),
            ]
        )
        if is_spine_blob(blob):
            spine.append(key)
        else:
            rest.append(key)
    return [*spine, *rest]
