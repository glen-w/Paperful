"""Drop-folder watch: attach PDFs and triage bibliography files into collections.

Distinct from snowball's ``state/snowball/watches/*/inbox.jsonl`` proposal queue.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .config import Config
from .handoff import MissingPdf, attach_pdf_file, openable_rows
from .collections_add import apply_adds, classify_rows
from .identity import LibraryFingerprint, inbox_dir_tag, merge_tags, publication_year
from .inbox_match import (
    HoldLedger,
    MatchResult,
    TAG_CREATED,
    build_doi_index,
    build_title_year_index,
    load_proposal,
    match_pdf,
    save_proposal,
    write_proposal,
)
from .inbox_route import (
    RouteResult,
    _existing_collections,
    _resolve_existing,
    route_collection,
    route_proposal_fields,
)
from .interop.load import load_records, parent_payload
from .library import LibraryBackend, LibraryError
from .resolve import WorkMeta, normalize_doi, work_by_doi
from .store import Manifest
from .zot import Item

PARTIAL_SUFFIXES = (".crdownload", ".tmp", ".part", ".download")
BIBLIO_SUFFIXES = frozenset(
    {".bib", ".bibtex", ".ris", ".enw", ".nbib", ".csv", ".tsv", ".xml"}
)
UNMATCHED_DIRNAME = "unmatched"
REVIEW_DIRNAME = "review"
SOURCE = "inbox"


@dataclass
class IngestEvent:
    path: str
    status: str  # attached | unmatched | error | skipped | held | proposed | created_gated | created_auto | added | already_in
    item_key: str = ""
    how: str = ""
    doi: str = ""
    detail: str = ""


@dataclass
class WatchStats:
    attached: int = 0
    unmatched: int = 0
    errors: int = 0
    skipped: int = 0
    held: int = 0
    proposed: int = 0
    created_gated: int = 0
    created_auto: int = 0
    added: int = 0
    already_in: int = 0
    events: list[IngestEvent] = field(default_factory=list)
    quit_reason: str = ""


def inbox_dir(cfg: Config) -> Path | None:
    return cfg.inbox_path


def ensure_inbox_dirs(cfg: Config) -> Path:
    """Create the drop folder and ``unmatched/``. Raises if ``[inbox].dir`` is empty."""
    root = cfg.inbox_path
    if root is None:
        raise ValueError(
            "[inbox].dir is empty. Set it in config.toml (e.g. ~/Documents/paperful_inbox)."
        )
    root.mkdir(parents=True, exist_ok=True)
    (root / UNMATCHED_DIRNAME).mkdir(parents=True, exist_ok=True)
    (root / REVIEW_DIRNAME).mkdir(parents=True, exist_ok=True)
    return root


def wait_stable(
    path: Path,
    settle_seconds: float,
    *,
    poll: float = 0.25,
    timeout: float = 120.0,
) -> bool:
    """True when size stays unchanged for ``settle_seconds`` (or settle is 0)."""
    if settle_seconds <= 0:
        return path.is_file()
    deadline = time.monotonic() + timeout
    last_size = -1
    stable_since: float | None = None
    while time.monotonic() < deadline:
        if not path.is_file():
            return False
        try:
            size = path.stat().st_size
        except OSError:
            return False
        now = time.monotonic()
        if size == last_size and size > 0:
            if stable_since is None:
                stable_since = now
            elif now - stable_since >= settle_seconds:
                return True
        else:
            last_size = size
            stable_since = None
        time.sleep(poll)
    return False


def _is_partial_name(name: str) -> bool:
    lower = name.lower()
    return any(lower.endswith(suf) for suf in PARTIAL_SUFFIXES)


def list_candidate_pdfs(root: Path) -> list[Path]:
    """Non-recursive ``*.pdf`` in the inbox root (not under ``unmatched/``)."""
    return _list_candidates(root, {".pdf"})


def list_candidate_drops(root: Path) -> list[Path]:
    """PDFs plus bibliography files (``.bib`` / ``.ris`` / ``.csv`` / …)."""
    return _list_candidates(root, {".pdf"} | BIBLIO_SUFFIXES)


def _list_candidates(root: Path, suffixes: set[str]) -> list[Path]:
    if not root.is_dir():
        return []
    out: list[Path] = []
    for path in sorted(root.iterdir()):
        if not path.is_file():
            continue
        if _is_partial_name(path.name):
            continue
        if path.suffix.lower() in suffixes:
            out.append(path)
    return out


def is_biblio_drop(path: Path) -> bool:
    return path.suffix.lower() in BIBLIO_SUFFIXES


def is_pdf_drop(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() == ".pdf"


def _fingerprint(path: Path) -> str:
    try:
        st = path.stat()
        size = st.st_size
        mtime = int(st.st_mtime)
    except OSError:
        return f"{path.resolve()}|missing"
    digest = ""
    try:
        h = hashlib.md5(usedforsecurity=False)
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                h.update(chunk)
        digest = h.hexdigest()
    except OSError:
        digest = "unreadable"
    return f"{path.resolve()}|{size}|{mtime}|{digest}"


class SeenLedger:
    """Append-only skip list so the same file is not ingested twice."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._seen: set[str] = set()
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    self._seen.add(line)
                    continue
                fp = row.get("fingerprint") or row.get("fp")
                if isinstance(fp, str) and fp:
                    self._seen.add(fp)

    def has(self, fingerprint: str) -> bool:
        return fingerprint in self._seen

    def add(self, fingerprint: str, *, path: str, status: str) -> None:
        if fingerprint in self._seen:
            return
        self._seen.add(fingerprint)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        row = {
            "fingerprint": fingerprint,
            "path": path,
            "status": status,
            "at": datetime.now(tz=timezone.utc).isoformat(),
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def move_unmatched(root: Path, pdf: Path, dest_name: str = UNMATCHED_DIRNAME) -> Path:
    dest_dir = root / dest_name
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / pdf.name
    if dest.exists():
        stem, suf = pdf.stem, pdf.suffix
        n = 1
        while True:
            candidate = dest_dir / f"{stem}-{n}{suf}"
            if not candidate.exists():
                dest = candidate
                break
            n += 1
    pdf.replace(dest)
    return dest


def ingest_one(
    cfg: Config,
    backend: LibraryBackend,
    manifest: Manifest,
    pdf: Path,
    *,
    doi_index: dict[str, Item],
    fifo_queue: deque[MissingPdf] | None = None,
    items_by_key: dict[str, Item] | None = None,
    title_index: dict[tuple[str, int], Item | None] | None = None,
    missing_items: list[Item] | None = None,
    holds: HoldLedger | None = None,
    collection: str = "",
    resolve_work: Callable[[str], WorkMeta | None] | None = None,
    extra_tags: list[str] | None = None,
    on_status: Callable[[str], None] | None = None,
    items: list[Item] | None = None,
    session: str = "drop",
) -> IngestEvent:
    """Match one stable PDF, attach, propose, create, hold, or quarantine."""
    say = on_status or (lambda _msg: None)
    root = ensure_inbox_dirs(cfg)
    matched = match_pdf(
        pdf,
        cfg=cfg,
        doi_index=doi_index,
        fifo_queue=fifo_queue,
        items_by_key=items_by_key,
        title_index=title_index,
        missing_items=missing_items,
        llm_match=lambda path, text, cands: _llm_match(cfg, path, text, cands),
        ocr_text=lambda path: _ocr_text(cfg, path),
    )
    if matched.item is not None:
        if matched.how == "llm" and matched.confidence is not None:
            if matched.confidence < cfg.inbox_llm_auto_attach_min:
                return _propose_attach(cfg, pdf, matched, collection, say, gated=True)
        attached = _attach_matched(
            cfg, backend, manifest, pdf, matched, doi_index, title_index, say
        )
        if attached.status == "attached" and matched.item is not None:
            extra = _maybe_file_after_attach(
                cfg,
                backend,
                matched.item,
                matched,
                collection=collection,
                items=items,
                say=say,
                session=session,
            )
            if extra:
                attached.detail = f"{attached.detail}; {extra}".strip("; ")
        return attached
    return _unmatched_path(
        cfg,
        backend,
        manifest,
        pdf,
        matched,
        holds=holds,
        collection=collection,
        resolve_work=resolve_work,
        doi_index=doi_index,
        title_index=title_index,
        say=say,
        root=root,
        extra_tags=extra_tags,
        items=items,
        session=session,
    )


def ingest_biblio_file(
    cfg: Config,
    backend: LibraryBackend,
    manifest: Manifest,
    path: Path,
    *,
    collection: str = "",
    resolve_work: Callable[[str], WorkMeta | None] | None = None,
    extra_tags: list[str] | None = None,
    on_status: Callable[[str], None] | None = None,
    items: list[Item] | None = None,
    session: str = "drop",
) -> list[IngestEvent]:
    """Parse one bibliography drop and triage each record into collections."""
    say = on_status or (lambda _msg: None)
    root = ensure_inbox_dirs(cfg)
    try:
        records = load_records(path)
    except Exception as exc:
        dest = move_unmatched(root, path)
        say(f"unmatched {path.name} → {dest} ({exc})")
        return [
            IngestEvent(
                path=str(path), status="unmatched", how="biblio", detail=str(exc)
            )
        ]
    if not records:
        dest = move_unmatched(root, path)
        say(f"unmatched {path.name} → {dest} (no bibliographic rows)")
        return [
            IngestEvent(
                path=str(path),
                status="unmatched",
                how="biblio",
                detail="no bibliographic rows",
            )
        ]
    events: list[IngestEvent] = []
    for index, record in enumerate(records, start=1):
        events.append(
            ingest_biblio_record(
                cfg,
                backend,
                manifest,
                path,
                record,
                index=index,
                collection=collection,
                resolve_work=resolve_work,
                extra_tags=extra_tags,
                on_status=say,
                items=items,
                session=session,
            )
        )
    _finish_biblio_drop(root, path, events, say)
    return events


def ingest_biblio_record(
    cfg: Config,
    backend: LibraryBackend,
    manifest: Manifest,
    path: Path,
    record: dict,
    *,
    index: int,
    collection: str = "",
    resolve_work: Callable[[str], WorkMeta | None] | None = None,
    extra_tags: list[str] | None = None,
    on_status: Callable[[str], None] | None = None,
    items: list[Item] | None = None,
    session: str = "drop",
) -> IngestEvent:
    """File or create one bibliography row using the PDF unmatched triage lanes."""
    say = on_status or (lambda _msg: None)
    matched = _matched_from_record(record)
    label = f"{path.name}#{index}"
    event = _unmatched_path(
        cfg,
        backend,
        manifest,
        path,
        matched,
        holds=None,
        collection=collection,
        resolve_work=resolve_work,
        doi_index={},
        title_index=None,
        say=say,
        root=ensure_inbox_dirs(cfg),
        extra_tags=extra_tags,
        items=items,
        session=session,
        consume=False,
        create=_biblio_create(cfg),
        file_existing=_biblio_file_existing(cfg),
        biblio=record,
        event_path=label,
    )
    if event.item_key:
        item = _item_from_key(backend, event.item_key)
        if item is None:
            item = Item(
                key=event.item_key,
                item_type=str(record.get("item_type") or "journalArticle"),
                title=matched.title,
                doi=matched.doi,
                arxiv_id=None,
                url=record.get("url"),
                year=matched.year,
                first_author=None,
                collection_paths=[],
                doi_source="none",
                has_pdf=False,
            )
        if items is not None and all(row.key != item.key for row in items):
            items.append(item)
        if event.status in {"created_auto", "added", "already_in"}:
            extra = _attach_record_pdfs(cfg, backend, manifest, item, record, say)
            if extra:
                event.detail = f"{event.detail}; {extra}".strip("; ")
    return event


def process_candidates(
    cfg: Config,
    backend: LibraryBackend,
    manifest: Manifest,
    items: list[Item],
    *,
    fifo_queue: deque[MissingPdf] | None = None,
    once: bool = False,
    idle_seconds: float | None = None,
    poll_seconds: float | None = None,
    settle_seconds: float | None = None,
    on_status: Callable[[str], None] | None = None,
    sleep_fn: Callable[[float], None] | None = None,
    collection: str = "",
    resolve_work: Callable[[str], WorkMeta | None] | None = None,
    now_fn: Callable[[], float] | None = None,
    extra_tags: list[str] | None = None,
    session: str = "drop",
) -> WatchStats:
    """Drain current PDFs and bibliography files (``once``) or poll until idle."""
    say = on_status or (lambda _msg: None)
    sleeper = sleep_fn or time.sleep
    clock = now_fn or time.monotonic
    root = ensure_inbox_dirs(cfg)
    poll = cfg.inbox_poll_seconds if poll_seconds is None else poll_seconds
    settle = cfg.inbox_settle_seconds if settle_seconds is None else settle_seconds
    idle = cfg.inbox_idle_seconds if idle_seconds is None else idle_seconds
    doi_index = build_doi_index(items)
    title_index = build_title_year_index(items)
    items_by_key = {it.key: it for it in items}
    missing = [it for it in items if not it.has_pdf]
    ledger = SeenLedger(cfg.inbox_seen_path)
    holds = HoldLedger(cfg.inbox_holds_path)
    stats = WatchStats()
    last_activity = clock()

    def _account(event: IngestEvent, *, fp: str, path: Path, ledger_file: bool) -> None:
        nonlocal last_activity
        stats.events.append(event)
        if event.status == "attached":
            stats.attached += 1
        elif event.status == "unmatched":
            stats.unmatched += 1
        elif event.status == "error":
            stats.errors += 1
        elif event.status == "held":
            stats.held += 1
            return
        elif event.status in {"proposed", "created_gated"}:
            stats.proposed += 1
            if event.status == "created_gated":
                stats.created_gated += 1
        elif event.status == "created_auto":
            stats.created_auto += 1
            if Path(event.path).suffix.lower() == ".pdf":
                stats.attached += 1
        elif event.status == "added":
            stats.added += 1
        elif event.status == "already_in":
            stats.already_in += 1
        else:
            return
        last_activity = clock()
        if ledger_file:
            ledger.add(fp, path=str(path), status=event.status)
            holds.drop(fp)

    def _handle(path: Path) -> None:
        fp = _fingerprint(path)
        if ledger.has(fp):
            stats.skipped += 1
            stats.events.append(
                IngestEvent(path=str(path), status="skipped", detail="seen")
            )
            return
        if not wait_stable(path, settle):
            say(f"skip unstable {path.name}")
            stats.skipped += 1
            stats.events.append(
                IngestEvent(path=str(path), status="skipped", detail="unstable")
            )
            return
        fp = _fingerprint(path)
        if ledger.has(fp):
            stats.skipped += 1
            return
        if is_biblio_drop(path):
            events = ingest_biblio_file(
                cfg,
                backend,
                manifest,
                path,
                collection=collection,
                resolve_work=resolve_work,
                extra_tags=extra_tags,
                on_status=say,
                items=items,
                session=session,
            )
            for event in events:
                _account(event, fp=fp, path=path, ledger_file=False)
            ledger.add(
                fp, path=str(path), status=events[-1].status if events else "empty"
            )
            holds.drop(fp)
            return
        event = ingest_one(
            cfg,
            backend,
            manifest,
            path,
            doi_index=doi_index,
            fifo_queue=fifo_queue,
            items_by_key=items_by_key,
            title_index=title_index,
            missing_items=missing,
            holds=holds,
            collection=collection,
            resolve_work=resolve_work,
            extra_tags=extra_tags,
            on_status=say,
            items=items,
            session=session,
        )
        _account(event, fp=fp, path=path, ledger_file=True)

    try:
        while True:
            candidates = list_candidate_drops(root)
            for path in candidates:
                _handle(path)
            if once:
                stats.quit_reason = "drain"
                break
            if idle > 0 and (clock() - last_activity) >= idle:
                stats.quit_reason = "idle"
                say(f"idle for {idle:g}s — stopping")
                break
            sleeper(poll)
    except KeyboardInterrupt:
        stats.quit_reason = "interrupt"
        say("interrupted")
    return stats


def fifo_from_missing(rows: list[MissingPdf]) -> deque[MissingPdf]:
    return deque(openable_rows(rows))


def events_as_report_items(events: list[IngestEvent]) -> list[dict]:
    return [
        {
            "path": e.path,
            "status": e.status,
            "itemKey": e.item_key,
            "how": e.how,
            "doi": e.doi,
            "detail": e.detail,
        }
        for e in events
    ]


def summary_from_stats(stats: WatchStats) -> dict:
    return {
        "attached": stats.attached,
        "unmatched": stats.unmatched,
        "errors": stats.errors,
        "skipped": stats.skipped,
        "held": stats.held,
        "proposed": stats.proposed,
        "created_gated": stats.created_gated,
        "created_auto": stats.created_auto,
        "added": stats.added,
        "already_in": stats.already_in,
        "quit_reason": stats.quit_reason,
    }


def apply_proposal(
    cfg: Config,
    backend: LibraryBackend,
    manifest: Manifest,
    proposal_id: str,
    *,
    resolve_work: Callable[[str], WorkMeta | None] | None = None,
    extra_tags: list[str] | None = None,
) -> dict:
    data = load_proposal(cfg, proposal_id)
    if data.get("status") != "pending":
        raise ValueError(f"proposal {proposal_id} is {data.get('status')}")
    action = data.get("action")
    pdf = Path(str(data.get("pdf") or ""))
    if action == "attach":
        key = str(data.get("item_key") or "")
        item = _item_from_key(backend, key)
        if item is None:
            raise ValueError(f"item {key} not found")
        _maybe_attach_drop(cfg, backend, manifest, item, pdf)
        data["status"] = "applied"
        save_proposal(data)
        return data
    if action == "create_parent":
        item = _create_inbox_parent(
            cfg,
            backend,
            data,
            resolve_work=resolve_work,
            extra_tags=merge_tags(data.get("extra_tags"), extra_tags),
        )
        extras = _proposal_paths(data)
        added: list[str] = []
        for path in extras[1:]:
            status = _add_membership(backend, item, path)
            if status == "added":
                added.append(path)
            if status.startswith("error:"):
                raise LibraryError(status.split(":", 1)[1] or "add_collection failed")
        if added:
            data["extra_collections"] = added
        _maybe_attach_drop(cfg, backend, manifest, item, pdf)
        data["status"] = "applied"
        data["item_key"] = item.key
        save_proposal(data)
        return data
    if action == "add_collection":
        key = str(data.get("item_key") or "")
        extras = _proposal_paths(data)
        item = _item_from_key(backend, key)
        if not key or item is None or not extras:
            raise ValueError("add_collection needs item_key and an existing collection")
        statuses: list[str] = []
        added: list[str] = []
        last_ok = ""
        for path in extras:
            status = _add_membership(backend, item, path)
            if status == "missing":
                continue
            if status.startswith("error:"):
                raise LibraryError(status.split(":", 1)[1] or "add_collection failed")
            statuses.append(status)
            last_ok = status
            if status == "added":
                added.append(path)
        if not statuses:
            raise ValueError("add_collection needs item_key and an existing collection")
        _maybe_attach_drop(cfg, backend, manifest, item, pdf)
        data["status"] = "applied"
        data["item_key"] = key
        data["add_status"] = last_ok
        if added:
            data["extra_collections"] = added
        save_proposal(data)
        return data
    raise ValueError(f"unknown proposal action {action!r}")


def reject_proposal(cfg: Config, proposal_id: str) -> dict:
    data = load_proposal(cfg, proposal_id)
    data["status"] = "rejected"
    save_proposal(data)
    return data


def _attach_matched(
    cfg: Config,
    backend: LibraryBackend,
    manifest: Manifest,
    pdf: Path,
    matched: MatchResult,
    doi_index: dict[str, Item],
    title_index: dict[tuple[str, int], Item | None] | None,
    say: Callable[[str], None],
) -> IngestEvent:
    item = matched.item
    assert item is not None
    if is_pdf_drop(pdf):
        try:
            attach_pdf_file(cfg, backend, manifest, item, pdf, source=SOURCE)
        except (OSError, ValueError, LibraryError) as exc:
            say(f"error {pdf.name}: {exc}")
            return IngestEvent(
                path=str(pdf),
                status="error",
                item_key=item.key,
                how=matched.how,
                doi=matched.doi or "",
                detail=str(exc),
            )
        if cfg.inbox_manager_metadata_s > 0:
            time.sleep(cfg.inbox_manager_metadata_s)
        try:
            pdf.unlink(missing_ok=True)
        except OSError as exc:
            say(f"attached {item.key} ← {pdf.name} (could not remove drop file: {exc})")
        else:
            say(f"attached {item.key} ← {pdf.name} ({matched.how})")
    else:
        say(f"filed {item.key} ← {pdf.name} ({matched.how})")
    doi = normalize_doi(item.doi)
    if doi and doi_index.get(doi) is item:
        del doi_index[doi]
    if title_index is not None:
        from .dedupe import normalize_dedupe_title

        tkey = (normalize_dedupe_title(item.title), item.year)
        if tkey in title_index:
            del title_index[tkey]
    if is_pdf_drop(pdf):
        item.has_pdf = True
    return IngestEvent(
        path=str(pdf),
        status="attached",
        item_key=item.key,
        how=matched.how,
        doi=matched.doi or "",
        detail=SOURCE,
    )


def _propose_attach(
    cfg: Config,
    pdf: Path,
    matched: MatchResult,
    collection: str,
    say: Callable[[str], None],
    *,
    gated: bool,
) -> IngestEvent:
    item = matched.item
    dest = write_proposal(
        cfg,
        {
            "action": "attach",
            "pdf": str(pdf),
            "item_key": item.key if item else "",
            "doi": matched.doi or "",
            "title": matched.title,
            "year": matched.year,
            "how": matched.how,
            "confidence": matched.confidence,
            "collection": collection,
        },
    )
    say(f"proposed attach {pdf.name} → {dest.name} ({matched.how})")
    return IngestEvent(
        path=str(pdf),
        status="proposed",
        item_key=item.key if item else "",
        how=matched.how,
        doi=matched.doi or "",
        detail=str(dest),
    )


def _unmatched_path(
    cfg: Config,
    backend: LibraryBackend,
    manifest: Manifest,
    pdf: Path,
    matched: MatchResult,
    *,
    holds: HoldLedger | None,
    collection: str,
    resolve_work: Callable[[str], WorkMeta | None] | None,
    doi_index: dict[str, Item],
    title_index: dict[tuple[str, int], Item | None] | None,
    say: Callable[[str], None],
    root: Path,
    extra_tags: list[str] | None = None,
    items: list[Item] | None = None,
    session: str = "drop",
    consume: bool = True,
    create: str | None = None,
    file_existing: str | None = None,
    biblio: dict | None = None,
    event_path: str = "",
) -> IngestEvent:
    create_mode = create if create is not None else cfg.inbox_create
    file_mode = file_existing if file_existing is not None else cfg.inbox_file_existing
    wait_s = cfg.inbox_quarantine_after_s
    if wait_s > 0 and holds is not None:
        fp = _fingerprint(pdf)
        first = holds.first_seen(fp, now=time.time())
        if (time.time() - first) < wait_s:
            say(f"held {pdf.name} (waiting {wait_s:g}s before unmatched)")
            return IngestEvent(
                path=str(pdf),
                status="held",
                how=matched.how,
                doi=matched.doi or "",
                detail="quarantine_after_s",
            )
    routed: RouteResult | None = None
    if file_mode != "off":
        existing = _existing_library_item(backend, items, matched)
        if existing is not None:
            if not collection.strip():
                routed = route_collection(
                    cfg,
                    backend,
                    matched,
                    text=matched.text,
                    filename=pdf.name,
                    items=items,
                    content_only=_content_only_route(cfg),
                    skip_collections=existing.collection_paths,
                    session=session,
                )
                if routed.collection:
                    collection = routed.collection
            event = _file_existing_item(
                cfg,
                backend,
                pdf,
                existing,
                matched,
                collection=collection,
                routed=routed,
                say=say,
                root=root,
                consume=consume,
                file_existing=file_mode,
                event_path=event_path,
            )
            if event is not None:
                return event
            if consume:
                dest = move_unmatched(root, pdf, REVIEW_DIRNAME)
                say(f"review {pdf.name} → {dest} (existing item, no collection)")
            return IngestEvent(
                path=event_path or str(pdf),
                status="unmatched",
                item_key=existing.key,
                how=matched.how,
                doi=matched.doi or "",
                detail="existing item, no collection",
            )
    if (
        not collection.strip()
        and create_mode != "attach_only"
        and (cfg.inbox_route != "off" or cfg.inbox_content_route != "off")
    ):
        routed = route_collection(
            cfg,
            backend,
            matched,
            text=matched.text,
            filename=pdf.name,
            items=items,
            content_only=_content_only_route(cfg),
            session=session,
        )
        if routed.collection:
            collection = routed.collection
    if (
        not collection.strip()
        and cfg.inbox_route == "auto"
        and create_mode != "attach_only"
        and session != "handoff"
    ):
        collection, routed = _fallback_uncategorised(cfg, routed)
    if create_mode == "create_gated" or _route_as_gated(
        cfg, collection, routed, create=create_mode
    ):
        return _propose_create(
            cfg,
            pdf,
            matched,
            collection,
            extra_tags,
            say,
            root,
            routed,
            consume=consume,
            biblio=biblio,
            event_path=event_path,
        )
    if not collection.strip():
        return _unmatched_drop(
            root, pdf, matched, consume, event_path, say, matched.reason or "unmatched"
        )
    if create_mode == "create_auto" and matched.doi:
        work = (resolve_work or _default_resolve(cfg))(matched.doi)
        if work is not None:
            fp = LibraryFingerprint.from_items(
                list(backend.items_in_scope(None))
                if hasattr(backend, "items_in_scope")
                else []
            )
            if fp.find(matched.doi, work.title, work.year) is None:
                data = {
                    "doi": matched.doi,
                    "title": work.title,
                    "year": work.year,
                    "collection": collection,
                }
                if biblio:
                    data["biblio"] = biblio
                item = _create_inbox_parent(
                    cfg, backend, data, work=work, extra_tags=extra_tags
                )
                _add_extra_memberships(cfg, backend, item, routed)
                attached = _attach_matched(
                    cfg,
                    backend,
                    manifest,
                    pdf,
                    MatchResult(item=item, how="doi", doi=matched.doi),
                    doi_index,
                    title_index,
                    say,
                )
                attached.status = "created_auto"
                attached.detail = _created_detail(routed)
                attached.path = event_path or attached.path
                say(f"created {item.key} ← {pdf.name}")
                return attached
        return _unmatched_drop(
            root,
            pdf,
            matched,
            consume,
            event_path,
            say,
            "create_auto fail-closed",
            dest_name=REVIEW_DIRNAME,
        )
    if create_mode == "create_auto" and _grey_create_key(matched):
        fp = LibraryFingerprint.from_items(
            list(backend.items_in_scope(None))
            if hasattr(backend, "items_in_scope")
            else []
        )
        if (
            fp.find(
                None,
                matched.title,
                matched.year,
                isbn=matched.isbn,
                report_number=matched.report_number,
                host=matched.host,
            )
            is None
        ):
            data = {
                "doi": "",
                "title": matched.title,
                "year": matched.year,
                "collection": collection,
            }
            if biblio:
                data["biblio"] = biblio
            item = _create_inbox_parent(cfg, backend, data, extra_tags=extra_tags)
            _add_extra_memberships(cfg, backend, item, routed)
            attached = _attach_matched(
                cfg,
                backend,
                manifest,
                pdf,
                MatchResult(
                    item=item,
                    how=matched.how or "grey_fingerprint",
                    title=matched.title,
                    year=matched.year,
                ),
                doi_index,
                title_index,
                say,
            )
            attached.status = "created_auto"
            attached.detail = _created_detail(routed)
            attached.path = event_path or attached.path
            say(f"created {item.key} ← {pdf.name}")
            return attached
        return _unmatched_drop(
            root,
            pdf,
            matched,
            consume,
            event_path,
            say,
            "create_auto fail-closed",
            dest_name=REVIEW_DIRNAME,
        )
    return _unmatched_drop(
        root, pdf, matched, consume, event_path, say, matched.reason or "unmatched"
    )


def _content_only_route(cfg: Config) -> bool:
    return cfg.inbox_route == "off"


def _uncategorised_path(cfg: Config) -> str:
    return (
        str(getattr(cfg, "inbox_uncategorised", "") or "").strip()
        or "paperful_uncategorised"
    )


def _fallback_uncategorised(
    cfg: Config, routed: RouteResult | None
) -> tuple[str, RouteResult]:
    path = _uncategorised_path(cfg)
    if routed is None:
        routed = RouteResult()
    routed.collection = path
    routed.collections = [path]
    routed.how = "uncategorised"
    routed.reason = routed.reason or "no topical winner"
    routed.confidence = routed.confidence or 1.0
    return path, routed


def _collection_key(backend: LibraryBackend, path: str) -> str:
    existing = _existing_collections(backend)
    resolved = _resolve_existing(path, existing)
    if not resolved:
        return ""
    return str(getattr(existing[resolved], "key", "") or "")


def _max_collection_slots(cfg: Config) -> int:
    return max(1, min(8, int(getattr(cfg, "inbox_max_collections", 1) or 1)))


def _already_collections(item: Item) -> list[str]:
    return [p for p in (item.collection_paths or []) if p and p != "_uncollected"]


def _routed_paths(routed: RouteResult | None, collection: str = "") -> list[str]:
    out: list[str] = []
    primary = collection.strip()
    if primary:
        out.append(primary)
    if routed is not None:
        extras = routed.collections or (
            [routed.collection] if routed.collection else []
        )
        for path in extras:
            p = str(path or "").strip()
            if p and p not in out:
                out.append(p)
    return out


def _proposal_paths(data: dict) -> list[str]:
    out: list[str] = []
    extras = data.get("route_collections") or data.get("collections") or []
    for path in [data.get("collection"), *extras]:
        p = str(path or "").strip()
        if p and p not in out:
            out.append(p)
    return out


def _new_memberships(
    cfg: Config,
    item: Item,
    routed: RouteResult | None,
    collection: str,
) -> list[str]:
    already = _already_collections(item)
    room = max(0, _max_collection_slots(cfg) - len(already))
    extra: list[str] = []
    for path in _routed_paths(routed, collection):
        if path in already or path in extra:
            continue
        extra.append(path)
        if len(extra) >= room:
            break
    return extra


def _add_membership(backend: LibraryBackend, item: Item, path: str) -> str:
    col_key = _collection_key(backend, path)
    if not col_key:
        return "missing"
    try:
        batch = classify_rows(
            [item.key], backend, collection_key=col_key, collection_path=path
        )
        apply_adds(backend, batch, col_key)
    except LibraryError as exc:
        return f"error:{exc}"
    row = batch.rows[0] if batch.rows else None
    if row is None:
        return "missing"
    if row.status == "error":
        return f"error:{row.detail}"
    if row.status in {"already-in", "already_in"}:
        return "already-in"
    paths = list(item.collection_paths or [])
    if path not in paths:
        paths.append(path)
        item.collection_paths = paths
    return "added"


def _add_extra_memberships(
    cfg: Config,
    backend: LibraryBackend,
    item: Item,
    routed: RouteResult | None,
) -> list[str]:
    added: list[str] = []
    for path in _new_memberships(cfg, item, routed, ""):
        if _add_membership(backend, item, path) == "added":
            added.append(path)
    return added


def _existing_library_item(
    backend: LibraryBackend,
    items: list[Item] | None,
    matched: MatchResult,
) -> Item | None:
    pool = list(items) if items is not None else []
    if not pool and hasattr(backend, "items_in_scope"):
        try:
            pool = list(backend.items_in_scope(None))
        except Exception:
            pool = []
    if not pool:
        return None
    hit = LibraryFingerprint.from_items(pool).find(
        matched.doi,
        matched.title,
        matched.year,
        isbn=matched.isbn,
        report_number=matched.report_number,
        host=matched.host,
    )
    if hit is None:
        return None
    for item in pool:
        if item.key == hit.item_key:
            return item
    return _item_from_key(backend, hit.item_key)


def _file_existing_gated(
    cfg: Config,
    routed: RouteResult | None,
    given: str,
    file_existing: str | None = None,
) -> bool:
    mode = file_existing if file_existing is not None else cfg.inbox_file_existing
    if mode == "gated":
        return True
    if mode != "auto":
        return True
    if given.strip():
        return False
    if routed is None:
        return True
    return routed.confidence < cfg.inbox_route_auto_min


def _file_existing_item(
    cfg: Config,
    backend: LibraryBackend,
    pdf: Path,
    item: Item,
    matched: MatchResult,
    *,
    collection: str,
    routed: RouteResult | None,
    say: Callable[[str], None],
    root: Path | None,
    consume: bool = True,
    file_existing: str | None = None,
    event_path: str = "",
) -> IngestEvent | None:
    extras = _new_memberships(cfg, item, routed, collection)
    how = routed.how if routed is not None else "given"
    if not extras:
        want = _routed_paths(routed, collection)
        already = _already_collections(item)
        if want and any(path in already for path in want):
            if consume and is_pdf_drop(pdf):
                try:
                    pdf.unlink(missing_ok=True)
                except OSError:
                    pass
            detail = ",".join(p for p in want if p in already) or want[0]
            say(f"already in {detail} ← {pdf.name}")
            return IngestEvent(
                path=event_path or str(pdf),
                status="already_in",
                item_key=item.key,
                how=how,
                doi=matched.doi or "",
                detail=detail,
            )
        return None
    if _file_existing_gated(cfg, routed, collection, file_existing=file_existing):
        return _propose_add_collection(
            cfg,
            pdf,
            item,
            matched,
            extras[0],
            say,
            routed,
            root=root,
            extras=extras,
            consume=consume,
            event_path=event_path,
        )
    added: list[str] = []
    already: list[str] = []
    for path in extras:
        status = _add_membership(backend, item, path)
        if status.startswith("error:"):
            say(f"error {pdf.name}: {status.split(':', 1)[1]}")
            return IngestEvent(
                path=str(pdf),
                status="error",
                item_key=item.key,
                how=matched.how,
                doi=matched.doi or "",
                detail=status.split(":", 1)[1],
            )
        if status == "already-in":
            already.append(path)
            continue
        if status == "added":
            added.append(path)
    if not added and not already:
        return None
    if consume and is_pdf_drop(pdf):
        try:
            pdf.unlink(missing_ok=True)
        except OSError:
            pass
    if added:
        detail = ",".join(added)
        say(f"added {item.key} → {detail} ← {pdf.name} ({how})")
        return IngestEvent(
            path=event_path or str(pdf),
            status="added",
            item_key=item.key,
            how=how,
            doi=matched.doi or "",
            detail=detail,
        )
    detail = ",".join(already)
    return IngestEvent(
        path=event_path or str(pdf),
        status="already_in",
        item_key=item.key,
        how=how,
        doi=matched.doi or "",
        detail=detail,
    )


def _maybe_file_after_attach(
    cfg: Config,
    backend: LibraryBackend,
    item: Item,
    matched: MatchResult,
    *,
    collection: str,
    items: list[Item] | None,
    say: Callable[[str], None],
    session: str = "drop",
) -> str:
    if collection.strip() or cfg.inbox_file_existing == "off":
        return ""
    routed = route_collection(
        cfg,
        backend,
        matched,
        text=matched.text,
        filename="",
        items=items,
        content_only=_content_only_route(cfg),
        skip_collections=item.collection_paths,
        session=session,
    )
    if not _new_memberships(cfg, item, routed, ""):
        return ""
    dummy = Path(matched.title or "attached.pdf")
    event = _file_existing_item(
        cfg,
        backend,
        dummy,
        item,
        matched,
        collection="",
        routed=routed,
        say=say,
        root=None,
    )
    if event is None:
        return ""
    if event.status == "added":
        return f"added:{event.detail}"
    if event.status == "already_in":
        return f"already_in:{event.detail}"
    if event.status == "proposed":
        return f"proposed:{event.detail}"
    if event.status == "error":
        return f"add_error:{event.detail}"
    return event.detail


def _propose_add_collection(
    cfg: Config,
    pdf: Path,
    item: Item,
    matched: MatchResult,
    collection: str,
    say: Callable[[str], None],
    routed: RouteResult | None,
    *,
    root: Path | None,
    extras: list[str] | None = None,
    consume: bool = True,
    event_path: str = "",
) -> IngestEvent:
    pdf_path = str(pdf)
    if consume and root is not None and is_pdf_drop(pdf):
        parked = move_unmatched(root, pdf, REVIEW_DIRNAME)
        pdf_path = str(parked)
    elif not is_pdf_drop(pdf):
        pdf_path = ""
    payload = {
        "action": "add_collection",
        "pdf": pdf_path,
        "item_key": item.key,
        "doi": matched.doi or "",
        "title": matched.title or item.title,
        "year": matched.year or item.year,
        "how": matched.how,
        "collection": collection,
    }
    if routed is not None:
        payload.update(route_proposal_fields(routed))
    if extras:
        payload["collection"] = extras[0]
        payload["route_collections"] = extras
    dest = write_proposal(cfg, payload)
    how = routed.how if routed is not None else "given"
    say(f"proposal {dest.name} add {item.key} → {collection} ({how})")
    detail = str(dest)
    if routed is not None:
        detail = f"{dest} route:{routed.collection or 'none'}:{routed.how}"
    return IngestEvent(
        path=event_path or str(pdf),
        status="proposed",
        item_key=item.key,
        how=matched.how,
        doi=matched.doi or "",
        detail=detail,
    )


def _route_as_gated(
    cfg: Config,
    collection: str,
    routed: RouteResult | None,
    create: str | None = None,
) -> bool:
    """True when a routed create_auto should write a proposal instead of minting."""
    mode = create if create is not None else cfg.inbox_create
    if mode != "create_auto":
        return False
    return cfg.inbox_route == "gated"


def _propose_create(
    cfg: Config,
    pdf: Path,
    matched: MatchResult,
    collection: str,
    extra_tags: list[str] | None,
    say: Callable[[str], None],
    root: Path,
    routed: RouteResult | None,
    consume: bool = True,
    biblio: dict | None = None,
    event_path: str = "",
) -> IngestEvent:
    parked_name = pdf.name
    pdf_path = str(pdf)
    if consume and is_pdf_drop(pdf):
        parked = move_unmatched(root, pdf, REVIEW_DIRNAME)
        parked_name = parked.name
        pdf_path = str(parked)
    elif not is_pdf_drop(pdf):
        pdf_path = ""
    payload = {
        "action": "create_parent",
        "pdf": pdf_path,
        "doi": matched.doi or "",
        "title": matched.title,
        "year": matched.year,
        "how": matched.how,
        "collection": collection,
        "extra_tags": list(extra_tags or []),
        "source": str(pdf),
    }
    if biblio:
        payload["biblio"] = biblio
    if routed is not None:
        payload.update(route_proposal_fields(routed))
    dest = write_proposal(cfg, payload)
    target = collection or "no collection"
    how = routed.how if routed is not None else "given"
    say(f"proposal {dest.name} for {parked_name} → {target} ({how})")
    detail = str(dest)
    if routed is not None:
        detail = f"{dest} route:{routed.collection or 'none'}:{routed.how}"
    return IngestEvent(
        path=event_path or str(pdf),
        status="created_gated",
        how=matched.how,
        doi=matched.doi or "",
        detail=detail,
    )


def _created_detail(routed: RouteResult | None) -> str:
    if routed is None or not routed.collection:
        return TAG_CREATED
    paths = routed.collections or [routed.collection]
    return f"{TAG_CREATED} route:{','.join(paths)}:{routed.how}"


def _grey_create_key(matched: MatchResult) -> bool:
    """True when create_auto may mint a parent without a DOI."""
    if matched.isbn or matched.report_number:
        return True
    if matched.host and matched.title and matched.year is not None:
        return True
    return bool(matched.how == "biblio" and matched.title and matched.year is not None)


def _create_inbox_parent(
    cfg: Config,
    backend: LibraryBackend,
    data: dict,
    *,
    resolve_work: Callable[[str], WorkMeta | None] | None = None,
    work: WorkMeta | None = None,
    extra_tags: list[str] | None = None,
) -> Item:
    from .acronyms import load_acronym_allowlist
    from .lint import normalize_saved_title, usable_work_title
    from .snowball.ingest import _creators, _item_type

    doi = normalize_doi(data.get("doi")) or ""
    if work is None and doi:
        work = (resolve_work or _default_resolve(cfg))(doi)
    title = normalize_saved_title(
        str((work.title if work else "") or data.get("title") or ""),
        load_acronym_allowlist(cfg.state_dir),
    )
    if not usable_work_title(title):
        raise ValueError("unusable title for inbox create")
    collection = str(data.get("collection") or "").strip()
    if not collection:
        raise ValueError("inbox create needs -C / collection")
    collection_key = backend.ensure_collection_path(collection)
    tags = merge_tags(
        cfg.ingest_default_tags,
        extra_tags,
        [TAG_CREATED],
        [inbox_dir_tag(cfg.inbox_dir)],
    )
    year = work.year if work else data.get("year")
    biblio = data.get("biblio") if isinstance(data.get("biblio"), dict) else {}
    item_type = (
        str(biblio.get("item_type") or "")
        or _item_type(work.work_type if work else "")
        or "journalArticle"
    )
    creators = (
        biblio.get("creators") if isinstance(biblio.get("creators"), list) else []
    )
    if not creators:
        creators = _creators([work.first_author] if work and work.first_author else [])
    record = {
        "item_type": item_type,
        "title": title,
        "creators": creators,
        "date": (
            str(biblio.get("date") or "")
            or (work.date if work and work.date else str(year or ""))
        ),
        "doi": doi or (work.doi if work else "") or biblio.get("doi") or "",
        "publication_title": (
            str(biblio.get("publication_title") or "")
            or (work.venue if work else "")
            or ""
        ),
        "abstract": str(biblio.get("abstract") or ""),
        "url": str(biblio.get("url") or ""),
        "extra": str(biblio.get("extra") or ""),
        "isbn": biblio.get("isbn") or "",
        "tags": [{"tag": t} for t in tags],
    }
    key = backend.create_parent(parent_payload(record, [collection_key]))
    return Item(
        key=key,
        item_type=str(record["item_type"]),
        title=title,
        doi=record["doi"] or None,
        arxiv_id=None,
        url=record.get("url") or None,
        year=publication_year(year),
        first_author=work.first_author if work else None,
        collection_paths=[collection],
        doi_source="crossref" if record["doi"] else "none",
        has_pdf=False,
    )


def _default_resolve(cfg: Config) -> Callable[[str], WorkMeta | None]:

    from .http import client as http_client

    client = http_client(follow_redirects=True, timeout=30, retries=0, guard=True)

    def resolve(doi: str) -> WorkMeta | None:
        return work_by_doi(client, doi, cfg.email)

    return resolve


def _biblio_create(cfg: Config) -> str:
    if cfg.inbox_create == "attach_only":
        return "create_gated"
    return cfg.inbox_create


def _biblio_file_existing(cfg: Config) -> str:
    if cfg.inbox_file_existing == "off":
        return "gated"
    return cfg.inbox_file_existing


def _matched_from_record(record: dict) -> MatchResult:
    from .greyid import normalize_isbn, registrable_host

    doi = normalize_doi(record.get("doi")) or ""
    title = str(record.get("title") or "")
    year = publication_year(record.get("year") or record.get("date"))
    url = str(record.get("url") or "")
    isbn = normalize_isbn(str(record.get("isbn") or ""))
    abstract = str(record.get("abstract") or "")
    return MatchResult(
        item=None,
        how="biblio",
        doi=doi or None,
        title=title,
        year=year,
        text=abstract,
        isbn=isbn,
        host=registrable_host(url) or "",
        reason="" if title or doi else "empty record",
    )


def _finish_biblio_drop(
    root: Path,
    path: Path,
    events: list[IngestEvent],
    say: Callable[[str], None],
) -> None:
    if not path.is_file():
        return
    statuses = {e.status for e in events}
    ok = {"created_auto", "added", "already_in", "proposed", "created_gated"}
    if statuses and statuses <= ok:
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            say(f"could not remove {path.name}: {exc}")
        return
    dest_name = UNMATCHED_DIRNAME if statuses <= {"unmatched"} else REVIEW_DIRNAME
    dest = move_unmatched(root, path, dest_name)
    say(f"{path.name} → {dest}")


def _unmatched_drop(
    root: Path,
    pdf: Path,
    matched: MatchResult,
    consume: bool,
    event_path: str,
    say: Callable[[str], None],
    detail: str,
    dest_name: str = UNMATCHED_DIRNAME,
) -> IngestEvent:
    if consume:
        dest = move_unmatched(root, pdf, dest_name)
        label = "review" if dest_name == REVIEW_DIRNAME else "unmatched"
        say(f"{label} {pdf.name} → {dest} ({detail})")
    return IngestEvent(
        path=event_path or str(pdf),
        status="unmatched",
        how=matched.how,
        doi=matched.doi or "",
        detail=detail,
    )


def _maybe_attach_drop(
    cfg: Config,
    backend: LibraryBackend,
    manifest: Manifest,
    item: Item,
    pdf: Path,
) -> None:
    if not is_pdf_drop(pdf):
        return
    attach_pdf_file(cfg, backend, manifest, item, pdf, source=SOURCE)
    pdf.unlink(missing_ok=True)


def _attach_record_pdfs(
    cfg: Config,
    backend: LibraryBackend,
    manifest: Manifest,
    item: Item,
    record: dict,
    say: Callable[[str], None],
) -> str:
    attached = 0
    for raw in record.get("pdfs") or []:
        path = Path(str(raw).replace("file://localhost", "").replace("file://", ""))
        if not is_pdf_drop(path):
            continue
        try:
            attach_pdf_file(cfg, backend, manifest, item, path, source=SOURCE)
        except (OSError, ValueError, LibraryError) as exc:
            say(f"skip pdf {path.name}: {exc}")
            continue
        attached += 1
    return f"pdfs:{attached}" if attached else ""


def _item_from_key(backend: LibraryBackend, key: str) -> Item | None:
    if not key:
        return None
    if hasattr(backend, "items_in_scope"):
        for item in backend.items_in_scope(None):
            if item.key == key:
                return item
    return None


def _ocr_text(cfg: Config, path: Path) -> str:
    if not cfg.inbox_ocr_for_match and cfg.inbox_match not in {"doi+title+ocr", "full"}:
        return ""
    try:
        from .ocr import ocr_text_for_match

        return ocr_text_for_match(cfg, path)
    except Exception:
        return ""


def _llm_match(
    cfg: Config, path: Path, text: str, candidates: list[Item]
) -> MatchResult | None:
    if not cfg.llm_enabled:
        return None
    short = [c for c in candidates if not c.has_pdf][:8]
    if not short or not text.strip():
        return None
    try:
        from .grounding import metadata_block
        from .llm import CompletionRequest, get_client
    except Exception:
        return None
    client = get_client(cfg)
    model = cfg.inbox_model or cfg.llm_model
    blocks = "\n\n".join(f"KEY {item.key}\n{metadata_block(item)}" for item in short)
    prompt = (
        "Which library item does this PDF excerpt belong to? "
        'Reply JSON only: {"item_key": "...", "match": true|false, '
        '"confidence": 0-1, "reason": "..."}. Use item_key from the list. '
        "If none match, match=false.\n\n"
        f"{blocks}\n\nPDF excerpt:\n{text[:6000]}"
    )
    try:
        data = client.complete_json(
            CompletionRequest(
                model=model,
                prompt=prompt,
                timeout_seconds=cfg.llm_timeout_s,
                json_mode=True,
            )
        )
    except Exception:
        return None
    if data.get("match") is not True:
        return None
    try:
        conf = float(data.get("confidence"))
    except (TypeError, ValueError):
        conf = 0.0
    if conf < cfg.inbox_llm_match_min_confidence:
        return MatchResult(
            item=None,
            how="llm",
            reason=f"low confidence {conf:.2f}",
            confidence=conf,
            text=text,
        )
    key = str(data.get("item_key") or "")
    item = next((c for c in short if c.key == key), None)
    if item is None:
        return None
    return MatchResult(
        item=item,
        how="llm",
        doi=normalize_doi(item.doi),
        confidence=conf,
        text=text,
        title=item.title,
        year=item.year,
    )
