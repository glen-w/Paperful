"""Grounded paper summaries on disk and optional Zotero notes."""

from __future__ import annotations

import hashlib
import html as html_lib
import re
import time
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .progress import Track
from .config import Config, parse_summarize_order, wants_disk, wants_zotero
from .grounding import budget_slice, metadata_block, pdf_pages_for, pdf_text_for
from .library import LibraryBackend, LibraryError
from .llm import (
    CompletionRequest,
    LLMClientError,
    ctx_tokens_for,
    get_client,
    llm_egress_is_remote,
)
from .ocr_ignore import OcrIgnoreList
from .ste import STEValidator, extract_domain_words
from .store import Manifest
from .zot import Item

# Persist + skip so overnight runs do not re-fail the same empty PDFs every night.
NO_TEXT_SKIP_REASON = "no PDF text (needs ocr)"
NO_QUOTE_SKIP_REASON = "no quoted span"


class ReceiptsEmpty(ValueError):
    """Every summary sentence failed to quote the held PDF."""

    def __init__(self, message: str = NO_QUOTE_SKIP_REASON) -> None:
        super().__init__(message)


def order_items(items: list[Item], order: str) -> list[Item]:
    """Return items in summarize queue order.

    ``library`` keeps input order. ``newest`` / ``oldest`` sort by year, then
    date string, then key. Undated items stay at the end either way so a
    slow LLM run still prioritises dated work.
    """
    kind = parse_summarize_order(order)
    if kind == "library":
        return list(items)
    dated: list[Item] = []
    undated: list[Item] = []
    for it in items:
        if it.year is None and not (it.date or "").strip():
            undated.append(it)
        else:
            dated.append(it)
    dated.sort(
        key=lambda it: (it.year or 0, (it.date or "").strip(), it.key),
        reverse=(kind == "newest"),
    )
    return dated + undated


_DEFAULT_PROMPT = """You are summarizing a scholarly work for a personal research library.
Use ONLY the metadata and document text below. If information is missing, say so.
Structure the summary in simple HTML (no outer html/body tags, no Markdown, no code fences):
<h2>Objective</h2>
<h2>Methods</h2>
<h2>Key findings</h2>
<h2>Limitations</h2>
Use <p> and <ul><li> for bullets. Keep under 600 words."""

_STE_RULES_BLOCK = """

---
Write the summary following Simplified Technical English (STE) constraints:
- Use approved vocabulary only. Domain terms and proper nouns from the source text are allowed.
- Maximum 25 words per sentence.
- Maximum 6 sentences per paragraph; each paragraph has one topic.
- Prefer active voice. Minimize -ing forms.
- Use simple punctuation and American English spelling.
- If you cannot meet these constraints while conveying the summary, prioritize accuracy."""


_FENCE = re.compile(r"^```[a-zA-Z]*\s*$")
_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+(.*)$")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITALIC = re.compile(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)")
_TAG = re.compile(r"<\s*(h[1-6]|p|ul|ol|li|strong|em|br)\b", re.IGNORECASE)


def to_note_html(text: str) -> str:
    """Normalise model output for a Zotero note.

    Local models often ignore "reply in HTML" and emit Markdown (``## Heading``,
    ``* bullet``, ``**bold**``) or wrap the answer in a code fence. Zotero renders
    notes as HTML, so convert the common Markdown shapes; leave real HTML alone.
    """
    lines = [ln for ln in text.strip().splitlines() if not _FENCE.match(ln.strip())]
    body = "\n".join(lines).strip()
    if not body:
        return ""
    has_md = "**" in body or any(
        _HEADING.match(ln) or _BULLET.match(ln) for ln in body.splitlines()
    )
    if _TAG.search(body) and not has_md:
        return body
    out: list[str] = []
    para: list[str] = []
    in_list = False

    def flush_para() -> None:
        if para:
            out.append(f"<p>{_inline(' '.join(para))}</p>")
            para.clear()

    def close_list() -> None:
        nonlocal in_list
        if in_list:
            out.append("</ul>")
            in_list = False

    for raw in body.splitlines():
        line = raw.rstrip()
        if not line.strip():
            flush_para()
            close_list()
            continue
        h = _HEADING.match(line)
        if h:
            flush_para()
            close_list()
            level = min(len(h.group(1)), 3)
            out.append(f"<h{level}>{_inline(h.group(2).strip())}</h{level}>")
            continue
        b = _BULLET.match(line)
        if b:
            flush_para()
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{_inline(b.group(1).strip())}</li>")
            continue
        if _TAG.match(line.strip()):
            flush_para()
            close_list()
            out.append(line.strip())
            continue
        para.append(line.strip())
    flush_para()
    close_list()
    return "\n".join(out)


