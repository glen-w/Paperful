# Factory verb (contributor)

`paperful factory` is a local, passage-bound working-paper pipeline. It is **off** until `[factory].enabled = true`. The files it writes are a draft a human revises. They are not a submission.

Product copy: [Factory](factory.md). This page is developer documentation. Public comparison / why / command tables do not describe the verb.

The implementation lives on the local branch `local/factory`. Do not push it as a public release until product copy is decided.

## Clock

1. Preflight: `[factory]`, `[snowball]`, `[rag]`, `[llm]` already on. `-C` required (resolves unique existing nested shelves via `resolve_collection_in` instead of creating a conflicting root duplicate; rejects ambiguous bare names; creates missing shelves). Bare `preset eoi` without `--admit campus`/`all` refused. `plots = true` and `cap = 0` are config errors. `--skip-collect` on a collection with zero items is refused here (before query distill and before a run directory is created); scope is the named collection, not its parent.
2. Collect: canonicalize `collection` to its resolved shelf path (`cursor.json` + `corpus.json`), distill the prompt into short OpenAlex queries (`[factory].query_distill`, default `auto`; artifact `queries.json`), split `factory_search_window` across distilled queries (`per_query_window`) so sub-topic queries all execute with shared `cap` and `cites_query=core` (`depth` 1, `per_hop_limit` 3, `most-cited`). When `gate="auto"` hits `auto_apply_max`, `_apply_capped_snowball_queue` selects top-ranked relevant `new` candidates up to the per-query cap via `run_apply` and persists `Candidate.created_key`. Then one SearXNG grey search **per** distilled query if configured (`[factory].grey_filetype`, default `both`; `remaining` subtracts only actually created snowball parents; skip recorded as `engine_suspended` when the engine is down), auto-create only auto-host `new` parents up to `cap` (review hits go to `search watch` inbox `factory-<id>`), relevance-filter cross-collection `exists` items (`collect_min_relevance`) before filing while preserving pre-existing shelf items (`_merge_scope_into_held`), PDF `run` from `--admit` (default `oa`, which includes `htmlpdf` for blog/webpage parents; `all`/`auto` adds campus, author_site, Scholar, Sci-Hub — see [scihub.md](scihub.md); `browser_agent` stays off during factory collect), `gaps`, and `rag ingest` (PDF plus htmlpdf `.md` sidecar as source `web`). Read-only corpus screening quarantines non-bibliographic/synthetic records (`excluded_synthetic_keys`) and collapses duplicate DOIs/PDFs/titles (`deduplicated_keys`) without mutating Zotero. Corpus card at `state/factory/<id>/corpus.json` (`admit`, `fetch_sources`, `counts.held_by_label`, `grey_review`, `excluded_synthetic_keys`, `deduplicated_keys`).
3. Options: pre-options Crossref/OpenAlex DOI metadata hydration (`records_hydrated.json`, live runs only), two-phase frame-then-bind proposer (`review` / `argument` / `methods` / `policy`) over sanitized bibliographic key cards, smooth cover/floor scaling across medium (`25–99`) and large (`>=100`) shelves, sub-query/prompt facet coverage (`extract_prompt_facets`) + opening/closing review bookends (`Introduction and Analytical Scope` and `Policy implications` / `Synthesis, Research Gaps, and Future Directions`), selective sub-topic anchor keys (`>=30` items), and deterministic key/locator binding with cross-section hub caps (`>=18` listed keys), recency pool/leftover sorting, and lexical-affinity leftover routing. Validator drops free-text keys, absence claims, and methods without method passages. Fewer than two survivors → `needs_human`, no draft.
4. Default gate: stop for `paperful factory continue <id> --option N`. `--gates all` also pauses after corpus, outline revise, and claim-check. `--gates none` auto-picks the survivor with the best prompt-fit (subject tokens, prompt/query facet coverage, approach match, and key breadth). A narrative-review prompt auto-picks only a `review` or `policy` outline; if none survived, the run stops at `needs_human` with `resume_after: options_genre`. Survivor files are renumbered `1..n` unless every survivor is a scaffold. Hands-off collect+write: `--gates none` (or `--skip-collect` to use the local collection as-is). `paperful factory list` and `paperful factory status <id>` inspect runs and reconcile stale `running` cursors. Briefing/synthesis prompts do not use the journal Abstract/Methods/Policy skeleton.
5. Strengthen: stuff + outline-lane review on the plan. Question and approach stay frozen. Gaps without a passage go to `notes.md`.
6. Write: body sections run first with a cross-section `section_claim_ledger` and `Abstract` is synthesised last from cited body passages and section takeaways (while remaining first in `draft.md`), with per-batch word ceilings (`batch_cap`), uncited-first Round-1 ordering, `[Author Year, Type]` provenance headers, grouped Pandoc citation (`[@K1, p. 4; @K2, pp. 8-9]`) and `loc` prefix normalization, CRediT/Data Availability/reference-list boilerplate filtering (`passage_class.py`), fourth-wall prompt-leakage filtering, varied temporal attribution rules, and conservative passage-entailed pair-split marker recovery (`Methods` on review/policy/argument framings is rendered deterministically as a corpus inventory from `corpus.json` and `selection.json`). Keep a body sentence only if it ends with `[@key]` / `[@key, p. N]` / `[@key, abstract]` that resolves to a retrieved passage. Else `dropped.md`. After a kept section, a QA pass poses questions, retrieves new allowed-key passages, and completes with the same keep rule. Absence-shaped questions and empty hits do not become “nobody has done this.”
7. Finish: evidence pack, body-only `stuff` quotes (skipping `Abstract`/`Methods`/`Conclusion`, CRediT/Data Availability/reference-list boilerplate, signposts, and trailing `(24).` ref numbers; capped at 1 quote per section with paragraph token-overlap matching), sentence-level semantic claim dedup in `compress`, section-locked `compose` (skipped on `FACTORY_WORKING_LANES`; active when `[factory].lanes = "full"`), `claim_check`, `cite_support` (per-cite TRACE comments), cited-only `screen` (retractions and preprint→VoR comments on cited keys), working-paper `critique_revise` (default `FACTORY_WORKING_LANES` = `reviewers` + `claims`, pruning unquoted `claim_unsupported_in_text` sentences when passage overlap `< 0.20`; `[factory].lanes = "full"` restores `marg`, `adversary`, `verify`, and local `context`, never `context-web`; masked-cite Vale filtering submission-only frontmatter rules + genre-matched MARG aspects + optional sampled Binoculars with timeout circuit-breaker), style `rewrite`, `scrub` (orphan `(YYYY)` lead and quote-comma repair, `man-made` → `human-made`, excess `"Writing in YYYY"` variation, and deterministic first-use acronym expansion in `Abstract` and body), `discourse`, section-windowed `tell_loop`, `publish_clean` (non-banner HTML TRACE/discourse comments move to `notes.md`), `assess` (`assess.json` + optional single `deepen` pass), and section-windowed `plain_sidecar` (`draft.plain.md`; canonical `draft.md` stays the record, gated by runtime `verify_factory_output` with checkpoint rollback, grouped-cite normalization, initialism-checked acronym guard, and automatic `## References` synchronization). Remaining suggested findings go to `notes.md`.
8. Cite phase 1: `--style` is a CSL slug or a `.csl` path (Vale packs under `styles/` may alias a CSL in `meta.json`; they are not Zotero style ids). Optional Pandoc `--citeproc` (`-t gfm-raw_html`) onto `draft.styled.md` with CSL sanitization (HTML entity unescaping, SEO pipe institution extraction, underscore title cleanup, parenthetical year fallback, ALL-CAPS surname normalization preserving institutional acronyms, `"report"` / `"chapter"` reclassification and DOI-prefix publisher fallback for repository/working-paper DOIs, adjacent marker cluster joining) and post-cite `verify_factory_output` verification (`citeproc_contract_failed` unlinks broken styled output and records `degraded` in `telemetry.json`), plus full end-to-end timings (`queries_s`, `collect_s`, `rag_ingest_s`, `options_s`, `strengthen_s`, `write_s`, `hygiene_s`, `cite_s`, `total_elapsed_s`) at `paper/telemetry.json`. Canonical `draft.md` keeps `[@key]`. No style URL downloads. Missing Pandoc → `citeproc_skipped`.
9. Declaration: after telemetry, build `paper/llm_ledger.json` from stages that ran and write `paper/declaration.md` (`--simple` / `--complete`, `--generative` / `--all`; cautious frame for catalog `depends`). See [ai-declarations](ai-declarations.md). `paperful/factory/declaration.py`.

