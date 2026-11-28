"""Draft one section at a time from retrieved passages."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..config import Config
from ..fsio import atomic_write_text
from .schemas import BANNER, factory_dir

RetrieveFn = Callable[[str, list[str]], list[dict[str, Any]]]
CompleteFn = Callable[[str], str]

MARKER_RE = re.compile(
    r"\[(?:see\s+)?@(?P<key>[A-Za-z0-9]+)(?:,\s*(?:p\.\s*|pp\.\s*)?(?P<loc>\d+(?:\s*-\s*\d+)?|abstract|body))?\]",
    re.I,
)
SENTENCE_MARKER_RE = re.compile(
    r"\[(?:see\s+)?@(?P<key>[A-Za-z0-9]+)(?:,\s*(?:p\.\s*|pp\.\s*)?(?P<loc>\d+(?:\s*-\s*\d+)?|abstract|body))?\]\s*[.?!]?\s*$",
    re.I,
)
LATEX_CITE_RE = re.compile(r"\\cite\{", re.I)
DOI_RE = re.compile(r"10\.\d{4,}/[^\s]+")


class FactoryWriteError(ValueError):
    def __init__(self, message: str, *, code: int = 1):
        super().__init__(message)
        self.code = code


def split_draft_sentences(text: str) -> list[str]:
    """Split sentences without treating ``p. 12`` / ``pp. 2-3`` as a boundary."""
    blobs: list[str] = []

    def _stash(match: re.Match[str]) -> str:
        blobs.append(match.group(0))
        return f"\x00{len(blobs) - 1}\x00"

    protected = MARKER_RE.sub(_stash, text or "")
    protected = re.sub(r"\bpp?\.", lambda m: m.group(0).replace(".", "·"), protected)
    parts = re.split(r"(?<=[.?!])\s+", protected)
    out: list[str] = []
    for part in parts:
        restored = re.sub(r"\x00(\d+)\x00", lambda m: blobs[int(m.group(1))], part)
        restored = restored.replace("pp·", "pp.").replace("p·", "p.")
        restored = restored.strip()
        if restored:
            out.append(restored)
    return out


def _page_token(raw: str) -> str:
    token = (raw or "").strip().lower().replace(" ", "")
    return re.sub(r"^pp?\.", "", token)


def _one_edit(left: str, right: str) -> bool:
    if left == right:
        return False
    if abs(len(left) - len(right)) > 1:
        return False
    if len(left) == len(right):
        return sum(a != b for a, b in zip(left, right, strict=True)) == 1
    short, long = (left, right) if len(left) < len(right) else (right, left)
    i = j = diffs = 0
    while i < len(short) and j < len(long):
        if short[i] == long[j]:
            i += 1
            j += 1
            continue
        diffs += 1
        if diffs > 1:
            return False
        j += 1
    return diffs + (len(long) - j) == 1


def resolve_citekey(key: str, retrieved_keys: set[str]) -> str | None:
    """Exact retrieved key, or the unique retrieved key one edit away."""
    key = (key or "").strip()
    if not key:
        return None
    if key in retrieved_keys:
        return key
    hits = [
        cand
        for cand in retrieved_keys
        if cand and (cand.lower() == key.lower() or _one_edit(key, cand))
    ]
    if len(hits) == 1:
        return hits[0]
    return None


def rewrite_near_keys(text: str, retrieved_keys: set[str]) -> str:
    def _repl(match: re.Match[str]) -> str:
        raw = match.group("key")
        resolved = resolve_citekey(raw, retrieved_keys)
        if not resolved or resolved == raw:
            return match.group(0)
        return match.group(0).replace(raw, resolved, 1)

    return MARKER_RE.sub(_repl, text or "")


@dataclass
class WriteResult:
    draft_path: Path
    dropped_path: Path
    cites_path: Path
    kept: int = 0
    dropped: int = 0
    cites: list[dict[str, str]] = field(default_factory=list)


def allowed_locators(option: dict[str, Any]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for section in option.get("sections") or []:
        for loc in section.get("locators") or []:
            key = str(loc.get("item_key") or "").strip()
            pages = str(loc.get("pages") or "abstract").strip().lower()
            if not key:
                continue
            out.setdefault(key, set()).add(pages)
        for key in section.get("item_keys") or []:
            out.setdefault(str(key), set()).add("abstract")
    return out


def locator_ok(
    key: str,
    loc: str,
    *,
    allowed: dict[str, set[str]],
    public_dois: set[str],
    unread: set[str],
) -> bool:
    key = key.strip()
    loc = (loc or "abstract").strip().lower()
    if key in unread:
        return loc in {"abstract", "body", ""}
    if key in public_dois:
        return False
    pages = allowed.get(key)
    if not pages:
        return False
    if loc in {"abstract", "body", ""}:
        return "abstract" in pages or loc in pages
    want = _page_token(loc)
    return any(want == _page_token(p) or loc == p.strip().lower() for p in pages)


def filter_sentence(
    sentence: str,
    *,
    allowed: dict[str, set[str]],
    public_dois: set[str],
    unread: set[str],
    retrieved_keys: set[str],
    hay: str = "",
) -> tuple[str | None, str | None]:
    text = rewrite_near_keys((sentence or "").strip(), retrieved_keys)
    if not text:
        return None, None
    if LATEX_CITE_RE.search(text):
        return None, "latex_cite"
    match = SENTENCE_MARKER_RE.search(text)
    if not match:
        return None, "no_marker"
    markers = list(MARKER_RE.finditer(text))
    if not markers:
        return None, "no_marker"
    cites: list[tuple[str, str]] = []
    for found in markers:
        key = found.group("key").strip()
        loc = (found.group("loc") or "abstract").strip().lower()
        loc = loc.replace(" ", "")
        resolved = resolve_citekey(key, retrieved_keys)
        if not resolved:
            return None, "marker_not_retrieved"
        key = resolved
        if not locator_ok(
            key, loc, allowed=allowed, public_dois=public_dois, unread=unread
        ):
            if loc not in {"abstract", "body"} and key in unread:
                return None, "unread_page_cite"
            if key in public_dois:
                return None, "public_metadata_page_cite"
            return None, "marker_outside_allowed"
        cites.append((key, loc))
    if hay:
        from ..rewrite_grounding import numbers_ok

        stripped = MARKER_RE.sub("", text)
        if not numbers_ok(stripped, hay):
            return None, "invented_number"
    return text, None


def write_draft(
    cfg: Config,
    *,
    factory_id: str,
    option: dict[str, Any],
    selection: dict[str, Any],
    retrieve: RetrieveFn,
    complete: CompleteFn,
    unread: set[str] | None = None,
    records: dict[str, Any] | None = None,
) -> WriteResult:
    dest = factory_dir(cfg, factory_id) / "paper"
    dest.mkdir(parents=True, exist_ok=True)
    allowed = allowed_locators(option)
    public = set(selection.get("public_metadata_dois") or [])
    unread_keys = set(unread or [])
    prior: list[str] = []
    kept_lines: list[str] = []
    dropped_lines: list[str] = []
    cites: list[dict[str, str]] = []
    kept_n = 0
    drop_n = 0

    kept_lines.append(f"<!-- {BANNER} -->")
    kept_lines.append("")
    kept_lines.append(f"# {option.get('title') or 'Draft'}")
    kept_lines.append("")

    for section in option.get("sections") or []:
        heading = str(section.get("heading") or "Section")
        keys = [
            str(k)
            for k in section.get("item_keys") or []
            if str(k) not in unread_keys and str(k) not in public
        ]
        passages = retrieve(str(section.get("job") or heading), keys)
        retrieved_keys = {
            str(p.get("item_key") or "") for p in passages if p.get("item_key")
        }
        section_allowed = {k: set(v) for k, v in allowed.items()}
        for passage in passages:
            pkey = str(passage.get("item_key") or "")
            allowed_keys = set(
                selection.get("allowed_keys") or option.get("allowed_keys") or keys
            )
            if pkey not in allowed_keys:
                continue
            if pkey in unread_keys or pkey in public:
                continue
            pages = str(passage.get("pages") or "abstract").strip().lower()
            if pkey:
                section_allowed.setdefault(pkey, set()).add(pages)
                token = _page_token(pages)
                if token:
                    section_allowed[pkey].add(token)
        hay = " ".join(
            str(p.get("text") or "")
            + " "
            + str(
                (records or {}).get(str(p.get("item_key") or ""), {}).get("year") or ""
            )
            for p in passages
        )
        if not retrieved_keys:
            dropped_lines.append(f"## {heading}")
            dropped_lines.append("omitted: no retrieved passage")
            dropped_lines.append("")
            continue
        prompt = _section_prompt(heading, section, passages, prior)
        body = complete(prompt)
        kept_lines.append(f"## {heading}")
        kept_lines.append("")
        section_kept = False
        for sentence in split_draft_sentences(body):
            kept, reason = filter_sentence(
                sentence,
                allowed=section_allowed,
                public_dois=public,
                unread=unread_keys,
                retrieved_keys=retrieved_keys,
                hay=hay,
            )
            if kept is None:
                drop_n += 1
                dropped_lines.append(sentence.strip())
                dropped_lines.append(f"reason: {reason}")
                dropped_lines.append("")
                continue
            if DOI_RE.search(MARKER_RE.sub("", kept)) and not _doi_in_passages(
                kept, passages
            ):
                drop_n += 1
                dropped_lines.append(kept)
                dropped_lines.append("reason: invented_doi")
                dropped_lines.append("")
                continue
            kept_lines.append(kept)
            kept_n += 1
            section_kept = True
            for found in MARKER_RE.finditer(kept):
                cites.append(
                    {
                        "item_key": found.group("key").strip(),
                        "citekey": found.group("key").strip(),
                        "pages": (found.group("loc") or "abstract").strip().lower(),
                    }
                )
        if not section_kept:
            kept_lines.append("")
            kept_lines.pop()  # heading already added; leave heading?
            # Keep the heading only if we had sentences; if all dropped, still show heading
            # with nothing is misleading — omit heading by rolling back last two lines.
            # We already appended heading; if no sentences kept, drop heading from draft.
            if kept_lines and kept_lines[-1] == "":
                kept_lines.pop()
            if kept_lines and kept_lines[-1] == f"## {heading}":
                kept_lines.pop()
            dropped_lines.append(f"## {heading} omitted (all sentences dropped)")
        else:
            kept_lines.append("")
            prior.append(heading)

    if kept_n == 0:
        notes = dest / "notes.md"
        atomic_write_text(
            notes,
            (notes.read_text(encoding="utf-8") if notes.is_file() else "")
            + "empty draft: zero kept sentences\n",
        )
        atomic_write_text(
            dest / "dropped.md",
            ("\n".join(dropped_lines).rstrip() + "\n") if dropped_lines else "",
        )
        raise FactoryWriteError("empty draft; refuse hollow paper")

    not_read = sorted(public | unread_keys)
    kept_lines.append("## References")
    kept_lines.append("")
    for cite in _unique_cites(cites, by_key=True):
        kept_lines.append(_reference_line(cfg, cite["item_key"], records))
    if not_read:
        kept_lines.append("")
        kept_lines.append("## Not read")
        kept_lines.append("")
        for key in not_read:
            kept_lines.append(f"- {key}")
        kept_lines.append("")

    draft_path = dest / "draft.md"
    dropped_path = dest / "dropped.md"
    cites_path = dest / "cites.jsonl"
    atomic_write_text(draft_path, "\n".join(kept_lines).rstrip() + "\n")
    atomic_write_text(
        dropped_path,
        ("\n".join(dropped_lines).rstrip() + "\n") if dropped_lines else "",
    )
    atomic_write_text(
        cites_path,
        "".join(json.dumps(row) + "\n" for row in _unique_cites(cites)),
    )
    notes = dest / "notes.md"
    if not notes.is_file():
        atomic_write_text(notes, "")
    return WriteResult(
        draft_path=draft_path,
        dropped_path=dropped_path,
        cites_path=cites_path,
        kept=kept_n,
        dropped=drop_n,
        cites=_unique_cites(cites),
    )


def _reference_line(cfg: Config, key: str, records: dict[str, Any] | None) -> str:
    rec: dict[str, Any] = {}
    if records and key in records:
        rec = dict(records[key] or {})
    else:
        try:
            from ..mirror import load_record

            rec = load_record(cfg.out_dir, key) or {}
        except Exception:
            rec = {}
    title = str(rec.get("title") or key)
    year = rec.get("year") or ""
    doi = rec.get("doi") or ""
    creators = rec.get("creators") or []
    author = key
    if isinstance(creators, list) and creators:
        first = creators[0] if isinstance(creators[0], dict) else {}
        author = str(first.get("lastName") or first.get("name") or key)
    elif rec.get("first_author"):
        author = str(rec["first_author"])
    extra = f" DOI: {doi}" if doi else ""
    return f"- {author} ({year}). {title}.{extra} [{key}]"


def _unique_cites(
    rows: list[dict[str, str]], *, by_key: bool = False
) -> list[dict[str, str]]:
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, str]] = []
    for row in rows:
        item = row.get("item_key") or ""
        key = (item, "") if by_key else (item, row.get("pages") or "")
        if key in seen:
            continue
        seen.add(key)
        out.append(row)
    return out


def _doi_in_passages(sentence: str, passages: list[dict[str, Any]]) -> bool:
    blob = " ".join(str(p.get("text") or "") for p in passages)
    for match in DOI_RE.findall(sentence):
        if match not in blob:
            return False
    return True


def _section_prompt(
    heading: str,
    section: dict[str, Any],
    passages: list[dict[str, Any]],
    prior: list[str],
) -> str:
    keys = sorted(
        {str(row.get("item_key") or "") for row in passages if row.get("item_key")}
    )
    lines = [
        "Write this section from the passages only.",
        "Every sentence must end with a marker [@KEY] or [@KEY, p. N] or [@KEY, abstract].",
        "Copy KEY characters exactly. Do not invent numbers, DOIs, or keys.",
        f"Allowed keys: {', '.join(keys)}",
        f"Heading: {heading}",
        f"Job: {section.get('job') or ''}",
    ]
    if prior:
        lines.append("Already written: " + ", ".join(prior))
    lines.append("Passages:")
    for row in passages:
        key = row.get("item_key")
        pages = row.get("pages") or "abstract"
        lines.append(f"- {key} {pages}: {row.get('text') or ''}")
    return "\n".join(lines)
