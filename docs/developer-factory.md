# Factory verb (contributor)

`paperful factory` is a local, passage-bound working-paper pipeline. It is **off** until `[factory].enabled = true`. The files it writes are a draft a human revises. They are not a submission.

Product copy: [Factory](factory.md). This page is developer documentation. Public comparison / why / command tables do not describe the verb.

The implementation lives on the local branch `local/factory`. Do not push it as a public release until product copy is decided.

## Clock

1. Preflight: `[factory]`, `[snowball]`, `[rag]`, `[llm]` already on. `-C` required (created if missing). Bare `preset eoi` without `--admit campus`/`all` refused. `plots = true` and `cap = 0` are config errors.
2. Collect: distill the prompt into short OpenAlex queries (`[factory].query_distill`, default `auto`; artifact `queries.json`), then one snowball crawl per query with shared `cap` and `cites_query=core` (`depth` 1, `per_hop_limit` 3, `most-cited`), one SearXNG grey search **per** distilled query if configured (`[factory].grey_filetype`, default `both`; skip recorded as `engine_suspended` when the engine is down), auto-create only auto-host `new` parents up to `cap` (review hits go to `search watch` inbox `factory-<id>`), PDF `run` from `--admit` (default `oa`, which includes `htmlpdf` for blog/webpage parents; `all`/`auto` adds campus, author_site, Scholar, Sci-Hub — see [scihub.md](scihub.md)), `gaps`, `rag ingest` (PDF plus htmlpdf `.md` sidecar as source `web`). Corpus card at `state/factory/<id>/corpus.json` (`admit`, `fetch_sources`, `counts.held_by_label`, `grey_review`).
3. Options: three grounded framings (`review` / `argument` / `methods` / `policy`). Validator drops free-text keys, absence claims, and methods without method passages. Fewer than two survivors → `needs_human`, no draft.
4. Default gate: stop for `paperful factory continue <id> --option N`. `--gates all` also pauses after corpus, outline revise, and claim-check. `--gates none` auto-picks the survivor with the best prompt-fit (title/headings/jobs vs the operator prompt). Hands-off collect+write: `--gates none --admit all`. Briefing/synthesis prompts do not use the journal Abstract/Methods/Policy skeleton.
5. Strengthen: stuff + outline-lane review on the plan. Question and approach stay frozen. Gaps without a passage go to `notes.md`.
6. Write: one section at a time, in passage batches from a stratified cover. Keep a sentence only if it ends with `[@key]` / `[@key, p. N]` / `[@key, abstract]` that resolves to a retrieved passage. Else `dropped.md`. After a kept section, a QA pass poses questions, retrieves new allowed-key passages, and completes with the same keep rule. Absence-shaped questions and empty hits do not become “nobody has done this.”
7. Finish: stuff quotes into citing sections, compose rewrite (markers frozen), then claim-check, cite-support (per-cite comments), screen (retractions and preprint→VoR comments), critique-revise (cap 2; `full` lanes include local `context`, not `context-web`), style rewrite, scrub, discourse, tell-loop. Assess writes `assess.json` and may deepen once from unused passages. Then one fail-open readability rewrite onto `draft.plain.md` (canonical `draft.md` stays the record). Remaining suggested findings go to `notes.md`. Critique cannot change the citation marker set.
8. Cite phase 1: optional Pandoc `--citeproc` onto `draft.styled.md`. Canonical `draft.md` keeps `[@key]`. No style URL downloads. Missing Pandoc → `citeproc_skipped`.

## Disk

| File | Schema |
| --- | --- |
| `state/factory/<id>/cursor.json` | `paperful.factory.cursor.v1` |
| `state/factory/<id>/queries.json` | `paperful.factory.queries.v1` |
| `state/factory/<id>/corpus.json` | `paperful.factory.corpus.v1` |
| `state/factory/<id>/options/<n>.json` | `paperful.factory.option.v1` |
| `state/factory/<id>/selection.json` | `paperful.factory.selection.v1` |
| `state/factory/<id>/paper/draft.md` | canonical markers + banner |
| `state/factory/<id>/paper/dropped.md` | rejected sentences |
| `state/factory/<id>/paper/cites.jsonl` | item_key / citekey / pages |
| `state/factory/<id>/paper/draft.styled.md` | citeproc display copy |
| `state/factory/<id>/paper/draft.plain.md` | optional readability sidecar (not the record) |
| `state/cite-support/<stamp>/` | `paperful.cite_support.v1` pack from finish `cite_support` |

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
