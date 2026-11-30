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


def test_wave1_heading_lock_split_repair_and_contract_rollback(
    tmp_path: Path, monkeypatch
):
    from paperful.config import Config
    from paperful.factory import finish as finish_mod
    from paperful.factory.assess import heading_word_counts
    from paperful.factory.contract import (
        CORPUS_METHODS_CLOSE,
        CORPUS_METHODS_OPEN,
        body_sentence_problems,
    )

    # 1. Body H1 headings after title are normalized, preventing section merges.
    corrupted = (
        "# Paper Title\n\n"
        "## Marine genetic resources\n\nFirst claim [@GOLDHOLD, p. 1].\n\n"
        "# Area-based management tools\n\nSecond claim [@GOLDHOLD, p. 2].\n"
    )
    counts = heading_word_counts(corrupted)
    assert "Marine genetic resources" in counts
    assert "Area-based management tools" in counts

    # 2. Split lead clause inherits paragraph's trailing marker; trailing uncited fails.
    split_para = (
        "EIAs identify planned impacts before execution. "
        "This process informs decisions [@GOLDHOLD, p. 1]."
    )
    repaired = finish_mod.attach_split_clause_markers(split_para)
    assert body_sentence_problems(repaired, allowed={"GOLDHOLD"}) == []
    trailing_uncited = (
        "EIAs identify planned impacts [@GOLDHOLD, p. 1]. "
        "This methodology facilitates rigorous analysis."
    )
    repaired_bad = finish_mod.attach_split_clause_markers(trailing_uncited)
    assert any(
        "missing terminal marker" in p
        for p in body_sentence_problems(repaired_bad, allowed={"GOLDHOLD"})
    )

    # 3. Corpus-methods blocks validate numbers against corpus_hay without fake [@KEY].
    methods_doc = (
        "# Title\n\n## Methods\n\n"
        f"{CORPUS_METHODS_OPEN}\n"
        "This review indexed 4 held PDFs from 2016 to 2021.\n"
        f"{CORPUS_METHODS_CLOSE}\n"
    )
    assert (
        body_sentence_problems(
            methods_doc,
            allowed={"GOLDHOLD"},
            corpus_hay="held 4 year_span 2016 2021",
        )
        == []
    )
    assert any(
        "corpus-methods unverified number" in p
        for p in body_sentence_problems(
            methods_doc,
            allowed={"GOLDHOLD"},
            corpus_hay="held 4 year_span 2020 2021",
        )
    )

    # 4. compose_by_section strips LLM-invented H1/H2 headings and preserves ## heading.
    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.llm_enabled = True
    cfg.factory_enabled = True
    monkeypatch.setattr("paperful.llm.get_client", lambda _c: object())
    monkeypatch.setattr(finish_mod, "finish_llm_timeout", lambda _c: 1.0)

    def fake_chat(_client, req):
        user = req.messages[0]["content"]
        body = user.split("\n\n", 2)[-1]
        return "# Area-based management tools\n\n## Rogue Sub\n\n" + body

    monkeypatch.setattr("paperful.llm.client.chat", fake_chat)
    src = (
        f"<!-- {BANNER} -->\n\n# Review\n\n"
        "## Area-based management tools\n\n"
        "Spatial measures conserve habitats [@GOLDHOLD, p. 1].\n"
    )
    composed, stats = finish_mod.compose_by_section(
        cfg, src, {"allowed_keys": {"GOLDHOLD"}}
    )
    assert stats["rewritten"] == 1
    assert "## Area-based management tools" in composed
    assert "## Rogue Sub" not in composed
    assert "\n# Area-based management tools" not in composed

    # 5. finish_draft rolls back any hygiene step that introduces uncited sentences.
    paper = tmp_path / "state" / "factory" / "rb1" / "paper"
    paper.mkdir(parents=True)
    (paper / "draft.md").write_text(src, encoding="utf-8")

    def rogue_step(_c, working, _ctx):
        return {
            "text": working.read_text(encoding="utf-8")
            + "\nUncited hallucinated sentence without marker.\n"
        }

    res = finish_mod.finish_draft(
        cfg,
        factory_id="rb1",
        option={"option_id": 1, "allowed_keys": ["GOLDHOLD"]},
        selection={"allowed_keys": ["GOLDHOLD"]},
        steps={"compose": rogue_step},
    )
    final_text = res.draft_path.read_text(encoding="utf-8")
    assert "Uncited hallucinated sentence" not in final_text
    assert "compose_contract_reverted" in res.skipped


def test_verify_factory_output_styled_references_contract(tmp_path: Path):
    test_verify_factory_output_honest_draft(tmp_path)
    root = tmp_path / "factory" / "run1"
    styled = root / "paper" / "draft.styled.md"
    styled.write_text(
        f"<!-- {BANNER} -->\n\n# Gold\n\nTwelve interviews were coded [1].\n\n## References\n\n<!-- engine: pandoc-citeproc -->\n",
        encoding="utf-8",
    )
    probs = verify_factory_output(root, hay="Twelve interviews were coded in 2020")
    assert "draft.styled.md has empty References" in probs

    styled.write_text(
        f"<!-- {BANNER} -->\n\n# Gold\n\nTwelve interviews were coded [1].\n\n## References\n\n[1] Gold (2020). Held.\n",
        encoding="utf-8",
    )
    assert verify_factory_output(root, hay="Twelve interviews were coded in 2020") == []
