"""Length, depth, and prompt-fit notes after factory hygiene. Not a word quota."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ..config import Config
from ..fsio import atomic_write_json, atomic_write_text
from .genre import prompt_fit_tokens, prompt_genre
from .schemas import BANNER, factory_dir
from .write import MARKER_RE, split_draft_sentences

_HEADING = re.compile(r"^(#{2,3})\s+(.+)$", re.M)
_ANY_HEADING = re.compile(r"^(#{1,3})\s+(.+)$", re.M)
THIN_SECTION_WORDS = 120
THIN_BODY_WORDS = 2500
FAT_ABSTRACT_WORDS = 300
FAT_SECTION_WORDS = 1800
FAT_BODY_WORDS = 9000
DEEPEN_APPROACHES = frozenset({"review", "argument", "policy"})


def _demote_body_h1(body: str) -> str:
    """Promote accidental body `# Section` lines (after the first `# Title`) to `##`."""
    seen_title = False
    out: list[str] = []
    for line in (body or "").splitlines():
        if line.startswith("# ") and not line.startswith("## "):
            if not seen_title:
                seen_title = True
                out.append(line)
                continue
            out.append("#" + line)
            continue
        out.append(line)
    return "\n".join(out)


def body_markdown(text: str) -> str:
    out = (text or "").replace(f"<!-- {BANNER} -->", "")
    while "<!--" in out and "-->" in out:
        start = out.find("<!--")
        end = out.find("-->", start)
        if end < 0:
            break
        out = out[:start] + out[end + 3 :]
    if "\n## References" in out:
        out = out.split("\n## References", 1)[0]
    return out.strip()


def word_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9']+", MARKER_RE.sub("", text or "")))


def heading_word_counts(text: str) -> dict[str, int]:
    body = _demote_body_h1(body_markdown(text))
    matches = list(_HEADING.finditer(body))
    out: dict[str, int] = {}
    for i, match in enumerate(matches):
        heading = match.group(2).strip()
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        out[heading] = word_count(body[start:end])
    return out


def load_write_meta(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def assess_draft(
    text: str,
    *,
    prompt: str = "",
    question: str = "",
    approach: str = "",
    unused_snippets: list[dict[str, Any]] | None = None,
    option: dict[str, Any] | None = None,
) -> dict[str, Any]:
    body = body_markdown(text)
    counts = heading_word_counts(text)
    unused = list(unused_snippets or [])
    unused_by_heading: dict[str, int] = {}
    for row in unused:
        heading = str(row.get("heading") or "")
        unused_by_heading[heading] = unused_by_heading.get(heading, 0) + 1
    thin = [
        heading
        for heading, n in counts.items()
        if heading.casefold() != "references"
        and n < THIN_SECTION_WORDS
        and unused_by_heading.get(heading, 0) > 0
    ]
    if not thin and unused and word_count(body) < THIN_BODY_WORDS:
        thin = [
            heading
            for heading, n in counts.items()
            if heading.casefold() != "references" and unused_by_heading.get(heading, 0)
        ]
    genre = prompt_genre(prompt or question)
    nouns = prompt_fit_tokens(prompt or question)
    have = prompt_fit_tokens(body)
    noun_hits = sorted(nouns & have)
    jobs = " ".join(
        str(s.get("job") or "")
        for s in (option or {}).get("sections") or []
        if isinstance(s, dict)
    )
    wanted_heads = [
        str(s.get("heading") or "")
        for s in (option or {}).get("sections") or []
        if isinstance(s, dict) and s.get("heading")
    ]
    missing_heads = [h for h in wanted_heads if h not in counts]
    qtoks = prompt_fit_tokens(question) if question else set()
    question_hits = sorted(qtoks & have) if qtoks else []
    notes: list[str] = []
    fat_headings = [
        heading
        for heading, n in counts.items()
        if heading.casefold() not in {"references", "abstract"}
        and n >= FAT_SECTION_WORDS
    ]
    abstract_words = 0
    for heading, n in counts.items():
        if heading.casefold() == "abstract":
            abstract_words = n
            break
    fat_abstract = abstract_words >= FAT_ABSTRACT_WORDS
    fat_body = word_count(body) >= FAT_BODY_WORDS
    fat = fat_abstract or fat_body or bool(fat_headings)
    if thin:
        notes.append("thin sections with unused passages: " + ", ".join(thin))
    if fat_abstract:
        notes.append(f"fat abstract: {abstract_words} words")
    if fat_headings:
        notes.append("fat sections: " + ", ".join(fat_headings))
    if fat_body:
        notes.append(f"fat body: {word_count(body)} words")
    if missing_heads:
        notes.append("missing outline headings: " + ", ".join(missing_heads))
    if question and len(question_hits) < max(1, len(qtoks) // 4):
        notes.append("question poorly covered in body")
    if word_count(body) < THIN_BODY_WORDS and unused and genre != "briefing":
        notes.append(
            f"body {word_count(body)} words with {len(unused)} unused snippets"
        )
    marker_keys = [m.group("key") for m in MARKER_RE.finditer(body)]
    if marker_keys:
        top_n = max(marker_keys.count(key) for key in set(marker_keys))
        top_key_share = round(top_n / len(marker_keys), 4)
    else:
        top_key_share = 0.0
    multi_marker_sentences = sum(
        1
        for sent in split_draft_sentences(body)
        if len(list(MARKER_RE.finditer(sent))) in {2, 3}
    )
    from .finish import acronym_collisions

    collisions = {
        acr: sorted(exps) for acr, exps in acronym_collisions(body).items()
    }
    deepen = should_deepen(
        genre=genre,
        approach=approach,
        thin=thin,
        unused=unused,
        body_words=word_count(body),
        fat=fat,
    )
    return {
        "schema": "paperful.factory.assess.v1",
        "genre": genre,
        "approach": approach,
        "body_words": word_count(body),
        "heading_words": counts,
        "thin_headings": thin,
        "fat_headings": fat_headings,
        "fat_abstract": fat_abstract,
        "unused_snippets": len(unused),
        "noun_hits": noun_hits,
        "question_hits": question_hits,
        "missing_headings": missing_heads,
        "jobs_overlap": len(prompt_fit_tokens(jobs) & have),
        "deepen": deepen,
        "notes": notes,
        "top_key_share": top_key_share,
        "multi_marker_sentences": multi_marker_sentences,
        "acronym_collisions": collisions,
    }


def should_deepen(
    *,
    genre: str,
    approach: str,
    thin: list[str],
    unused: list[dict[str, Any]],
    body_words: int,
    deepen_mode: str = "unused",
    fat: bool = False,
) -> bool:
    mode = (deepen_mode or "unused").strip().lower()
    if mode in {"off", "false", "0", "no"}:
        return False
    if fat:
        return False
    if genre == "briefing":
        return False
    if not unused:
        return False
    approach_l = (approach or "").strip().lower()
    if (
        approach_l
        and approach_l not in DEEPEN_APPROACHES
        and genre
        not in {
            "review",
            "other",
        }
    ):
        return False
    if thin:
        return True
    academic = approach_l in DEEPEN_APPROACHES or genre == "review"
    return academic and body_words < THIN_BODY_WORDS


def write_assess(
    cfg: Config,
    factory_id: str,
    payload: dict[str, Any],
) -> Path:
    dest = factory_dir(cfg, factory_id) / "paper"
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / "assess.json"
    atomic_write_json(path, payload)
    notes_path = dest / "notes.md"
    lines = [f"assess: {payload.get('body_words', 0)} body words"]
    lines.extend(f"assess: {n}" for n in payload.get("notes") or [])
    if payload.get("deepen"):
        lines.append("assess: deepen=unused")
    extra = notes_path.read_text(encoding="utf-8") if notes_path.is_file() else ""
    atomic_write_text(notes_path, extra + "\n".join(lines) + "\n")
    return path
