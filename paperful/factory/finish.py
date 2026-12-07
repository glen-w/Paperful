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
from .write import MARKER_RE, normalize_citation_brackets, split_draft_sentences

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
POLISH_STEPS: tuple[str, ...] = ("scrub", "discourse", "tell_loop", "publish_clean")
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
    {
        "vale_unavailable",
        "ai_model_unavailable",
        "ai_model_timeout",
        "forensics_unavailable",
    }
)

HYGIENE_STAGES: frozenset[str] = frozenset(
    {"write", "compose", "review", "rewrite", "polish", "assess", "finish"}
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
    profile = (
        str(getattr(cfg, "factory_finish_profile", "full") or "full").strip().lower()
    )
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


def detect_temporal_conflicts(text: str) -> list[str]:
    """Detect contradictory prospective-vs-completed status or milestone dates across passages."""
    blob = text or ""
    notes: list[str] = []
    status_pairs = (
        (
            "entry into force",
            re.compile(
                r"(?i)\b(?:not\s+yet\s+(?:legally\s+binding|entered\s+into\s+force|in\s+force)|"
                r"awaiting\s+entry\s+into\s+force)\b"
            ),
            re.compile(r"(?i)\bentered\s+into\s+force\s+(?:on|in)\b"),
        ),
        (
            "approval or enactment",
            re.compile(
                r"(?i)\b(?:not\s+yet\s+(?:approved|enacted|ratified|published|completed)|"
                r"awaiting\s+(?:approval|enactment|ratification|publication))\b"
            ),
            re.compile(
                r"(?i)\b(?:was|were|has\s+been)\s+(?:approved|enacted|ratified|published|completed)\s+(?:on|in)\b"
            ),
        ),
    )
    for label, pending_rx, completed_rx in status_pairs:
        if pending_rx.search(blob) and completed_rx.search(blob):
            notes.append(
                f"temporal-conflict: draft states both pending and completed {label}"
            )

    milestone_dates_re = re.compile(
        r"(?i)\b(adopted|enacted|approved|published|launched|established|signed|ratified)\s+on\s+"
        r"(\d{1,2}\s+[A-Z][a-z]+\s+\d{4})\b"
    )
    by_verb: dict[str, set[str]] = {}
    for match in milestone_dates_re.finditer(blob):
        verb = match.group(1).lower()
        by_verb.setdefault(verb, set()).add(match.group(0).strip())
    for verb, dates in sorted(by_verb.items()):
        if len(dates) >= 2:
            notes.append(f"temporal-conflict: conflicting {verb} dates {sorted(dates)}")
    return notes


def mixed_date_notes(text: str) -> list[str]:
    """Flag milestone verbs or status transitions paired with conflicting years."""
    years_re = re.compile(r"\b(?:19|20)\d{2}\b")
    events = (
        ("adoption", re.compile(r"(?i)\badopt(?:ed|ion|s)?\b")),
        ("entry into force", re.compile(r"(?i)\bentr(?:y|ed) into force\b")),
        ("enactment", re.compile(r"(?i)\benact(?:ed|ment)\b")),
        ("approval", re.compile(r"(?i)\bapprov(?:ed|al)\b")),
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
    notes.extend(detect_temporal_conflicts(blob))
    return notes


_H2 = re.compile(r"^(#{2,3}) (.+)$", re.M)
_SENT_END_PUNCT = re.compile(r'([.?!])(["\')\]]*)\s*$')


def _normalize_body_h1(body: str) -> str:
    """Demote accidental `# Section` lines after the document `# Title` to `## `."""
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


def _normalize_doc_headings(text: str) -> str:
    """Preserve `# Title` once; demote stray `# Section` body headings to `## `."""
    if not text:
        return text
    src = text
    refs_at = re.search(r"\n## References\b", src)
    tail = src[refs_at.start() :] if refs_at else ""
    body = src[: refs_at.start()] if refs_at else src
    fixed = _normalize_body_h1(body)
    rebuilt = fixed + tail
    if text.endswith("\n") and not rebuilt.endswith("\n"):
        rebuilt += "\n"
    return rebuilt


def attach_split_clause_markers(text: str) -> str:
    """Attach a paragraph's trailing citation marker to uncited lead clauses split by compose."""
    from .contract import CORPUS_METHODS_CLOSE, CORPUS_METHODS_OPEN
    from .write import SENTENCE_MARKER_RE

    in_corpus = False
    rebuilt_lines: list[str] = []
    for line in (text or "").splitlines():
        stripped = line.strip()
        if CORPUS_METHODS_OPEN in stripped:
            in_corpus = True
        if CORPUS_METHODS_CLOSE in stripped:
            in_corpus = False
            rebuilt_lines.append(line)
            continue
        if (
            in_corpus
            or not stripped
            or stripped.startswith("#")
            or stripped.startswith("<!--")
            or stripped.startswith("- ")
        ):
            rebuilt_lines.append(line)
            continue
        if stripped.startswith("## References") or stripped.startswith("## Not read"):
            rebuilt_lines.append(line)
            continue
        sents = split_draft_sentences(stripped)
        if len(sents) <= 1:
            rebuilt_lines.append(line)
            continue
        fixed_sents = list(sents)
        changed = False
        for idx, sent in enumerate(fixed_sents):
            if SENTENCE_MARKER_RE.search(sent.strip()):
                continue
            donor_marker = ""
            for later in fixed_sents[idx + 1 :]:
                m = SENTENCE_MARKER_RE.search(later.strip())
                if m:
                    found = list(MARKER_RE.finditer(later))
                    if found:
                        donor_marker = found[-1].group(0).strip()
                    break
            if not donor_marker:
                continue
            s_clean = sent.strip()
            punct = _SENT_END_PUNCT.search(s_clean)
            if punct:
                s_clean = (
                    s_clean[: punct.start()]
                    + f" {donor_marker}"
                    + punct.group(1)
                    + punct.group(2)
                )
            else:
                s_clean = f"{s_clean} {donor_marker}."
            fixed_sents[idx] = s_clean
            changed = True
        rebuilt_lines.append(" ".join(fixed_sents) if changed else line)
    out = "\n".join(rebuilt_lines)
    if (text or "").endswith("\n") and not out.endswith("\n"):
        out += "\n"
    return out


def _draft_blocks(text: str) -> tuple[str, list[tuple[str, str, str]], str]:
    """Preamble, (heading_line, heading, body) sections, references tail."""
    src = _normalize_doc_headings(text or "")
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
        end = (
            matches[i + 1].start()
            if i + 1 < len(body) and i + 1 < len(matches)
            else len(body)
        )
        heading_line = match.group(0)
        heading = match.group(2).strip()
        sections.append((heading_line, heading, body[start:end]))
    return preamble, sections, tail


_DEDUP_SENT_STOP = frozenset(
    {
        "about",
        "above",
        "across",
        "after",
        "against",
        "although",
        "among",
        "analysis",
        "article",
        "author",
        "authors",
        "because",
        "before",
        "between",
        "beyond",
        "both",
        "could",
        "current",
        "despite",
        "different",
        "during",
        "example",
        "existing",
        "first",
        "following",
        "from",
        "further",
        "furthermore",
        "general",
        "given",
        "have",
        "however",
        "important",
        "including",
        "into",
        "more",
        "moreover",
        "most",
        "noted",
        "only",
        "other",
        "over",
        "paper",
        "provide",
        "provides",
        "recent",
        "reported",
        "research",
        "results",
        "section",
        "several",
        "should",
        "show",
        "shows",
        "some",
        "specific",
        "state",
        "states",
        "study",
        "studies",
        "such",
        "than",
        "that",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "under",
        "very",
        "were",
        "what",
        "when",
        "where",
        "which",
        "while",
        "with",
        "within",
        "would",
        "writing",
    }
)


def _claim_signature(sent: str) -> tuple[set[str], set[str], tuple[str, ...]]:
    keys = {
        m.group("key").strip() for m in MARKER_RE.finditer(sent or "") if m.group("key")
    }
    bare = MARKER_RE.sub(" ", sent or "")
    nums = tuple(sorted(set(re.findall(r"\b\d+(?:\.\d+)?\b", bare))))
    toks = {
        t for t in re.findall(r"[a-z]{4,}", bare.lower()) if t not in _DEDUP_SENT_STOP
    }
    return toks, keys, nums


def _is_redundant_claim_sentence(
    sent: str,
    prior_sigs: list[tuple[set[str], set[str], tuple[str, ...]]],
) -> bool:
    toks, keys, nums = _claim_signature(sent)
    if len(toks) < 6 or not keys:
        return False
    for p_toks, p_keys, p_nums in prior_sigs:
        if not (keys <= p_keys):
            continue
        extra_nums = {
            n
            for n in nums
            if n not in p_nums and not re.fullmatch(r"(?:19|20)\d{2}", n)
        }
        if extra_nums:
            continue
        inter = len(toks & p_toks)
        union = len(toks | p_toks)
        jacc = inter / max(1, union)
        contain = inter / max(1, len(toks))
        if jacc >= 0.68 or contain >= 0.78:
            return True
    return False


def compress_manuscript(text: str) -> tuple[str, dict[str, int]]:
    """Drop near-duplicate, factory-voice, and fragment paragraphs/sentences. Markers may shrink."""
    from .contract import CORPUS_METHODS_OPEN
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
    prior_body_sigs: list[tuple[set[str], set[str], tuple[str, ...]]] = []
    dropped_paras = 0
    dropped_sents = 0
    out_sections: list[str] = []
    for heading_line, heading, body in sections:
        is_front_sec = heading.strip().casefold() in {"abstract", "methods"}
        paras: list[str] = []
        for para in _body_paragraphs(body):
            if CORPUS_METHODS_OPEN in para:
                paras.append(para)
                kept_paras.append(para)
                continue
            kept_sents: list[str] = []
            for sent in split_draft_sentences(para):
                if _is_fragment(sent) or _is_factory_voice(sent):
                    dropped_sents += 1
                    continue
                if not is_front_sec and _is_redundant_claim_sentence(
                    sent, prior_body_sigs
                ):
                    dropped_sents += 1
                    continue
                kept_sents.append(sent)
                if not is_front_sec:
                    sig = _claim_signature(sent)
                    if len(sig[0]) >= 6 and sig[1]:
                        prior_body_sigs.append(sig)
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
        block = (
            heading_line + "\n\n" + "\n\n".join(paras) + "\n"
            if paras
            else heading_line + "\n"
        )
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
    from ..rewrite_grounding import (
        freeze_preserved_dedupe,
        freeze_tokens_canonical,
        thaw,
    )
    from .contract import body_sentence_problems

    frozen, mapping = freeze_tokens_canonical(text)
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
        t_conflicts = detect_temporal_conflicts(text)
        if t_conflicts:
            lead += (
                "Reconcile temporal shifts: frame older pre-adoption or "
                "pre-entry-into-force claims in past tense ('Prior to entry into "
                "force, ...') rather than contradicting newer status claims.\n\n"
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
    if not freeze_preserved_dedupe(
        selected_frozen=frozen, reply=raw or "", mapping=mapping
    ):
        ctx["compose_skip"] = "compose_reverted"
        return None
    thawed = attach_split_clause_markers(thaw(raw or "", mapping))
    if marker_keys(text) != marker_keys(thawed) or not (
        _markers(thawed) <= _markers(text)
    ):
        ctx["compose_skip"] = "compose_reverted"
        return None
    allowed = set(ctx.get("allowed_keys") or [])
    if allowed and not marker_keys(thawed) <= allowed:
        ctx["compose_skip"] = "compose_reverted"
        return None
    unread = set(ctx.get("unread") or [])
    pub_keys = set(ctx.get("public_keys") or [])
    if not body_sentence_problems(text, allowed=allowed or None):
        if body_sentence_problems(
            thawed,
            allowed=allowed or None,
            unread=unread,
            public_keys=pub_keys,
        ):
            ctx["compose_skip"] = "compose_reverted"
            return None
    if not acronym_expansions_consistent(text, thawed):
        ctx["compose_skip"] = "compose_acronym_mismatch"
        return None
    return thawed


def _strip_invented_headings(body: str, *, allowed_subheadings: set[str]) -> str:
    """Drop LLM-invented `#`/`##`/`###` lines inside a section body."""
    cleaned: list[str] = []
    for line in (body or "").splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            if stripped in allowed_subheadings:
                cleaned.append(line)
            continue
        cleaned.append(line)
    return "\n".join(cleaned).strip()


def compose_by_section(
    cfg: Config, text: str, ctx: dict[str, Any]
) -> tuple[str, dict[str, int]]:
    from .contract import CORPUS_METHODS_OPEN
    from .write import _body_paragraphs, _word_count, section_word_cap

    preamble, sections, tail = _draft_blocks(text)
    rewritten = 0
    reverted = 0
    chunks: list[str] = [preamble.rstrip()]
    for heading_line, heading, body in sections:
        piece = (
            (heading_line + "\n\n" + body.strip()).rstrip()
            if body.strip()
            else heading_line
        )
        if CORPUS_METHODS_OPEN in body or not body.strip():
            chunks.append(piece)
            continue
        allowed_subs = {
            m.group(0).strip() for m in re.finditer(r"^#{3}\s+.+$", body, re.M)
        }
        cap = section_word_cap(heading)
        body_only = body.strip()
        trial = compose_manuscript(cfg, body_only, ctx, heading=heading, word_cap=cap)
        if trial is None:
            reverted += 1
            chunks.append(piece)
            continue
        cleaned = _strip_invented_headings(trial, allowed_subheadings=allowed_subs)
        if not cleaned:
            reverted += 1
            chunks.append(piece)
            continue
        if _word_count(cleaned) > int(cap * 1.10) and _word_count(
            cleaned
        ) > _word_count(body_only):
            paras = _body_paragraphs(cleaned)
            while len(paras) > 1 and _word_count("\n\n".join(paras)) > int(cap * 1.05):
                paras.pop()
            trimmed = "\n\n".join(paras).strip()
            if marker_keys(trimmed) == marker_keys(body_only):
                cleaned = trimmed
            else:
                reverted += 1
                chunks.append(piece)
                continue
        rewritten += 1
        chunks.append((heading_line + "\n\n" + cleaned).rstrip())
    rebuilt = "\n\n".join(part for part in chunks if part is not None and part != "")
    if tail:
        rebuilt = rebuilt.rstrip() + "\n\n" + tail.lstrip()
    return rebuilt.strip() + "\n", {"rewritten": rewritten, "reverted": reverted}


def finish_llm_timeout(cfg: Config) -> float:
    explicit = float(getattr(cfg, "factory_finish_timeout_s", 0) or 0)
    if explicit > 0:
        return explicit
    base = float(getattr(cfg, "llm_timeout_s", 120) or 120)
    return max(base, 600.0)


CORE_HONESTY_STEPS = frozenset({"claim_check", "cite_support", "screen"})


@dataclass
class FinishResult:
    draft_path: Path
    notes: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    step_timings: list[dict[str, Any]] = field(default_factory=list)
    degraded: list[str] = field(default_factory=list)


_NUMERIC_STYLE_FALLBACK_SLUGS = frozenset(
    {
        "ieee",
        "nature",
        "science",
        "vancouver",
        "elsevier-vancouver",
        "elsevier-with-titles",
        "ama",
        "nlm",
        "bmj",
        "lancet",
        "jama",
        "marine-policy",
        "marinepolicy",
        "numbered-mini",
    }
)
_CSL_NUMERIC_RE = re.compile(r'citation-format\s*=\s*["\']([a-z0-9_-]+)["\']', re.I)
_OPAQUE_KEY_NOISE_RE = re.compile(
    r"(?i)\b(?:opaque\s+(?:internal\s+)?identifier|internal\s+identifier\s+or\s+hash|"
    r"hash\s+rather\s+than\s+a\s+standard\s+author[- ]year|"
    r"citation\s+key\s+['\"`]?[A-Z0-9]{8}['\"`]?)\b"
)


def _is_numbered_style(style_slug: str, *, cfg: Config | None = None) -> bool:
    raw = (style_slug or "").strip()
    if not raw:
        return False
    candidates: list[Path] = [Path(raw)]
    slug = raw.lower().replace("_", "-")
    if cfg is not None:
        candidates.append(Path(cfg.state_dir) / "csl" / f"{slug}.csl")
        candidates.append(Path(cfg.state_dir) / "csl" / f"{raw}.csl")
    for csl_path in candidates:
        if csl_path.is_file():
            try:
                head = csl_path.read_text(encoding="utf-8", errors="ignore")[:4000]
            except OSError:
                head = ""
            match = _CSL_NUMERIC_RE.search(head)
            if match:
                return match.group(1).lower() == "numeric"
    return (
        slug in _NUMERIC_STYLE_FALLBACK_SLUGS
        or "numeric" in slug
        or "numbered" in slug
        or "vancouver" in slug
    )


def _vale_manuscript(
    text: str,
    *,
    style: str = "",
    records: dict[str, Any] | None = None,
    cfg: Config | None = None,
) -> str:
    """Strip banners/comments and render cite stand-ins so Vale checks prose, not [@KEY]."""
    out = (text or "").replace(f"<!-- {BANNER} -->", "")
    while "<!--" in out and "-->" in out:
        start = out.find("<!--")
        end = out.find("-->", start)
        if end < 0:
            break
        out = out[:start] + out[end + 3 :]
    for tail_marker in ("\n## Not read", "\n## References"):
        if tail_marker in out:
            out = out.split(tail_marker, 1)[0]
    numbered = _is_numbered_style(style, cfg=cfg)
    rec_map = records or {}
    key_numbers: dict[str, int] = {}

    def _mask(match: re.Match[str]) -> str:
        key = match.group("key").strip()
        loc = (match.group("loc") or "").strip()
        if numbered:
            idx = key_numbers.setdefault(key, len(key_numbers) + 1)
            return f"[{idx}]"
        rec = rec_map.get(key) if isinstance(rec_map, dict) else None
        if isinstance(rec, dict):
            surname = str(rec.get("first_author") or "").split(",")[0].strip()
            year = str(rec.get("year") or "").strip()
            if surname and year:
                loc_str = (
                    f", p. {loc}" if loc and loc not in {"abstract", "body"} else ""
                )
                return f"({surname}, {year}{loc_str})"
        idx = key_numbers.setdefault(key, len(key_numbers) + 1)
        return f"[{idx}]"

    out = MARKER_RE.sub(_mask, out)
    return out.strip() + "\n"


_SUBMISSION_ONLY_VALE_SUFFIXES = (
    "_numberedsections",
    "_requiredcompetinginterests",
    "_requireddataavailability",
    "_requiredkeywords",
    "_requiredabstract",
    "_requiredhighlights",
    "_requiredcredit",
    "_requiredfunding",
    "_graphicalabstract",
    "_checklist_prisma",
    "_checklistprisma",
)
_SUBMISSION_VALE_RE = re.compile(
    r"prisma|competinginterest|requiredkeywords|numberedsections|"
    r"requiredhighlights|graphicalabstract|dataavailability|"
    r"requiredfunding|requiredcredit|requiredabstract|missing_section",
    re.I,
)
_VALE_ACRONYM_TOKEN_RE = re.compile(r"'([A-Z]{2,8})'")


def _drop_pre_citeproc_noise(
    findings: list[Any],
    allowed_keys: set[str] | None = None,
    *,
    draft_text: str = "",
) -> list[Any]:
    """Drop false findings complaining about raw [@KEY] tokens or submission frontmatter on working drafts."""
    out: list[Any] = []
    keys = set(allowed_keys or ())
    defined_acronyms: set[str] = set()
    if draft_text:
        defined_acronyms.update(
            m.group(2) for m in _ACRONYM_EXPANSION_RE.finditer(draft_text)
        )
        defined_acronyms.update(re.findall(r"\(([A-Z]{2,8})s?\)", draft_text))
    seen_acronyms: set[str] = set()
    for row in findings or []:
        if not isinstance(row, dict):
            out.append(row)
            continue
        code = str(row.get("code") or "").strip().lower()
        detail = str(row.get("detail") or "")
        if code.startswith("vale_") and "citation" in code:
            continue
        if code == "cite_not_in_bibliography" and "[@" in (draft_text or ""):
            continue
        if code.startswith("vale_") and code.endswith(_SUBMISSION_ONLY_VALE_SUFFIXES):
            continue
        if code.startswith("vale_") and _SUBMISSION_VALE_RE.search(code):
            continue
        if code.startswith("vale_") and code.endswith("_acronyms"):
            m_acr = _VALE_ACRONYM_TOKEN_RE.search(detail)
            acr = m_acr.group(1) if m_acr else ""
            if acr and (acr in defined_acronyms or acr in seen_acronyms):
                continue
            if acr:
                seen_acronyms.add(acr)
        if _OPAQUE_KEY_NOISE_RE.search(detail):
            continue
        if keys and code in {"existing_or_new_code", "clarity", "citation_format"}:
            if any(k in detail for k in keys) and (
                "identifier" in detail.lower() or "citation key" in detail.lower()
            ):
                continue
        out.append(row)
    return out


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
    return sum(
        1 for sent in split_draft_sentences(text or "") if MARKER_RE.search(sent)
    )


def marker_keys(text: str) -> set[str]:
    return {m.group("key") for m in MARKER_RE.finditer(text or "") if m.group("key")}


_ACRONYM_EXPANSION_RE = re.compile(
    r"\b((?:[A-Z][A-Za-z0-9-]+(?:\s+(?:of|in|the|and|for|on|to|by|with|at|from|under|within|a|an))?\s+){1,7}[A-Z][A-Za-z0-9-]+)\s*\(([A-Z]{3,6})s?\)"
)
_MINOR_EXPANSION_WORDS = frozenset(
    {"of", "in", "the", "and", "for", "on", "to", "by", "with", "at", "from", "a", "an"}
)
_REF_KEY_TAG_RE = re.compile(r"\[(?P<key>[A-Z0-9]{8})\]\s*(?:<!--.*?-->\s*)*$")
_ORPHAN_YEAR_VERB_RE = re.compile(
    r"(?P<prefix>^|[.!?]\s+)\((?P<year>19\d{2}|20\d{2})\)\s+(?P<verb>[a-z]{3,})\b"
)
_PLURAL_REPORTING_VERBS = frozenset(
    {
        "analyze",
        "analyse",
        "argue",
        "assess",
        "caution",
        "conclude",
        "contend",
        "critique",
        "demonstrate",
        "describe",
        "discuss",
        "document",
        "emphasize",
        "emphasise",
        "evaluate",
        "examine",
        "explore",
        "find",
        "highlight",
        "identify",
        "illustrate",
        "indicate",
        "investigate",
        "note",
        "observe",
        "outline",
        "point",
        "propose",
        "question",
        "recommend",
        "report",
        "reveal",
        "show",
        "stress",
        "suggest",
        "trace",
        "underscore",
        "warn",
    }
)


def _subseq_len(needle: str, haystack: str) -> int:
    pos = 0
    for ch in haystack:
        if pos < len(needle) and ch == needle[pos]:
            pos += 1
    return pos


def _expansion_matches_acronym(expansion: str, acronym: str) -> bool:
    words = re.findall(r"[A-Za-z0-9]+", expansion or "")
    acr = (acronym or "").strip().upper()
    if not words or not acr:
        return True
    target_len = len(acr)
    for idx, word in enumerate(words):
        if word.lower() in _MINOR_EXPANSION_WORDS:
            continue
        if word[0].upper() != acr[0]:
            continue
        sub = words[idx:]
        if len(sub) > target_len + 5:
            continue
        content_sub = [w for w in sub if w.lower() not in _MINOR_EXPANSION_WORDS]
        initials = "".join(w[0].upper() for w in sub)
        matched = _subseq_len(acr, initials)
        if len(content_sub) >= target_len:
            req = target_len if target_len <= 3 else target_len - 1
            if matched >= req:
                return True
        else:
            joined = "".join(sub).upper()
            if (
                _subseq_len(acr, joined) == target_len
                and content_sub
                and content_sub[-1][0].upper() in acr[1:]
            ):
                return True
    return False


def _extract_acronym_pairs(text: str) -> set[tuple[str, str]]:
    out: set[tuple[str, str]] = set()
    for match in _ACRONYM_EXPANSION_RE.finditer(text or ""):
        exp = re.sub(r"\s+", " ", match.group(1).strip())
        acr = match.group(2).strip().upper()
        out.add((exp, acr))
    return out


def acronym_collisions(text: str) -> dict[str, set[str]]:
    """Acronyms whose bound text expands them in more than one way."""
    by_acr: dict[str, set[str]] = {}
    for exp, acr in _extract_acronym_pairs(text):
        by_acr.setdefault(acr, set()).add(exp)
    return {acr: exps for acr, exps in by_acr.items() if len(exps) > 1}


def acronym_prompt_rule(text: str) -> str:
    collisions = acronym_collisions(text)
    if not collisions:
        return ""
    bits = [
        f"{acr} is used for more than one expansion: {'; '.join(sorted(exps))}."
        for acr, exps in sorted(collisions.items())
    ]
    return (
        " ".join(bits) + " In each sentence use one of those expansions in words. "
        "They are different things."
    )


def acronym_expansions_consistent(original: str, candidate: str) -> bool:
    """Reject a new expansion that clashes with the acronym or with one already used."""
    orig_pairs = _extract_acronym_pairs(original)
    cand_pairs = _extract_acronym_pairs(candidate)
    for exp, acr in cand_pairs - orig_pairs:
        if not _expansion_matches_acronym(exp, acr):
            return False
    known: dict[str, set[str]] = {}
    for exp, acr in orig_pairs:
        known.setdefault(acr, set()).add(exp.casefold())
    for exp, acr in cand_pairs:
        prior = known.get(acr)
        if prior and exp.casefold() not in prior:
            return False
    return True


def sync_markdown_references(
    text: str,
    *,
    cfg: Config | None = None,
    records: dict[str, Any] | None = None,
) -> str:
    """Synchronize ``## References`` ``[KEY8CHR]`` bullets with body citations."""
    from .cite_render import cited_keys

    ref_match = re.search(r"^##\s+References\s*$", text or "", flags=re.M)
    if ref_match is None:
        return text
    head = text[: ref_match.start()]
    rest = text[ref_match.end() :]
    cited_order = cited_keys(head)
    if not cited_order:
        return text

    # Preserve optional `## Not read` tail or trailing HTML comments.
    sub_match = re.search(r"^##\s+\S.*$", rest, flags=re.M)
    refs_body = rest[: sub_match.start()] if sub_match else rest
    after_refs = rest[sub_match.start() :] if sub_match else ""

    keyed_lines: dict[str, str] = {}
    plain_bullets: list[str] = []
    trailing_comments: list[str] = []
    for raw_line in refs_body.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            continue
        if stripped.startswith("<!--"):
            trailing_comments.append(raw_line)
            continue
        tag_m = _REF_KEY_TAG_RE.search(stripped)
        if tag_m:
            k = tag_m.group("key")
            keyed_lines.setdefault(k, raw_line)
        elif stripped.startswith("- "):
            plain_bullets.append(raw_line)

    if not keyed_lines and plain_bullets:
        return text

    rebuilt_bullets: list[str] = []
    for k in cited_order:
        if k in keyed_lines:
            rebuilt_bullets.append(keyed_lines[k])
        elif cfg is not None:
            from .write import _reference_line

            rebuilt_bullets.append(_reference_line(cfg, k, records))

    if not rebuilt_bullets and not keyed_lines:
        return text

    out_parts = [head.rstrip(), "", "## References", ""]
    out_parts.extend(rebuilt_bullets)
    if after_refs.strip():
        out_parts.append("")
        out_parts.append(after_refs.strip())
    if trailing_comments:
        out_parts.extend(trailing_comments)
    return "\n".join(out_parts).rstrip() + "\n"


def _narrative_author_prefix(
    key: str,
    verb: str,
    *,
    cfg: Config | None = None,
    records: dict[str, Any] | None = None,
) -> str:
    from .cite_render import _is_garbled_family, clean_author_label

    rec: dict[str, Any] = {}
    if records and isinstance(records.get(key), dict):
        rec = dict(records[key])
    elif cfg is not None:
        try:
            from ..mirror import load_record

            rec = load_record(cfg.out_dir, key) or {}
        except Exception:
            rec = {}
    primary = clean_author_label(rec, key=key)
    plural_verb = verb.lower() in _PLURAL_REPORTING_VERBS and not verb.lower().endswith(
        "s"
    )
    if not primary:
        return "Published analyses" if plural_verb else "Published analysis"

    valid_fams: list[str] = []
    creators = rec.get("creators") or []
    if isinstance(creators, list):
        for cr in creators:
            if not isinstance(cr, dict):
                continue
            fam = str(
                cr.get("lastName") or cr.get("family") or cr.get("name") or ""
            ).strip()
            giv = str(cr.get("firstName") or cr.get("given") or "").strip()
            if fam and not _is_garbled_family(fam, key, given=giv):
                valid_fams.append(fam)
    if len(valid_fams) >= 3:
        return f"{valid_fams[0]} et al."
    if len(valid_fams) == 2:
        return f"{valid_fams[0]} and {valid_fams[1]}"
    raw_fa = str(rec.get("first_author") or "")
    if "et al" in raw_fa.lower() or (plural_verb and len(valid_fams) <= 1):
        return f"{primary} et al." if "et al" not in primary.lower() else primary
    return primary


_UNIVERSAL_ACRONYM_FALLBACKS: dict[str, str] = {
    "UNCLOS": "United Nations Convention on the Law of the Sea",
    "IPCC": "Intergovernmental Panel on Climate Change",
    "IPBES": "Intergovernmental Science-Policy Platform on Biodiversity and Ecosystem Services",
    "UNFCCC": "United Nations Framework Convention on Climate Change",
    "UNEP": "United Nations Environment Programme",
    "IMO": "International Maritime Organization",
    "BBNJ": "Biodiversity Beyond National Jurisdiction",
    "EIA": "environmental impact assessment",
    "MRV": "monitoring, reporting, and verification",
    "CHM": "Clearing-House Mechanism",
}
_WRITING_IN_LEAD_RE = re.compile(
    r"(?P<lead>(?:^|(?<=[.!?]\s)))Writing in (?P<yr>(?:19|20)\d{2}),\s+"
    r"(?P<who>[A-Z][A-Za-zÀ-ÖØ-öø-ÿ'’-]+(?:\s+et\s+al\.|\s+and\s+[A-Z][A-Za-zÀ-ÖØ-öø-ÿ'’-]+)?)\s+"
    r"(?P<verb>noted|argued|reported|observed|identified|highlighted|emphasized|stressed|found|showed)\b"
)


def _mask_quotes_and_cites(line: str) -> tuple[str, list[str]]:
    spans: list[str] = []

    def _stash(m: re.Match[str]) -> str:
        spans.append(m.group(0))
        return f"\x00{len(spans) - 1}\x00"

    masked = MARKER_RE.sub(_stash, line)
    masked = re.sub(r'"[^"\n]{1,600}"|[“][^”\n]{1,600}[”]|<!--.*?-->', _stash, masked)
    return masked, spans


def _unmask_spans(line: str, spans: list[str]) -> str:
    return re.sub(r"\x00(\d+)\x00", lambda m: spans[int(m.group(1))], line)


def expand_first_use_acronyms(
    text: str,
    *,
    records: dict[str, Any] | None = None,
) -> str:
    """Deterministically expand first bare acronym uses in Abstract and body."""
    if not text:
        return text
    collisions = acronym_collisions(text)
    known: dict[str, str] = {}
    for exp, acr in sorted(_extract_acronym_pairs(text)):
        if acr not in collisions and _expansion_matches_acronym(exp, acr):
            known.setdefault(acr, exp)
    for rec in (records or {}).values():
        if not isinstance(rec, dict):
            continue
        t_str = str(rec.get("title") or "")
        for exp, acr in _extract_acronym_pairs(t_str):
            if (
                acr not in collisions
                and acr not in known
                and _expansion_matches_acronym(exp, acr)
            ):
                known[acr] = exp
    for acr, exp in _UNIVERSAL_ACRONYM_FALLBACKS.items():
        if (
            acr not in collisions
            and acr not in known
            and _expansion_matches_acronym(exp, acr)
        ):
            known[acr] = exp
    if not known:
        return text

    lines = text.splitlines()
    out: list[str] = []
    zone = "preamble"
    expanded_in_zone: dict[str, set[str]] = {"abstract": set(), "body": set()}
    in_methods = False
    for line in lines:
        stripped = line.strip()
        if "<!-- factory:corpus-methods -->" in stripped:
            in_methods = True
        if "<!-- /factory:corpus-methods -->" in stripped:
            in_methods = False
            out.append(line)
            continue
        h_match = re.match(r"^##+\s+(.+)$", stripped)
        if h_match:
            h_name = h_match.group(1).strip().casefold()
            if h_name == "abstract":
                zone = "abstract"
            elif h_name in {"references", "not read"}:
                zone = "refs"
            elif h_name == "methods":
                zone = "methods"
            else:
                zone = "body"
            out.append(line)
            continue
        if (
            zone not in {"abstract", "body"}
            or in_methods
            or not stripped
            or stripped.startswith("<!--")
        ):
            out.append(line)
            continue
        masked, spans = _mask_quotes_and_cites(line)
        seen_set = expanded_in_zone[zone]
        for exp, acr in _extract_acronym_pairs(masked):
            seen_set.add(acr)
        for acr, exp in sorted(known.items(), key=lambda kv: -len(kv[0])):
            if acr in seen_set:
                continue
            if exp.casefold() in masked.casefold():
                seen_set.add(acr)
                continue
            pat = re.compile(rf"(?<!\()\b{re.escape(acr)}\b(?!\))")
            m = pat.search(masked)
            if m is None:
                continue
            replacement = f"{exp} ({acr})"
            masked = masked[: m.start()] + replacement + masked[m.end() :]
            seen_set.add(acr)
        out.append(_unmask_spans(masked, spans))
    candidate = "\n".join(out) + ("\n" if text.endswith("\n") else "")
    if _markers(text) != _markers(candidate):
        return text
    if not acronym_expansions_consistent(text, candidate):
        return text
    return candidate


def repair_prose_glitches(
    text: str,
    *,
    cfg: Config | None = None,
    records: dict[str, Any] | None = None,
) -> str:
    """Deterministically repair quote-commas, orphan ``(YYYY)`` leads, Vale tokens, and repetitive openers."""
    if not text:
        return text
    out_lines: list[str] = []
    in_refs = False
    writing_in_seen = 0
    for line in text.splitlines():
        stripped = line.strip()
        if re.match(r"^##\s+(References|Not read)\b", stripped, flags=re.I):
            in_refs = True
            out_lines.append(line)
            continue
        if in_refs or stripped.startswith("<!--") or stripped.startswith("#"):
            out_lines.append(line)
            continue
        fixed = (
            line.replace(',",', '",')
            .replace(",”,", ",”")
            .replace('",,', '",')
            .replace("”,,", "”,")
        )
        masked, spans = _mask_quotes_and_cites(fixed)
        masked = re.sub(
            r"\b(M|m)an-made\b",
            lambda m: "Human-made" if m.group(1) == "M" else "human-made",
            masked,
        )

        def _vary_writing_lead(m: re.Match[str]) -> str:
            nonlocal writing_in_seen
            writing_in_seen += 1
            if writing_in_seen <= 2:
                return m.group(0)
            return (
                f"{m.group('lead')}{m.group('who')} ({m.group('yr')}) {m.group('verb')}"
            )

        masked = _WRITING_IN_LEAD_RE.sub(_vary_writing_lead, masked)
        fixed = _unmask_spans(masked, spans)
        if "[@" in fixed and "(" in fixed:

            def _fix_orphan(match: re.Match[str]) -> str:
                before = fixed[: match.start()]
                if before and re.search(
                    r"(?:\b(?:et\s+al|cf|e\.g|i\.e|v|vs|inc|ltd|co|corp|dept|jr|sr)|(?<!\w)[A-Z])\s*$",
                    before,
                    flags=re.IGNORECASE,
                ):
                    return match.group(0)
                tail = fixed[match.end() :]
                sent_tail = re.split(r"(?<=[.!?])\s+(?=[A-Z(])", tail, maxsplit=1)[0]
                m_cite = MARKER_RE.search(sent_tail) or MARKER_RE.search(tail)
                if m_cite is None:
                    return match.group(0)
                ckey = m_cite.group("key").strip()
                prefix = match.group("prefix")
                year = match.group("year")
                verb = match.group("verb")
                actor = _narrative_author_prefix(ckey, verb, cfg=cfg, records=records)
                return f"{prefix}{actor} ({year}) {verb}"

            fixed = _ORPHAN_YEAR_VERB_RE.sub(_fix_orphan, fixed)
        out_lines.append(fixed)
    trail = "\n" if text.endswith("\n") else ""
    repaired = "\n".join(out_lines) + trail
    return expand_first_use_acronyms(repaired, records=records)


def drop_unsupported_critique_sentences(
    text: str,
    findings: list[dict[str, Any]],
    *,
    dropped_path: Path | None = None,
    evidence_by_key: dict[str, str] | None = None,
) -> tuple[str, int]:
    """Drop unquoted sentences flagged as ``claim_unsupported_in_text`` when evidence overlap < 0.20."""
    from .contract import CORPUS_METHODS_OPEN
    from .write import _body_paragraphs, split_draft_sentences

    bad_targets: list[set[str]] = []
    for row in findings or []:
        if not isinstance(row, dict):
            continue
        if str(row.get("code") or "") != "claim_unsupported_in_text":
            continue
        raw = str(row.get("quote") or "").strip()
        if not raw:
            detail = str(row.get("detail") or "")
            if ":" in detail:
                raw = detail.split(":", 1)[1].strip()
        toks = _quote_content_tokens(raw)
        if len(toks) >= 4:
            bad_targets.append(toks)
    if not bad_targets:
        return text, 0

    preamble, sections, tail = _draft_blocks(text)
    if not sections:
        return text, 0
    dropped_sents: list[str] = []
    out_sections: list[str] = []
    for heading_line, _heading, body in sections:
        raw_paras = _body_paragraphs(body)
        total_sec_sents = sum(len(split_draft_sentences(p)) for p in raw_paras)
        sec_kept_sents = 0
        paras: list[str] = []
        for para in raw_paras:
            if CORPUS_METHODS_OPEN in para:
                paras.append(para)
                continue
            kept_here: list[str] = []
            sents = split_draft_sentences(para)
            for idx, sent in enumerate(sents):
                remaining_after = (
                    (total_sec_sents - idx - 1) + sec_kept_sents + len(kept_here)
                )
                stripped_sent = sent.lstrip()
                is_direct_quote = stripped_sent.startswith(('"', "“"))
                s_toks = _quote_content_tokens(sent)
                matched_bad = (
                    not is_direct_quote
                    and remaining_after >= 1
                    and len(s_toks) >= 4
                    and any(
                        (len(s_toks & bt) / max(1, min(len(s_toks), len(bt)))) >= 0.72
                        for bt in bad_targets
                    )
                )
                if matched_bad and evidence_by_key:
                    cited_ks = [
                        m.group("key").strip() for m in MARKER_RE.finditer(sent)
                    ]
                    ev_blob = " ".join(
                        str(evidence_by_key.get(k) or "") for k in cited_ks
                    )
                    ev_toks = _quote_content_tokens(ev_blob)
                    if (
                        ev_toks
                        and (len(s_toks & ev_toks) / max(1, len(s_toks))) >= 0.20
                    ):
                        matched_bad = False
                if matched_bad:
                    dropped_sents.append(sent)
                    continue
                kept_here.append(sent)
            if kept_here:
                sec_kept_sents += len(kept_here)
                paras.append(" ".join(kept_here))
        block = (
            heading_line + "\n\n" + "\n\n".join(paras) + "\n"
            if paras
            else heading_line + "\n"
        )
        out_sections.append(block)
    if not dropped_sents:
        return text, 0
    if dropped_path is not None:
        prev = (
            dropped_path.read_text(encoding="utf-8") if dropped_path.is_file() else ""
        )
        atomic_write_text(
            dropped_path,
            prev
            + "\n".join(f"{s}\nreason: critique_unsupported\n" for s in dropped_sents)
            + "\n",
        )
    rebuilt = preamble.rstrip() + "\n\n" + "\n\n".join(out_sections)
    if tail:
        rebuilt = rebuilt.rstrip() + "\n\n" + tail.lstrip()
    return rebuilt.strip() + "\n", len(dropped_sents)


def revise_keeps(original: str, edited: str, allowed: set[str] | None) -> bool:
    """Keep a critique-revise pass only when markers, keys, and sentence cites stay intact."""
    from .contract import body_sentence_problems

    if _markers(original) != _markers(edited):
        return False
    pool = set(allowed or [])
    if pool and not (marker_keys(edited) <= pool):
        return False
    if not acronym_expansions_consistent(original, edited):
        return False
    if not body_sentence_problems(original, allowed=pool or None):
        if body_sentence_problems(edited, allowed=pool or None):
            return False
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


_QUOTE_CAPTION_OR_MASTHEAD_RE = re.compile(
    r"(?i)(?:\*\*|__)?\b(?:FIGURE|FIG\.|TABLE|BOX)\s+\d+\b|"
    r"\b(?:ORIGINAL\s+PAPER|RESEARCH\s+ARTICLE|COLOUR\s+FIGURE|WILEYONLINELIBRARY|"
    r"ALL\s+RIGHTS\s+RESERVED|CREATIVE\s+COMMONS)\b|"
    r"https?://|doi\.org/|\b\d{2,4}\s+[A-Z][A-Za-z]+\s+[A-Z][A-Za-z]+\s*$"
)
_QUOTE_BROKEN_LIGATURE_RE = re.compile(
    r"(?i)\b[a-z]{2,}-(?:c|on|ons|onal|ents?|tion|tions|ment|ments)\b"
)
_QUOTE_INTERNAL_XREF_RE = re.compile(
    r"(?i)\b(?:Section|Chapter|Appendix|Annex|Sub-?section)\s+\d+(?:\.\d+)*\b|"
    r"\b(?:explored|discussed|described|shown|listed|detailed)\s+"
    r"(?:in\s+[^.]{0,35}\s+)?(?:above|below|infra|supra)\b|"
    r"\bin\s+the\s+(?:next|following|preceding|previous)\s+section\b|"
    r"\bthe\s+remainder\s+of\s+this\s+(?:paper|article|study|section)\b|"
    r"\bthis\s+(?:paper|article|study|section)\s+(?:is\s+(?:organized|structured)\s+as\s+follows|maps|outlines|proceeds)\b"
)
_QUOTE_TRAILING_REFNUM_RE = re.compile(
    r"\(\s*\d{1,3}(?:\s*[,–-]\s*\d{1,3})*\s*\)\s*[.?!][\"'”)]*$"
)
_QUOTE_TRAILING_CONJ_RE = re.compile(
    r"(?i)\b(?:and|or|to|of|in|for|with|by|from|that|which|as|into|between)\s*[.?!]?[\"”')]*$"
)
_STUFF_SKIP_HEADINGS = frozenset(
    {"abstract", "methods", "references", "conclusion", "conclusions", "not read"}
)
_EXISTING_STUFF_QUOTE_RE = re.compile(
    r'(?:^|\s)["“][^"”\n]{35,320}["”]\s*\[@[A-Za-z0-9]+'
)


def _usable_quote(quote: str) -> bool:
    from .passage_class import is_boilerplate_passage

    text = (quote or "").strip()
    if len(text) < 40 or len(text) > 280:
        return False
    if text.endswith("…") or text.endswith("..."):
        return False
    if "|" in text and (text.count("|") >= 2 or "|---" in text):
        return False
    if is_boilerplate_passage(text):
        return False
    low = text.lower()
    if "conflicts of interest" in low or "compliance with ethical" in low:
        return False
    if "the views expressed are those of the authors" in low:
        return False
    stripped = text.lstrip("\"'“")
    if stripped and stripped[0].islower():
        return False
    if not re.search(r'[.?!]["\'”)]*$', text):
        return False
    if _QUOTE_TRAILING_REFNUM_RE.search(text):
        return False
    if _QUOTE_TRAILING_CONJ_RE.search(text):
        return False
    if _QUOTE_CAPTION_OR_MASTHEAD_RE.search(text):
        return False
    if _QUOTE_BROKEN_LIGATURE_RE.search(text):
        return False
    if _QUOTE_INTERNAL_XREF_RE.search(text):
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


def _quote_content_tokens(text: str) -> set[str]:
    raw = MARKER_RE.sub(" ", text or "").lower()
    stop = {
        "about",
        "after",
        "also",
        "among",
        "between",
        "both",
        "could",
        "during",
        "from",
        "have",
        "into",
        "more",
        "most",
        "only",
        "other",
        "over",
        "some",
        "such",
        "than",
        "that",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "under",
        "very",
        "were",
        "what",
        "when",
        "where",
        "which",
        "while",
        "with",
        "within",
        "would",
    }
    return {t for t in re.findall(r"[a-z]{4,}", raw) if t not in stop}


def _insert_quote_in_citing_section(text: str, extra: str, *, key: str) -> str | None:
    """Insert a quote into a body heading that already cites ``key``. Skip front/back matter."""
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
    q_toks = _quote_content_tokens(extra)
    multi_section = len(matches) >= 2
    for i, match in enumerate(matches):
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(head)
        body = head[start:end]
        heading = match.group(2).strip()
        if heading.casefold() in _STUFF_SKIP_HEADINGS:
            continue
        if _EXISTING_STUFF_QUOTE_RE.search(body):
            continue
        if cite and cite not in body and cite not in match.group(0):
            continue
        if cite and cite in body:
            paras = re.split(r"(\n\s*\n)", body)
            best_idx: int | None = None
            best_overlap = -1
            for p_idx, part in enumerate(paras):
                if cite in part and not part.strip().startswith("#"):
                    ov = len(q_toks & _quote_content_tokens(part))
                    if ov > best_overlap:
                        best_overlap = ov
                        best_idx = p_idx
            if best_idx is not None:
                para_toks = _quote_content_tokens(paras[best_idx])
                other_sec_cites = sum(
                    1
                    for j, m2 in enumerate(matches)
                    if j != i
                    and m2.group(2).strip().casefold() not in _STUFF_SKIP_HEADINGS
                    and cite
                    in head[
                        m2.end() : (
                            matches[j + 1].start()
                            if j + 1 < len(matches)
                            else len(head)
                        )
                    ]
                )
                if (
                    multi_section
                    and other_sec_cites > 0
                    and q_toks
                    and len(para_toks) >= 8
                    and best_overlap == 0
                ):
                    continue
                paras[best_idx] = paras[best_idx].rstrip() + " " + extra
                rebuilt_body = "".join(paras)
                return head[:start] + rebuilt_body + head[end:] + refs
        if multi_section:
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
    if not acronym_expansions_consistent(original, edited):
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
    if not acronym_expansions_consistent(original, edited):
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

    coll = str(
        ctx.get("collection") or (ctx.get("option") or {}).get("collection") or ""
    )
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
    _append_notes(notes_path, ["context_log: paper/context.json"])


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


_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)


def strip_pipeline_comments(text: str) -> tuple[str, list[str]]:
    """Remove non-banner HTML comments from a published draft; return notes lines."""
    notes: list[str] = []

    def _keep(match: re.Match[str]) -> str:
        raw = match.group(0)
        inner = raw[4:-3].strip()
        if inner == BANNER or inner.startswith(BANNER):
            return raw
        notes.append(re.sub(r"\s+", " ", raw).strip())
        return ""

    cleaned = _HTML_COMMENT_RE.sub(_keep, text or "")
    cleaned = re.sub(r"[ \t]+\n", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned, notes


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
    public_keys = {
        str(k).strip()
        for k in (selection.get("public_metadata_keys") or [])
        if str(k).strip()
    }
    ctx = {
        "option": option,
        "selection": selection,
        "approach": str(selection.get("approach") or option.get("approach") or "")
        .strip()
        .lower(),
        "allowed_keys": allowed - unread,
        "unread": unread,
        "public_keys": public_keys,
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
    from .contract import body_sentence_problems

    checkpoint_path = paper / "draft.checkpoint.md"
    steps = steps if steps is not None else default_finish_steps(cfg)
    order = finish_step_order(cfg)
    text = _normalize_doc_headings(working.read_text(encoding="utf-8"))
    atomic_write_text(working, text)
    was_honest = not body_sentence_problems(
        text,
        allowed=ctx["allowed_keys"] or None,
        unread=unread,
        public_keys=public_keys,
    )
    if was_honest:
        atomic_write_text(checkpoint_path, text)
    import time

    step_timings: list[dict[str, Any]] = []
    degraded: list[str] = []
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
        step_t0 = time.monotonic()
        if on_step is not None:
            on_step(name, phase, "start", "")
        if fn is None:
            skipped.append(f"{name}_not_wired")
            step_timings.append(
                {
                    "step": name,
                    "phase": phase,
                    "status": "skipped",
                    "detail": "not_wired",
                    "elapsed_s": round(time.monotonic() - step_t0, 3),
                }
            )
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
            step_timings.append(
                {
                    "step": name,
                    "phase": phase,
                    "status": "skipped",
                    "detail": str(exc)[:120],
                    "elapsed_s": round(time.monotonic() - step_t0, 3),
                }
            )
            if on_step is not None:
                on_step(name, phase, "skipped", str(exc))
            if stop_after and name == stop_after:
                paused = True
                break
            continue
        except Exception as inf:
            skipped.append(f"{name}_unavailable:{inf}")
            if name in CORE_HONESTY_STEPS:
                deg_msg = f"{name}:{inf}"
                degraded.append(deg_msg)
                notes.append(f"core_step_degraded:{deg_msg[:120]}")
            step_timings.append(
                {
                    "step": name,
                    "phase": phase,
                    "status": "degraded" if name in CORE_HONESTY_STEPS else "skipped",
                    "detail": str(inf)[:120],
                    "elapsed_s": round(time.monotonic() - step_t0, 3),
                }
            )
            if on_step is not None:
                on_step(name, phase, "skipped", str(inf))
            if stop_after and name == stop_after:
                paused = True
                break
            continue
        elapsed_step = round(time.monotonic() - step_t0, 3)
        if "text" in result:
            candidate = normalize_citation_brackets(
                _normalize_doc_headings(str(result["text"]))
            )
            violations = (
                body_sentence_problems(
                    candidate,
                    allowed=ctx["allowed_keys"] or None,
                    unread=unread,
                    public_keys=public_keys,
                )
                if was_honest
                else []
            )
            if violations:
                reason = f"{name}_contract_reverted"
                skipped.append(reason)
                atomic_write_text(working, text)
                step_timings.append(
                    {
                        "step": name,
                        "phase": phase,
                        "status": "skipped",
                        "detail": reason,
                        "elapsed_s": elapsed_step,
                    }
                )
                if on_step is not None:
                    on_step(name, phase, "skipped", reason)
                extra = (
                    notes_path.read_text(encoding="utf-8")
                    if notes_path.is_file()
                    else ""
                )
                atomic_write_text(
                    notes_path,
                    extra
                    + f"hygiene {phase} skipped: {name} ({reason}: {violations[0][:100]})\n",
                )
                if stop_after and name == stop_after:
                    paused = True
                    break
                continue
            text = sync_markdown_references(
                candidate, cfg=cfg, records=ctx.get("records")
            )
            atomic_write_text(working, text)
            if was_honest:
                atomic_write_text(checkpoint_path, text)
            if result.get("skipped"):
                extra = (
                    notes_path.read_text(encoding="utf-8")
                    if notes_path.is_file()
                    else ""
                )
                atomic_write_text(
                    notes_path,
                    extra + f"hygiene {phase} note: {name} ({result['skipped']})\n",
                )
                skipped.append(str(result["skipped"]))
        elif result.get("skipped"):
            skipped.append(str(result["skipped"]))
            skip_detail = str(result["skipped"])
            step_timings.append(
                {
                    "step": name,
                    "phase": phase,
                    "status": "skipped",
                    "detail": skip_detail[:120],
                    "elapsed_s": elapsed_step,
                }
            )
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
        step_timings.append(
            {
                "step": name,
                "phase": phase,
                "status": "done",
                "detail": detail[:120],
                "elapsed_s": elapsed_step,
            }
        )
        if on_step is not None:
            on_step(name, phase, "done", f"{detail} · +{elapsed_step:.1f}s")
        extra = notes_path.read_text(encoding="utf-8") if notes_path.is_file() else ""
        atomic_write_text(notes_path, extra + f"hygiene {phase} done: {name}\n")
        if stop_after and name == stop_after:
            paused = True
            break
    if not paused:
        text = sync_markdown_references(text, cfg=cfg, records=ctx.get("records"))
        if BANNER not in text:
            text = f"<!-- {BANNER} -->\n\n" + text.lstrip()
        atomic_write_text(source, text)
    if skipped:
        extra = notes_path.read_text(encoding="utf-8") if notes_path.is_file() else ""
        atomic_write_text(
            notes_path, extra + "\n".join(f"skipped: {s}" for s in skipped) + "\n"
        )
    if collection and source.is_file() and not paused:
        from ..wiki.auto import maybe_file

        maybe_file(
            cfg,
            lane="factory",
            collection=collection,
            payload={
                "markdown": source.read_text(encoding="utf-8"),
                "factory_id": factory_id,
            },
        )
    return FinishResult(
        draft_path=source if not paused else working,
        notes=notes,
        skipped=skipped,
        step_timings=step_timings,
        degraded=degraded,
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
        cited_in_text = marker_keys(text)
        allowed_pool = {
            str(k).strip() for k in (ctx.get("allowed_keys") or []) if str(k).strip()
        }
        keys = sorted((cited_in_text & allowed_pool) if allowed_pool else cited_in_text)
        if not keys:
            return {}
        try:
            try:
                lib = open_library(cfg, read_only=True)
            except TypeError:
                lib = open_library(cfg)
            backend = mirrored(cfg, lib)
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
                    getattr(row, "code", None) or getattr(row, "status", "") or ""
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
        from ..peer_review_vale import vale_ini_for_run

        skipped: list[str] = []
        slug = str(ctx.get("style") or cfg.factory_style or "").strip().lower()
        ini = vale_ini_for_run(cfg, style_slug=slug, dest=working.parent)
        if ini is not None:
            cfg.peer_review_vale_config = ini
        use_vale = bool(sh.which("vale")) and ini is not None
        if not use_vale:
            skipped.append("vale_unavailable")
        client = ctx.get("llm_client")
        if "llm_client" not in ctx:
            client = _factory_llm_client(cfg)
            ctx["llm_client"] = client
        use_ai = (
            cfg.factory_ai_model != "off"
            and not bool(ctx.get("ai_model_circuit_open"))
            and extra_available()
            and (client is not None or cfg.factory_ai_model == "on")
        )
        if not use_ai and cfg.factory_ai_model != "off" and not extra_available():
            skipped.append("ai_model_unavailable")
        use_for = cfg.factory_forensics != "off" and bool(sh.which("paperguard"))
        if not use_for and cfg.factory_forensics != "off":
            skipped.append("forensics_unavailable")
        from ..cli_runtime import _spinner

        draft_body = working.read_text(encoding="utf-8")
        review_path = working
        if use_vale:
            review_path = working.parent / "manuscript.txt"
            atomic_write_text(
                review_path,
                _vale_manuscript(
                    draft_body,
                    style=slug,
                    records=ctx.get("records"),
                    cfg=cfg,
                ),
            )
        approach = (
            str(
                ctx.get("approach")
                or (ctx.get("selection") or {}).get("approach")
                or (ctx.get("option") or {}).get("approach")
                or ""
            )
            .strip()
            .lower()
        )
        review_cfg = cfg
        if approach in {"review", "policy", "argument", "briefing"} and not getattr(
            cfg, "peer_review_advanced_aspects", ()
        ):
            aspects = (
                ("clarity", "policy", "evidence-base")
                if approach == "policy"
                else ("clarity", "impact", "evidence-base")
            )
            try:
                from dataclasses import is_dataclass, replace as dc_replace

                if is_dataclass(cfg):
                    review_cfg = dc_replace(cfg, peer_review_advanced_aspects=aspects)
            except Exception:
                review_cfg = cfg
        collections, scope_items = _review_scope(cfg, ctx)
        with _spinner("Peer review") as spin:
            pack = build_peer_review(
                review_cfg,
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
            ai_meta = pack.get("ai_model")
            if isinstance(ai_meta, dict) and ai_meta.get("skipped") in {
                "timeout",
                "error",
                "unavailable",
            }:
                ctx["ai_model_circuit_open"] = True
                if ai_meta.get("skipped") == "timeout":
                    skipped.append("ai_model_timeout")
            allowed_k = set(ctx.get("allowed_keys") or [])
            pack["findings"] = _drop_pre_citeproc_noise(
                drop_absence_findings(pack.get("findings") or []),
                allowed_k,
                draft_text=draft_body,
            )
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
        notes: list[str] = [f"lanes: {','.join(lanes)}"]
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
        from .write import _word_count

        configured_passes = int(getattr(cfg, "factory_critique_passes", 0) or 0)
        if configured_passes > 0:
            pass_cap = configured_passes
        elif _word_count(original) >= 5000:
            pass_cap = 1
        else:
            pass_cap = CRITIQUE_REVISE_CAP
        applied_pass = False
        for attempt in range(pass_cap):
            try:
                pack, extra_skip = _peer_review_once(cfg, working, ctx, lanes=lanes)
            except Exception as exc:
                skipped.append(f"peer_review_unavailable:{exc}")
                break
            skipped.extend(s for s in extra_skip if s not in OPTIONAL_REVIEW_SKIPS)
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
            pruned_text, n_pruned = drop_unsupported_critique_sentences(
                current,
                list(pack.get("findings") or []),
                dropped_path=ctx.get("dropped_path"),
                evidence_by_key=ctx.get("evidence_by_key"),
            )
            if n_pruned > 0 and pruned_text != current:
                current = pruned_text
                applied_pass = True
                atomic_write_text(working, current)
                notes.append(f"critique_dropped_unsupported:{n_pruned}")
            vale_notes = []
            for row in pack.get("findings") or []:
                if not isinstance(row, dict):
                    continue
                code = str(row.get("code") or "")
                detail = str(row.get("detail") or "")
                if code.startswith("vale_"):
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
            if attempt + 1 >= pass_cap:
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
        updated = repair_prose_glitches(updated, cfg=cfg, records=ctx.get("records"))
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
            extra = (
                notes_path.read_text(encoding="utf-8") if notes_path.is_file() else ""
            )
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
        from .lanes import FACTORY_WORKING_LANES, resolve_factory_lanes

        if tuple(resolve_factory_lanes(cfg)) == FACTORY_WORKING_LANES:
            ctx["compose_skip"] = "compose_skipped:working_lanes"
            return {"skipped": "compose_skipped:working_lanes"}
        text = working.read_text(encoding="utf-8")
        _preamble, sections, _tail = _draft_blocks(text)
        if sections:
            sectional, stats = compose_by_section(cfg, text, ctx)
            if stats.get("rewritten", 0) == 0 and stats.get("reverted", 0) > 0:
                skip = str(ctx.get("compose_skip") or "compose_reverted")
                return {"skipped": skip}
            if sectional == text:
                return {}
            return {"text": sectional}
        glued = compose_manuscript(cfg, text, ctx)
        if glued is None:
            skip = str(ctx.get("compose_skip") or "compose_unavailable")
            return {"skipped": skip}
        if glued == text:
            return {}
        return {"text": glued}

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
            headings = {str(h) for h in (payload.get("thin_headings") or []) if h}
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
                approach=str(selection.get("approach") or option.get("approach") or ""),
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
        from .contract import CORPUS_METHODS_OPEN, body_sentence_problems
        from .write import _word_count

        text = working.read_text(encoding="utf-8")
        hits = distinctive_phrase_hits(text.lower())[:5]
        if not hits:
            return {}
        notes = [f"ai_tell:{h.get('phrase')}" for h in hits]
        binoculars_before = None
        if not ctx.get("ai_model_circuit_open"):
            try:
                from ..peer_review_ai_model import extra_available, run_ai_model

                if extra_available():
                    bino_timeout = min(
                        45.0,
                        float(getattr(cfg, "factory_ai_model_timeout_s", 30.0) or 30.0),
                    )
                    scored = run_ai_model(text[:16000], timeout_s=bino_timeout)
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

        allowed = set(ctx.get("allowed_keys") or [])

        def _rewrite_chunk(chunk: str, *, use_bino: bool) -> str:
            cur = chunk
            chunk_hits = distinctive_phrase_hits(cur.lower())[:5]
            if not chunk_hits:
                return cur
            b_before = binoculars_before if use_bino else None
            for _attempt in range(2):
                frozen, mapping = freeze_tokens(cur)
                prompt_str = TELL_LOOP_PROMPT + frozen
                try:
                    request = ChatRequest(
                        model=cfg.llm_model,
                        messages=({"role": "user", "content": prompt_str},),
                        timeout_seconds=finish_llm_timeout(cfg),
                        temperature=0.2,
                        think=False,
                        num_ctx=ctx_tokens_for(
                            prompt_str, max_num_ctx=int(cfg.llm_max_num_ctx or 32768)
                        ),
                    )
                    from ..cli_runtime import _spinner

                    with _spinner("Tell-loop…"):
                        raw = chat(client, request)
                except Exception:
                    break
                edited = thaw(raw or "", mapping)
                b_after = None
                if b_before is not None and not ctx.get("ai_model_circuit_open"):
                    try:
                        scored = run_ai_model(edited[:16000], timeout_s=30)
                        if scored:
                            b_after = float(scored.get("score") or 0)
                    except Exception:
                        b_after = None
                after_hits = distinctive_phrase_hits(edited.lower())
                keep = tell_loop_keep(
                    cur,
                    edited,
                    binoculars_before=b_before,
                    binoculars_after=b_after,
                    new_unsupported=False,
                )
                if b_before is None and len(after_hits) > len(chunk_hits):
                    keep = False
                if allowed and not (marker_keys(edited) <= allowed):
                    keep = False
                if keep and not body_sentence_problems(cur, allowed=allowed or None):
                    if body_sentence_problems(edited, allowed=allowed or None):
                        keep = False
                if keep:
                    cur = edited
                    chunk_hits = after_hits[:5]
                    if b_after is not None:
                        b_before = b_after
                    if not chunk_hits:
                        break
            return cur

        preamble, sections, tail = _draft_blocks(text)
        if len(sections) >= 2 and _word_count(text) > 1800:
            new_pre = _rewrite_chunk(preamble, use_bino=False)
            out_secs: list[str] = []
            for heading_line, _heading, body in sections:
                piece = (
                    (heading_line + "\n\n" + body.strip()).rstrip()
                    if body.strip()
                    else heading_line
                )
                if CORPUS_METHODS_OPEN in body or not body.strip():
                    out_secs.append(piece)
                    continue
                allowed_subs = {
                    m.group(0).strip() for m in re.finditer(r"^#{3}\s+.+$", body, re.M)
                }
                rewritten_body = _rewrite_chunk(body.strip(), use_bino=False)
                cleaned = _strip_invented_headings(
                    rewritten_body, allowed_subheadings=allowed_subs
                )
                if cleaned and tell_loop_keep(
                    body.strip(),
                    cleaned,
                    binoculars_before=None,
                    binoculars_after=None,
                    new_unsupported=False,
                ):
                    out_secs.append((heading_line + "\n\n" + cleaned).rstrip())
                else:
                    out_secs.append(piece)
            current = (new_pre.rstrip() + "\n\n" + "\n\n".join(out_secs)).strip()
            if tail:
                current = current.rstrip() + "\n\n" + tail.lstrip()
            current = current.strip() + "\n"
        else:
            current = _rewrite_chunk(text, use_bino=True)
        if current != text:
            return {"text": current, "notes": notes}
        return {"notes": notes}

    def publish_clean(
        cfg: Config, working: Path, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        text = working.read_text(encoding="utf-8")
        cleaned, stripped = strip_pipeline_comments(text)
        if stripped:
            notes_path = ctx.get("notes_path")
            if isinstance(notes_path, Path):
                _append_notes(notes_path, ["publish_clean:"] + stripped)
        if cleaned != text:
            return {
                "text": cleaned,
                "notes": [f"stripped_comments:{len(stripped)}"],
            }
        return {}

    def plain_sidecar(  # pragma: no cover
        cfg: Config, working: Path, ctx: dict[str, Any]
    ) -> dict[str, Any]:
        from ..rewrite_grounding import freeze_tokens, thaw
        from .contract import CORPUS_METHODS_OPEN
        from .write import _word_count

        text = sync_markdown_references(
            working.read_text(encoding="utf-8"),
            cfg=cfg,
            records=ctx.get("records"),
        )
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

        def _polish_chunk(chunk: str) -> str | None:
            frozen, mapping = freeze_tokens(chunk)
            prompt_str = PLAIN_SIDECAR_PROMPT + frozen
            request = ChatRequest(
                model=cfg.llm_model,
                messages=({"role": "user", "content": prompt_str},),
                timeout_seconds=finish_llm_timeout(cfg),
                temperature=0.2,
                think=False,
                num_ctx=ctx_tokens_for(
                    prompt_str, max_num_ctx=int(cfg.llm_max_num_ctx or 32768)
                ),
            )
            from ..cli_runtime import _spinner

            with _spinner("Plain sidecar…"):
                raw = chat(client, request)
            return thaw(raw or "", mapping)

        preamble, sections, tail = _draft_blocks(text)
        if len(sections) >= 2 and _word_count(text) > 1800:
            any_polished = False
            out_secs: list[str] = []
            for heading_line, _heading, body in sections:
                piece = (
                    (heading_line + "\n\n" + body.strip()).rstrip()
                    if body.strip()
                    else heading_line
                )
                if CORPUS_METHODS_OPEN in body or not body.strip():
                    out_secs.append(piece)
                    continue
                allowed_subs = {
                    m.group(0).strip() for m in re.finditer(r"^#{3}\s+.+$", body, re.M)
                }
                try:
                    raw_body = _polish_chunk(body.strip())
                except Exception:
                    raw_body = None
                cleaned = (
                    _strip_invented_headings(raw_body, allowed_subheadings=allowed_subs)
                    if raw_body
                    else ""
                )
                if cleaned and sidecar_keep(body.strip(), cleaned, allowed=allowed):
                    out_secs.append((heading_line + "\n\n" + cleaned).rstrip())
                    any_polished = True
                else:
                    out_secs.append(piece)
            if not any_polished:
                write_plain_sidecar(dest, text, "", allowed=allowed)
                return {"skipped": "plain_sidecar_reverted"}
            edited = (preamble.rstrip() + "\n\n" + "\n\n".join(out_secs)).strip()
            if tail:
                edited = edited.rstrip() + "\n\n" + tail.lstrip()
            edited = edited.strip() + "\n"
        else:
            try:
                edited_opt = _polish_chunk(text)
            except Exception as exc:
                write_plain_sidecar(dest, text, "", allowed=allowed)
                return {"skipped": f"plain_sidecar_unavailable:{exc}"}
            edited = edited_opt or ""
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
        "publish_clean": publish_clean,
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