## Modules (`paperful/factory/`)

| Module | Responsibility |
| --- | --- |
| `preflight.py` | Config gates, `-C` / `--skip-collect` / `--style` checks |
| `collect.py`, `queries.py`, `enrich.py` | Query distill, multi-query snowball + capped apply, SearXNG grey search, PDF run, RAG ingest, read-only dedup/synthetic screening |
| `options.py`, `genre.py`, `passage_class.py` | Cover retrieval, boilerplate/reference-list filtering, facet/bookend normalization, key/locator binding, option validation & auto-pick |
| `strengthen.py` | Outline locator stuffing + outline-lane critique |
| `write.py`, `absence.py` | Post-body Abstract synthesis, batch-budgeted section drafting, grouped-cite normalization, sentence honesty filter, `_section_qa`, deterministic `Methods` |
| `finish.py`, `lanes.py`, `style_pack.py`, `assess.py` | 14-step hygiene runner, body-only `stuff`, semantic `compress`, `critique_revise`, deterministic acronym/prose `scrub`, `assess` + `deepen`, `plain_sidecar` |
| `cite_render.py` | Crossref/OpenAlex DOI metadata hydration, CSL-JSON sanitization, Pandoc `--citeproc` |
| `declaration.py` | `llm_ledger.json` + `declaration.md` |
| `contract.py`, `cursor.py`, `schemas.py` | Frozen schemas, stale-cursor reconciliation, `verify_factory_output` structural honesty audit |
| `gold.py`, `oneshot_score.py`, `e2e.py` | Offline golden corpus generator, benchmark scoring, opt-in E2E helpers |