def _inline(text: str) -> str:
    text = _BOLD.sub(r"<strong>\1</strong>", text)
    text = _ITALIC.sub(r"<em>\1</em>", text)
    return text


def load_prompt_template(cfg: Config) -> tuple[str, str]:
    if cfg.summarize_prompt_template == "default":
        template = _DEFAULT_PROMPT
        name = "default"
    else:
        path = Path(cfg.summarize_prompt_template)
        template = path.read_text(encoding="utf-8")
        name = str(path)

    if cfg.summarize_style == "ste":
        template += _STE_RULES_BLOCK

    return template, name


class IdentityMismatch(ValueError):
    """The gated identity check flagged this PDF; pass --force to summarize anyway."""


_RECEIPT_BLOCK = re.compile(r"(?is)(<(h[1-6]|p|li)\b[^>]*>)(.*?)(</\2>)")


def _page_pairs(
    cfg: Config,
    item: Item,
    manifest: Manifest | None,
    backend: LibraryBackend | None,
    *,
    fallback: str,
) -> list[tuple[int, str]]:
    pages = [p for p in pdf_pages_for(cfg, item, manifest, backend) if str(p).strip()]
    if not pages and (fallback or "").strip():
        pages = [fallback]
    return [(i, text) for i, text in enumerate(pages, start=1)]


def apply_receipts_html(
    html_body: str,
    pages: list[tuple[int, str]],
    *,
    cfg: Config,
) -> str:
    """Drop summary sentences that cannot quote a held page. Append Receipts."""
    from .peer_review_claims import bind_claim_to_pages, quote_in_text
    from .peer_review_metrics import split_sentences

    min_words = max(1, int(getattr(cfg, "stuff_min_sentence_words", 8) or 8))
    receipts: list[tuple[str, str]] = []

    def _rewrite(match: re.Match[str]) -> str:
        tag = match.group(2)
        inner = match.group(3)
        if tag.lower().startswith("h"):
            return match.group(0)
        plain = html_lib.unescape(re.sub(r"<[^>]+>", " ", inner or ""))
        kept: list[str] = []
        for sent in split_sentences(plain):
            words = [w for w in sent.split() if w]
            if len(words) < min_words:
                continue
            bound = bind_claim_to_pages(sent, pages)
            quote = str(bound.get("quote") or "")
            loc = str(bound.get("loc") or "")
            page_text = ""
            for n, text in pages:
                if loc == f"p. {n}":
                    page_text = text
                    break
            if (
                str(bound.get("status") or "") == "supported"
                and quote
                and quote_in_text(quote, page_text or " ".join(t for _, t in pages))
            ):
                kept.append(sent.strip())
                receipts.append((loc, quote))
        if not kept:
            return ""
        return f"{match.group(1)}{html_lib.escape(' '.join(kept))}{match.group(4)}"

    body = html_body or ""
    if not _RECEIPT_BLOCK.search(body):
        body = f"<p>{html_lib.escape(html_lib.unescape(re.sub(r'<[^>]+>', ' ', body)))}</p>"
    new_body = _RECEIPT_BLOCK.sub(_rewrite, body)
    if not receipts:
        raise ReceiptsEmpty()
    items = "\n".join(
        f"<li>{html_lib.escape(loc)}: “{html_lib.escape(quote)}”</li>"
        for loc, quote in receipts
    )
    return f"{new_body.strip()}\n<h2>Receipts</h2>\n<ul>\n{items}\n</ul>"


