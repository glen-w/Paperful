"""Structural factory contract over the gold tiny corpus."""

from __future__ import annotations

import json
from pathlib import Path

from paperful.factory.contract import verify_factory_output
from paperful.factory.gold import (
    ABSTRACT_KEY,
    ALL_KEYS,
    HELD_KEYS,
    UNREAD_KEY,
    write_gold_corpus,
)
from paperful.factory.schemas import (
    BANNER,
    CORPUS_KEYS,
    CURSOR_KEYS,
    OPTION_KEYS,
    SELECTION_KEYS,
)
from paperful.store import ITEM_RECORD_KEYS


def test_gold_corpus_records_and_pdfs(tmp_path: Path):
    dest = write_gold_corpus(tmp_path / "gold")
    out = dest / "out" / "GoldDemo"
    folders = [p for p in out.iterdir() if p.is_dir()]
    assert len(folders) == 6
    for folder in folders:
        rec = json.loads((folder / "record.json").read_text(encoding="utf-8"))
        assert ITEM_RECORD_KEYS <= rec.keys()
        key = rec["item_key"]
        if key in HELD_KEYS:
            assert (folder / "paper.pdf").is_file()
            assert (folder / "paper.pdf").read_bytes().startswith(b"%PDF-1.4")
        else:
            assert not (folder / "paper.pdf").is_file()
    assert (dest / "apa-mini.csl").is_file()
    assert (dest / "numbered-mini.csl").is_file()
    xml = (dest / "apa-mini.csl").read_text(encoding="utf-8")
    assert 'version="1.0"' in xml


def test_verify_factory_output_honest_draft(tmp_path: Path):
    root = tmp_path / "factory" / "run1"
    paper = root / "paper"
    paper.mkdir(parents=True)
    opts = root / "options"
    opts.mkdir()
    now = "2020-01-01T00:00:00+00:00"
    (root / "cursor.json").write_text(
        json.dumps(
            {
                "schema": "paperful.factory.cursor.v1",
                "factory_id": "run1",
                "created_at": now,
                "updated_at": now,
                "stage": "done",
                "status": "done",
                "prompt": "q",
                "collection": "GoldDemo",
                "fingerprint": "abc",
                "notes": [],
                "paths": {},
                "skipped": [],
            }
        ),
        encoding="utf-8",
    )
    (root / "corpus.json").write_text(
        json.dumps(
            {
                "schema": "paperful.factory.corpus.v1",
                "created_at": now,
                "collection": "GoldDemo",
                "held_pdfs": list(HELD_KEYS),
                "held_no_file": [ABSTRACT_KEY],
                "new_parents": [],
                "missing_pdfs": [UNREAD_KEY],
                "year_span": [2016, 2021],
                "grey": "skipped",
                "grey_reason": "x",
                "grey_review": [],
                "admit": "oa",
                "fetch_sources": ["unpaywall"],
                "fingerprint": "abc",
                "notes": [],
                "counts": {},
            }
        ),
        encoding="utf-8",
    )
    option = {
        "schema": "paperful.factory.option.v1",
        "option_id": 1,
        "title": "Review",
        "approach": "review",
        "question": "What is known?",
        "sections": [],
        "will_not_claim": [],
        "thin": False,
        "allowed_keys": list(HELD_KEYS),
    }
    (opts / "1.json").write_text(json.dumps(option), encoding="utf-8")
    (opts / "1.md").write_text("# Review\n", encoding="utf-8")
    (root / "selection.json").write_text(
        json.dumps(
            {
                "schema": "paperful.factory.selection.v1",
                "created_at": now,
                "option_id": 1,
                "file_hash": "x",
                "allowed_keys": list(HELD_KEYS),
                "public_metadata_dois": [],
                "authorizes_prose": True,
                "fingerprint": "abc",
                "question": "What is known?",
                "approach": "review",
                "outline_revised": False,
            }
        ),
        encoding="utf-8",
    )
    (paper / "draft.md").write_text(
        f"<!-- {BANNER} -->\n\n# Gold\n\n"
        "Twelve interviews were coded [@GOLDHOLD, p. 1].\n\n"
        "## References\n\nGold (2020).\n",
        encoding="utf-8",
    )
    (paper / "cites.jsonl").write_text(
        json.dumps({"item_key": "GOLDHOLD", "pages": "p. 1"}) + "\n",
        encoding="utf-8",
    )
    problems = verify_factory_output(
        root,
        ledger_keys=set(ALL_KEYS),
        unread_keys={UNREAD_KEY},
        hay="Twelve interviews were coded in 2020",
    )
    assert problems == []
    assert CURSOR_KEYS
    assert CORPUS_KEYS
    assert OPTION_KEYS
    assert SELECTION_KEYS