## Disk

| File | Schema / Role |
| --- | --- |
| `state/factory/<id>/cursor.json` | `paperful.factory.cursor.v1` |
| `state/factory/<id>/queries.json` | `paperful.factory.queries.v1` |
| `state/factory/<id>/corpus.json` | `paperful.factory.corpus.v1` |
| `state/factory/<id>/records_hydrated.json` | Crossref/OpenAlex DOI metadata overlay (when hydrated) |
| `state/factory/<id>/options/<n>.json` & `<n>.md` | `paperful.factory.option.v1` + readable framing outline (`options/dropped.jsonl` audits rejected options) |
| `state/factory/<id>/selection.json` | `paperful.factory.selection.v1` |
| `state/factory/<id>/paper/draft.md` | canonical markers + banner |
| `state/factory/<id>/paper/draft.work.md` | incremental section/hygiene resume scratchpad |
| `state/factory/<id>/paper/draft.checkpoint.md` | pre-hygiene honest checkpoint for rollback |
| `state/factory/<id>/paper/draft.styled.md` | citeproc display copy (`refs.json`, `style.csl`, `draft.citeproc-in.md` alongside) |
| `state/factory/<id>/paper/draft.plain.md` | optional readability sidecar (not the record) |
| `state/factory/<id>/paper/declaration.md` | generative AI statement (from ledger) |
| `state/factory/<id>/paper/llm_ledger.json` | `paperful.factory.llm_ledger.v1` |
| `state/factory/<id>/paper/write_meta.json` | per-section kept/dropped/QA counts + `unused_snippets` |
| `state/factory/<id>/paper/assess.json` | `paperful.factory.assess.v1` |
| `state/factory/<id>/paper/telemetry.json` | `paperful.factory.telemetry.v1` |
| `state/factory/<id>/paper/cites.jsonl` | item_key / citekey / pages |
| `state/factory/<id>/paper/dropped.md` | rejected sentences + reasons |
| `state/factory/<id>/paper/notes.md` | deduplication, mixed-claim, Vale, and critique notes |
| `state/cite-support/<stamp>/` | `paperful.cite_support.v1` pack from finish `cite_support` |