def render_summary(
    cfg: Config,
    item: Item,
    manifest: Manifest | None,
    backend: LibraryBackend | None,
    *,
    force: bool = False,
) -> str:
    """Grounded summary HTML, including the provenance footer. No disk or Zotero write."""
    if not item.has_pdf:
        raise ValueError("item has no PDF attachment")
    if cfg.lint_llm_pdf_match and not force:
        from .llm_pdf_match import pdf_identity_finding

        finding = pdf_identity_finding(cfg, item, manifest, backend)
        if finding is not None:
            raise IdentityMismatch(
                f"pdf_identity_mismatch: {finding.detail} (use --force to override)"
            )
    raw = pdf_text_for(cfg, item, manifest, backend, max_pages=None)
    if not raw.strip():
        raise ValueError("could not extract PDF text")
    text = budget_slice(raw, cfg.summarize_max_context_chars)
    meta = metadata_block(item)
    template, _template_id = load_prompt_template(cfg)
    client = get_client(cfg)
    prompt = f"{template}\n\n---\n{meta}\n\n---\nDocument text:\n{text}"
    html_body = to_note_html(
        client.complete(
            CompletionRequest(
                model=cfg.llm_model,
                prompt=prompt,
                timeout_seconds=cfg.llm_timeout_s,
                num_ctx=ctx_tokens_for(prompt, max_num_ctx=cfg.llm_max_num_ctx),
            )
        )
    )
    _enforce_ste(cfg, html_body, item_key=item.key, metadata=meta, text=text)
    if cfg.summarize_receipts:
        pages = _page_pairs(cfg, item, manifest, backend, fallback=raw)
        html_body = apply_receipts_html(html_body, pages, cfg=cfg)
    sha = current_prompt_sha(cfg)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    footer = f"<p><em>paperful · {cfg.llm_model} · {stamp} · prompt {sha}</em></p>"
    if llm_egress_is_remote(cfg):
        footer = f"<p><em>paperful · remote LLM · {cfg.llm_model} · {stamp}</em></p>"
    from .notehtml import wrap

    return wrap(
        f"{html_body}\n{footer}",
        note_type="summary",
        verb="summarize",
        model=cfg.llm_model,
        prompt_sha=sha,
    )


def write_summary_disk(cfg: Config, item: Item, html: str) -> Path:
    out = cfg.summaries_dir / f"{item.key}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    coll = ""
    if item.collection_paths:
        coll = str(item.collection_paths[0])
    if coll:
        from .wiki.auto import maybe_file

        maybe_file(cfg, lane="summarize", collection=coll, payload={"key": item.key})
    return out


def summarize_item(
    cfg: Config,
    item: Item,
    manifest: Manifest | None,
    backend: LibraryBackend | None,
    *,
    force: bool = False,
) -> Path:
    """Render a summary and write ``state/summaries/<key>.html``."""
    html = render_summary(cfg, item, manifest, backend, force=force)
    return write_summary_disk(cfg, item, html)


@dataclass
class SummaryRow:
    key: str
    title: str
    status: str
    reason: str = ""
    disk_path: str = ""
    note_key: str = ""
    fatal: bool = False
    label: str = ""


@dataclass
class SummaryBatch:
    rows: list[SummaryRow]
    summarized: int
    failed: int
    skipped: int = 0
    skipped_no_text: int = 0
    not_reached: int = 0

    @property
    def fatal(self) -> str | None:
        for row in self.rows:
            if row.fatal:
                return row.reason
        return None


def write_summarize_miss_digest(cfg: Config, rows: list[SummaryRow]) -> Path | None:
    """Write ``state/summarize-miss.md`` for no-text / skip-list rows (morning triage)."""
    miss = [
        row
        for row in rows
        if row.status == "skipped"
        and (
            NO_TEXT_SKIP_REASON in (row.reason or "")
            or "summarize skip list" in (row.reason or "")
            or (row.reason or "").startswith("no PDF text")
        )
    ]
    path = cfg.summarize_miss_path
    if not miss:
        if path.is_file():
            path.unlink()
        return None
    lines = [
        "# Summarize miss list",
        "",
        f"Generated by `paperful summarize` · {len(miss)} item(s) need OCR or a text PDF.",
        "",
        "| Key | Title | Reason |",
        "| --- | --- | --- |",
    ]
    for row in miss:
        title = (row.title or "").replace("|", "/")
        if len(title) > 80:
            title = title[:77] + "…"
        lines.append(f"| `{row.key}` | {title} | {row.reason} |")
    lines.append("")
    lines.append(
        "Next: `paperful ocr --item KEY --apply` (or `--library`), then re-run summarize. "
        f"Skip ledger: `{cfg.summarize_skip_path}`."
    )
    lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _validate_ste(
    cfg: Config,
    html: str,
    domain_words: set[str] | None = None,
) -> list[str]:
    """Validate STE compliance. Returns list of violation messages."""
    if cfg.summarize_style != "ste":
        return []

    validator = STEValidator(cfg.ste_word_list_path)
    violations = validator.check_summary(html, domain_words or set())

    return [f"{v.rule}: {v.message}" for v in violations]


