"""Configuration loading for paperful."""

from __future__ import annotations

import os
import sys
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from collections.abc import Callable
from typing import Any

from .exclude import ExcludeRule
from .rewrite_areas import RewriteArea
from .playbooks import (
    GreyPlaybook,
    load_pack_dir,
    merge_playbooks,
    playbook_from_dict,
)

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib


# Default Ollama ``num_predict`` for peer-review Markdown / JSON reviewers (~700 words).
PEER_REVIEW_REVIEWER_MAX_TOKENS = 2048


@dataclass(frozen=True)
class PeerReviewer:
    """One LLM reviewer for ``paperful peer-review --llm``."""

    id: str
    model: str = ""  # empty → [llm].model
    prompt: str = "default"  # default builtin JSON prompt, or a path
    max_tokens: int = PEER_REVIEW_REVIEWER_MAX_TOKENS  # Ollama num_predict; 0 → omit


# Sci-Hub is opt-in (legal grey zone in some jurisdictions). Add "scihub" to
# `sources` or pass --scihub; it is not in the default list.
# Google Scholar is also opt-in: CAPTCHA / session login ambers first-run doctor
# when it sits in the default list. Add "scholar" to `sources` when you want it.
DEFAULT_SOURCES = [
    "unpaywall",
    "openalex",
    "arxiv",
    "biorxiv",
    "europepmc",
    "semanticscholar",
    "core",
    "openaire",
    "direct",
    "ezproxy",
    "htmlpdf",
]
# Open access + campus EZProxy only (no Scholar, no Sci-Hub) — suitable for EOI / policy-sensitive runs.
# Same list as DEFAULT_SOURCES today: Scholar and Sci-Hub are already opt-in.
EOI_SOURCES = [
    "unpaywall",
    "openalex",
    "arxiv",
    "biorxiv",
    "europepmc",
    "semanticscholar",
    "core",
    "openaire",
    "direct",
    "ezproxy",
    "htmlpdf",
]
# No campus login. Drops ezproxy; htmlpdf stays (it does not need EZProxy).
OA_SOURCES = [name for name in DEFAULT_SOURCES if name != "ezproxy"]
SOURCE_PRESETS: dict[str, list[str]] = {"eoi": EOI_SOURCES, "oa": OA_SOURCES}
KNOWN_MANAGERS = ("zotero", "mendeley", "endnote")
DEFAULT_MIRRORS = [
    "sci-hub.ru",
    "sci-hub.ren",
    "sci-hub.box",
    "sci-hub.se",
    "sci-hub.st",
]
SCIHUB_DISCLAIMER = (
    "Sci-Hub occupies a legal grey zone in some jurisdictions. "
    "You are responsible for complying with the laws that apply to you. "
    "The authors and distributors of this tool do not encourage copyright infringement."
)
RECOVER_DISCLAIMER = (
    "Browser recovery is experimental. You are responsible for publisher terms "
    "and applicable law. Page content may be sent to a remote LLM; using a local "
    "LLM does not send page content off this machine."
)
CAMOFOX_DISCLAIMER = (
    "Camofox recovery is experimental and opt-in. It uses a separate Camoufox "
    "browser (not the vault Chromium SSO profile). You are responsible for "
    "publisher terms and applicable law. This is not a Cloudflare-bypass product."
)
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


