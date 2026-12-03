"""Offline tests for factory AI declaration rendering and ledger build."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from paperful.factory.declaration import (
    DeclarationFlagError,
    SECTION_TITLE,
    STEM,
    build_llm_ledger,
    render_declaration,
    resolve_declaration_mode,
    write_declaration_artifacts,
)
from paperful.factory.schemas import factory_dir
from tests.test_factory import _cfg, _enable
from tests.textutil import plain_text


def test_resolve_declaration_mode_defaults_and_combos():
    assert resolve_declaration_mode() == ("simple", "")
    assert resolve_declaration_mode(simple=True) == ("simple", "")
    assert resolve_declaration_mode(simple=True, generative=True) == (
        "simple",
        "generative",
    )
    assert resolve_declaration_mode(simple=True, all_llm=True) == ("simple", "all")
    assert resolve_declaration_mode(complete=True) == ("complete", "generative")
    assert resolve_declaration_mode(complete=True, generative=True) == (
        "complete",
        "generative",
    )
    assert resolve_declaration_mode(complete=True, all_llm=True) == ("complete", "all")
    assert resolve_declaration_mode(default_detail="complete") == (
        "complete",
        "generative",
    )
    assert resolve_declaration_mode(
        default_detail="simple", default_scope="all"
    ) == ("simple", "all")


def test_resolve_declaration_mode_mutual_exclusion():
    with pytest.raises(DeclarationFlagError):
        resolve_declaration_mode(simple=True, complete=True)
    with pytest.raises(DeclarationFlagError):
        resolve_declaration_mode(generative=True, all_llm=True)


def _ledger_with(*ran_ids: str, model: str = "qwen2.5:7b", provider: str = "ollama"):
    from paperful.factory.declaration import FEATURE_CATALOG

    features = []
    for spec in FEATURE_CATALOG:
        status = "ran" if spec.id in ran_ids else "absent"
        row = {
            "id": spec.id,
            "status": status,
            "generative": spec.generative,
            "llm_involved": spec.llm_involved,
            "descriptor": spec.descriptor,
        }
        if status == "ran" and spec.llm_involved:
            row["model"] = model
            row["provider"] = provider
        features.append(row)
    return {
        "schema": "paperful.factory.llm_ledger.v1",
        "factory_id": "test",
        "provider": provider,
        "model": model,
        "features": features,
    }


def test_render_simple_bare():
    text = render_declaration(_ledger_with("write"), detail="simple", scope="")
    assert SECTION_TITLE in text
    assert STEM in text
    assert "to draft" not in text
    assert "full responsibility" in text
    assert "During the preparation of this work" in text


def test_render_simple_generative_joins_depends():
    text = render_declaration(
        _ledger_with("query_distill", "write", "ai_model"),
        detail="simple",
        scope="generative",
    )
    assert "to distill search queries" in text
    assert "draft passage-grounded working-paper prose" in text
    # Detector is llm_involved but generative=no → omitted from --generative
    assert "AI-prose detector" not in text


def test_render_simple_all_includes_detector():
    text = render_declaration(
        _ledger_with("write", "ai_model"),
        detail="simple",
        scope="all",
    )
    assert "AI-prose detector" in text
    assert "draft passage-grounded" in text


def test_render_complete_generative_lists_models():
    text = render_declaration(
        _ledger_with("write", "compose", "ai_model"),
        detail="complete",
        scope="generative",
    )
    assert "Paperful features used:" in text
    assert "draft passage-grounded" in text
    assert "tighten section prose" in text
    assert "AI-prose detector" not in text
    assert "Models:" in text
    assert "qwen2.5:7b" in text


def test_render_complete_all_includes_detector():
    text = render_declaration(
        _ledger_with("write", "ai_model"),
        detail="complete",
        scope="all",
    )
    assert "AI-prose detector" in text


def test_render_empty_generative_falls_back_to_stem():
    text = render_declaration(_ledger_with(), detail="simple", scope="generative")
    assert STEM in text
    first = text.split(STEM, 1)[1].split(".")[0]
    assert " to " not in first


def test_build_llm_ledger_from_disk(tmp_path: Path):
    cfg = _cfg(tmp_path)
    _enable(cfg)
    cfg.llm_provider = "ollama"
    cfg.llm_model = "qwen2.5:7b"
    fid = "decl1"
    root = factory_dir(cfg, fid)
    paper = root / "paper"
    paper.mkdir(parents=True)
    (root / "queries.json").write_text(
        json.dumps(
            {
                "schema": "paperful.factory.queries.v1",
                "mode": "distilled",
                "model": "qwen2.5:7b",
                "queries": ["ocean eia"],
                "core": "ocean eia",
            }
        ),
        encoding="utf-8",
    )
    (root / "options").mkdir()
    (root / "selection.json").write_text(
        json.dumps(
            {
                "schema": "paperful.factory.selection.v1",
                "option_id": 1,
                "outline_revised": True,
                "allowed_keys": [],
                "created_at": "t",
                "file_hash": "",
                "public_metadata_dois": [],
                "authorizes_prose": True,
                "fingerprint": "",
                "question": "q",
                "approach": "review",
            }
        ),
        encoding="utf-8",
    )
    (paper / "draft.md").write_text("# Draft\n", encoding="utf-8")
    telemetry = {
        "stage_timings": {
            "options_s": 1.0,
            "strengthen_s": 0.5,
            "write_s": 2.0,
            "hygiene_s": 3.0,
        },
        "hygiene_steps": [
            {"step": "compose", "status": "done"},
            {"step": "critique_revise", "status": "done"},
            {"step": "rewrite", "status": "skipped"},
            {"step": "tell_loop", "status": "done"},
            {"step": "plain_sidecar", "status": "done"},
        ],
        "skipped": ["ai_model_unavailable"],
        "degraded": [],
    }
    ledger = build_llm_ledger(cfg, fid, telemetry=telemetry, cursor={})
    by_id = {f["id"]: f for f in ledger["features"]}
    assert by_id["query_distill"]["status"] == "ran"
    assert by_id["options"]["status"] == "ran"
    assert by_id["strengthen"]["status"] == "ran"
    assert by_id["write"]["status"] == "ran"
    assert by_id["compose"]["status"] == "ran"
    assert by_id["critique_revise"]["status"] == "ran"
    assert by_id["rewrite"]["status"] == "skipped"
    assert by_id["tell_loop"]["status"] == "ran"
    assert by_id["plain_sidecar"]["status"] == "ran"
    assert by_id["ai_model"]["status"] == "skipped"
    assert ledger["provider"] == "ollama"
    assert ledger["model"] == "qwen2.5:7b"


def test_config_declaration_keys_roundtrip(tmp_path: Path):
    from paperful.config import load_config

    cfg_path = tmp_path / "config.toml"
    cfg_path.write_text(
        "[factory]\n"
        'declaration_detail = "complete"\n'
        'declaration_scope = "all"\n',
        encoding="utf-8",
    )
    cfg = load_config(cfg_path)
    assert cfg.factory_declaration_detail == "complete"
    assert cfg.factory_declaration_scope == "all"


def test_config_declaration_rejects_bad_values(tmp_path: Path):
    from paperful.config import load_config

    bad = tmp_path / "bad.toml"
    bad.write_text('[factory]\ndeclaration_detail = "verbose"\n', encoding="utf-8")
    with pytest.raises(Exception):
        load_config(bad)


def test_cli_mutual_exclusion_flags():
    from paperful import cli
    from typer.testing import CliRunner

    runner = CliRunner()
    res = runner.invoke(
        cli.app,
        ["factory", "run", "--simple", "--complete", "-C", "Demo", "prompt"],
    )
    assert res.exit_code != 0
    combined = plain_text(res.stdout + res.stderr).lower()
    assert "mutually exclusive" in combined or res.exit_code == 2


def test_cli_help_lists_declaration_flags():
    from paperful import cli
    from typer.testing import CliRunner

    runner = CliRunner()
    help_out = plain_text(
        runner.invoke(cli.app, ["factory", "run", "--help"]).stdout
    )
    assert "--simple" in help_out
    assert "--complete" in help_out
    assert "--generative" in help_out
    assert "--all" in help_out


def test_catalog_omits_recover_and_metadata():
    from paperful.factory.declaration import FEATURE_CATALOG

    ids = {f.id for f in FEATURE_CATALOG}
    assert "recover" not in ids
    assert "browser_agent" not in ids
    assert "fix_metadata" not in ids


def test_write_declaration_artifacts(tmp_path: Path):
    cfg = _cfg(tmp_path)
    _enable(cfg)
    cfg.llm_model = "test-model"
    fid = "decl2"
    root = factory_dir(cfg, fid)
    paper = root / "paper"
    paper.mkdir(parents=True)
    (paper / "draft.md").write_text("# T\n", encoding="utf-8")
    telemetry = {
        "stage_timings": {"write_s": 1.0, "options_s": 1.0},
        "hygiene_steps": [{"step": "compose", "status": "done"}],
        "skipped": [],
        "degraded": [],
    }
    ledger_path, decl_path = write_declaration_artifacts(
        cfg,
        fid,
        detail="complete",
        scope="generative",
        telemetry=telemetry,
        cursor={"declaration_detail": "complete", "declaration_scope": "generative"},
    )
    assert ledger_path.is_file()
    assert decl_path.is_file()
    text = decl_path.read_text(encoding="utf-8")
    assert "Paperful features used:" in text
    notes = (paper / "notes.md").read_text(encoding="utf-8")
    assert "declaration: paper/declaration.md" in notes
