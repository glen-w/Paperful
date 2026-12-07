from __future__ import annotations

from paperful.config import Config, _from_dict
from paperful.wiki.auto import maybe_file, wiki_auto_on
from paperful.wiki.pages import read_page
from paperful.wiki.paths import collection_slug, wiki_dir


def test_wiki_auto_off_by_default(tmp_path):
    cfg = _from_dict({}, tmp_path / "config.toml")
    assert cfg.wiki_auto_ingest is False
    assert cfg.wiki_concepts is True
    assert wiki_auto_on(cfg, "ask") is False
    assert maybe_file(cfg, lane="ask", collection="ocean", payload={}) == "off"


def test_wiki_from_unknown_is_error(tmp_path):
    import pytest

    with pytest.raises(ValueError, match="unknown"):
        _from_dict({"wiki": {"from": ["ask", "nope"]}}, tmp_path / "config.toml")


def test_wiki_auto_parses(tmp_path):
    cfg = _from_dict(
        {
            "llm": {"enabled": True},
            "rag": {"enabled": True},
            "wiki": {"auto_ingest": True, "from": ["ask", "factory"]},
        },
        tmp_path / "config.toml",
    )
    assert cfg.wiki_auto_ingest is True
    assert wiki_auto_on(cfg, "ask")
    assert not wiki_auto_on(cfg, "summarize")
    assert wiki_auto_on(cfg, "factory")
    assert cfg.wiki_concepts is True


def test_wiki_concepts_parses(tmp_path):
    cfg = _from_dict({"wiki": {"concepts": False}}, tmp_path / "config.toml")
    assert cfg.wiki_concepts is False


def _auto(cfg: Config) -> Config:
    cfg.wiki_auto_ingest = True
    cfg.llm_enabled = True
    cfg.rag_enabled = True
    return cfg


def test_ask_lane_skips_without_markers(tmp_path):
    cfg = _auto(Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state"))
    status = maybe_file(
        cfg,
        lane="ask",
        collection="ocean",
        payload={"question": "Q", "answer": "Smooth prose with no cites.", "sources": []},
    )
    assert status == "skip"


def test_ask_lane_rewrites_paren_cite(tmp_path):
    cfg = _auto(Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state"))
    status = maybe_file(
        cfg,
        lane="ask",
        collection="ocean",
        payload={
            "question": "Q",
            "answer": "Marshes store carbon (Smith, p. 3).",
            "sources": [{"itemKey": "AAAA1111", "pages": ["3"]}],
            "stamp": "paren1",
        },
    )
    assert status == "wrote"
    page = read_page(wiki_dir(cfg, "ocean"), "queries/paren1.md")
    assert page is not None
    assert "[@AAAA1111, p. 3]" in page.body


def test_digest_ungrounded_flag(tmp_path):
    cfg = _auto(Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state"))
    maybe_file(
        cfg,
        lane="digest",
        collection="ocean",
        payload={"markdown": "- New paper · `10.1/x`\n", "stamp": "job2"},
    )
    page = read_page(wiki_dir(cfg, "ocean"), "outputs/digest-job2.md")
    assert page is not None
    assert page.meta.get("grounded") is False


def test_ask_lane_files_marked_answer(tmp_path):
    cfg = _auto(Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state"))
    status = maybe_file(
        cfg,
        lane="ask",
        collection="ocean/blue",
        payload={
            "question": "What stores carbon?",
            "answer": "Marshes store carbon [@AAAA1111, p. 1].",
            "sources": [{"itemKey": "AAAA1111"}],
            "stamp": "thread1",
        },
    )
    assert status == "wrote"
    page = read_page(wiki_dir(cfg, "ocean/blue"), "queries/thread1.md")
    assert page is not None
    assert "[@AAAA1111" in page.body


def test_digest_lane_files_bullets(tmp_path):
    cfg = _auto(Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state"))
    status = maybe_file(
        cfg,
        lane="digest",
        collection="ocean",
        payload={"markdown": "# Digest\n\n- New paper · `10.1/x`\n", "stamp": "job1"},
    )
    assert status == "wrote"
    assert (wiki_dir(cfg, "ocean") / "outputs" / "digest-job1.md").is_file()


def test_factory_lane_locks_copy(tmp_path):
    cfg = _auto(Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state"))
    draft = "# Draft\n\nMarshes store carbon [@AAAA1111, p. 1].\n"
    status = maybe_file(
        cfg,
        lane="factory",
        collection="ocean",
        payload={"markdown": draft, "factory_id": "abc123", "keys": ["AAAA1111"]},
    )
    assert status == "wrote"
    page = read_page(wiki_dir(cfg, "ocean"), "outputs/factory-abc123.md")
    assert page is not None and page.locked


def test_maybe_file_swallows_errors(tmp_path, monkeypatch):
    cfg = _auto(Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state"))

    def boom(*_a, **_k):
        raise RuntimeError("nope")

    monkeypatch.setattr("paperful.wiki.auto._file", boom)
    assert maybe_file(cfg, lane="ask", collection="ocean", payload={}) == "error"


def test_no_collection_skips(tmp_path):
    cfg = _auto(Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state"))
    assert maybe_file(cfg, lane="ask", collection="", payload={}) == "no_collection"


def test_locked_wiki_copy_not_clobbered(tmp_path):
    cfg = _auto(Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state"))
    payload = {
        "markdown": "# Draft\n\nHeld [@AAAA1111, p. 1].\n",
        "factory_id": "lockme",
        "keys": ["AAAA1111"],
    }
    assert maybe_file(cfg, lane="factory", collection="ocean", payload=payload) == "wrote"
    again = dict(payload)
    again["markdown"] = "# Other\n"
    assert maybe_file(cfg, lane="factory", collection="ocean", payload=again) == "locked"
    page = read_page(wiki_dir(cfg, "ocean"), "outputs/factory-lockme.md")
    assert page is not None and "Held" in page.body


def test_wiki_auto_needs_llm(tmp_path):
    cfg = Config(out_dir=tmp_path / "out", state_dir=tmp_path / "state")
    cfg.wiki_auto_ingest = True
    assert wiki_auto_on(cfg, "factory") is False


def test_collection_slug_nested():
    assert collection_slug("ocean/blue carbon")
    assert "/" not in collection_slug("ocean/blue carbon")