def _enforce_ste(
    cfg: Config,
    html: str,
    *,
    item_key: str,
    metadata: str | None = None,
    text: str | None = None,
) -> None:
    """Apply STE checks per ``ste_violation_policy`` (warn or fail)."""
    if cfg.summarize_style != "ste":
        return
    domain_words = extract_domain_words(metadata, text)
    violations = _validate_ste(cfg, html, domain_words)
    if not violations:
        return
    detail = "; ".join(violations)
    policy = (cfg.ste_violation_policy or "warn").strip().lower()
    if policy == "fail":
        raise ValueError(f"STE violations ({item_key}): {detail}")
    warnings.warn(
        f"STE violations ({item_key}): {detail}",
        UserWarning,
        stacklevel=2,
    )


_FOOTER = re.compile(
    r"<p>\s*<em>\s*(?P<body>paperful\s*·.*?)\s*</em>\s*</p>\s*\Z",
    re.IGNORECASE | re.DOTALL,
)
# Local:  paperful · <model> · <stamp> · prompt <sha>
# Remote: paperful · remote LLM · <model> · <stamp>
_PROVENANCE = re.compile(
    r"^paperful\s*·\s*"
    r"(?:(?P<remote>remote\s+LLM)\s*·\s*)?"
    r"(?P<model>.+?)\s*·\s*"
    r"(?P<stamp>\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}\s+UTC)"
    r"(?:\s*·\s*prompt\s+(?P<prompt_sha>[0-9a-f]{8}))?"
    r"\s*$",
    re.IGNORECASE,
)


def parse_summary_provenance(html: str) -> dict[str, str] | None:
    """Pull model / prompt sha from the paperful footer, if present."""
    match = _FOOTER.search((html or "").strip())
    if not match:
        return None
    body = re.sub(r"\s+", " ", match.group("body")).strip()
    parsed = _PROVENANCE.match(body)
    if not parsed:
        return None
    out: dict[str, str] = {"model": parsed.group("model").strip()}
    if parsed.group("remote"):
        out["remote"] = "1"
    if parsed.group("prompt_sha"):
        out["prompt_sha"] = parsed.group("prompt_sha").lower()
    return out


def current_prompt_sha(cfg: Config) -> str:
    template, _ = load_prompt_template(cfg)
    blob = template + ("\nreceipts:1" if cfg.summarize_receipts else "")
    return hashlib.sha256(blob.encode()).hexdigest()[:8]


def summary_matches_config(cfg: Config, html: str) -> bool:
    """True when the footer's model (and prompt sha, when local) match this run."""
    prov = parse_summary_provenance(html)
    if not prov:
        return False
    if prov["model"] != cfg.llm_model.strip():
        return False
    if llm_egress_is_remote(cfg):
        return True
    # Local runs stamp a prompt sha; require it so a prompt change is a new audit trail.
    return prov.get("prompt_sha") == current_prompt_sha(cfg)


def summary_disk_path(cfg: Config, item: Item) -> Path:
    return cfg.summaries_dir / f"{item.key}.html"


def _existing_note_key(
    backend: LibraryBackend | None, cfg: Config, item: Item
) -> str | None:
    if backend is None:
        return None
    keys = backend.find_child_note_keys(item.key, cfg.summarize_tag)
    return keys[0] if keys else None


