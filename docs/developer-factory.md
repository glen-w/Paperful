# Factory verb (contributor)

`paperful factory` is a local, passage-bound working-paper pipeline. It is **off** until `[factory].enabled = true`. The files it writes are a draft a human revises. They are not a submission.

Product copy: [Factory](factory.md). This page is developer documentation. Public comparison / why / command tables do not describe the verb.

The implementation lives on the local branch `local/factory`. Do not push it as a public release until product copy is decided.

## Clock

1. Preflight: `[factory]`, `[snowball]`, `[rag]`, `[llm]` already on. `-C` required (created if missing). Bare `preset eoi` without `--admit campus`/`all` refused. `plots = true` and `cap = 0` are config errors.
2. Collect: distill the prompt into short OpenAlex queries (`[factory].query_distill`, default `auto`; artifact `queries.json`), then one snowball crawl per query with shared `cap` and `cites_query=core` (`depth` 1, `per_hop_limit` 3, `most-cited`), one SearXNG grey search **per** distilled query if configured (`[factory].grey_filetype`, default `both`; skip recorded as `engine_suspended` when the engine is down), auto-create only auto-host `new` parents up to `cap` (review hits go to `search watch` inbox `factory-<id>`), PDF `run` from `--admit` (default `oa`, which includes `htmlpdf` for blog/webpage parents; `all`/`auto` adds campus, author_site, Scholar, Sci-Hub — see [scihub.md](scihub.md)), `gaps`, `rag ingest` (PDF plus htmlpdf `.md` sidecar as source `web`). Read-only corpus screening quarantines non-bibliographic/synthetic records (`excluded_synthetic_keys`) and collapses duplicate DOIs/PDFs/titles (`deduplicated_keys`) without mutating Zotero. Corpus card at `state/factory/<id>/corpus.json` (`admit`, `fetch_sources`, `counts.held_by_label`, `grey_review`, `excluded_synthetic_keys`, `deduplicated_keys`).
3. Options: two-phase frame-then-bind proposer (`review` / `argument` / `methods` / `policy`) over sanitized bibliographic key cards, normalizing `review` front-matter to standalone `Abstract` + `Methods`, prioritizing selective sub-topic anchor keys on broad collections (`>=200` items), and binding retrieved section keys and page locators deterministically with cross-section hub caps and lexical-affinity leftover routing. Validator drops free-text keys, absence claims, and methods without method passages. Fewer than two survivors → `needs_human`, no draft.
4. Default gate: stop for `paperful factory continue <id> --option N`. `--gates all` also pauses after corpus, outline revise, and claim-check. `--gates none` auto-picks the survivor with the best prompt-fit (title/headings/jobs vs the operator prompt). A narrative-review prompt auto-picks only a `review` or `policy` outline; if none survived, the run stops at `needs_human` with `resume_after: options_genre`. Survivor files are renumbered `1..n` unless every survivor is a scaffold. Hands-off collect+write: `--gates none --admit all` (or `--skip-collect` to use the local collection as-is). `paperful factory list` and `paperful factory status <id>` inspect runs and reconcile stale `running` cursors. Briefing/synthesis prompts do not use the journal Abstract/Methods/Policy skeleton.
5. Strengthen: stuff + outline-lane review on the plan. Question and approach stay frozen. Gaps without a passage go to `notes.md`.
6. Write: one section at a time, with per-batch word ceilings (`batch_cap`) across passage batches so verbose early batches cannot starve later batches or `_section_qa`, uncited-first Round-1 ordering, `[Author Year, Type]` provenance headers, live mirror `record.json` year hydration, and conservative passage-entailed pair-split marker recovery (`Methods` on review/policy/argument framings is rendered deterministically from `corpus.json` and `selection.json`). Keep a body sentence only if it ends with `[@key]` / `[@key, p. N]` / `[@key, abstract]` that resolves to a retrieved passage. Else `dropped.md`. After a kept section, a QA pass poses questions, retrieves new allowed-key passages, and completes with the same keep rule. Absence-shaped questions and empty hits do not become “nobody has done this.”
7. Finish: evidence pack, paragraph-woven `stuff` quotes, `compress`, section-locked `compose` (canonical dedupe-safe freeze), `claim_check`, `cite_support` (per-cite TRACE comments), cited-only `screen` (retractions and preprint→VoR comments on cited keys), working-paper `critique_revise` (default `FACTORY_WORKING_LANES` = `reviewers` + `claims`; `[factory].lanes = "full"` restores `marg`, `adversary`, `verify`, and `context`; masked-cite Vale filtering submission-only frontmatter rules + genre-matched MARG aspects when those lanes run + optional sampled Binoculars with timeout circuit-breaker; `full` lanes include local `context`, not `context-web`), style `rewrite`, `scrub` (including orphan `(YYYY)` lead and quote-comma repair), `discourse`, section-windowed `tell_loop`, `assess` (`assess.json` + optional single deepen pass), and section-windowed `plain_sidecar` (`draft.plain.md`; canonical `draft.md` stays the record, gated by runtime `verify_factory_output` with checkpoint rollback, initialism-checked acronym guard, and automatic `## References` synchronization). Remaining suggested findings go to `notes.md`.
8. Cite phase 1: optional Pandoc `--citeproc` (`-t gfm-raw_html`) onto `draft.styled.md` with grey-literature CSL sanitization (HTML entity unescaping, SEO pipe institution extraction, underscore title cleanup, parenthetical year fallback) and post-cite `verify_factory_output` verification (`citeproc_contract_failed` unlinks broken styled output and records `degraded` in `telemetry.json`), plus full end-to-end timings (`queries_s`, `collect_s`, `rag_ingest_s`, `options_s`, `strengthen_s`, `write_s`, `hygiene_s`, `cite_s`, `total_elapsed_s`) at `paper/telemetry.json`. Canonical `draft.md` keeps `[@key]`. No style URL downloads. Missing Pandoc → `citeproc_skipped`.
9. Declaration: after telemetry, build `paper/llm_ledger.json` from stages that ran and write `paper/declaration.md` (`--simple` / `--complete`, `--generative` / `--all`; cautious frame for catalog `depends`). See [ai-declarations](ai-declarations.md). `paperful/factory/declaration.py`.