@dataclass
class Config:
    email: str = ""
    out_dir: Path = Path("out")
    state_dir: Path = Path("state")
    manager: str = "zotero"
    mendeley_client_id: str = ""
    mendeley_client_secret: str = ""
    mendeley_redirect_uri: str = "http://127.0.0.1:8765/callback"
    endnote_library: Path | None = None
    sources: list[str] = field(default_factory=lambda: list(DEFAULT_SOURCES))
    scihub_mirrors: list[str] = field(default_factory=lambda: list(DEFAULT_MIRRORS))
    delay_scihub_s: tuple[float, float] = (3.0, 8.0)
    concurrency_oa: int = 4
    min_pdf_bytes: int = 10_000
    # One-page density gate: soft-reject sparse stubs; hold dense one-pagers for admit.
    gate_short_pdfs: bool = True
    short_pdf_min_words: int = 200
    crossref_min_score: float = 0.90
    doi_suspect_score: float = 0.70
    verify_doi: bool = True
    core_api_key: str = ""
    attach: bool = True
    app_name: str = "paperful"
    mirror_failures_before_skip: int = 3
    source_routing: bool = (
        True  # skip sources that look inapplicable from item metadata
    )
    fetch_order: str = "policy"  # policy | list
    scholar_when: str = "auto"  # auto | phase | interleave
    serpapi_enabled: bool = False
    serpapi_max_calls: int = 20  # 0 = no cap; counts paid Scholar searches this run
    camofox_enabled: bool = False
    camofox_during_run: bool = True
    camofox_base_url: str = "http://127.0.0.1:9377"
    camofox_max_wall_s: float = 90.0
    # External GROBID sidecar for structured PDF sections. Off by default.
    grobid_enabled: bool = False
    grobid_base_url: str = "http://127.0.0.1:8070"
    grobid_timeout_s: float = 120.0
    grobid_allow_remote: bool = False
    grobid_consolidate_header: int = 0
    grobid_consolidate_citations: int = 0
    # Opt-in PyPI update notice (doctor only; no telemetry). Off by default.
    update_check: bool = False
    handoff_scholar: bool = True
    request_channels: str = "off"  # off | rg | email | both | rg_then_email_after_days
    request_email_after_days: int = 14
    request_rg_override: bool | None = None
    twenty_enabled: bool = False
    twenty_base_url: str = ""
    twenty_lookup_on_preflight: bool = False
    twenty_retry_max: int = 8
    twenty_retry_base_seconds: float = 1.0
    twenty_min_interval_seconds: float = 0.15
    twenty_sync_note_title: str = "Paperful"
    twenty_provenance_keyword: str = "paperful"
    twenty_fetch_listing_max: int = 20
    twenty_writeback_listings: bool = False
    circuit_breaker_threshold: int = (
        3  # captcha/block failures before a source pauses, then one probe
    )
    user_agent: str = USER_AGENT
    # Campus EZProxy. Empty base disables the source.
    ezproxy_base: str = ""
    # After a run, pause on a TTY to re-login and retry session-expired items.
    ezproxy_relogin: bool = True
    ezproxy_cookies: Path | None = (
        None  # Netscape cookies.txt; default state/ezproxy-cookies.txt
    )
    scholar_cookies: Path | None = (
        None  # Netscape cookies.txt; default state/scholar-cookies.txt
    )
    # Grey-lit PDF playbooks: builtin ocean/gov pack + optional dir packs + [[grey_playbooks]].
    grey_playbooks_builtin: bool = True
    grey_playbooks_dir: Path | None = None
    grey_playbooks: list[GreyPlaybook] = field(default_factory=list)
    # Hand-curated collection protection: [[exclude]] rules (see paperful.exclude).
    exclude_rules: tuple[ExcludeRule, ...] = ()
    config_path: Path | None = None
    # Learned publisher recipes: gated logs wins; auto writes packs/learned.toml.
    playbooks_promote: str = "gated"  # gated | auto
    playbooks_auto_min_hits: int = 2
    # Named run configs from [profiles.*]. Not grey-lit playbooks.
    run_profiles: dict[str, dict[str, Any]] = field(default_factory=dict)
    # LLM (local-first Ollama; LiteLLM optional via paperful[llm])
    llm_enabled: bool = False
    llm_provider: str = "ollama"  # ollama | litellm
    llm_model: str = "qwen2.5:7b"
    llm_base_url: str = "http://127.0.0.1:11434"
    llm_api_base: str = ""
    llm_allow_remote: bool = False
    llm_timeout_s: float = 120.0
    llm_max_num_ctx: int = 32_768
    mirror_pdfs: str = "all"  # all | lazy | none
    mirror_gone: str = "mark"  # mark | trash: an item that left the library
    mirror_refresh: str = "auto"  # auto | manual: refresh before a command reads
    # Firefox capture. Independent of [mirror].refresh.
    extension_snapshot: str = "auto"  # auto | off: refresh out/ once before a capture
    extension_collection: str = "Capture"
    extension_drop: str = ""  # empty → inbox dir, else state/capture/drop
    extension_concurrency: int = 2
    browser_agent_max_steps: int = 20
    browser_agent_max_wall_s: float = 300.0
    browser_agent_model: str = ""
    browser_agent_fallback_model: str = ""
    browser_agent_during_run: bool = True
    browser_agent_use_vision: bool = False
    browser_agent_use_thinking: bool = True
    fix_metadata_llm_title: bool = False
    lint_llm_pdf_match: bool = False
    lint_llm_pdf_match_min_confidence: float = 0.6
    screen_detectors: tuple[str, ...] = (
        "retracted",
        "withdrawn",
        "expression_of_concern",
        "pubpeer",
        "tortured",
        "scigen",
        "mathgen",
        "suspect",
    )
    screen_tortured_min: int = 5
    screen_pubpeer: bool = False
    screen_fingerprint_max_age_days: int = 14
    screen_fingerprint_dir: Path | None = None
    screen_tag: str = "paperful-pps"
    peer_review_llm: bool = False
    peer_review_lanes: tuple[str, ...] = ()
    peer_review_tag: str = "paperful-peer-review"
    peer_review_overlap_top_k: int = 40
    peer_review_overlap_n_min: int = 6
    peer_review_overlap_n_max: int = 12
    peer_review_overlap_df_max: int = 0  # 0 → auto from corpus size
    peer_review_cite_age_years: int = 10
    peer_review_max_context_chars: int = 24_000
    peer_review_ai_model: bool = False
    peer_review_discourse: bool = True
    peer_review_vale: bool = False
    peer_review_vale_config: Path | None = None
    peer_review_vale_min_alert_level: str = "suggestion"
    peer_review_vale_timeout_s: float = 60.0
    peer_review_forensics: bool = False
    peer_review_forensics_timeout_s: float = 300.0
    peer_review_glossary: bool = True
    peer_review_glossary_dir: Path | None = None  # None → state_dir / "glossary"
    peer_review_glossary_similarity_min: float = 0.88
    peer_review_advanced: bool = False
    peer_review_advanced_max_rounds: int = 4
    peer_review_advanced_max_workers: int = 4
    peer_review_advanced_max_comments: int = 12
    peer_review_advanced_refine: bool = True
    peer_review_advanced_timeout_s: float = 0.0  # 0 → max(llm.timeout_s, 600)
    peer_review_context_timeout_s: float = 0.0  # 0 → max(llm.timeout_s, 600)
    peer_review_context_max_comments: int = 12
    peer_review_context_max_hits: int = 8
    peer_review_adversary_max_comments: int = 12
    peer_review_discipline_max_comments: int = 12
    peer_review_outline_max_comments: int = 12
    peer_review_claims_max: int = 8
    peer_review_claims_max_comments: int = 16
    peer_review_claims_timeout_s: float = 0.0  # 0 → [llm].timeout_s
    peer_review_claims_cite_max_sources: int = 3
    peer_review_verify_timeout_s: float = 0.0  # 0 → max(llm.timeout_s, 600)
    peer_review_verify_max_comments: int = 16
    peer_review_verify_max_segments: int = 8
    peer_review_advanced_aspects: tuple[str, ...] = ()
    peer_review_reviewers: tuple[PeerReviewer, ...] = ()
    rewrite_areas: tuple[str, ...] = ("style",)
    rewrite_outputs: tuple[str, ...] = ("edits", "tracked")
    rewrite_comments: str = "off"
    rewrite_max_edits: int = 80
    rewrite_timeout_s: float = 0.0
    rewrite_openxml_audit: bool = False
    rewrite_openxml_audit_policy: str = "warn"  # warn | fail
    rewrite_sanitize: bool = True
    rewrite_sanitize_invisible: bool = True
    rewrite_sanitize_c2pa: bool = True
    rewrite_sanitize_trackers: bool = True
    rewrite_tracker_scope: str = "edited"  # edited | all
    rewrite_tracker_rate: float = 0.08
    rewrite_tracker_prose: bool = True
    rewrite_facts_worklog: bool = True
    rewrite_tell_regression: bool = True
    rewrite_critic: bool = False
    rewrite_stock_comments: bool = True
    rewrite_specialists: tuple[RewriteArea, ...] = ()
    summarize_prompt_template: str = "default"
    summarize_max_context_chars: int = 24_000
    summarize_tag: str = "paperful-summary"
    summarize_dest: str = "both"  # disk | zotero | both
    summarize_order: str = "library"  # library | newest | oldest
    summarize_style: str = "plain"  # plain | ste
    summarize_receipts: bool = False
    ste_violation_policy: str = "warn"  # warn | fail
    ste_word_list_path: Path | None = None
    synthesize_prompt_template: str = "default"
    synthesize_layout: str = "default"  # default | conflict | review
    synthesize_max_context_chars: int = 24_000
    synthesize_tag: str = "paperful-report"
    synthesize_dest: str = "both"  # disk | zotero | both
    synthesize_timeout_s: float = 0.0  # 0 → max(llm.timeout_s, 300)
    gaps_handoff: str = "list"  # list | tabs | walk | watch
    gaps_downloads_dir: str = ""  # empty → ~/Downloads
    # PDF drop folder for handoff watch / `paperful inbox` (not snowball inbox.jsonl).
    inbox_dir: str = ""  # empty → feature off
    inbox_watch_after_handoff: bool = True
    inbox_poll_seconds: float = 2.0
    inbox_settle_seconds: float = 1.5
    inbox_idle_seconds: float = 0.0  # 0 → wait forever (Ctrl+C)
    inbox_match: str = "doi_only"  # doi_only | doi+title | doi+title+ocr | full
    inbox_quarantine_after_s: float = 0.0  # 0 → unmatched immediately
    inbox_ocr_for_match: bool = False
    inbox_llm_match: str = "off"  # off | when_thin | always
    inbox_llm_match_min_confidence: float = 0.75
    inbox_llm_auto_attach_min: float = 0.92
    inbox_model: str = ""
    inbox_provider: str = ""
    inbox_create: str = "attach_only"  # attach_only | create_gated | create_auto
    inbox_route: str = "off"  # off | gated | auto
    inbox_llm_route: str = "off"  # off | when_thin | always
    inbox_content_route: str = "off"  # off | when_thin | always
    inbox_file_existing: str = "off"  # off | gated | auto
    inbox_max_collections: int = 1  # 1 = unique winner; item may join up to this many
    inbox_uncategorised: str = "paperful_uncategorised"
    inbox_route_min_confidence: float = 0.75
    inbox_route_auto_min: float = 0.92
    inbox_title_resolve: bool = False
    inbox_manager_metadata_s: float = 0.0
    # Academic HTML→PDF. off leaves journals alone. gated writes a proposal.
    htmlpdf_academic: str = "off"  # off | gated | auto
    htmlpdf_upgrade: bool = False  # run retries snapshot-only items
    htmlpdf_keep_snapshot: bool = False  # leave the print beside a native PDF
    ingest_default_tags: tuple[str, ...] = ()
    ingest_dedupe_scope: str = "library"
    snowball_enabled: bool = False
    snowball_max_candidates: int = 200
    snowball_per_hop_limit: int = 50
    snowball_per_hop_rank: str = "most-cited"  # most-cited | least-cited | random
    snowball_prioritize: str = "popular"  # popular | recency | historical
    snowball_depth: int = 1
    snowball_direction: str = "refs+keywords"
    snowball_keyword_limit: int = 3
    snowball_keyword_hop_limit: int = 50
    snowball_keyword_min_score: float = 0.0
    snowball_search_keywords: bool = True
    snowball_gate: str = "dry-run"
    snowball_target_collection: str = ""
    snowball_fetch_pdfs: str = "off"  # off | fast | full
    snowball_dedupe_scope: str = "library"  # library | collection | none
    snowball_tag_prefix: str = "paperful-snowball"
    snowball_default_tags: tuple[str, ...] = ()
    snowball_types: tuple[str, ...] = ()
    snowball_study_designs: tuple[str, ...] = ()
    snowball_listed_in: tuple[str, ...] = ()
    # Citation-map literature categories (OpenAlex study designs + user rules).
    snowball_map_categories: tuple[str, ...] = (
        "evidence-synthesis",
        "trials",
        "clinical-trials",
        "observational",
        "case-reports",
        "protocols",
        "narrative-reviews",
        "preprints",
        "books",
        "commentary",
    )
    snowball_map_category_defs: tuple[dict[str, Any], ...] = ()
    snowball_oa_only: bool = False
    # Opt-in OpenAlex snapshot store. Empty backend = API only.
    openalex_store_backend: str = ""  # ssh_duckdb | local_duckdb | (later http)
    openalex_store_ssh_host: str = ""
    openalex_store_ssh_user: str = ""
    openalex_store_parquet_glob: str = ""
    openalex_store_cites_index_glob: str = ""
    openalex_store_snapshot_date: str = ""  # YYYY-MM-DD of the full snapshot loaded
    openalex_store_duckdb_bin: str = "duckdb"
    openalex_store_timeout_s: float = 120.0
    openalex_store_fail_limit: int = 3
    openalex_store_build_timeout_s: float = 7200.0
    snowball_venue_include: tuple[str, ...] = ()
    snowball_venue_exclude: tuple[str, ...] = ()
    snowball_languages: tuple[str, ...] = ()
    snowball_min_seed_citations: int = 0
    snowball_note_provenance: bool = True
    snowball_backends: tuple[str, ...] = (
        "openalex",
        "crossref",
        "semanticscholar",
        "orcid",
        "europepmc",
        "pdf",
    )
    snowball_approve_each_max: int = 20
    snowball_hybrid_seeds: int = 5
    snowball_refine: bool = False
    snowball_dedupe_after: str = "off"  # off | classify | apply
    snowball_author_site_preflight: bool = False
    snowball_author_site_max_authors: int = 15
    snowball_author_site_max_queries: int = 20
    # ORCID snowball: off = only explicit --doi / seed-queue DOIs (no full public ORCID list,
    # no OpenAlex ``works_by_author_orcid`` corpus dump).
    snowball_orcid_public_works: bool = False
    snowball_orcid_author_works: bool = False
    # Hop ≥ 1 rows from a keyword seed need keyword/ref/seed overlap (see rank.py).
    snowball_hop_min_overlap: int = 1
    # gate auto aborts when more than this many new parents would be created (0 = off).
    snowball_auto_apply_max: int = 0
    # Saturation stop. off keeps the one-shot hop caps.
    snowball_stop_rule: str = (
        "off"  # off | marginal_yield | asymptotic_coverage | budget | any
    )
    snowball_stop_eps: float = 0.01
    snowball_stop_k: int = 2
    snowball_stop_tau: float = 0.95
    snowball_stop_min_points: int = 4
    snowball_stop_max_screened: int = 0
    # Alert loop / collection digest cadence (days). 0 = every keepup run.
    keepup_interval_days: int = 7
    # ``paperful metrics refresh``: skip cache rows newer than this (0 = always fetch).
    metrics_stale_days: int = 30
    metrics_sources: tuple[str, ...] = ("openalex", "crossref")
    metrics_note_tag: str = "paperful-metrics"
    # `paperful precedent`: held RAG passages + OpenAlex public metadata.
    precedent_held_k: int = 10
    precedent_public_k: int = 25
    precedent_search_keywords: bool = True
    # `paperful stuff`: extra library cites per sentence / outline section.
    stuff_k: int = 3
    stuff_min_sentence_words: int = 8
    stuff_min_query_words: int = 4
    stuff_max_units: int = 200
    stuff_lane: str = "manuscript"  # manuscript | outline
    # Per-cite TRACE always; local NLI extra off even if installed.
    cite_support_nli: bool = False
    # `paperful factory`: off until the operator sets enabled.
    factory_enabled: bool = False
    factory_cap: int = 100
    factory_max_candidates: int | None = None
    factory_auto_apply: bool = True
    factory_preset: str = "oa"
    factory_admit: str = "oa"
    factory_grey: str = "if_configured"
    factory_hop_depth: int = 1
    factory_per_hop_limit: int = 3
    factory_per_hop_rank: str = "most-cited"
    factory_options: int = 3
    factory_options_attempts: int = 3
    factory_write: bool = True
    factory_cite_insert: str = "grounded"
    factory_plots: bool = False
    factory_gates: str = "option"
    factory_hygiene: bool = True
    factory_finish_profile: str = "full"  # full | light
    factory_declaration_detail: str = "simple"  # simple | complete
    factory_declaration_scope: str = ""  # "" | generative | all
    factory_finish_timeout_s: float = 0  # 0 = max(llm_timeout_s, 600)
    factory_ai_model: str = "if_available"
    factory_forensics: str = "if_available"
    factory_critic: bool = True
    factory_resume: bool = True
    factory_style: str = ""
    factory_csl: Path | None = None
    factory_lanes: str = "working"
    factory_query_distill: str = "auto"  # auto | on | off
    factory_query_max: int = 6
    factory_cover_cap: int = 0  # 0 = auto (100 keys when the shelf is large)
    factory_write_cover_cap: int = 24
    factory_write_per_key: int = 3
    factory_write_batch: int = 4
    factory_write_qa: bool = True
    factory_write_qa_max: int = 4
    factory_deepen: str = "unused"  # unused | off
    factory_ai_model_timeout_s: float = 90.0
    factory_critique_passes: int = 0  # 0 = auto (1 when >=5000 words, else 2)
    factory_allow_synthetic_items: bool = False
    factory_collect_min_relevance: float = 0.25
    searxng_base_url: str = ""
    # `paperful search` / Discover Web. CLI --max / --probe override when set.
    search_max: int = 20
    search_probe: bool = True
    search_auto_hosts: tuple[str, ...] = ()
    search_gate: str = "dry-run"  # dry-run | auto | approve-batch
    factory_grey_filetype: str = "both"
    snowball_web: bool = False
    # Where plain-language lines are written. note | tag | off.
    remarks_surface: str = "note"
    oa_honesty_stamp_fields: tuple[str, ...] = ("license", "oa_status", "version")
    oa_honesty_license_block: tuple[str, ...] = ()
    # OCRmyPDF text layer for scanned PDFs. languages is a Tesseract -l list.
    ocr_languages: str = "eng"
    ocr_timeout_s: float = 600.0
    ocr_auto_ignore_failures: bool = True
    # Library index for `paperful rag` / `paperful ask`. Reads the mirror only.
    rag_enabled: bool = False
    rag_auto_ingest: bool = (
        False  # index new PDFs after run / attach / inbox / snapshot / ocr
    )
    wiki_auto_ingest: bool = False
    wiki_from: tuple[str, ...] = ("ask", "summarize", "digest", "factory")
    wiki_concepts: bool = True
    rag_ocr: str = "auto"  # auto | off. auto rewrites scanned PDFs under out/
    rag_parser: str = "light"  # light | docling | grobid | liteparse | hybrid
    rag_liteparse_route: str = "all"  # all | tables | ocr; hybrid only
    rag_embed_provider: str = "ollama"  # ollama | litellm
    rag_embed_model: str = "nomic-embed-text"
    rag_embed_base_url: str = ""  # empty → llm.base_url
    rag_embed_api_base: str = ""  # empty → llm.api_base
    rag_embed_batch_size: int = 32
    rag_chunk_chars: int = 2048
    rag_chunk_overlap: int = 256
    rag_top_k: int = 10
    rag_max_context_chars: int = 24_000
    rag_hybrid: bool = True  # vector + full-text; falls back to vector only
    rag_abstracts: bool = True  # index the abstract when an item has no readable PDF
    rag_model: str = ""  # chat model for `ask`; empty → llm.model
    rag_focus: str = (
        "default"  # default | questions | gaps | methods | answered | conflict
    )
    rag_prompt: str = ""  # custom system prompt file for ask; empty → focus preset
    rag_dest: str = "disk"  # disk | zotero | both — batch note writes (needs --apply)
    rag_extract_questions_llm: bool = False  # LLM lane for `rag questions`
    rag_ask_mode: str = "simple"  # simple | advanced — per-run --ask-mode overrides
    rag_max_chunks_per_item: int = 3
    rag_overfetch: int = 3
    rag_evidence_k: int = 8  # advanced: candidate pool (simple uses top_k)
    rag_answer_max_sources: int = 5
    rag_relevance_cutoff: int = 1  # inclusive; 0 still drops "not applicable"
    rag_summary_model: str = ""  # empty → rag.model or llm.model
    rag_summary_concurrency: int = 2
    rag_summary_length: str = "about 80 words"
    rag_evidence_fallback: str = "raw"  # raw | drop
    rag_query_variants: int = 1  # advanced; 2–4 multi-query fusion
    rag_insufficient_retries: int = 0
    rag_cite_hops: int = 0
    rag_cite_scope: str = "scope"  # scope | library
    rag_mmr_lambda: float = 1.0  # 1.0 = off; below 1 diversity rerank
    rag_context_neighbors: int = 0
    # Structured IMRaD section extract (`extract-sections`).
    extract_sections_llm: bool = False
    extract_sections_headings: str = (
        ""  # extra synonym TOML; also state/section-headings.toml
    )
    extract_sections_fields: tuple[str, ...] = (
        "abstract",
        "conclusion",
        "methodology",
        "research_questions",
    )
    extract_sections_raw_map: bool = True
    extract_sections_max_field_chars: int = 20_000
    # Workbench Library item table (server-rendered pagination).
    ui_library_page_size: int = 50
    ui_library_page_sizes: tuple[int, ...] = (25, 50, 100, 200)
    # Workbench Grab: "manual" leaves PDFs in out/ until Attach; "auto" writes
    # them when the library supports it (Zotero 10+). CLI `attach` is separate.
    ui_attach_mode: str = "auto"
    # Discover citation map library panel: sidebar | popup | both | off.
    ui_citation_map_edit: str = "both"
    # After Add to library from the map, also enqueue Find PDF.
    ui_citation_map_auto_search: bool = False
    # Remove from library: trash (default). remove_from_collection reserved.
    ui_citation_map_remove: str = "trash"
    # Discover People tab co-author network panel.
    ui_coauthor_network: str = "on"
    # Discover Web tab (SearXNG grey search).
    ui_web_search: str = "on"
    # Attachment hygiene. Off until `paperful attachments --apply`.
    attachments_fix_broken: bool = False
    attachments_merge_files: bool = False
    attachments_rename: bool = False
    attachments_link: bool = False

    def __post_init__(self) -> None:
        # Resolve pack+user once so Config() in tests gets the builtin examples.
        if not self.grey_playbooks and self.grey_playbooks_builtin:
            self.grey_playbooks = merge_playbooks(True, ())

    @property
    def delay_serial_s(self) -> tuple[float, float]:
        """Pause window for serial vault / Sci-Hub fetches. Same bytes as delay_scihub_s."""
        return self.delay_scihub_s

    @property
    def manifest_path(self) -> Path:
        return self.state_dir / "manifest.jsonl"

    @property
    def patches_path(self) -> Path:
        return self.state_dir / "metadata-patches.jsonl"

    @property
    def dedupe_applied_path(self) -> Path:
        return self.state_dir / "dedupe-applied.jsonl"

    @property
    def versions_applied_path(self) -> Path:
        return self.state_dir / "versions-applied.jsonl"

    @property
    def ocr_ignore_path(self) -> Path:
        return self.state_dir / "ocr-ignore.jsonl"

    @property
    def summarize_skip_path(self) -> Path:
        """JSONL of items summarize should not retry (no PDF text, etc.)."""
        return self.state_dir / "summarize-skip.jsonl"

    @property
    def summarize_miss_path(self) -> Path:
        """Human miss digest for overnight / morning triage."""
        return self.state_dir / "summarize-miss.md"

    @property
    def pdf_cache_dir(self) -> Path:
        return self.state_dir / "pdf-cache"

    @property
    def local_key_path(self) -> Path:
        return self.state_dir / "zotero-local-api-key.json"

    @property
    def ezproxy_cookie_path(self) -> Path:
        return self.ezproxy_cookies or (self.state_dir / "ezproxy-cookies.txt")

    @property
    def scholar_cookie_path(self) -> Path:
        return self.scholar_cookies or (self.state_dir / "scholar-cookies.txt")

    @property
    def summaries_dir(self) -> Path:
        return self.state_dir / "summaries"

    @property
    def wiki_dir(self) -> Path:
        return self.state_dir / "wiki"

    @property
    def reports_dir(self) -> Path:
        return self.state_dir / "reports"

    @property
    def rag_dir(self) -> Path:
        return self.state_dir / "rag"

    @property
    def sections_dir(self) -> Path:
        return self.state_dir / "sections"

    @property
    def evidence_dir(self) -> Path:
        return self.state_dir / "evidence"

    @property
    def peer_reviews_dir(self) -> Path:
        return self.state_dir / "peer-reviews"

    @property
    def rewrites_dir(self) -> Path:
        return self.state_dir / "rewrites"

    @property
    def glossary_dir(self) -> Path:
        raw = self.peer_review_glossary_dir
        if raw is None:
            return self.state_dir / "glossary"
        if raw.is_absolute():
            return raw
        return (self.state_dir / raw).resolve()

    @property
    def inbox_path(self) -> Path | None:
        """Resolved PDF drop folder, or None when ``[inbox].dir`` is unset."""
        raw = (self.inbox_dir or "").strip()
        if not raw:
            return None
        return Path(raw).expanduser()

    @property
    def inbox_seen_path(self) -> Path:
        return self.state_dir / "inbox-seen.jsonl"

    @property
    def inbox_holds_path(self) -> Path:
        return self.state_dir / "inbox-holds.json"

    @property
    def inbox_proposals_dir(self) -> Path:
        return self.state_dir / "inbox" / "proposals"

    @property
    def htmlpdf_proposals_dir(self) -> Path:
        return self.state_dir / "htmlpdf" / "proposals"

    @property
    def author_requests_path(self) -> Path:
        return self.state_dir / "author-requests.jsonl"

    @property
    def author_contacts_dir(self) -> Path:
        return self.state_dir / "author-contacts"

    def effective_synthesize_timeout(self) -> float:
        if self.synthesize_timeout_s > 0:
            return self.synthesize_timeout_s
        return max(self.llm_timeout_s, 300.0)


