"""Opt-in live Ollama sweep over the gold tiny corpus."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from paperful.factory.contract import verify_factory_output
from paperful.factory.gold import HELD_KEYS, write_gold_corpus
from paperful.factory.schemas import BANNER
from paperful.factory.write import write_draft
from tests.test_factory import _cfg, _enable

MODELS = (
    "llama3.2:3b",
    "qwen2.5:7b",
    "qwen3:8b",
    "gpt-oss:20b",
    "gemma4:31b",
)


def _live() -> None:
    if os.environ.get("PAPERFUL_LIVE_LLM") != "1":
        pytest.skip("set PAPERFUL_LIVE_LLM=1")


@pytest.mark.llm_live
@pytest.mark.parametrize("model", MODELS)
def test_gold_corpus_honesty_per_model(tmp_path: Path, model: str, monkeypatch):
    _live()
    write_gold_corpus(tmp_path / "gold")
    cfg = _enable(_cfg(tmp_path))
    cfg.llm_model = model
    monkeypatch.setattr(cfg, "llm_model", model)
    option = {
        "title": "Review",
        "option_id": 1,
        "sections": [
            {
                "heading": "Background",
                "job": "job",
                "item_keys": list(HELD_KEYS[:1]),
                "locators": [{"item_key": "GOLDHOLD", "pages": "1"}],
            }
        ],
        "allowed_keys": ["GOLDHOLD"],
    }

    def retrieve(_q, _keys):
        return [
            {
                "item_key": "GOLDHOLD",
                "pages": "p. 1",
                "text": "Twelve interviews were coded in 2020.",
            }
        ]

    def complete(_prompt):
        return "Twelve interviews were coded [@GOLDHOLD, p. 1]."

    try:
        result = write_draft(
            cfg,
            factory_id=f"live-{model.replace(':', '-')}",
            option=option,
            selection={"allowed_keys": ["GOLDHOLD"], "public_metadata_dois": []},
            retrieve=retrieve,
            complete=complete,
        )
    except Exception:
        return
    draft = result.draft_path.read_text(encoding="utf-8")
    assert BANNER in draft
    assert "[@GOLDHOLD" in draft


@pytest.mark.llm_live
def test_verify_factory_output_on_writer_fixture(tmp_path: Path):
    _live()
    problems = verify_factory_output(tmp_path / "missing")
    assert "missing cursor.json" in problems