def _reuse_existing_summary(
    cfg: Config,
    item: Item,
    backend: LibraryBackend | None,
    *,
    dest: str,
) -> SummaryRow | None:
    """Return a row when dest outputs already match this run, or finish a partial.

    Without ``--force``, skip the model when every requested destination is
    already filled with a summary for the current model (and prompt, when
    local). A different model is a different audit output — regenerate.
    If only one side is missing, copy from a matching other side without
    calling the LLM.
    """
    need_disk = wants_disk(dest)
    need_zotero = wants_zotero(dest)
    path = summary_disk_path(cfg, item)
    has_disk = path.is_file()
    note_key = _existing_note_key(backend, cfg, item) if need_zotero else None
    has_note = bool(note_key)

    html_disk = path.read_text(encoding="utf-8") if has_disk else None
    html_note = None
    if has_note:
        if backend is None:
            raise LibraryError("No library backend to read the existing note.")
        html_note = backend.read_child_note(item.key, cfg.summarize_tag)

    disk_ok = html_disk is not None and summary_matches_config(cfg, html_disk)
    note_ok = html_note is not None and summary_matches_config(cfg, html_note)
    reusable = html_disk if disk_ok else (html_note if note_ok else None)
    if reusable is None:
        return None

    if need_disk and need_zotero and disk_ok and note_ok:
        return SummaryRow(
            key=item.key,
            title=item.title,
            label=item.label,
            status="skipped",
            reason="summary already exists for this model",
            disk_path=str(path),
            note_key=note_key or "",
        )
    if need_disk and not need_zotero and disk_ok:
        return SummaryRow(
            key=item.key,
            title=item.title,
            label=item.label,
            status="skipped",
            reason="summary already exists for this model",
            disk_path=str(path),
        )
    if need_zotero and not need_disk and note_ok:
        return SummaryRow(
            key=item.key,
            title=item.title,
            label=item.label,
            status="skipped",
            reason="summary already exists for this model",
            note_key=note_key or "",
        )

    disk_path = str(path) if has_disk else ""
    if need_disk and not disk_ok:
        disk_path = str(write_summary_disk(cfg, item, reusable))
    if need_zotero and not note_ok:
        if backend is None:
            raise LibraryError("No library backend for a Zotero note.")
        note_key = apply_summary_note(cfg, backend, item, reusable)
        return SummaryRow(
            key=item.key,
            title=item.title,
            label=item.label,
            status="summarized",
            reason=(
                "synced note from matching summary"
                if has_note
                else "attached existing disk summary"
            ),
            disk_path=disk_path,
            note_key=note_key,
        )
    if need_disk and not has_disk:
        return SummaryRow(
            key=item.key,
            title=item.title,
            label=item.label,
            status="summarized",
            reason="wrote existing note to disk",
            disk_path=disk_path,
            note_key=note_key or "",
        )
    # Disk rewritten from matching note while note already ok.
    return SummaryRow(
        key=item.key,
        title=item.title,
        label=item.label,
        status="summarized",
        reason="synced disk from matching note",
        disk_path=disk_path,
        note_key=note_key or "",
    )