def test_verify_factory_output_catches_absence_and_unread(tmp_path: Path):
    root = tmp_path / "factory" / "run2"
    paper = root / "paper"
    paper.mkdir(parents=True)
    (root / "options").mkdir()
    now = "2020-01-01T00:00:00+00:00"
    for name, extra in (
        (
            "cursor.json",
            {
                "schema": "paperful.factory.cursor.v1",
                "factory_id": "run2",
                "created_at": now,
                "updated_at": now,
                "stage": "done",
                "status": "done",
                "prompt": "q",
                "collection": "GoldDemo",
                "fingerprint": "abc",
                "notes": [],
                "paths": {},
                "skipped": [],
            },
        ),
        (
            "corpus.json",
            {
                "schema": "paperful.factory.corpus.v1",
                "created_at": now,
                "collection": "GoldDemo",
                "held_pdfs": [],
                "held_no_file": [],
                "new_parents": [],
                "missing_pdfs": [],
                "year_span": [None, None],
                "grey": "skipped",
                "grey_reason": "",
                "grey_review": [],
                "admit": "oa",
                "fetch_sources": [],
                "fingerprint": "abc",
                "notes": [],
                "counts": {},
            },
        ),
        (
            "selection.json",
            {
                "schema": "paperful.factory.selection.v1",
                "created_at": now,
                "option_id": 1,
                "file_hash": "x",
                "allowed_keys": [UNREAD_KEY],
                "public_metadata_dois": [],
                "authorizes_prose": True,
                "fingerprint": "abc",
                "question": "q",
                "approach": "review",
                "outline_revised": False,
            },
        ),
    ):
        (root / name).write_text(json.dumps(extra), encoding="utf-8")
    (root / "options" / "1.json").write_text(
        json.dumps(
            {
                "schema": "paperful.factory.option.v1",
                "option_id": 1,
                "title": "T",
                "approach": "review",
                "question": "q",
                "sections": [],
                "will_not_claim": [],
                "thin": False,
                "allowed_keys": [UNREAD_KEY],
            }
        ),
        encoding="utf-8",
    )
    (root / "options" / "1.md").write_text("nobody has done this\n", encoding="utf-8")
    (paper / "draft.md").write_text(
        f"<!-- {BANNER} -->\n\n# T\n\nA page claim [@GOLDUNRD, p. 2].\n",
        encoding="utf-8",
    )
    problems = verify_factory_output(
        root, ledger_keys=set(ALL_KEYS), unread_keys={UNREAD_KEY}
    )
    assert any("absence" in p for p in problems)
    assert any("unread" in p for p in problems)


def test_verify_missing_run_dir(tmp_path: Path):
    problems = verify_factory_output(tmp_path / "nope")
    assert any("cursor" in p for p in problems)
    assert any("draft" in p for p in problems)


def test_verify_latex_and_banner(tmp_path: Path):
    root = tmp_path / "run"
    (root / "paper").mkdir(parents=True)
    (root / "paper" / "draft.md").write_text(
        "# No banner\nA claim \\cite{GOLDHOLD}.\n", encoding="utf-8"
    )
    problems = verify_factory_output(root)
    assert any("BANNER" in p for p in problems)
    assert any("cite" in p.lower() for p in problems)
