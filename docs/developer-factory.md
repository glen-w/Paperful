# Factory verb (contributor)

`paperful factory` is a local, passage-bound working-paper pipeline. It is **off** until `[factory].enabled = true`. The files it writes are a draft a human revises. They are not a submission.

This page is developer documentation. Public comparison / why / command tables do not describe the verb.

The implementation lives on the local branch `local/factory`. Do not push it as a public release until product copy is decided.

## Clock

1. Preflight: `[factory]`, `[snowball]`, `[rag]`, `[llm]` already on. `-C` required (created if missing). `eoi` refused. `plots = true` and `cap = 0` are config errors.
2. Collect: snowball from the prompt (`depth` 1, `per_hop_limit` 3, `most-cited`), SearXNG grey if configured (skip recorded), auto-create new parents up to `cap`, OA `run`, `gaps`, `rag ingest`. Corpus card at `state/factory/<id>/corpus.json`.
3. Options: three grounded framings (`review` / `argument` / `methods` / `policy`). Validator drops free-text keys, absence claims, and methods without method passages. Fewer than two survivors → `needs_human`, no draft.
4. Default gate: stop for `paperful factory continue <id> --option N`. `--gates all` also pauses after corpus, outline revise, and claim-check. `--gates none` auto-picks the first survivor.
5. Strengthen: stuff + outline-lane review on the plan. Question and approach stay frozen. Gaps without a passage go to `notes.md`.
6. Write: one section at a time. Keep a sentence only if it ends with `[@key]` / `[@key, p. N]` / `[@key, abstract]` that resolves to a retrieved passage. Else `dropped.md`.
7. Finish: claim-check, stuff insert (quote + allowed key only), screen comments, peer-review, rewrite, scrub, tell-loop (revert if markers break or Binoculars gets worse).
8. Cite phase 1: optional Pandoc `--citeproc` onto `draft.styled.md`. Canonical `draft.md` keeps `[@key]`. No style URL downloads. Missing Pandoc → `citeproc_skipped`.

## Disk

| File | Schema |
| --- | --- |
| `state/factory/<id>/cursor.json` | `paperful.factory.cursor.v1` |
| `state/factory/<id>/corpus.json` | `paperful.factory.corpus.v1` |
| `state/factory/<id>/options/<n>.json` | `paperful.factory.option.v1` |
| `state/factory/<id>/selection.json` | `paperful.factory.selection.v1` |
| `state/factory/<id>/paper/draft.md` | canonical markers + banner |
| `state/factory/<id>/paper/dropped.md` | rejected sentences |
| `state/factory/<id>/paper/cites.jsonl` | item_key / citekey / pages |
| `state/factory/<id>/paper/draft.styled.md` | citeproc display copy |

Golden cursor: `tests/fixtures/factory_cursor_v1/cursor.json`.

## Honesty

- No sentence in `draft.md` without a resolving marker
- No page cite for unread / `public-metadata-only`
- Empty precedent is not “nobody has done this”
- `context-web` must not add bibliography entries
- `dedupe --apply` is never called
- Sci-Hub / Scholar are not on this path
- Banner on `draft.md` and `draft.styled.md`

## Next testing priority

Fixture and fake-LLM tests in `tests/test_factory.py` are the CI bar. A later pass should add: live Ollama dogfood (opt-in, not CI), a tiny gold corpus, and a structural contract on `draft.md` (banner, markers, drops). Do not download models in the default suite.