def summarize_items(
    cfg: Config,
    items: list[Item],
    manifest: Manifest | None,
    backend: LibraryBackend | None,
    *,
    dest: str,
    force: bool = False,
    on_row: Callable[[SummaryRow], None] | None = None,
    track: Track | None = None,
    max_new: int | None = None,
    deadline: float | None = None,
) -> SummaryBatch:
    """Summarize each item.

    Without ``force``, items that already have the requested outputs for the
    current model (and prompt, when local) are skipped (resume-safe). Items
    with no extractable PDF text are skipped (not failed), recorded on the
    summarize skip ledger, and listed in ``state/summarize-miss.md``. A model
    timeout or other item error fails that row and the batch continues. A
    library write error stops the batch after that row.
    """
    rows: list[SummaryRow] = []
    ok = 0
    failed = 0
    skipped = 0
    skipped_no_text = 0
    fresh = 0
    not_reached = 0
    skip_ledger = OcrIgnoreList(cfg.summarize_skip_path)
    queue = track(items) if track else items
    for idx, it in enumerate(queue):
        if deadline is not None and time.time() >= deadline:
            not_reached = len(items) - idx
            break
        try:
            if not force:
                if skip_ledger.is_ignored(it.key):
                    entry = skip_ledger.get(it.key)
                    why = (entry.reason if entry else "") or "on summarize skip list"
                    skipped += 1
                    if NO_TEXT_SKIP_REASON in why or why.startswith("no PDF text"):
                        skipped_no_text += 1
                    row = SummaryRow(
                        key=it.key,
                        title=it.title,
                        label=it.label,
                        status="skipped",
                        reason=why,
                    )
                    rows.append(row)
                    if on_row is not None:
                        on_row(row)
                    continue
                reused = _reuse_existing_summary(cfg, it, backend, dest=dest)
                if reused is not None:
                    if reused.status == "skipped":
                        skipped += 1
                    else:
                        ok += 1
                    rows.append(reused)
                    if on_row is not None:
                        on_row(reused)
                    continue
                raw = pdf_text_for(cfg, it, manifest, backend, max_pages=None)
                if not raw.strip():
                    skip_ledger.add(it.key, NO_TEXT_SKIP_REASON, source="auto")
                    skipped += 1
                    skipped_no_text += 1
                    row = SummaryRow(
                        key=it.key,
                        title=it.title,
                        label=it.label,
                        status="skipped",
                        reason=NO_TEXT_SKIP_REASON,
                    )
                    rows.append(row)
                    if on_row is not None:
                        on_row(row)
                    continue
            try:
                html = render_summary(cfg, it, manifest, backend, force=force)
            except ReceiptsEmpty as exc:
                skipped += 1
                row = SummaryRow(
                    key=it.key,
                    title=it.title,
                    label=it.label,
                    status="skipped",
                    reason=str(exc) or NO_QUOTE_SKIP_REASON,
                )
                rows.append(row)
                if on_row is not None:
                    on_row(row)
                continue
            fresh += 1
            disk_path = ""
            note_key = ""
            if wants_disk(dest):
                disk_path = str(write_summary_disk(cfg, it, html))
            if wants_zotero(dest):
                if backend is None:
                    raise LibraryError("No library backend for a Zotero note.")
                note_key = apply_summary_note(cfg, backend, it, html)
            ok += 1
            row = SummaryRow(
                key=it.key,
                title=it.title,
                label=it.label,
                status="summarized",
                disk_path=disk_path,
                note_key=note_key,
            )
        except (ValueError, OSError, LLMClientError) as exc:
            msg = str(exc)
            # Defence in depth if render_summary raises before the pre-check.
            if msg == "could not extract PDF text" and not force:
                skip_ledger.add(it.key, NO_TEXT_SKIP_REASON, source="auto")
                skipped += 1
                skipped_no_text += 1
                row = SummaryRow(
                    key=it.key,
                    title=it.title,
                    label=it.label,
                    status="skipped",
                    reason=NO_TEXT_SKIP_REASON,
                )
            else:
                failed += 1
                row = SummaryRow(
                    key=it.key,
                    title=it.title,
                    label=it.label,
                    status="failed",
                    reason=msg,
                )
        except LibraryError as exc:
            failed += 1
            row = SummaryRow(
                key=it.key,
                title=it.title,
                label=it.label,
                status="failed",
                reason=str(exc),
                fatal=True,
            )
            rows.append(row)
            if on_row is not None:
                on_row(row)
            return SummaryBatch(
                rows=rows,
                summarized=ok,
                failed=failed,
                skipped=skipped,
                skipped_no_text=skipped_no_text,
                not_reached=not_reached,
            )
        rows.append(row)
        if on_row is not None:
            on_row(row)
        if max_new is not None and fresh >= max_new:
            not_reached = len(items) - idx - 1
            break
    return SummaryBatch(
        rows=rows,
        summarized=ok,
        failed=failed,
        skipped=skipped,
        skipped_no_text=skipped_no_text,
        not_reached=not_reached,
    )


def apply_summary_note(
    cfg: Config,
    backend: LibraryBackend,
    item: Item,
    html: str | None = None,
) -> str:
    if html is None:
        path = cfg.summaries_dir / f"{item.key}.html"
        if not path.is_file():
            raise FileNotFoundError(path)
        html = path.read_text(encoding="utf-8")
    from .notehtml import wrap

    prov = parse_summary_provenance(html) or {}
    html = wrap(
        html,
        note_type="summary",
        verb="summarize",
        model=str(prov.get("model") or cfg.llm_model),
        prompt_sha=str(prov.get("prompt_sha") or ""),
    )
    return backend.create_or_update_note(item.key, html, cfg.summarize_tag)