Key `[factory]` settings and defaults (`paperful/config.py`, `paperful/config_tables.py`): `enabled = false`, `cap = 100`, `max_candidates` (`max(200, cap)` when unset), `auto_apply = true`, `preset = "oa"`, `admit = "oa"`, `grey = "if_configured"`, `grey_filetype = "both"`, `hop_depth = 1`, `per_hop_limit = 3`, `per_hop_rank = "most-cited"`, `collect_min_relevance = 0.25`, `allow_synthetic_items = false`, `query_distill = "auto"`, `query_max = 6`, `options = 3`, `options_attempts = 3`, `cover_cap = 0` (`auto`), `gates = "option"`, `write = true`, `write_cover_cap = 24`, `write_per_key = 3`, `write_batch = 4`, `write_qa = true`, `write_qa_max = 4`, `cite_insert = "grounded"`, `hygiene = true`, `finish_profile = "full"` (`full` / `light` / `fast`), `lanes = "working"` (`working` / `full`), `critique_passes = 0` (`auto`: `1` when `>= 5000` words, else `2`), `critic = true`, `deepen = "unused"` (`unused` / `off`), `finish_timeout_s = 0` (`max(llm_timeout_s, 600)`), `ai_model = "if_available"`, `ai_model_timeout_s = 90.0`, `forensics = "if_available"`, `style = ""`, `csl = None`, `declaration_detail = "simple"`, `declaration_scope = ""`, `resume = true`, `plots = false` (`true` refused). Unexpected code exceptions in core honesty steps (`claim_check`, `cite_support`, `screen`) record `degraded` in `telemetry.json` and `note = "degraded_core_hygiene"` on `cursor.json`.

Golden cursor: `tests/fixtures/factory_cursor_v1/cursor.json`.

## Honesty

- No sentence in `draft.md` without a resolving marker
- No page cite for unread / `public-metadata-only`
- Empty precedent is not “nobody has done this”
- `context-web` must not add bibliography entries
- `dedupe --apply` is never called
- Sci-Hub / Scholar / campus are off the default `--admit oa`; `--admit all` opts in and the corpus card labels attachments
- Banner on `draft.md` and `draft.styled.md`
- `draft.plain.md` is a readability sibling; it is not the record

## Testing tiers

Default CI is offline: `tests/test_factory*.py` plus the structural contract in `paperful/factory/contract.py` over `tests/fixtures/factory_gold_corpus/` (generated by `paperful.factory.gold`). Live Ollama is opt-in (`PAPERFUL_LIVE_LLM=1`, marker `llm_live`). Full CLI E2E is opt-in (`PAPERFUL_E2E=1`, `scripts/e2e_factory.py`, marker `e2e_live`). Do not download models in the default suite.

`--gates` pauses (`corpus`, `option`, `outline`, `claims`, `all`, `none`) write `cursor.json` `status=needs_human` and resume with `paperful factory continue <id>` (`--option` required only to pick a framing). `--admit` selects collect fetch lanes (`oa` default; `all` / `auto` for hands-off including Scholar and Sci-Hub when the operator asks).