## Disk

| File | Schema |
| --- | --- |
| `state/factory/<id>/cursor.json` | `paperful.factory.cursor.v1` |
| `state/factory/<id>/queries.json` | `paperful.factory.queries.v1` |
| `state/factory/<id>/corpus.json` | `paperful.factory.corpus.v1` |
| `state/factory/<id>/options/<n>.json` | `paperful.factory.option.v1` |
| `state/factory/<id>/selection.json` | `paperful.factory.selection.v1` |
| `state/factory/<id>/paper/draft.md` | canonical markers + banner |
| `state/factory/<id>/paper/declaration.md` | generative AI statement (from ledger) |
| `state/factory/<id>/paper/llm_ledger.json` | `paperful.factory.llm_ledger.v1` |
| `state/factory/<id>/paper/draft.checkpoint.md` | pre-hygiene honest checkpoint for rollback |
| `state/factory/<id>/paper/dropped.md` | rejected sentences |
| `state/factory/<id>/paper/cites.jsonl` | item_key / citekey / pages |
| `state/factory/<id>/paper/draft.styled.md` | citeproc display copy |
| `state/factory/<id>/paper/draft.plain.md` | optional readability sidecar (not the record) |
| `state/factory/<id>/paper/telemetry.json` | `paperful.factory.telemetry.v1` |
| `state/cite-support/<stamp>/` | `paperful.cite_support.v1` pack from finish `cite_support` |

Key `[factory]` settings beyond core gates/caps: `finish_profile` (`full` / `fast`), `critique_passes` (default `1`), `ai_model_timeout_s` (default `90.0`), `allow_synthetic_items` (default `false`), and `collect_min_relevance` (default `0.25`). Unexpected code exceptions in core honesty steps (`claim_check`, `cite_support`, `screen`) record `degraded` in `telemetry.json` and `note = "degraded_core_hygiene"` on `cursor.json`.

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