def _candidate_paths(explicit: Path | None) -> list[Path]:
    if explicit:
        return [explicit]
    here = Path(__file__).resolve().parent.parent
    return [
        Path.cwd() / "config.toml",
        here / "config.toml",
        Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        / "paperful"
        / "config.toml",
    ]


def load_config(path: Path | None = None) -> Config:
    """Load config.toml from an explicit path or the usual locations; defaults otherwise."""
    for candidate in _candidate_paths(path):
        if candidate.is_file():
            with candidate.open("rb") as fh:
                raw: dict[str, Any] = tomllib.load(fh)
            return _from_dict(raw, candidate)
    if path is not None:
        raise FileNotFoundError(path)
    return Config()


def _from_dict(raw: dict[str, Any], source: Path) -> Config:
    cfg = Config(config_path=source)
    if "email" in raw:
        cfg.email = str(raw["email"])
    if "manager" in raw:
        cfg.manager = str(raw["manager"]).strip().lower() or "zotero"
    if "out_dir" in raw:
        cfg.out_dir = Path(str(raw["out_dir"])).expanduser()
    if "state_dir" in raw:
        cfg.state_dir = Path(str(raw["state_dir"])).expanduser()
    if "sources" in raw:
        cfg.sources = [str(s) for s in raw["sources"]]
    if "scihub_mirrors" in raw:
        cfg.scihub_mirrors = [str(m) for m in raw["scihub_mirrors"]]
    delay_raw = raw.get("delay_serial_s", raw.get("delay_scihub_s"))
    if delay_raw is not None:
        lo, hi = delay_raw
        cfg.delay_scihub_s = (float(lo), float(hi))
    if "concurrency_oa" in raw:
        cfg.concurrency_oa = max(1, int(raw["concurrency_oa"]))
    if "min_pdf_bytes" in raw:
        cfg.min_pdf_bytes = int(raw["min_pdf_bytes"])
    if "gate_short_pdfs" in raw:
        cfg.gate_short_pdfs = bool(raw["gate_short_pdfs"])
    if "short_pdf_min_words" in raw:
        cfg.short_pdf_min_words = max(0, int(raw["short_pdf_min_words"]))
    if "crossref_min_score" in raw:
        cfg.crossref_min_score = float(raw["crossref_min_score"])
    if "doi_suspect_score" in raw:
        cfg.doi_suspect_score = float(raw["doi_suspect_score"])
    if "verify_doi" in raw:
        cfg.verify_doi = bool(raw["verify_doi"])
    if "core_api_key" in raw:
        cfg.core_api_key = str(raw["core_api_key"]).strip()
    if "attach" in raw:
        cfg.attach = bool(raw["attach"])
    if "app_name" in raw:
        cfg.app_name = str(raw["app_name"])
    if "mirror_failures_before_skip" in raw:
        cfg.mirror_failures_before_skip = int(raw["mirror_failures_before_skip"])
    if "source_routing" in raw:
        cfg.source_routing = bool(raw["source_routing"])
    if "circuit_breaker_threshold" in raw:
        cfg.circuit_breaker_threshold = max(1, int(raw["circuit_breaker_threshold"]))
    if "user_agent" in raw:
        cfg.user_agent = str(raw["user_agent"])
    if "ezproxy_base" in raw:
        cfg.ezproxy_base = str(raw["ezproxy_base"]).strip()
    if "ezproxy_relogin" in raw:
        cfg.ezproxy_relogin = bool(raw["ezproxy_relogin"])
    if "ezproxy_cookies" in raw and raw["ezproxy_cookies"]:
        cfg.ezproxy_cookies = Path(str(raw["ezproxy_cookies"])).expanduser()
    if "scholar_cookies" in raw and raw["scholar_cookies"]:
        cfg.scholar_cookies = Path(str(raw["scholar_cookies"])).expanduser()
    if "grey_playbooks_builtin" in raw:
        cfg.grey_playbooks_builtin = bool(raw["grey_playbooks_builtin"])
    if "grey_playbooks_dir" in raw and raw["grey_playbooks_dir"]:
        cfg.grey_playbooks_dir = Path(str(raw["grey_playbooks_dir"])).expanduser()
    user_playbooks: list[GreyPlaybook] = []
    for i, row in enumerate(raw.get("grey_playbooks") or []):
        if not isinstance(row, dict):
            warnings.warn(
                f"config grey_playbooks[{i}] ignored: expected a table, got {type(row).__name__}",
                UserWarning,
                stacklevel=2,
            )
            continue
        pb = playbook_from_dict(row)
        if pb:
            user_playbooks.append(pb)
        else:
            name = row.get("name", "?")
            kind = row.get("kind", "?")
            warnings.warn(
                f"config grey_playbooks entry {name!r} (kind={kind!r}) ignored: "
                "need name and kind in {{rewrite, scrape, synthesize}}",
                UserWarning,
                stacklevel=2,
            )
    if not cfg.out_dir.is_absolute():
        cfg.out_dir = (source.parent / cfg.out_dir).resolve()
    if not cfg.state_dir.is_absolute():
        cfg.state_dir = (source.parent / cfg.state_dir).resolve()
    if cfg.grey_playbooks_dir is not None and not cfg.grey_playbooks_dir.is_absolute():
        cfg.grey_playbooks_dir = (source.parent / cfg.grey_playbooks_dir).resolve()
    if cfg.ezproxy_cookies is None:
        cfg.ezproxy_cookies = cfg.state_dir / "ezproxy-cookies.txt"
    elif not cfg.ezproxy_cookies.is_absolute():
        cfg.ezproxy_cookies = (source.parent / cfg.ezproxy_cookies).resolve()
    if cfg.scholar_cookies is None:
        cfg.scholar_cookies = cfg.state_dir / "scholar-cookies.txt"
    elif not cfg.scholar_cookies.is_absolute():
        cfg.scholar_cookies = (source.parent / cfg.scholar_cookies).resolve()
    # Builtin → dir packs → inline [[grey_playbooks]]; same name wins later.
    extra = (
        load_pack_dir(cfg.grey_playbooks_dir)
        if cfg.grey_playbooks_dir is not None
        else []
    )
    cfg.grey_playbooks = merge_playbooks(
        cfg.grey_playbooks_builtin, user_playbooks, extra=extra
    )
    cfg.run_profiles = _parse_run_profiles(raw)
    _apply_snowball(raw.get("snowball"), cfg)
    _apply_nested_tables(raw, cfg, source)
    return cfg


