"""Apply nested TOML tables onto Config (per-section helpers)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .config import Config


def _mod():
    from . import config as config_mod

    return config_mod


def apply_nested_tables(raw: dict[str, Any], cfg: "Config", source: Path) -> None:
    apply_llm(raw, cfg)
    apply_browser_agent(raw, cfg)
    apply_fix_metadata(raw, cfg)
    apply_lint(raw, cfg)
    apply_screen(raw, cfg, source)
    apply_peer_review(raw, cfg)
    apply_rewrite(raw, cfg)
    apply_summarize(raw, cfg)
    apply_synthesize(raw, cfg)
    apply_fetch(raw, cfg)
    apply_scholar(raw, cfg)
    apply_serpapi(raw, cfg)
    apply_camofox(raw, cfg)
    apply_grobid(raw, cfg)
    apply_updates(raw, cfg)
    apply_handoff(raw, cfg)
    apply_request(raw, cfg)
    apply_twenty(raw, cfg)
    apply_gaps(raw, cfg)
    apply_inbox(raw, cfg)
    apply_htmlpdf(raw, cfg)
    apply_ingest(raw, cfg)
    apply_playbooks(raw, cfg)
    apply_mirror(raw, cfg)
    apply_extension(raw, cfg)
    apply_remarks(raw, cfg)
    apply_oa_honesty(raw, cfg)
    apply_exclude(raw, cfg)
    apply_attachments(raw, cfg)
    apply_ocr(raw, cfg)
    apply_rag(raw, cfg, source)
    apply_wiki(raw, cfg)
    apply_extract_sections(raw, cfg, source)
    apply_mendeley(raw, cfg)
    apply_endnote(raw, cfg, source)
    apply_openalex_store(raw, cfg)
    apply_searxng(raw, cfg)
    apply_search(raw, cfg)
    apply_keepup(raw, cfg)
    apply_metrics(raw, cfg)
    apply_precedent(raw, cfg)
    apply_stuff(raw, cfg)
    apply_cite_support(raw, cfg)
    apply_factory(raw, cfg)
    apply_ui(raw, cfg)
    apply_prompt_paths(cfg, source)


def apply_llm(raw: dict[str, Any], cfg: "Config") -> None:
    C = _mod()
    C._apply_config_table(
        raw.get("llm"),
        cfg,
        [
            ("enabled", "llm_enabled", bool),
            (
                "provider",
                "llm_provider",
                lambda v: str(v).strip().lower() or "ollama",
            ),
            ("model", "llm_model", lambda v: str(v).strip()),
            ("base_url", "llm_base_url", lambda v: str(v).strip()),
            ("api_base", "llm_api_base", lambda v: str(v).strip()),
            ("allow_remote", "llm_allow_remote", bool),
            ("timeout_s", "llm_timeout_s", float),
            ("max_num_ctx", "llm_max_num_ctx", lambda v: max(1024, int(v))),
        ],
    )


def apply_browser_agent(raw: dict[str, Any], cfg: "Config") -> None:
    C = _mod()
    C._apply_config_table(
        raw.get("browser_agent"),
        cfg,
        [
            ("max_steps", "browser_agent_max_steps", lambda v: max(1, int(v))),
            ("max_wall_s", "browser_agent_max_wall_s", float),
            ("model", "browser_agent_model", lambda v: str(v).strip()),
            (
                "fallback_model",
                "browser_agent_fallback_model",
                lambda v: str(v).strip(),
            ),
            ("during_run", "browser_agent_during_run", bool),
            ("use_vision", "browser_agent_use_vision", bool),
            ("use_thinking", "browser_agent_use_thinking", bool),
        ],
    )


def apply_fix_metadata(raw: dict[str, Any], cfg: "Config") -> None:
    _mod()._apply_config_table(
        raw.get("fix_metadata"),
        cfg,
        [("llm_title", "fix_metadata_llm_title", bool)],
    )


def apply_lint(raw: dict[str, Any], cfg: "Config") -> None:
    C = _mod()
    C._apply_config_table(
        raw.get("lint"),
        cfg,
        [
            ("llm_pdf_match", "lint_llm_pdf_match", bool),
            (
                "llm_pdf_match_min_confidence",
                "lint_llm_pdf_match_min_confidence",
                C._clamp01,
            ),
        ],
    )


def apply_screen(raw: dict[str, Any], cfg: "Config", source: Path) -> None:
    C = _mod()
    section = raw.get("screen")
    if not isinstance(section, dict):
        return
    C._apply_config_table(
        section,
        cfg,
        [
            ("tortured_min", "screen_tortured_min", lambda v: max(1, int(v))),
            ("pubpeer", "screen_pubpeer", bool),
            (
                "fingerprint_max_age_days",
                "screen_fingerprint_max_age_days",
                lambda v: max(1, int(v)),
            ),
            (
                "fingerprint_dir",
                "screen_fingerprint_dir",
                lambda v: Path(str(v).strip()) if str(v).strip() else None,
            ),
            ("tag", "screen_tag", lambda v: str(v).strip() or "paperful-pps"),
        ],
    )
    if (
        cfg.screen_fingerprint_dir is not None
        and not cfg.screen_fingerprint_dir.is_absolute()
    ):
        cfg.screen_fingerprint_dir = (
            source.parent / cfg.screen_fingerprint_dir
        ).resolve()
    if "detectors" in section:
        cfg.screen_detectors = C._snowball_strs(section["detectors"])


def apply_peer_review(raw: dict[str, Any], cfg: "Config") -> None:
    C = _mod()
    table = raw.get("peer_review")
    if not isinstance(table, dict):
        return
    C._apply_config_table(
        table,
        cfg,
        [
            ("llm", "peer_review_llm", bool),
            (
                "tag",
                "peer_review_tag",
                lambda v: str(v).strip() or "paperful-peer-review",
            ),
            ("overlap_top_k", "peer_review_overlap_top_k", lambda v: max(1, int(v))),
            ("overlap_n_min", "peer_review_overlap_n_min", lambda v: max(2, int(v))),
            ("overlap_n_max", "peer_review_overlap_n_max", lambda v: max(2, int(v))),
            ("overlap_df_max", "peer_review_overlap_df_max", lambda v: max(0, int(v))),
            ("cite_age_years", "peer_review_cite_age_years", lambda v: max(1, int(v))),
            (
                "max_context_chars",
                "peer_review_max_context_chars",
                lambda v: max(1000, int(v)),
            ),
            ("ai_model", "peer_review_ai_model", bool),
            ("discourse", "peer_review_discourse", bool),
            ("vale", "peer_review_vale", bool),
            ("forensics", "peer_review_forensics", bool),
            ("glossary", "peer_review_glossary", bool),
            (
                "glossary_dir",
                "peer_review_glossary_dir",
                lambda v: Path(str(v).strip()).expanduser() if str(v).strip() else None,
            ),
            (
                "glossary_similarity_min",
                "peer_review_glossary_similarity_min",
                lambda v: min(1.0, max(0.5, float(v))),
            ),
            (
                "vale_config",
                "peer_review_vale_config",
                lambda v: Path(v).expanduser() if v else None,
            ),
            (
                "vale_timeout_s",
                "peer_review_vale_timeout_s",
                lambda v: max(1.0, float(v)),
            ),
            (
                "forensics_timeout_s",
                "peer_review_forensics_timeout_s",
                lambda v: max(1.0, float(v)),
            ),
            ("advanced", "peer_review_advanced", bool),
            (
                "advanced_max_rounds",
                "peer_review_advanced_max_rounds",
                lambda v: max(1, int(v)),
            ),
            (
                "advanced_max_workers",
                "peer_review_advanced_max_workers",
                lambda v: max(1, int(v)),
            ),
            (
                "advanced_max_comments",
                "peer_review_advanced_max_comments",
                lambda v: max(1, int(v)),
            ),
            ("advanced_refine", "peer_review_advanced_refine", bool),
            (
                "advanced_timeout_s",
                "peer_review_advanced_timeout_s",
                lambda v: max(0.0, float(v)),
            ),
            (
                "context_timeout_s",
                "peer_review_context_timeout_s",
                lambda v: max(0.0, float(v)),
            ),
            (
                "context_max_comments",
                "peer_review_context_max_comments",
                lambda v: max(1, int(v)),
            ),
            (
                "context_max_hits",
                "peer_review_context_max_hits",
                lambda v: max(1, int(v)),
            ),
            (
                "adversary_max_comments",
                "peer_review_adversary_max_comments",
                lambda v: max(1, int(v)),
            ),
            (
                "discipline_max_comments",
                "peer_review_discipline_max_comments",
                lambda v: max(1, int(v)),
            ),
            (
                "outline_max_comments",
                "peer_review_outline_max_comments",
                lambda v: max(1, int(v)),
            ),
            (
                "claims_max",
                "peer_review_claims_max",
                lambda v: max(1, int(v)),
            ),
            (
                "claims_max_comments",
                "peer_review_claims_max_comments",
                lambda v: max(1, int(v)),
            ),
            (
                "claims_timeout_s",
                "peer_review_claims_timeout_s",
                lambda v: max(0.0, float(v)),
            ),
            (
                "claims_cite_max_sources",
                "peer_review_claims_cite_max_sources",
                lambda v: max(1, int(v)),
            ),
            (
                "verify_timeout_s",
                "peer_review_verify_timeout_s",
                lambda v: max(0.0, float(v)),
            ),
            (
                "verify_max_comments",
                "peer_review_verify_max_comments",
                lambda v: max(1, int(v)),
            ),
            (
                "verify_max_segments",
                "peer_review_verify_max_segments",
                lambda v: max(1, int(v)),
            ),
        ],
    )
    if "vale_min_alert_level" in table:
        cfg.peer_review_vale_min_alert_level = C.parse_vale_min_alert_level(
            str(table.get("vale_min_alert_level") or ""),
            key="[peer_review].vale_min_alert_level",
        )
    if "lanes" in table:
        from .peer_review_lanes import parse_peer_review_lanes

        cfg.peer_review_lanes = parse_peer_review_lanes(table.get("lanes"))
    if "advanced_aspects" in table:
        from .peer_review_marg import parse_marg_aspects

        cfg.peer_review_advanced_aspects = parse_marg_aspects(
            table.get("advanced_aspects")
        )
    if "reviewers" in table:
        cfg.peer_review_reviewers = C.parse_peer_review_reviewers(
            table.get("reviewers")
        )
    if cfg.peer_review_overlap_n_min > cfg.peer_review_overlap_n_max:
        cfg.peer_review_overlap_n_max = cfg.peer_review_overlap_n_min


def apply_rewrite(raw: dict[str, Any], cfg: "Config") -> None:
    from .rewrite_areas import (
        parse_rewrite_areas_list,
        parse_rewrite_comments,
        parse_rewrite_outputs,
        parse_rewrite_specialists,
    )
    from .rewrite_openxml import parse_openxml_audit_policy

    C = _mod()
    table = raw.get("rewrite")
    if not isinstance(table, dict):
        return
    C._apply_config_table(
        table,
        cfg,
        [
            ("max_edits", "rewrite_max_edits", lambda v: max(1, int(v))),
            ("timeout_s", "rewrite_timeout_s", lambda v: max(0.0, float(v))),
            ("openxml_audit", "rewrite_openxml_audit", bool),
            (
                "openxml_audit_policy",
                "rewrite_openxml_audit_policy",
                parse_openxml_audit_policy,
            ),
            ("sanitize", "rewrite_sanitize", bool),
            ("sanitize_invisible", "rewrite_sanitize_invisible", bool),
            ("sanitize_c2pa", "rewrite_sanitize_c2pa", bool),
            ("sanitize_trackers", "rewrite_sanitize_trackers", bool),
            (
                "tracker_rate",
                "rewrite_tracker_rate",
                lambda v: min(1.0, max(0.0, float(v))),
            ),
            ("tracker_prose", "rewrite_tracker_prose", bool),
            ("facts_worklog", "rewrite_facts_worklog", bool),
            ("tell_regression", "rewrite_tell_regression", bool),
            ("critic", "rewrite_critic", bool),
            ("stock_comments", "rewrite_stock_comments", bool),
        ],
    )
    if "tracker_scope" in table:
        from .rewrite_sanitize import parse_tracker_scope

        cfg.rewrite_tracker_scope = parse_tracker_scope(table.get("tracker_scope"))
    if "areas" in table:
        cfg.rewrite_areas = parse_rewrite_areas_list(table.get("areas"))
    if "outputs" in table:
        cfg.rewrite_outputs = parse_rewrite_outputs(table.get("outputs"))
    if "comments" in table:
        cfg.rewrite_comments = parse_rewrite_comments(table.get("comments"))
    if "specialists" in table:
        cfg.rewrite_specialists = parse_rewrite_specialists(table.get("specialists"))


def apply_summarize(raw: dict[str, Any], cfg: "Config") -> None:
    C = _mod()
    summ = raw.get("summarize")
    if not isinstance(summ, dict):
        return
    C._apply_config_table(
        summ,
        cfg,
        [
            ("prompt_template", "summarize_prompt_template", lambda v: str(v).strip()),
            (
                "max_context_chars",
                "summarize_max_context_chars",
                lambda v: max(1000, int(v)),
            ),
            (
                "tag",
                "summarize_tag",
                lambda v: str(v).strip() or "paperful-summary",
            ),
            (
                "ste_word_list_path",
                "ste_word_list_path",
                lambda v: Path(v).expanduser() if v else None,
            ),
            ("receipts", "summarize_receipts", bool),
        ],
    )
    if "dest" in summ:
        cfg.summarize_dest = C.parse_dest(str(summ["dest"]), key="[summarize].dest")
    if "order" in summ:
        cfg.summarize_order = C.parse_summarize_order(
            str(summ["order"]), key="[summarize].order"
        )
    if "style" in summ:
        cfg.summarize_style = C.parse_summarize_style(
            str(summ["style"]), key="[summarize].style"
        )
    if "ste_violation_policy" in summ:
        cfg.ste_violation_policy = C.parse_ste_violation_policy(
            str(summ["ste_violation_policy"]),
            key="[summarize].ste_violation_policy",
        )


def apply_synthesize(raw: dict[str, Any], cfg: "Config") -> None:
    C = _mod()
    synth = raw.get("synthesize")
    if not isinstance(synth, dict):
        return
    C._apply_config_table(
        synth,
        cfg,
        [
            (
                "prompt_template",
                "synthesize_prompt_template",
                lambda v: str(v).strip(),
            ),
            (
                "layout",
                "synthesize_layout",
                lambda v: C.parse_synthesize_layout(v, key="[synthesize].layout"),
            ),
            (
                "max_context_chars",
                "synthesize_max_context_chars",
                lambda v: max(1000, int(v)),
            ),
            (
                "tag",
                "synthesize_tag",
                lambda v: str(v).strip() or "paperful-report",
            ),
            ("timeout_s", "synthesize_timeout_s", float),
        ],
    )
    if "dest" in synth:
        cfg.synthesize_dest = C.parse_dest(str(synth["dest"]), key="[synthesize].dest")


def apply_fetch(raw: dict[str, Any], cfg: "Config") -> None:
    fetch = raw.get("fetch")
    if isinstance(fetch, dict) and "order" in fetch:
        cfg.fetch_order = _mod()._one_of(
            "[fetch].order", fetch["order"], ("policy", "list")
        )


def apply_scholar(raw: dict[str, Any], cfg: "Config") -> None:
    scholar_tbl = raw.get("scholar")
    if isinstance(scholar_tbl, dict) and "when" in scholar_tbl:
        cfg.scholar_when = _mod()._one_of(
            "[scholar].when", scholar_tbl["when"], ("auto", "phase", "interleave")
        )


def apply_serpapi(raw: dict[str, Any], cfg: "Config") -> None:
    _mod()._apply_config_table(
        raw.get("serpapi"),
        cfg,
        [
            ("enabled", "serpapi_enabled", bool),
            ("max_calls", "serpapi_max_calls", lambda v: max(0, int(v))),
        ],
    )


def apply_camofox(raw: dict[str, Any], cfg: "Config") -> None:
    _mod()._apply_config_table(
        raw.get("camofox"),
        cfg,
        [
            ("enabled", "camofox_enabled", bool),
            ("during_run", "camofox_during_run", bool),
            ("base_url", "camofox_base_url", lambda v: str(v).strip()),
            ("max_wall_s", "camofox_max_wall_s", float),
        ],
    )


def apply_grobid(raw: dict[str, Any], cfg: "Config") -> None:
    _mod()._apply_config_table(
        raw.get("grobid"),
        cfg,
        [
            ("enabled", "grobid_enabled", bool),
            ("base_url", "grobid_base_url", lambda v: str(v).strip()),
            ("timeout_s", "grobid_timeout_s", float),
            ("allow_remote", "grobid_allow_remote", bool),
            (
                "consolidate_header",
                "grobid_consolidate_header",
                lambda v: max(0, min(3, int(v))),
            ),
            (
                "consolidate_citations",
                "grobid_consolidate_citations",
                lambda v: max(0, min(2, int(v))),
            ),
        ],
    )


def apply_updates(raw: dict[str, Any], cfg: "Config") -> None:
    _mod()._apply_config_table(
        raw.get("updates"),
        cfg,
        [("check", "update_check", bool)],
    )


def apply_handoff(raw: dict[str, Any], cfg: "Config") -> None:
    handoff_tbl = raw.get("handoff")
    if isinstance(handoff_tbl, dict) and "scholar" in handoff_tbl:
        cfg.handoff_scholar = bool(handoff_tbl["scholar"])


def apply_request(raw: dict[str, Any], cfg: "Config") -> None:
    C = _mod()
    req = raw.get("request")
    if not isinstance(req, dict):
        return
    if "channels" in req:
        cfg.request_channels = C._one_of(
            "[request].channels",
            req["channels"],
            ("off", "rg", "email", "both", "rg_then_email_after_days"),
        )
    if "email_after_days" in req:
        cfg.request_email_after_days = max(0, int(req["email_after_days"]))


def apply_twenty(raw: dict[str, Any], cfg: "Config") -> None:
    _mod()._apply_config_table(
        raw.get("twenty"),
        cfg,
        [
            ("enabled", "twenty_enabled", bool),
            ("base_url", "twenty_base_url", lambda v: str(v).strip().rstrip("/")),
            ("lookup_on_preflight", "twenty_lookup_on_preflight", bool),
            ("retry_max", "twenty_retry_max", lambda v: max(0, int(v))),
            (
                "retry_base_seconds",
                "twenty_retry_base_seconds",
                lambda v: max(0.0, float(v)),
            ),
            (
                "min_interval_seconds",
                "twenty_min_interval_seconds",
                lambda v: max(0.0, float(v)),
            ),
            (
                "sync_note_title",
                "twenty_sync_note_title",
                lambda v: str(v).strip() or "Paperful",
            ),
            (
                "provenance_keyword",
                "twenty_provenance_keyword",
                lambda v: str(v).strip() or "paperful",
            ),
            ("fetch_listing_max", "twenty_fetch_listing_max", lambda v: max(0, int(v))),
            ("writeback_listings", "twenty_writeback_listings", bool),
        ],
    )


def apply_gaps(raw: dict[str, Any], cfg: "Config") -> None:
    gaps = raw.get("gaps")
    if not isinstance(gaps, dict):
        return
    if "handoff" in gaps:
        from .handoff import parse_handoff

        cfg.gaps_handoff = parse_handoff(str(gaps["handoff"]))
    if "downloads_dir" in gaps:
        cfg.gaps_downloads_dir = str(gaps["downloads_dir"]).strip()


def apply_inbox(raw: dict[str, Any], cfg: "Config") -> None:
    C = _mod()
    inbox = raw.get("inbox")
    if not isinstance(inbox, dict):
        return
    C._apply_config_table(
        inbox,
        cfg,
        [
            ("dir", "inbox_dir", lambda v: str(v).strip()),
            ("watch_after_handoff", "inbox_watch_after_handoff", bool),
            ("poll_seconds", "inbox_poll_seconds", lambda v: max(0.2, float(v))),
            ("settle_seconds", "inbox_settle_seconds", lambda v: max(0.0, float(v))),
            ("idle_seconds", "inbox_idle_seconds", lambda v: max(0.0, float(v))),
            (
                "quarantine_after_s",
                "inbox_quarantine_after_s",
                lambda v: max(0.0, float(v)),
            ),
            ("ocr_for_match", "inbox_ocr_for_match", bool),
            ("llm_match_min_confidence", "inbox_llm_match_min_confidence", C._clamp01),
            ("llm_auto_attach_min", "inbox_llm_auto_attach_min", C._clamp01),
            ("route_min_confidence", "inbox_route_min_confidence", C._clamp01),
            ("route_auto_min", "inbox_route_auto_min", C._clamp01),
            (
                "max_collections",
                "inbox_max_collections",
                lambda v: max(1, min(8, int(v))),
            ),
            (
                "uncategorised",
                "inbox_uncategorised",
                lambda v: str(v).strip() or "paperful_uncategorised",
            ),
            ("model", "inbox_model", lambda v: str(v).strip()),
            ("provider", "inbox_provider", lambda v: str(v).strip()),
            ("title_resolve", "inbox_title_resolve", bool),
            (
                "manager_metadata_s",
                "inbox_manager_metadata_s",
                lambda v: max(0.0, float(v)),
            ),
        ],
    )
    if "match" in inbox:
        cfg.inbox_match = C._one_of(
            "[inbox].match",
            inbox["match"],
            ("doi_only", "doi+title", "doi+title+ocr", "full"),
        )
    if "llm_match" in inbox:
        cfg.inbox_llm_match = C._one_of(
            "[inbox].llm_match",
            inbox["llm_match"],
            ("off", "when_thin", "always"),
        )
    if "create" in inbox:
        cfg.inbox_create = C._one_of(
            "[inbox].create",
            inbox["create"],
            ("attach_only", "create_gated", "create_auto"),
        )
    if "route" in inbox:
        cfg.inbox_route = C._one_of(
            "[inbox].route",
            inbox["route"],
            ("off", "gated", "auto"),
        )
    if "llm_route" in inbox:
        cfg.inbox_llm_route = C._one_of(
            "[inbox].llm_route",
            inbox["llm_route"],
            ("off", "when_thin", "always"),
        )
    if "content_route" in inbox:
        cfg.inbox_content_route = C._one_of(
            "[inbox].content_route",
            inbox["content_route"],
            ("off", "when_thin", "always"),
        )
    if "file_existing" in inbox:
        cfg.inbox_file_existing = C._one_of(
            "[inbox].file_existing",
            inbox["file_existing"],
            ("off", "gated", "auto"),
        )


def apply_htmlpdf(raw: dict[str, Any], cfg: "Config") -> None:
    C = _mod()
    htmlpdf = raw.get("htmlpdf")
    if not isinstance(htmlpdf, dict):
        return
    if "academic" in htmlpdf:
        cfg.htmlpdf_academic = C._one_of(
            "[htmlpdf].academic",
            htmlpdf["academic"],
            ("off", "gated", "auto"),
        )
    C._apply_config_table(
        htmlpdf,
        cfg,
        [
            ("upgrade", "htmlpdf_upgrade", bool),
            ("keep_snapshot", "htmlpdf_keep_snapshot", bool),
        ],
    )


def apply_ingest(raw: dict[str, Any], cfg: "Config") -> None:
    C = _mod()
    ingest = raw.get("ingest")
    if not isinstance(ingest, dict):
        return
    if "default_tags" in ingest:
        cfg.ingest_default_tags = C._snowball_strs(ingest["default_tags"])
    if "dedupe_scope" in ingest:
        cfg.ingest_dedupe_scope = C._one_of(
            "[ingest].dedupe_scope",
            ingest["dedupe_scope"],
            ("library", "collection"),
        )


def apply_playbooks(raw: dict[str, Any], cfg: "Config") -> None:
    C = _mod()
    learned = raw.get("playbooks")
    if not isinstance(learned, dict):
        return
    if "promote" in learned:
        cfg.playbooks_promote = C.parse_playbooks_promote(str(learned["promote"]))
    if "auto_min_hits" in learned:
        hits = int(learned["auto_min_hits"])
        if hits < 1:
            raise ValueError("[playbooks].auto_min_hits must be >= 1")
        cfg.playbooks_auto_min_hits = hits


def apply_mirror(raw: dict[str, Any], cfg: "Config") -> None:
    C = _mod()
    mirror = raw.get("mirror")
    if not isinstance(mirror, dict):
        return
    if "pdfs" in mirror:
        cfg.mirror_pdfs = C.parse_pdfs(str(mirror["pdfs"]))
    if "gone" in mirror:
        cfg.mirror_gone = C._one_of("[mirror].gone", mirror["gone"], ("mark", "trash"))
    if "refresh" in mirror:
        cfg.mirror_refresh = C._one_of(
            "[mirror].refresh", mirror["refresh"], ("auto", "manual")
        )


def apply_extension(raw: dict[str, Any], cfg: "Config") -> None:
    """``[extension]`` — Firefox capture. Does not change ``[mirror].refresh``."""
    block = raw.get("extension")
    if not isinstance(block, dict):
        return
    C = _mod()
    if "snapshot" in block:
        cfg.extension_snapshot = C._one_of(
            "[extension].snapshot", block["snapshot"], ("auto", "off")
        )
    if "collection" in block and str(block["collection"]).strip():
        cfg.extension_collection = str(block["collection"]).strip()
    if "drop" in block:
        cfg.extension_drop = str(block["drop"] or "").strip()
    if "concurrency" in block:
        try:
            n = int(block["concurrency"])
        except (TypeError, ValueError) as exc:
            raise ValueError("[extension].concurrency must be 1–4") from exc
        if n < 1 or n > 4:
            raise ValueError("[extension].concurrency must be 1–4")
        cfg.extension_concurrency = n


def apply_remarks(raw: dict[str, Any], cfg: "Config") -> None:
    remarks = raw.get("remarks")
    if isinstance(remarks, dict) and remarks.get("surface") not in (None, ""):
        cfg.remarks_surface = _mod().parse_remarks_surface(str(remarks["surface"]))


def apply_oa_honesty(raw: dict[str, Any], cfg: "Config") -> None:
    C = _mod()
    oa_honesty = raw.get("oa_honesty")
    if not isinstance(oa_honesty, dict):
        return
    if "stamp_fields" in oa_honesty:
        cfg.oa_honesty_stamp_fields = C._snowball_strs(oa_honesty["stamp_fields"])
    if "license_block" in oa_honesty:
        cfg.oa_honesty_license_block = C._snowball_strs(oa_honesty["license_block"])


def apply_exclude(raw: dict[str, Any], cfg: "Config") -> None:
    """Top-level ``[[exclude]]`` array — protect collection subtrees from writes."""
    if "exclude" not in raw:
        return
    from .exclude import parse_exclude_rules

    cfg.exclude_rules = parse_exclude_rules(raw.get("exclude"))


def apply_attachments(raw: dict[str, Any], cfg: "Config") -> None:
    _mod()._apply_config_table(
        raw.get("attachments"),
        cfg,
        [
            ("fix_broken", "attachments_fix_broken", bool),
            ("merge_files", "attachments_merge_files", bool),
            ("rename", "attachments_rename", bool),
            ("link", "attachments_link", bool),
        ],
    )


def apply_ocr(raw: dict[str, Any], cfg: "Config") -> None:
    _mod()._apply_config_table(
        raw.get("ocr"),
        cfg,
        [
            ("languages", "ocr_languages", lambda v: str(v).strip() or "eng"),
            ("timeout_s", "ocr_timeout_s", lambda v: max(1.0, float(v))),
            ("auto_ignore_failures", "ocr_auto_ignore_failures", bool),
        ],
    )


def apply_wiki(raw: dict[str, Any], cfg: "Config") -> None:
    C = _mod()
    wiki = raw.get("wiki")
    if not isinstance(wiki, dict):
        return
    C._apply_config_table(
        wiki,
        cfg,
        [
            ("auto_ingest", "wiki_auto_ingest", bool),
            ("from", "wiki_from", C.parse_wiki_from),
            ("concepts", "wiki_concepts", bool),
        ],
    )
    unknown = sorted(set(wiki) - {"auto_ingest", "from", "concepts"})
    if unknown:
        raise ValueError(f"[wiki] unknown keys: {', '.join(unknown)}")


def apply_rag(raw: dict[str, Any], cfg: "Config", source: Path) -> None:
    C = _mod()
    rag = raw.get("rag")
    if not isinstance(rag, dict):
        return
    C._apply_config_table(
        rag,
        cfg,
        [
            ("enabled", "rag_enabled", bool),
            ("auto_ingest", "rag_auto_ingest", bool),
            ("ocr", "rag_ocr", lambda v: C.parse_rag_ocr(str(v))),
            ("parser", "rag_parser", lambda v: C.parse_rag_parser(str(v))),
            (
                "liteparse_route",
                "rag_liteparse_route",
                lambda v: C.parse_rag_liteparse_route(str(v)),
            ),
            (
                "embed_provider",
                "rag_embed_provider",
                lambda v: C.parse_rag_embed_provider(str(v)),
            ),
            ("embed_base_url", "rag_embed_base_url", lambda v: str(v).strip()),
            ("embed_api_base", "rag_embed_api_base", lambda v: str(v).strip()),
            ("embed_batch_size", "rag_embed_batch_size", lambda v: max(1, int(v))),
            ("chunk_chars", "rag_chunk_chars", lambda v: max(200, int(v))),
            ("chunk_overlap", "rag_chunk_overlap", lambda v: max(0, int(v))),
            ("top_k", "rag_top_k", lambda v: max(1, int(v))),
            (
                "max_context_chars",
                "rag_max_context_chars",
                lambda v: max(1000, int(v)),
            ),
            ("hybrid", "rag_hybrid", bool),
            ("abstracts", "rag_abstracts", bool),
            ("model", "rag_model", lambda v: str(v).strip()),
            ("focus", "rag_focus", lambda v: C.parse_rag_focus(str(v))),
            ("dest", "rag_dest", lambda v: C.parse_dest(str(v), key="[rag].dest")),
            ("extract_questions_llm", "rag_extract_questions_llm", bool),
            ("ask_mode", "rag_ask_mode", lambda v: C.parse_rag_ask_mode(str(v))),
            (
                "max_chunks_per_item",
                "rag_max_chunks_per_item",
                lambda v: max(1, int(v)),
            ),
            ("overfetch", "rag_overfetch", lambda v: max(1, int(v))),
            ("evidence_k", "rag_evidence_k", lambda v: max(1, int(v))),
            (
                "answer_max_sources",
                "rag_answer_max_sources",
                lambda v: max(1, int(v)),
            ),
            (
                "relevance_cutoff",
                "rag_relevance_cutoff",
                lambda v: max(0, min(10, int(v))),
            ),
            ("summary_model", "rag_summary_model", lambda v: str(v).strip()),
            (
                "summary_concurrency",
                "rag_summary_concurrency",
                lambda v: max(1, int(v)),
            ),
            (
                "summary_length",
                "rag_summary_length",
                lambda v: str(v).strip() or "about 80 words",
            ),
            (
                "evidence_fallback",
                "rag_evidence_fallback",
                lambda v: C.parse_rag_evidence_fallback(str(v)),
            ),
            (
                "query_variants",
                "rag_query_variants",
                lambda v: max(1, min(4, int(v))),
            ),
            (
                "insufficient_retries",
                "rag_insufficient_retries",
                lambda v: max(0, min(2, int(v))),
            ),
            ("cite_hops", "rag_cite_hops", lambda v: max(0, min(2, int(v)))),
            ("cite_scope", "rag_cite_scope", lambda v: C.parse_rag_cite_scope(str(v))),
            (
                "mmr_lambda",
                "rag_mmr_lambda",
                lambda v: min(1.0, max(0.0, float(v))),
            ),
            (
                "context_neighbors",
                "rag_context_neighbors",
                lambda v: max(0, int(v)),
            ),
        ],
    )
    if "embed_model" in rag:
        model = str(rag["embed_model"]).strip()
        if not model:
            raise ValueError("config [rag].embed_model is empty")
        cfg.rag_embed_model = model
    if "prompt" in rag:
        cfg.rag_prompt = C._resolve_prompt_path(str(rag["prompt"]), source)
        if cfg.rag_prompt == "default":
            cfg.rag_prompt = ""
    cfg.rag_chunk_overlap = min(cfg.rag_chunk_overlap, cfg.rag_chunk_chars // 2)


def apply_extract_sections(raw: dict[str, Any], cfg: "Config", source: Path) -> None:
    C = _mod()
    table = raw.get("extract_sections")
    if not isinstance(table, dict):
        return
    C._apply_config_table(
        table,
        cfg,
        [
            ("llm", "extract_sections_llm", bool),
            ("raw_map", "extract_sections_raw_map", bool),
            (
                "max_field_chars",
                "extract_sections_max_field_chars",
                lambda v: max(500, int(v)),
            ),
        ],
    )
    if "headings" in table:
        cfg.extract_sections_headings = C._resolve_prompt_path(
            str(table["headings"]), source
        )
        if cfg.extract_sections_headings == "default":
            cfg.extract_sections_headings = ""
    if "fields" in table:
        cfg.extract_sections_fields = C._snowball_strs(table["fields"])


def apply_mendeley(raw: dict[str, Any], cfg: "Config") -> None:
    C = _mod()
    men = raw.get("mendeley")
    if not isinstance(men, dict):
        return
    C._apply_config_table(
        men,
        cfg,
        [
            ("client_id", "mendeley_client_id", lambda v: str(v).strip()),
            ("client_secret", "mendeley_client_secret", lambda v: str(v).strip()),
        ],
    )
    if "redirect_uri" in men and men["redirect_uri"]:
        cfg.mendeley_redirect_uri = str(men["redirect_uri"]).strip()


def apply_endnote(raw: dict[str, Any], cfg: "Config", source: Path) -> None:
    en = raw.get("endnote")
    if isinstance(en, dict) and en.get("library"):
        lib = Path(str(en["library"])).expanduser()
        if not lib.is_absolute():
            lib = (source.parent / lib).resolve()
        cfg.endnote_library = lib


def apply_openalex_store(raw: dict[str, Any], cfg: "Config") -> None:
    _mod()._apply_config_table(
        raw.get("openalex_store"),
        cfg,
        [
            (
                "backend",
                "openalex_store_backend",
                lambda v: str(v).strip().lower(),
            ),
            ("ssh_host", "openalex_store_ssh_host", lambda v: str(v).strip()),
            ("ssh_user", "openalex_store_ssh_user", lambda v: str(v).strip()),
            ("parquet_glob", "openalex_store_parquet_glob", lambda v: str(v).strip()),
            (
                "cites_index_glob",
                "openalex_store_cites_index_glob",
                lambda v: str(v).strip(),
            ),
            (
                "snapshot_date",
                "openalex_store_snapshot_date",
                lambda v: str(v).strip()[:10],
            ),
            (
                "duckdb_bin",
                "openalex_store_duckdb_bin",
                lambda v: str(v).strip() or "duckdb",
            ),
            ("timeout_s", "openalex_store_timeout_s", lambda v: max(1.0, float(v))),
            (
                "fail_limit",
                "openalex_store_fail_limit",
                lambda v: max(1, int(v)),
            ),
            (
                "build_timeout_s",
                "openalex_store_build_timeout_s",
                lambda v: max(60.0, float(v)),
            ),
        ],
    )


def apply_searxng(raw: dict[str, Any], cfg: "Config") -> None:
    searx = raw.get("searxng")
    if isinstance(searx, dict) and searx.get("base_url"):
        cfg.searxng_base_url = str(searx["base_url"]).strip().rstrip("/")


def apply_search(raw: dict[str, Any], cfg: "Config") -> None:
    block = raw.get("search")
    if not isinstance(block, dict):
        return
    if "max" in block:
        cfg.search_max = max(1, int(block["max"]))
    if "probe" in block:
        cfg.search_probe = bool(block["probe"])
    if "auto_hosts" in block:
        from .search.rank import parse_hosts

        cfg.search_auto_hosts = tuple(parse_hosts(block.get("auto_hosts")))
    if "gate" in block and str(block.get("gate") or "").strip():
        gate = str(block["gate"]).strip().lower()
        if gate not in {"dry-run", "auto", "approve-batch"}:
            raise ValueError("[search].gate must be dry-run, auto, or approve-batch")
        cfg.search_gate = gate


def apply_keepup(raw: dict[str, Any], cfg: "Config") -> None:
    keepup = raw.get("keepup")
    if not isinstance(keepup, dict):
        return
    if "interval_days" in keepup:
        cfg.keepup_interval_days = max(0, int(keepup["interval_days"]))


def apply_metrics(raw: dict[str, Any], cfg: "Config") -> None:
    C = _mod()
    section = raw.get("metrics")
    if not isinstance(section, dict):
        return
    C._apply_config_table(
        section,
        cfg,
        [
            ("stale_days", "metrics_stale_days", lambda v: max(0, int(v))),
            (
                "note_tag",
                "metrics_note_tag",
                lambda v: str(v).strip() or "paperful-metrics",
            ),
        ],
    )
    if "sources" in section:
        cfg.metrics_sources = C._snowball_strs(section["sources"])


def apply_precedent(raw: dict[str, Any], cfg: "Config") -> None:
    C = _mod()
    C._apply_config_table(
        raw.get("precedent"),
        cfg,
        [
            ("held_k", "precedent_held_k", lambda v: max(1, int(v))),
            ("public_k", "precedent_public_k", lambda v: max(1, int(v))),
            ("search_keywords", "precedent_search_keywords", bool),
        ],
    )


def _stuff_lane(value: Any) -> str:
    raw = str(value or "").strip().lower() or "manuscript"
    if raw not in ("manuscript", "outline"):
        raise ValueError(f"[stuff].lane {value!r} must be manuscript or outline")
    return raw


def apply_stuff(raw: dict[str, Any], cfg: "Config") -> None:
    C = _mod()
    C._apply_config_table(
        raw.get("stuff"),
        cfg,
        [
            ("k", "stuff_k", lambda v: max(1, int(v))),
            (
                "min_sentence_words",
                "stuff_min_sentence_words",
                lambda v: max(1, int(v)),
            ),
            ("min_query_words", "stuff_min_query_words", lambda v: max(1, int(v))),
            ("max_units", "stuff_max_units", lambda v: max(1, int(v))),
            ("lane", "stuff_lane", _stuff_lane),
        ],
    )


def apply_cite_support(raw: dict[str, Any], cfg: "Config") -> None:
    C = _mod()
    C._apply_config_table(
        raw.get("cite_support"),
        cfg,
        [
            ("nli", "cite_support_nli", bool),
        ],
    )


FACTORY_TOML_KEYS = frozenset(
    {
        "enabled",
        "cap",
        "max_candidates",
        "auto_apply",
        "preset",
        "admit",
        "grey",
        "grey_filetype",
        "hop_depth",
        "per_hop_limit",
        "per_hop_rank",
        "options",
        "write",
        "cite_insert",
        "plots",
        "gates",
        "hygiene",
        "ai_model",
        "forensics",
        "critic",
        "resume",
        "style",
        "csl",
        "lanes",
        "query_distill",
        "query_max",
        "options_attempts",
        "finish_profile",
        "declaration_detail",
        "declaration_scope",
        "finish_timeout_s",
        "cover_cap",
        "write_cover_cap",
        "write_per_key",
        "write_batch",
        "write_qa",
        "write_qa_max",
        "deepen",
        "ai_model_timeout_s",
        "critique_passes",
        "allow_synthetic_items",
        "collect_min_relevance",
    }
)


def _factory_gates(value: Any) -> str:
    if isinstance(value, list):
        parts = [str(v).strip().lower() for v in value if str(v).strip()]
        return ",".join(parts) if parts else "option"
    raw = str(value or "option").strip().lower() or "option"
    allowed = {"option", "corpus", "outline", "claims", "all", "none"}
    tokens = [p.strip() for p in raw.replace(" ", ",").split(",") if p.strip()]
    for tok in tokens:
        if tok not in allowed:
            raise ValueError(
                f"[factory].gates {value!r} must be option, corpus, outline, "
                "claims, all, none, or a comma list of those"
            )
    return ",".join(tokens) if tokens else "option"


def _factory_admit(value: Any) -> str:
    from .factory.schemas import admit_canonical, parse_admit

    if isinstance(value, list):
        parts = [str(v).strip().lower() for v in value if str(v).strip()]
        raw = ",".join(parts) if parts else "oa"
    else:
        raw = str(value or "oa").strip().lower() or "oa"
    return admit_canonical(parse_admit(raw))


def _factory_grey(value: Any) -> str:
    raw = str(value or "if_configured").strip().lower() or "if_configured"
    if raw not in ("if_configured", "off", "on"):
        raise ValueError("[factory].grey must be if_configured, off, or on")
    return raw


def _factory_grey_filetype(value: Any) -> str:
    from .search.rank import normalize_filetype

    kind = normalize_filetype(str(value or "both"))
    if kind not in {"pdf", "none", "both"}:
        raise ValueError("[factory].grey_filetype must be pdf, none, or both")
    return kind


def _factory_preset(value: Any) -> str:
    raw = str(value or "oa").strip().lower() or "oa"
    if raw not in ("oa", "eoi"):
        raise ValueError("[factory].preset must be oa or eoi")
    return raw


def _factory_cite_insert(value: Any) -> str:
    raw = str(value or "grounded").strip().lower() or "grounded"
    if raw != "grounded":
        raise ValueError("[factory].cite_insert must be grounded")
    return raw


def _factory_deepen(value: Any) -> str:
    raw = str(value or "unused").strip().lower() or "unused"
    if raw in {"false", "0", "no"}:
        raw = "off"
    if raw not in ("unused", "off"):
        raise ValueError("[factory].deepen must be unused or off")
    return raw


def _factory_query_distill(value: Any) -> str:
    raw = str(value or "auto").strip().lower() or "auto"
    if raw not in ("auto", "on", "off"):
        raise ValueError("[factory].query_distill must be auto, on, or off")
    return raw


def _factory_declaration_detail(value: Any) -> str:
    raw = str(value or "simple").strip().lower() or "simple"
    if raw not in ("simple", "complete"):
        raise ValueError("[factory].declaration_detail must be simple or complete")
    return raw


def _factory_declaration_scope(value: Any) -> str:
    raw = str(value or "").strip().lower()
    if raw in ("", "none", "off"):
        return ""
    if raw not in ("generative", "all"):
        raise ValueError(
            "[factory].declaration_scope must be empty, generative, or all"
        )
    return raw


def apply_factory(raw: dict[str, Any], cfg: "Config") -> None:
    section = raw.get("factory")
    if not isinstance(section, dict):
        return
    unknown = sorted(str(k) for k in section if k not in FACTORY_TOML_KEYS)
    if unknown:
        raise ValueError(f"[factory] unknown keys: {', '.join(unknown)}")
    if section.get("plots") is True:
        raise ValueError("[factory].plots true is a config error")
    if "cap" in section and int(section["cap"]) == 0:
        raise ValueError("[factory].cap 0 is a config error")
    C = _mod()
    C._apply_config_table(
        section,
        cfg,
        [
            ("enabled", "factory_enabled", bool),
            ("cap", "factory_cap", lambda v: max(1, int(v))),
            (
                "max_candidates",
                "factory_max_candidates",
                lambda v: max(1, int(v)),
            ),
            ("auto_apply", "factory_auto_apply", bool),
            ("preset", "factory_preset", _factory_preset),
            ("admit", "factory_admit", _factory_admit),
            ("grey", "factory_grey", _factory_grey),
            ("grey_filetype", "factory_grey_filetype", _factory_grey_filetype),
            ("hop_depth", "factory_hop_depth", lambda v: max(0, int(v))),
            (
                "per_hop_limit",
                "factory_per_hop_limit",
                lambda v: max(1, int(v)),
            ),
            (
                "per_hop_rank",
                "factory_per_hop_rank",
                C.parse_per_hop_rank,
            ),
            ("options", "factory_options", lambda v: max(2, int(v))),
            (
                "options_attempts",
                "factory_options_attempts",
                lambda v: max(1, int(v)),
            ),
            ("write", "factory_write", bool),
            ("cite_insert", "factory_cite_insert", _factory_cite_insert),
            ("plots", "factory_plots", bool),
            ("gates", "factory_gates", _factory_gates),
            ("hygiene", "factory_hygiene", bool),
            ("finish_profile", "factory_finish_profile", str),
            (
                "declaration_detail",
                "factory_declaration_detail",
                _factory_declaration_detail,
            ),
            (
                "declaration_scope",
                "factory_declaration_scope",
                _factory_declaration_scope,
            ),
            (
                "finish_timeout_s",
                "factory_finish_timeout_s",
                lambda v: max(0.0, float(v)),
            ),
            (
                "ai_model",
                "factory_ai_model",
                lambda v: str(v).strip().lower() or "if_available",
            ),
            (
                "forensics",
                "factory_forensics",
                lambda v: str(v).strip().lower() or "if_available",
            ),
            ("critic", "factory_critic", bool),
            ("resume", "factory_resume", bool),
            ("style", "factory_style", lambda v: str(v).strip()),
            (
                "csl",
                "factory_csl",
                lambda v: Path(str(v)).expanduser() if str(v).strip() else None,
            ),
            ("lanes", "factory_lanes", lambda v: str(v).strip() or "working"),
            ("query_distill", "factory_query_distill", _factory_query_distill),
            (
                "query_max",
                "factory_query_max",
                lambda v: max(1, min(8, int(v))),
            ),
            (
                "cover_cap",
                "factory_cover_cap",
                lambda v: max(0, int(v)),
            ),
            (
                "write_cover_cap",
                "factory_write_cover_cap",
                lambda v: max(1, int(v)),
            ),
            (
                "write_per_key",
                "factory_write_per_key",
                lambda v: max(1, int(v)),
            ),
            (
                "write_batch",
                "factory_write_batch",
                lambda v: max(1, int(v)),
            ),
            ("write_qa", "factory_write_qa", bool),
            (
                "write_qa_max",
                "factory_write_qa_max",
                lambda v: max(1, min(8, int(v))),
            ),
            ("deepen", "factory_deepen", _factory_deepen),
            (
                "ai_model_timeout_s",
                "factory_ai_model_timeout_s",
                lambda v: max(5.0, float(v)),
            ),
            (
                "critique_passes",
                "factory_critique_passes",
                lambda v: max(0, min(3, int(v))),
            ),
            ("allow_synthetic_items", "factory_allow_synthetic_items", bool),
            (
                "collect_min_relevance",
                "factory_collect_min_relevance",
                lambda v: max(0.0, min(1.0, float(v))),
            ),
        ],
    )


def _positive_int_tuple(raw: Any) -> tuple[int, ...]:
    if isinstance(raw, int):
        return (max(1, raw),)
    if isinstance(raw, str):
        parts = [part.strip() for part in raw.split(",") if part.strip()]
        return tuple(max(1, int(part)) for part in parts)
    if isinstance(raw, list):
        return tuple(max(1, int(part)) for part in raw)
    return ()


def apply_ui(raw: dict[str, Any], cfg: "Config") -> None:
    ui = raw.get("ui")
    if not isinstance(ui, dict):
        return
    C = _mod()
    default = cfg.ui_library_page_size
    sizes = cfg.ui_library_page_sizes
    if "library_page_size" in ui:
        default = max(1, int(ui["library_page_size"]))
    if "library_page_sizes" in ui:
        parsed = _positive_int_tuple(ui["library_page_sizes"])
        if parsed:
            sizes = parsed
    cfg.ui_library_page_size, cfg.ui_library_page_sizes = (
        C.normalize_ui_library_page_sizes(default, sizes)
    )
    mode = str(ui.get("attach_mode") or "").strip().lower()
    if mode in {"manual", "auto"}:
        cfg.ui_attach_mode = mode
    edit = str(ui.get("citation_map_edit") or "").strip().lower()
    if edit in {"sidebar", "popup", "both", "off"}:
        cfg.ui_citation_map_edit = edit
    if "citation_map_auto_search" in ui:
        cfg.ui_citation_map_auto_search = bool(ui["citation_map_auto_search"])
    remove = str(ui.get("citation_map_remove") or "").strip().lower()
    if remove in {"trash", "remove_from_collection"}:
        cfg.ui_citation_map_remove = remove
    network = str(ui.get("coauthor_network") or "").strip().lower()
    if network in {"on", "off"}:
        cfg.ui_coauthor_network = network
    web = str(ui.get("web_search") or "").strip().lower()
    if web in {"on", "off"}:
        cfg.ui_web_search = web


def apply_prompt_paths(cfg: "Config", source: Path) -> None:
    C = _mod()
    cfg.summarize_prompt_template = C._resolve_prompt_path(
        cfg.summarize_prompt_template, source
    )
    cfg.synthesize_prompt_template = C._resolve_prompt_path(
        cfg.synthesize_prompt_template, source
    )
    if cfg.peer_review_reviewers:
        cfg.peer_review_reviewers = tuple(
            C.PeerReviewer(
                id=row.id,
                model=row.model,
                prompt=C._resolve_prompt_path(row.prompt, source),
                max_tokens=row.max_tokens,
            )
            for row in cfg.peer_review_reviewers
        )
    if cfg.rewrite_specialists:
        from .rewrite_areas import RewriteArea

        cfg.rewrite_specialists = tuple(
            RewriteArea(
                id=row.id,
                model=row.model,
                prompt=C._resolve_prompt_path(row.prompt, source),
                codes=row.codes,
            )
            for row in cfg.rewrite_specialists
        )
    if cfg.ste_word_list_path is not None and not cfg.ste_word_list_path.is_absolute():
        cfg.ste_word_list_path = (source.parent / cfg.ste_word_list_path).resolve()
    if (
        cfg.peer_review_vale_config is not None
        and not cfg.peer_review_vale_config.is_absolute()
    ):
        cfg.peer_review_vale_config = (
            source.parent / cfg.peer_review_vale_config
        ).resolve()