def parse_dedupe_after(value: Any) -> str:
    """Post-create snowball hygiene: off, classify, or apply."""
    if value is None or value is False:
        return "off"
    if value is True:
        return "classify"
    text = str(value).strip().lower()
    if text in {"", "0", "false", "no", "off", "none"}:
        return "off"
    if text in {"classify", "pack", "dry-run"}:
        return "classify"
    if text in {"apply", "merge"}:
        return "apply"
    raise ValueError("dedupe_after must be off, classify, or apply")


def parse_fetch_pdfs(value: Any) -> str:
    """Snowball PDF mode: off (metadata only), fast (first pass), or full (then the run stack)."""
    if value is None or value is False:
        return "off"
    if value is True:
        return "fast"
    text = str(value).strip().lower()
    if text in {"", "0", "false", "no", "off", "none"}:
        return "off"
    if text in {"1", "true", "yes", "on", "fast"}:
        return "fast"
    if text == "full":
        return "full"
    raise ValueError("fetch_pdfs must be off, fast, or full.")


def parse_cap(value: Any) -> int:
    """Snowball numeric cap. ``all`` / ``unlimited`` / ``0`` → 0 (no cap)."""
    if value is None:
        raise ValueError("cap is required")
    if isinstance(value, bool):
        raise ValueError("cap must be a number or all")
    if isinstance(value, int):
        return 0 if value <= 0 else value
    if isinstance(value, float):
        return 0 if value <= 0 else int(value)
    text = str(value).strip().lower()
    if text in {"all", "unlimited", "0"}:
        return 0
    if text.isdigit():
        number = int(text)
        return 0 if number <= 0 else number
    raise ValueError("cap must be a positive number or all")


def parse_per_hop_rank(value: Any) -> str:
    """How a numeric per_hop_limit picks neighbours."""
    text = str(value or "most-cited").strip().lower().replace("_", "-")
    if text in {"most-cited", "most", "cited", "top"}:
        return "most-cited"
    if text in {"least-cited", "least", "bottom"}:
        return "least-cited"
    if text in {"random", "sample", "shuffle"}:
        return "random"
    raise ValueError("per_hop_rank must be most-cited, least-cited, or random")


def _apply_snowball(raw: Any, cfg: Config) -> None:
    if not isinstance(raw, dict):
        return
    if "enabled" in raw:
        cfg.snowball_enabled = bool(raw["enabled"])
    if "max_candidates" in raw:
        cfg.snowball_max_candidates = parse_cap(raw["max_candidates"])
    if "per_hop_limit" in raw:
        cfg.snowball_per_hop_limit = parse_cap(raw["per_hop_limit"])
    if "per_hop_rank" in raw and raw["per_hop_rank"]:
        cfg.snowball_per_hop_rank = parse_per_hop_rank(raw["per_hop_rank"])
    if "prioritize" in raw and raw["prioritize"]:
        from .snowball.discover import parse_prioritize

        cfg.snowball_prioritize = parse_prioritize(raw["prioritize"])
    if "depth" in raw:
        cfg.snowball_depth = int(raw["depth"])
    if "direction" in raw and raw["direction"]:
        cfg.snowball_direction = str(raw["direction"]).strip()
    if "search_keywords" in raw:
        cfg.snowball_search_keywords = bool(raw["search_keywords"])
    if "keyword_limit" in raw:
        from .snowball.expand import parse_keyword_limit

        cfg.snowball_keyword_limit = parse_keyword_limit(raw["keyword_limit"])
    if "keyword_hop_limit" in raw:
        from .snowball.expand import parse_keyword_hop_limit

        cfg.snowball_keyword_hop_limit = parse_keyword_hop_limit(
            raw["keyword_hop_limit"]
        )
    if "keyword_min_score" in raw:
        from .snowball.expand import parse_keyword_min_score

        cfg.snowball_keyword_min_score = parse_keyword_min_score(
            raw["keyword_min_score"]
        )
    if "gate" in raw and raw["gate"]:
        cfg.snowball_gate = str(raw["gate"]).strip()
    if "web" in raw:
        cfg.snowball_web = bool(raw["web"])
    if "target_collection" in raw and raw["target_collection"]:
        cfg.snowball_target_collection = str(raw["target_collection"]).strip()
    if "fetch_pdfs" in raw:
        cfg.snowball_fetch_pdfs = parse_fetch_pdfs(raw["fetch_pdfs"])
    if "dedupe_scope" in raw and raw["dedupe_scope"]:
        cfg.snowball_dedupe_scope = str(raw["dedupe_scope"]).strip()
    if "tag_prefix" in raw and raw["tag_prefix"]:
        cfg.snowball_tag_prefix = str(raw["tag_prefix"]).strip()
    if "default_tags" in raw:
        cfg.snowball_default_tags = _snowball_strs(raw["default_tags"])
    if "types" in raw:
        cfg.snowball_types = _snowball_strs(raw["types"])
    if "study_designs" in raw:
        from .snowball.expand import parse_study_designs

        cfg.snowball_study_designs = parse_study_designs(raw["study_designs"])
    if "listed_in" in raw:
        from .snowball.expand import parse_listed_in

        cfg.snowball_listed_in = parse_listed_in(raw["listed_in"])
    if "map_categories" in raw:
        from .snowball.map_categories import parse_map_categories

        cfg.snowball_map_categories = parse_map_categories(raw["map_categories"])
    if "map_category_defs" in raw:
        from .snowball.map_categories import parse_map_category_defs

        cfg.snowball_map_category_defs = parse_map_category_defs(
            raw["map_category_defs"]
        )
        if "map_categories" not in raw:
            # New custom defs join the default map set unless map_categories is set.
            extra = tuple(
                str(item.get("id") or "")
                for item in cfg.snowball_map_category_defs
                if str(item.get("id") or "")
                and str(item.get("id") or "") not in cfg.snowball_map_categories
            )
            cfg.snowball_map_categories = cfg.snowball_map_categories + extra
    if "oa_only" in raw:
        cfg.snowball_oa_only = bool(raw["oa_only"])
    if "venue_include" in raw:
        cfg.snowball_venue_include = _snowball_strs(raw["venue_include"])
    if "venue_exclude" in raw:
        cfg.snowball_venue_exclude = _snowball_strs(raw["venue_exclude"])
    if "languages" in raw:
        cfg.snowball_languages = _snowball_strs(raw["languages"])
    if "min_seed_citations" in raw:
        cfg.snowball_min_seed_citations = int(raw["min_seed_citations"])
    if "note_provenance" in raw:
        cfg.snowball_note_provenance = bool(raw["note_provenance"])
    if "backends" in raw:
        cfg.snowball_backends = _snowball_strs(raw["backends"])
    if "approve_each_max" in raw:
        cfg.snowball_approve_each_max = int(raw["approve_each_max"])
    if "hybrid_seeds" in raw:
        cfg.snowball_hybrid_seeds = int(raw["hybrid_seeds"])
    if "refine" in raw:
        cfg.snowball_refine = bool(raw["refine"])
    if "dedupe_after" in raw and raw["dedupe_after"] is not None:
        cfg.snowball_dedupe_after = parse_dedupe_after(raw["dedupe_after"])
    if "author_site_preflight" in raw:
        cfg.snowball_author_site_preflight = bool(raw["author_site_preflight"])
    if "author_site_max_authors" in raw:
        cfg.snowball_author_site_max_authors = int(raw["author_site_max_authors"])
    if "author_site_max_queries" in raw:
        cfg.snowball_author_site_max_queries = int(raw["author_site_max_queries"])
    if "orcid_public_works" in raw:
        cfg.snowball_orcid_public_works = bool(raw["orcid_public_works"])
    if "orcid_author_works" in raw:
        cfg.snowball_orcid_author_works = bool(raw["orcid_author_works"])
    if "hop_min_overlap" in raw:
        cfg.snowball_hop_min_overlap = max(0, int(raw["hop_min_overlap"]))
    if "auto_apply_max" in raw:
        cfg.snowball_auto_apply_max = max(0, int(raw["auto_apply_max"]))
    if any(
        key in raw
        for key in (
            "stop_rule",
            "stop_eps",
            "stop_k",
            "stop_tau",
            "stop_min_points",
            "stop_max_screened",
        )
    ):
        from .snowball.stop import parse_stop_params

        params = parse_stop_params(
            rule=raw.get("stop_rule", cfg.snowball_stop_rule),
            eps=raw.get("stop_eps", cfg.snowball_stop_eps),
            k=raw.get("stop_k", cfg.snowball_stop_k),
            tau=raw.get("stop_tau", cfg.snowball_stop_tau),
            min_points=raw.get("stop_min_points", cfg.snowball_stop_min_points),
            max_screened=raw.get("stop_max_screened", cfg.snowball_stop_max_screened),
        )
        cfg.snowball_stop_rule = params.rule
        cfg.snowball_stop_eps = params.eps
        cfg.snowball_stop_k = params.k
        cfg.snowball_stop_tau = params.tau
        cfg.snowball_stop_min_points = params.min_points
        cfg.snowball_stop_max_screened = params.max_screened


def _snowball_strs(raw: Any) -> tuple[str, ...]:
    if isinstance(raw, str):
        return tuple(part.strip() for part in raw.split(",") if part.strip())
    if isinstance(raw, list):
        return tuple(str(part).strip() for part in raw if str(part).strip())
    return ()


def _parse_run_profiles(raw: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Raw `[profiles.*]` tables. Validated when a profile is selected, not at load."""
    profiles = raw.get("profiles") or {}
    if not profiles:
        return {}
    if not isinstance(profiles, dict):
        warnings.warn(
            f"config profiles ignored: expected a table, got {type(profiles).__name__}",
            UserWarning,
            stacklevel=2,
        )
        return {}
    out: dict[str, dict[str, Any]] = {}
    for key, row in profiles.items():
        if isinstance(row, dict):
            out[str(key)] = dict(row)
            continue
        warnings.warn(
            f"config profiles.{key} ignored: expected a table, got {type(row).__name__}",
            UserWarning,
            stacklevel=2,
        )
    return out


_DESTS = frozenset({"disk", "zotero", "both"})
_PDF_MODES = frozenset({"all", "lazy", "none"})
_REMARK_SURFACES = frozenset({"note", "tag", "off"})


def parse_remarks_surface(value: str) -> str:
    """Normalise ``[remarks].surface``. ``note`` is the default."""
    surface = str(value).strip().lower()
    if surface not in _REMARK_SURFACES:
        raise ValueError(
            f"config [remarks].surface {value!r} must be note, tag, or off"
        )
    return surface


def _one_of(name: str, value: Any, allowed: tuple[str, ...]) -> str:
    mode = str(value).strip().lower()
    if mode not in allowed:
        raise ValueError(f"config {name} {value!r} must be {' or '.join(allowed)}")
    return mode


def parse_pdfs(value: str) -> str:
    """Normalise ``[mirror].pdfs``. ``all`` is the default.

    ``all`` copies every PDF the manager holds into its item folder. ``lazy``
    copies one the first time a command needs it. ``none`` keeps manager PDFs
    out of the mirror. ``additional`` is the old name for ``lazy``.
    """
    mode = str(value).strip().lower()
    if mode == "additional":
        return "lazy"
    if mode not in _PDF_MODES:
        raise ValueError(f"config [mirror].pdfs {value!r} must be all, lazy, or none")
    return mode


def parse_playbooks_promote(value: str) -> str:
    key = value.strip().lower()
    if key not in {"gated", "auto"}:
        raise ValueError(f"[playbooks].promote {value!r} must be gated or auto")
    return key


def parse_dest(value: str, *, key: str = "dest") -> str:
    """Normalise a write destination. Blank means both; anything else must be known."""
    dest = str(value).strip().lower()
    if not dest:
        return "both"
    if dest not in _DESTS:
        raise ValueError(f"config {key} {value!r} must be disk, zotero, or both")
    return dest


_RAG_OCR_MODES = frozenset({"auto", "off"})
_RAG_PARSERS = frozenset({"light", "docling", "grobid", "liteparse", "hybrid"})
_RAG_LITEPARSE_ROUTES = frozenset({"all", "tables", "ocr"})
_RAG_EMBED_PROVIDERS = frozenset({"ollama", "litellm"})
_RAG_FOCI = frozenset(
    {"default", "questions", "gaps", "methods", "answered", "conflict"}
)
_RAG_ASK_MODES = frozenset({"simple", "advanced"})
_RAG_EVIDENCE_FALLBACKS = frozenset({"raw", "drop"})
_RAG_CITE_SCOPES = frozenset({"scope", "library"})


def parse_wiki_from(value: Any) -> tuple[str, ...]:
    from .wiki.paths import WIKI_FROM_DEFAULT, WIKI_FROM_KNOWN

    if value is None:
        return WIKI_FROM_DEFAULT
    if isinstance(value, str):
        parts = [p.strip() for p in value.split(",") if p.strip()]
    elif isinstance(value, (list, tuple)):
        parts = [str(p).strip() for p in value if str(p).strip()]
    else:
        raise ValueError("config [wiki].from must be a list of lane names")
    unknown = [p for p in parts if p not in WIKI_FROM_KNOWN]
    if unknown:
        raise ValueError(
            f"config [wiki].from unknown names: {', '.join(unknown)}. "
            f"Use {', '.join(sorted(WIKI_FROM_KNOWN))}"
        )
    return tuple(parts) or WIKI_FROM_DEFAULT


def parse_rag_focus(value: str) -> str:
    focus = str(value).strip().lower() or "default"
    if focus not in _RAG_FOCI:
        raise ValueError(
            f"config [rag].focus {value!r} must be one of: "
            + ", ".join(sorted(_RAG_FOCI))
        )
    return focus


def parse_rag_ask_mode(value: str) -> str:
    mode = str(value).strip().lower() or "simple"
    if mode not in _RAG_ASK_MODES:
        raise ValueError("config [rag].ask_mode must be simple or advanced")
    return mode


def parse_rag_evidence_fallback(value: str) -> str:
    fallback = str(value).strip().lower() or "raw"
    if fallback not in _RAG_EVIDENCE_FALLBACKS:
        raise ValueError("config [rag].evidence_fallback must be raw or drop")
    return fallback


def parse_rag_cite_scope(value: str) -> str:
    scope = str(value).strip().lower() or "scope"
    if scope not in _RAG_CITE_SCOPES:
        raise ValueError("config [rag].cite_scope must be scope or library")
    return scope


def parse_rag_ocr(value: str) -> str:
    """Normalise ``[rag].ocr``. ``auto`` is the default."""
    mode = str(value).strip().lower()
    if mode not in _RAG_OCR_MODES:
        raise ValueError(f"config [rag].ocr {value!r} must be auto or off")
    return mode


def parse_rag_parser(value: str) -> str:
    """Normalise ``[rag].parser``. ``light`` is the default."""
    parser = str(value).strip().lower()
    if parser not in _RAG_PARSERS:
        raise ValueError(
            "config [rag].parser "
            f"{value!r} must be light, docling, grobid, liteparse, or hybrid"
        )
    return parser


def parse_rag_liteparse_route(value: str) -> str:
    """Normalise ``[rag].liteparse_route``. ``all`` is the hybrid default."""
    route = str(value).strip().lower() or "all"
    if route not in _RAG_LITEPARSE_ROUTES:
        raise ValueError(
            f"config [rag].liteparse_route {value!r} must be all, tables, or ocr"
        )
    return route


def parse_rag_embed_provider(value: str) -> str:
    provider = str(value).strip().lower()
    if provider not in _RAG_EMBED_PROVIDERS:
        raise ValueError(
            f"config [rag].embed_provider {value!r} must be ollama or litellm"
        )
    return provider


_SUMMARIZE_ORDERS = frozenset({"library", "newest", "oldest"})
_SUMMARIZE_STYLES = frozenset({"plain", "ste"})
_SYNTHESIZE_LAYOUTS = frozenset({"default", "conflict", "review"})
_STE_VIOLATION_POLICIES = frozenset({"warn", "fail"})
_VALE_MIN_ALERT_LEVELS = frozenset({"suggestion", "warning", "error"})


def parse_summarize_order(value: str, *, key: str = "order") -> str:
    """Normalise summarize queue order. Blank means library (input) order."""
    order = str(value).strip().lower()
    if not order:
        return "library"
    if order not in _SUMMARIZE_ORDERS:
        raise ValueError(f"config {key} {value!r} must be newest, oldest, or library")
    return order


def parse_synthesize_layout(value: str, *, key: str = "layout") -> str:
    """Normalise synthesize layout. Blank means default."""
    layout = str(value).strip().lower()
    if not layout:
        return "default"
    if layout not in _SYNTHESIZE_LAYOUTS:
        raise ValueError(f"config {key} {value!r} must be default, conflict, or review")
    return layout


def parse_summarize_style(value: str, *, key: str = "style") -> str:
    """Normalise summarize style. Blank means plain."""
    style = str(value).strip().lower()
    if not style:
        return "plain"
    if style not in _SUMMARIZE_STYLES:
        raise ValueError(f"config {key} {value!r} must be plain or ste")
    return style


def parse_ste_violation_policy(value: str, *, key: str = "ste_violation_policy") -> str:
    """Normalise STE violation policy. Blank means warn."""
    policy = str(value).strip().lower()
    if not policy:
        return "warn"
    if policy not in _STE_VIOLATION_POLICIES:
        raise ValueError(f"config {key} {value!r} must be warn or fail")
    return policy


def parse_vale_min_alert_level(
    value: str, *, key: str = "[peer_review].vale_min_alert_level"
) -> str:
    """Normalise Vale MinAlertLevel. Blank means suggestion."""
    level = str(value).strip().lower()
    if not level:
        return "suggestion"
    if level not in _VALE_MIN_ALERT_LEVELS:
        raise ValueError(
            f"config {key} {value!r} must be suggestion, warning, or error"
        )
    return level


def wants_disk(dest: str) -> bool:
    return dest in ("disk", "both")


def wants_zotero(dest: str) -> bool:
    return dest in ("zotero", "both")


def package_root() -> Path:
    """Repo / wheel root (parent of the ``paperful`` package)."""
    return Path(__file__).resolve().parent.parent


def _resolve_prompt_path(value: str, source: Path) -> str:
    if not value or value == "default":
        return "default"
    raw = Path(value).expanduser()
    if raw.is_absolute():
        return str(raw)
    rel = raw.as_posix()
    path = Path(rel)
    beside_config = (source.parent / path).resolve()
    if beside_config.is_file():
        return str(beside_config)
    shipped = (package_root() / path).resolve()
    if shipped.is_file():
        return str(shipped)
    return str(beside_config)


def parse_peer_review_reviewers(raw: Any) -> tuple[PeerReviewer, ...]:
    """Parse ``[[peer_review.reviewers]]`` tables."""
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ValueError(
            "[peer_review].reviewers must be an array of tables ([[peer_review.reviewers]])"
        )
    out: list[PeerReviewer] = []
    seen: set[str] = set()
    for i, row in enumerate(raw, start=1):
        if not isinstance(row, dict):
            raise ValueError(f"[peer_review.reviewers] entry {i} must be a table")
        default_id = "reviewer" if len(raw) == 1 else f"reviewer-{i}"
        rid = str(row.get("id") or "").strip() or default_id
        if rid in seen:
            raise ValueError(f"[peer_review.reviewers] duplicate id {rid!r}")
        seen.add(rid)
        model = str(row.get("model") or "").strip()
        prompt = str(row.get("prompt") or "default").strip() or "default"
        max_tokens = PEER_REVIEW_REVIEWER_MAX_TOKENS
        if "max_tokens" in row and row.get("max_tokens") is not None:
            max_tokens = max(0, int(row.get("max_tokens")))
        out.append(
            PeerReviewer(id=rid, model=model, prompt=prompt, max_tokens=max_tokens)
        )
    return tuple(out)


def peer_review_reviewers_for(
    cfg: Config, wanted: list[str] | None = None
) -> tuple[PeerReviewer, ...]:
    """Configured reviewers, or one implicit default reviewer."""
    rows = cfg.peer_review_reviewers
    if not rows:
        rows = (PeerReviewer(id="reviewer", model="", prompt="default"),)
    if wanted:
        want = {w.strip() for w in wanted if str(w).strip()}
        if want:
            rows = tuple(r for r in rows if r.id in want)
    return rows


def _clamp01(value: Any) -> float:
    return min(1.0, max(0.0, float(value)))


def normalize_ui_library_page_sizes(
    default: int, sizes: tuple[int, ...]
) -> tuple[int, tuple[int, ...]]:
    """Ensure a positive default and sorted unique page-size options."""
    default_n = max(1, int(default))
    opts = sorted({max(1, int(s)) for s in sizes})
    if not opts:
        opts = [default_n]
    if default_n not in opts:
        opts.append(default_n)
        opts.sort()
    return default_n, tuple(opts)


def _apply_config_table(
    table: Any,
    cfg: Config,
    fields: list[tuple[str, str, Callable[[Any], Any]]],
) -> None:
    if not isinstance(table, dict):
        return
    for key, attr, coerce in fields:
        if key in table:
            setattr(cfg, attr, coerce(table[key]))


def _apply_nested_tables(raw: dict[str, Any], cfg: Config, source: Path) -> None:
    from .config_tables import apply_nested_tables

    apply_nested_tables(raw, cfg, source)
