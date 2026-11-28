# Writing and finishing toolchain

Scope: the writing half only (after a user has already selected one outline / framing / approach / option). Source of truth is the repo at `/Users/89298/Documents/paperful`. Prior notes that called `stuff` unshipped are stale: `paperful stuff` is a registered verb, documented in [docs/commands.md](docs/commands.md) and implemented in [paperful/stuff.py](paperful/stuff.py).

Status words used below: **shipped** (CLI verb writes the named files), **partial** (a related artifact exists but does not do the factory step), **missing** (no verb, prompt, or pack).

No verb consumes a selected framing and emits a manuscript. The product comparison states that outright: “Paperful does not generate manuscripts” and “Paperful writing help is peer-review, suggest edits, and extra-cite suggestions (`stuff` does not insert cites)” — [docs/comparison.md](docs/comparison.md).

## What do `stuff`, `ask`, `ask --claim-check`, `synthesize`, `summarize`, `evidence`, `extract-sections`, `rag questions`, `rag answered`, and `precedent` write to disk?

### Takeaway

Every one of these verbs is **shipped** and writes under `state/`. None writes a manuscript, a `.bib` inside the draft, or a `\cite{}`. The closest paper-shaped output is `synthesize`, which writes an HTML literature-review report from summary notes that already exist. `stuff` is a citation-suggestion pack, not an unshipped stub.

### Cited Findings

- **`stuff` — shipped, zero prose.** Module docstring: “`paperful.stuff.pack.v1`: extra library cites per claim. No LLM prose.” Schema `paperful.stuff.pack.v1`. Required keys: `schema`, `stuff_id`, `created_at`, `scope`, `lane`, `k`, `input`, `counts`, `rows`, `skips`. Lanes `manuscript` | `outline`. Honesty banner: “Similarity is not proof the source supports the claim. Extra cites belong in Zotero before `\cite`; this pack does not invent BibTeX.” `write_pack` writes `state/stuff/<id>/<stamp>/pack.json` and `pack.md`. Hits carry `item_key`, `title`, `pages`, `score`, `passage`, `doi`, `year`. Skips: `short`, `biblio`, `over_cap`, `empty` (docs); outline also skips canonical References / Acknowledgements. Does not need `[llm]`. Fail closed if the index is missing or empty. `--item` XOR `--file`. `--dry-run` writes nothing. Never writes Zotero. Also a run report via the shared run writer (`state/runs/<stamp>-stuff.json`, documented). — [paperful/stuff.py](paperful/stuff.py); [docs/stuff.md](docs/stuff.md); [docs/commands.md](docs/commands.md)
- **`ask` (one question) — shipped, one cited answer, not a paper.** Needs `[rag].enabled`, `[llm].enabled`, and a built index. Prints an answer with `[S1]` markers, then Sources lines that include title, pages, and the library item key (example in docs: `[2WZ8G7GW]`). When the model cites nothing, unused passages are listed as “Retrieved, not cited.” Each run calls `write_command_report(..., command="ask")`, which lands at `state/runs/<stamp>-ask.json` (`write_run_report` names the file `{stamp}-{cmd}.json`). TTY follow-ups (no question on the command line) also save a thread at `state/rag/threads/<id>.json`, schema `paperful.rag.thread.v1`. Follow-ups rewrite the retrieval query; the model still sees the conversation. One-shot CLI answers are independent unless `--thread`. `--focus` (`default|questions|gaps|methods|answered|conflict`) is a bundled system prompt, not a third mode. `--prompt FILE` wins over focus. — [docs/rag.md](docs/rag.md); [paperful/ask_cmd.py](paperful/ask_cmd.py); [paperful/runreport.py](paperful/runreport.py); [paperful/rag/thread.py](paperful/rag/thread.py)
- **`ask --from-file` — shipped batch pack.** `write_pack` writes `state/ask-batch/<stamp>/pack.json` (`paperful.ask_batch.v1`) and `answers.md`. Optional `--apply -C … --to zotero|both` writes one collection note tagged `paperful-ask-batch`. `--apply` with `--to disk` exits 1. Unchanged question + focus + index tip rows are skipped unless `--force`. — [paperful/rag/batch.py](paperful/rag/batch.py); [paperful/ask_cmd.py](paperful/ask_cmd.py); [docs/rag.md](docs/rag.md)
- **`ask --claim-check` — shipped labels, no model, no inserted cites.** Schema `paperful.claim_check.v1`. Module: “No LLM. No invented citations. Similarity is not a truth verdict.” Labels: `supported` (quote that occurs in a held chunk, plus item key and pages), `mixed` (fixed phrase “passages touch this topic and do not state the claim”), `unsupported` (no index hit). `write_pack` writes `state/ask-claims/<stamp>/pack.json` and `pack.md`. Keys: `schema`, `claim_check_id`, `created_at`, `scope`, `k`, `input`, `counts`, `rows`, `skips`. Banner: “it does not insert citations.” `--apply` and `--from-file` are invalid. `--item` is the manuscript; `-C` is search scope. Fail closed if `[rag]` is off or the index is empty. Also writes `state/runs/<stamp>-ask.json` with `claim_check: true`. — [paperful/claim_check.py](paperful/claim_check.py); [paperful/ask_cmd.py](paperful/ask_cmd.py); [docs/rag.md](docs/rag.md); [docs/commands.md](docs/commands.md)
- **`summarize` — shipped per-item HTML note, not a manuscript.** `write_summary_disk` writes `state/summaries/<key>.html` (`summaries_dir` = `state/summaries`). Default dest `both`: that HTML plus one tagged child note in the reference manager. `--to disk` leaves the library tree clean. Builtin prompt asks for Objective / Methods / Key findings / Limitations. Footer: `paperful · <model> · <UTC date> · prompt <sha8>`. `--receipts` drops sentences that cannot quote the held PDF and appends a Receipts list (`p. N: “quote”`); if nothing quotes, the item is skipped and no empty file is written. `[summarize].style = ste` appends ASD-STE100 constraints (≤25 words/sentence) and a post-check (`warn` | `fail`). Refuses an item flagged by PDF-identity lint unless `--force`. Also `state/summarize-skip.jsonl` and `state/summarize-miss.md`. — [paperful/summarize.py](paperful/summarize.py); [paperful/config.py](paperful/config.py); [docs/llm.md](docs/llm.md); [docs/commands.md](docs/commands.md)
- **`synthesize` — shipped HTML review of those notes, the only multi-paper prose.** Reads `state/summaries/<key>.html` (else the tagged child note). Does not reopen PDFs. `write_report_files` writes `state/reports/<slug>.html` and `<slug>.json` (`paperful.synthesis.v1`, source hashes). `--dry-run` prints counts and a **chunk plan** (how notes fit `[synthesize].max_context_chars`) and does not call the model. Layouts cite only `[Surname Year]`: `default` (Corpus / Themes / agreement / disagreements / gaps / reading order), `conflict` (camps, no smoothed narrative), `review` (Abstract / Research question / Methods in this set / Findings / Limits / Conclusions). `--prompt FILE` overrides the layout. After the model text, Paperful appends Sources (key, DOI, source note’s model and date), Not included, and any `[Surname Year]` that matches no source. Unless `--to disk`, one standalone note per named `-C` collection, tags `paperful-report` and `paperful-report:<slug>`. Run report: `state/runs/<stamp>-synthesize.json`. — [paperful/synthesize.py](paperful/synthesize.py); [docs/llm.md](docs/llm.md); [docs/commands.md](docs/commands.md)
- **`evidence` — shipped quote table over held PDFs, no model.** `write_pack` writes `state/evidence/<stamp>/pack.json` (`paperful.evidence.v1`), `pack.md`, and `table.csv`. Frozen keys: `schema`, `evidence_id`, `created_at`, `scope`, `rows`, `counts`, `skips`. Columns: design (Extra `study_design`, else Zotero item type, else `unspecified`), n, method, finding, loc. Every cell is a quote that occurs in the PDF or the literal `check this`. Reuses `state/sections/<key>.json` when present. `--apply` is refused (exits 1). Not a verdict and does not invent statistics. Docs point draft-sentence support at `ask --claim-check`, not this verb. — [paperful/evidence.py](paperful/evidence.py); [docs/evidence.md](docs/evidence.md); [docs/commands.md](docs/commands.md)
- **`extract-sections` — shipped IMRaD JSON per mirror item, not a draft.** `write_item` writes `state/sections/<key>.json`, schema `paperful.sections.v1`. Fields entries: `text`, `provenance` `rule|grobid|llm`, optional `heading` / `pages`; optional raw `sections` map; optional `engine`. Deterministic heading lane always runs; `--grobid` prefers TEI (`state/grobid/<sha256>.tei.xml`) and falls back; `--llm` fills only missing MVP fields. Skips an existing file unless `--force`. Does not need `[rag].enabled`. Does not write reference-manager notes. Run report: `state/runs/<stamp>-extract-sections.json`. — [paperful/sections/command.py](paperful/sections/command.py); [docs/rag.md](docs/rag.md); [docs/commands.md](docs/commands.md)
- **`rag questions` — shipped extracted questions, not proposed framings.** Schema `paperful.rag.questions.v1`. `write_item` writes `state/rag/questions/<key>.json` with `item_key`, `title`, `year`, and `questions` whose provenance is `rule` or `llm` (`--llm` / `[rag].extract_questions_llm`). Rules run on indexed page text plus abstract. `--dry-run` writes nothing. — [paperful/rag/questions.py](paperful/rag/questions.py); [docs/rag.md](docs/rag.md); [docs/commands.md](docs/commands.md)
- **`rag answered` — shipped verdict pack over those questions (or a file).** Schema `paperful.rq_answered.v1`. Reuses the batch engine with focus `answered`. `write_pack` writes `state/rq-answered/<stamp>/pack.json` and `pack.md`. Row verdicts: `answered` | `partial` | `not_found`, plus `answer`, `cited`, `sources`. `--after-item` keeps only newer years and drops the asking paper from retrieval. — [paperful/rag/answered.py](paperful/rag/answered.py); [docs/rag.md](docs/rag.md); [docs/commands.md](docs/commands.md)
- **`precedent` — shipped discovery pack, always dry-run.** Schema `paperful.precedent.pack.v1`. Module: “This pack never claims absence of prior art.” `write_pack` writes `state/precedent/<stamp>-<scope>/pack.json`, `pack.md`, and `dois.txt` (public-metadata DOIs whose `suggested_action` is `ingest-dois` only). Required keys: `schema`, `scope`, `created_at`, `query`, `counts`, `findings`, `rows`. Row evidence is `held` (passage from the local index) or `public-metadata-only` (OpenAlex). Empty public hits mean OpenAlex returned nothing for this query and budget. `--seed-doi` adds similar neighbours. Does not fetch PDFs. Distinct from `ask --focus gaps` (held PDFs only) and `refs gap` (cited-in-PDF). Run report: `state/runs/<stamp>-precedent.json`. — [paperful/precedent.py](paperful/precedent.py); [docs/commands.md](docs/commands.md)

How much of a paper each can produce:

| Verb | Manuscript prose | Traceable cite into a draft |
| --- | --- | --- |
| `stuff` | none | suggestion rows only (`item_key` + pages + passage) |
| `ask` | one answer paragraph | `[S1]` + item key in the answer / run JSON, not in a paper file |
| `ask --claim-check` | none (labels) | quote + item key + pages on the sentence, not inserted |
| `summarize` | one HTML note per held PDF | page quotes when `--receipts` |
| `synthesize` | one HTML review of those notes | `[Surname Year]` plus a Sources list of keys/DOIs; not `\cite` |
| `evidence` | a CSV/Markdown table | quote + page loc, or `check this` |
| `extract-sections` | structured fields | none |
| `rag questions` / `rag answered` | extracted RQs and verdicts | cited sources on answered rows |
| `precedent` | none | held passages or OpenAlex metadata |

### Inferences

- A factory that “writes the paper” cannot call any of these as the drafting step. They are retrieval, notes, tables, or a summary-of-summaries. `synthesize --layout review` is the only bundled shape that looks like a short review article, and it is still a report over notes, not a user-selected framing.
- `stuff` being documented and writing `paperful.stuff.pack.v1` closes the old “unshipped” gap. The remaining gap is insertion, which the banner and the comparison page both refuse.

### Gaps

- This pass did not execute the CLI against a live index, so on-disk examples are the writers’ paths and schemas, not a captured sample pack.
- Exact JSON shape of a single `ask` answer inside `state/runs/<stamp>-ask.json` (beyond `command="ask"` and the documented questions/answers/sources) was not line-quoted from the report builder.

## Is there a style pass, rewrite, or humanise verb?

### Takeaway

**`rewrite` is a shipped verb** (workbench label: Suggest edits). It applies an existing peer-review pack to a manuscript you already have. **Style is a rewrite area (default), a set of Vale YAML packs, and four prompt files — not its own verb.** **Humanise / humanize does not exist** anywhere in `*.py`, `*.md`, `*.toml`, or `*.yml`. The style prompt forbids the usual humanise move (“No first-person soul”).

### Cited Findings

- **`paperful rewrite` — shipped verb.** `paperful/rewrite.py` (`SCHEMA = paperful.rewrite.pack.v1`) plus `rewrite_cmd.py`, `rewrite_areas.py`, `rewrite_plan.py`, `rewrite_llm.py`, `rewrite_docx.py`, `rewrite_office.py`, `rewrite_pdf.py`, `rewrite_sanitize.py`, and tests in `tests/test_rewrite.py`. Docs: “It is apply-from-peer-review. It does not re-run peer-review, does not overwrite the source file, and does not write to the reference manager.” `--pack`, `--item`, and `--file` locate the peer-review pack. `--file` with `--pack` is allowed: the pack supplies findings; `--file` is the manuscript to edit. Exit 1 if no pack exists. Never calls `build_peer_review`. Writes `state/rewrites/<peer-review-id>/<stamp>/` as `plan.json` (`paperful.rewrite.plan.v1`), `pack.md`, `pack.json`. Optional outputs: `edits` (always in the plan), `sidecar`, `tracked` (`tracked.docx` / `tracked.pptx` / `tracked.odt`; markdown and other text sources get a Word spine), `odt` (`tracked.odt`), `pdf` (`tracked.pdf`). `--dry-run` writes nothing. Not in `paperful all`. — [docs/rewrite.md](docs/rewrite.md); [docs/commands.md](docs/commands.md); [paperful/rewrite.py](paperful/rewrite.py)
- **Areas (flags on the verb, not separate verbs).** Default `style`. Repeatable `--area`: `style`, `cites`, `structure`, `comments`, `all`. `style`: Vale, glossary/acronyms, `long_sentence` / `hedge_words` / `passive_voice`, academic discourse (`weasel_citation`, `hype_copy`, `chatbot_residue`, `marketing_closer`, `discourse_scaffold`), and unquoted `text_overlap` as a **comment** naming a held item key and pages. “Overlap comments … do not insert a cite.” Glossary `suggested` and obvious Vale swaps are deterministic and run with `[llm]` off. `cites` (off): bibliography locators; cite keys only from the extract/pack; retracted / withdrawn / EoC cites are comments, never deletes. `structure` (off): missing headings, float caption/mention, missing ethics/data mentions. “No invented results.” `comments` (off): reviewer notes as comments. Always skip: dismissed rows, direct quotations, AI-tells / Binoculars, PaperGuard, file-health, metrics summaries, identity lint, non-actionable praise. “AI-tell codes stay skipped so Suggest edits is not a detector scrubber.” — [docs/rewrite.md](docs/rewrite.md)
- **Prompt files, not verbs.** `prompts/rewrite-style.md`, `prompts/rewrite-structure.md`, `prompts/rewrite-cites.md`, `prompts/rewrite-comments.md`. Config `[[rewrite.specialists]]` `prompt = "default"` or a path such as `prompts/rewrite-style.md`. Style prompt: “Keep the paper's academic voice. No first-person "soul", anecdotes, or invented specifics. Do not invent numbers, named studies, citations, URLs, or experiments.” Cites prompt: “Never invent a citation key, DOI, or author-year that is not already in PAPER_CONTENT or the finding.” Structure prompt: a missing section “may insert a heading plus a one-line stub that the author must fill.” LLM is required only when a selected area still has findings without a deterministic replacement. — [prompts/rewrite-style.md](prompts/rewrite-style.md); [prompts/rewrite-cites.md](prompts/rewrite-cites.md); [prompts/rewrite-structure.md](prompts/rewrite-structure.md); [docs/rewrite.md](docs/rewrite.md); [docs/llm.md](docs/llm.md)
- **`styles/` — Vale style packs, not a verb.** [styles/README.md](styles/README.md): “Example Vale packs for optional `paperful peer-review --vale`.” Packs: `JMLC` (Harvard author–year), `JCP` (author–year), `MarinePolicy` (numbered `[1]`), `PaperfulAi` (promotional / chatbot leftovers; “Not venue-specific”). “Do not enable `JCP` and `MarinePolicy` together.” None is an official journal package. Wired by copying `vale.ini.example` to `.vale.ini` and running `peer-review --vale`. `PaperfulAi` README: “hygiene, not an authorship detector and not a Turnitin bypass.” — [styles/README.md](styles/README.md); [styles/PaperfulAi/README.md](styles/PaperfulAi/README.md); [docs/peer-review.md](docs/peer-review.md)
- **Humanise — missing.** A repo search for `humanis` / `humanize` in `*.py`, `*.md`, `*.toml`, and `*.yml` returned no matches. There is no humanise verb, prompt, style pack, or doc. The nearest opposites are: rewrite style forbidding “first-person soul”; `PaperfulAi` flagging chatbot leftovers; rewrite copy sanitizer (invisible Unicode, C2PA, token-tracker channels) with the explicit line “This is not a Turnitin or GPTZero bypass.” — [docs/rewrite.md](docs/rewrite.md); [prompts/rewrite-style.md](prompts/rewrite-style.md)
- **`[summarize].style = ste` is a summary-note constraint, not a manuscript style pass.** It applies only when summarizing a held PDF. — [docs/llm.md](docs/llm.md)
- Other `prompts/` files are peer-review reviewer prompts (`peer-review-foundations.md`, `peer-review-line-editor.md`, `peer-review-openreview.md`, `peer-review-hoops-book.md`), not drafters. — [prompts/](prompts/)

### Inferences

- A factory “style” toggle can call `peer-review --vale` (findings) and then `rewrite --area style` (edits). Both require a manuscript file that already exists and, for rewrite, a peer-review pack. They do not restyle a generated draft that was never reviewed.
- A factory “humanise” toggle has nothing to call. Shipping one would be a new prompt and a new verb or rewrite area. The current style prompt is written to prevent that behaviour.

### Gaps

- Whether a user-local Vale ini (gitignored under `styles/`) exists on this machine was not checked. Shipped examples are the four packs above.
- `rewrite` specialist prompt resolution (`prompt = "default"` vs the four files) was read from docs and the style file, not from every branch of `rewrite_llm.py`.

## What does `peer-review` check, and can it run on a factory-produced draft (`--file`)? What does it refuse?

### Takeaway

**Shipped.** `paperful peer-review --file PATH` is a first-class input, same as `--item`, so a factory draft on disk can be reviewed if it is a supported format. The verb checks an existing manuscript and writes a pack. It refuses to be a referee, to upload the file, to score it, to insert citations, and to run review lanes after an identity mismatch unless `--force`. `--apply` (a library child note) is refused for `--file`.

### Cited Findings

- **Output.** `write_pack` writes `state/peer-reviews/<id>/<stamp>/pack.json` (`paperful.peer_review.pack.v1`) and `pack.md`. `<id>` is the library item key or `file-<filename-stem>` for `--file`. Dismissals: `state/peer-reviews/<id>/dismissed.jsonl`. Run report: `state/runs/<stamp>-peer-review.json`. `--dry-run` does not write `state/peer-reviews/`. Workbench uploads copy to `state/peer-reviews/uploads/<stamp>-<safe>/` (40 MB cap) and never write `out/` or the reference manager. — [paperful/peer_review.py](paperful/peer_review.py); [docs/peer-review.md](docs/peer-review.md)
- **`--file` formats.** pdf, txt, md, html, htm, docx, odt, rtf, pptx, and legacy `.doc` if `antiword` / `catdoc` / `soffice` is on PATH (else exit 1). Also `csv` / `xlsx` / `xls` so PaperGuard can scan a table (`xlsx`/`xls` have no text extract; checkers see an empty document). “Unknown binaries are refused.” `--item` and `--file` are mutually exclusive. `-C` is the overlap / cited-not-in-library corpus, not the manuscript. — [docs/peer-review.md](docs/peer-review.md)
- **Always-on checkers (no model), lane `checked` unless noted.** File health (`needs_ocr`, `empty_extract`, `short_pdf`, `skipped_not_pdf`). Structure (`missing_section` for methods, results, limitations, related work). Identity / integrity (lint codes; `pps_*`). Bibliography (`cite_not_in_bibliography`, `bibliography_not_cited`, `cited_not_in_library`). Cited-work status online (`unresolved_doi`, `cited_retracted`, `cited_withdrawn`, `cited_expression_of_concern`, `citation_age`, `self_citation`). Floats (`caption_not_referenced`, `mention_without_caption`). Acronyms (`acronym_undefined`; glossary mismatch when `state/glossary/` has entries). Abstract numbers (`abstract_number_missing`, info). Reproducibility / ethics (`missing_mention`: limitations, data, funding, ethics, COI, code/data URL). Checklists (`checklist_prisma` / `checklist_consort`, mention only). Stats (`statcheck_p_mismatch`, `grim_impossible_mean`, `p_without_n`). Prose (`long_sentence` ≥40 words, `hedge_words`, `passive_voice` as info; skips quotations). Metrics (`readability_summary`, `lexical_diversity_summary`). Heuristic AI-prose tells are **suggested** info (`ai_tell`, `ai_tell_summary`, `ai_tells_abstain` below 150 words), “not proof of authorship.” Library overlap: `text_overlap` against `state/rag/text/` with actions `cite` / `quote` / `review`; “Flags to review, not a plagiarism verdict.” Quoted spans are skipped. — [docs/peer-review.md](docs/peer-review.md)
- **Optional, off unless asked.** `--lane` `reviewers` | `marg` | `adversary` | `outline` | `claims` | `verify` | `context` | `context-web` (each needs `[llm].enabled`, else `skipped: llm_disabled` and the pack still writes). `--ai-model` (Binoculars). `--vale` (house style, **checked** `vale_*`; missing binary records `vale_unavailable` and the rest of the pack still runs). `--forensics` (PaperGuard subprocess, **suggested**). `--grobid` changes chunking for marg / claims / verify only. — [docs/peer-review.md](docs/peer-review.md); [docs/llm.md](docs/llm.md)
- **What it refuses.** “This is a pre-submission / reading-aid pack, not a referee and not Google Deep Review. It does not upload the manuscript and does not call a similarity API.” No overall score. “Do not narrate misconduct.” Identity mismatch “refuses all review lanes unless `--force`.” Offline skips Crossref/OpenAlex (`doi_status_skipped_offline` / `identity_skipped_offline`). `--apply` “posts a tagged child note only for a library `--item`. Uploads stay disk-only.” Overlap comments in Suggest edits “do not insert a citation.” `context-web` is the only peer-review path that may query OpenAlex / SearXNG, and only when opted in; it is metadata, not a fetched PDF. `--lane claims` “is not a truth verdict, not accept/reject, and not a paper generator.” `--lane verify` “is not Deep Review.” `--lane outline` “Not a finished-manuscript verdict.” — [docs/peer-review.md](docs/peer-review.md)
- **`--file` on a factory draft is allowed by contract** because `--file` is any supported path, not a library item. The verb does not know the word factory. A draft the factory wrote as `.md` or `.docx` is in the format table. A draft that is not one of those suffixes is an unknown binary and is refused. New packs store an input file hash; `rewrite` warns on drift if a later `--file` does not match, and still tries to re-align unique quotes. — [docs/peer-review.md](docs/peer-review.md); [docs/rewrite.md](docs/rewrite.md)

### Inferences

- The intended factory sequence “write, then review” can end with `peer-review --file <draft>`. It cannot start there. Review does not create the draft, and `rewrite` will not run until that pack exists.
- Overlap action `cite` is a finding label (“distinctive span also in a held PDF”), not an inserted citation. Stuff remains the extra-cite pack for merely similar sentences.

### Gaps

- The exact exit code when `--file` is an unknown binary was read as “exit 1” only for legacy `.doc` without a converter. Other unknown binaries are documented as “refused” without a quoted exit code in the section read.
- Whether `--apply` on `--file` exits 1 or is a CLI error was documented as “needs `--item`” / “uploads stay disk-only,” not line-quoted from the command parser.

## How are citations inserted today, and can a factory emit a draft with traceable citations back to mirror PDFs / item keys?

### Takeaway

**Citations are not inserted into a manuscript.** Traceability exists in packs (item key, pages, passage or quote, sometimes DOI). A factory can attach those packs beside a draft. It cannot, with current tools, emit a draft whose body contains `\cite{}` or CSL that resolves to mirror PDFs. CSL/Quarto is explicitly parked. BibTeX export is a library dump, not a draft bibliography.

### Cited Findings

- **`stuff` does not insert.** Banner and docs: “this pack does not invent BibTeX”; “Not auto-insert into the manuscript. `--apply` and stance labels stay later.” Rows are quote + locator + ≤ k hits (`item_key`, title, pages, score, passage snippet). “Extra cites belong in Zotero before `\cite`.” — [paperful/stuff.py](paperful/stuff.py); [docs/stuff.md](docs/stuff.md)
- **`ask --claim-check` does not insert.** Banner: “it does not insert citations.” Supported rows include a quote that occurs in the held chunk plus item key and pages. — [paperful/claim_check.py](paperful/claim_check.py); [docs/rag.md](docs/rag.md)
- **`rewrite --area cites` does not invent keys.** “Cite keys only from the extract/pack.” Prompt: “Never invent a citation key, DOI, or author-year.” `cite_not_in_bibliography` may insert a bibliography line only if the cited key/text is already in the body. `text_overlap` comments name a held item key and pages and “do not insert a `\cite{}`.” — [docs/rewrite.md](docs/rewrite.md); [prompts/rewrite-cites.md](prompts/rewrite-cites.md)
- **`peer-review` overlap action `cite` is a flag**, for a distinctive span under 20 words that also appears on a held PDF page. “Suggest edits comments the copy with that item key and does not insert a citation.” — [docs/peer-review.md](docs/peer-review.md)
- **`synthesize` cites surname-year in HTML**, then appends a Sources list with library key and DOI. That is traceable from the report back to items, not a manuscript cite command, and not a link to the mirror PDF path. — [docs/llm.md](docs/llm.md)
- **`ask` answers** use `[S1]` plus a Sources block with pages and the item key. The answer is stdout and `state/runs/<stamp>-ask.json` (and batch `answers.md`), not a paper. — [docs/rag.md](docs/rag.md)
- **BibTeX export is shipped and separate.** `paperful export` writes the scoped library as RIS, BibTeX, or EndNote XML (`paperful/export_cmd.py`, `paperful/interop/bibtex.py`). It is a catalogue dump (`--collection` or `--library`), not a citation pass over a draft. MCP `proposal_export` / report export accept `bibtex` or `ris` for packs, same family. — [paperful/export_cmd.py](paperful/export_cmd.py); [paperful/interop/bibtex.py](paperful/interop/bibtex.py); [docs/commands.md](docs/commands.md)
- **CSL is missing as a Paperful feature.** Roadmap: “Point at Better BibTeX + Quarto (do not vendor CSL)” and “Park CSL/Quarto as a Paperful feature — point people at Better BibTeX.” Comparison: “Living cites without a model: Better BibTeX → Quarto.” — [docs/ROADMAP.md](docs/ROADMAP.md); [docs/comparison.md](docs/comparison.md)
- **Traceability that does exist, if a factory kept the packs:** `stuff` hit `item_key` + `pages` + `passage` + optional `doi`; claim-check hit `item_key` + `pages` + `quote`; precedent held rows are passages from the index; `state/rag/text/<key>.json` is the page cache overlap and claim lanes read. Mirror PDFs live under `out/` (the index is built from that mirror). None of those writers emit a draft that points at `out/<key>.pdf`. — [paperful/stuff.py](paperful/stuff.py); [paperful/claim_check.py](paperful/claim_check.py); [docs/rag.md](docs/rag.md)

### Inferences

- A factory can emit a draft **plus** a `stuff` or claim-check pack and honestly call the citations traceable. It cannot emit a draft whose sentences already contain those citations unless it invents the insertion step the banners forbid.
- Item keys in those packs are the join key back to the mirror. DOI is optional on a stuff hit and is not a file path.

### Gaps

- The on-disk layout of a mirror PDF (`out/` folder name vs item key) was not re-read in this pass. Docs say the index is built from the mirror and overlap reads `state/rag/text/`.
- Whether `proposal_export` (MCP) writes a `.bib` next to a manuscript or only returns text was not opened beyond the format enum `bibtex|ris`.

## What would “propose outline / framings / approaches / options” require? Is there any verb that proposes structures?

### Takeaway

**No verb proposes alternative outlines, framings, approaches, or options.** Existing tools either retrieve questions and passages, chunk notes for a summary-of-summaries, or review an outline the user already wrote. A factory “propose” step would be new.

### Cited Findings

- **`peer-review --lane outline` reviews a plan; it does not invent one.** “Treats the extract as a plan, not a finished paper. Deterministic heading detection builds a section skeleton (word counts; `outline_thin` when a named section has almost no body).” One JSON turn emits pressure codes: `outline_claim`, `outline_warrant`, `outline_gap`, `outline_scope`, `outline_balance`, `outline_evidence`, `outline_audience`, `outline_sequence`. `pack.md` gains an Outline section. Top-level `outline` on the pack is that skeleton when the lane ran. Input example is an existing file: `peer-review --file ./outline.docx --lane outline`. “Not a finished-manuscript verdict.” — [docs/peer-review.md](docs/peer-review.md)
- **`stuff --lane outline` consumes an outline.** “one row per section (`outline_slices`)”; query is `{heading} {body}`. It searches the index for extra cites. It does not propose the headings. — [docs/stuff.md](docs/stuff.md)
- **`synthesize --dry-run` is a chunk plan**, “counts and chunk plan, no model call”: how many summary notes fit the context budget. Layouts (`default`, `conflict`, `review`) are fixed HTML shapes, not alternative arguments generated from a user choice. — [docs/llm.md](docs/llm.md)
- **`rag questions` extracts research questions already in indexed papers** (rules, optional LLM). `rag answered` asks whether the corpus already answers them. That is a queue of other people’s RQs, not framings for a new paper. — [docs/rag.md](docs/rag.md); [paperful/rag/questions.py](paperful/rag/questions.py)
- **`precedent` is a phrase → held passages + OpenAlex list.** Always dry-run. It does not rank approaches or write an outline. Empty public hits are not a novelty claim. — [paperful/precedent.py](paperful/precedent.py)
- **`snowball` briefing is a queue export, not a paper structure.** `write_run_briefing` writes `briefing.md` beside a snowball queue. Sections are `new`, `exists`, `version`, `deferred`. “No library writes.” — [paperful/snowball/briefing.py](paperful/snowball/briefing.py)
- **`ask --focus questions|gaps`** changes the system prompt for an answer over retrieved passages. “Focus is a prompt, not a third Ask mode.” It does not write an outline file. — [docs/rag.md](docs/rag.md)
- **`rewrite --area structure`** can insert a heading plus a one-line stub the author must fill, only for a `missing_section` finding on an existing manuscript. “Do not invent results.” — [prompts/rewrite-structure.md](prompts/rewrite-structure.md)

### Inferences

- “User selects one outline / framing / approach / option” has no producer. The selection UI would be choosing among objects Paperful does not generate. The nearest inputs a factory could show without inventing a proposer are: extracted RQs (`rag questions`), a `synthesize` layout id, a `precedent` pack, or an outline file the user already has.
- After a selection, the writing half still has no consumer that expands that choice into sections of a paper. `stuff --lane outline` and `peer-review --lane outline` both assume the outline text already exists.

### Gaps

- No search was done for a hidden “framing” or “approach” string inside snowball rank or playbooks beyond the briefing writer. Those subsystems are discovery/fetch, and the comparison page assigns manuscript generation to other products.
- What a minimal proposer would need to read (which of RQ JSON, precedent rows, or section fields) is a design choice, not something the code specifies.

## Sensible modular finishing passes

### Takeaway

Eight toggles cover the intended “write, then cite, style, humanise, review” flow. Three are real tool chains on a draft that already exists. One (`synthesize`) can emit review-shaped HTML from notes but is not a draft from a framing. Draft generation, cite insertion, humanise, and outline proposal are explicit gaps.

### Cited Findings

1. **Propose structures — missing.** No verb emits alternative outlines or framings. See the previous section. A toggle here would be new code. — [docs/comparison.md](docs/comparison.md); [docs/peer-review.md](docs/peer-review.md)
2. **Draft from the selected framing — missing.** No writer turns a choice into a manuscript. `synthesize --layout review` (**shipped, wrong input**) writes `state/reports/<slug>.html` from summary notes, with `[Surname Year]` and a Sources list of keys/DOIs. It does not take an outline file or a framing id. — [docs/llm.md](docs/llm.md); [docs/comparison.md](docs/comparison.md)
3. **Extra citations — shipped as a pack, insertion missing.** `stuff --file <draft> --lane manuscript|outline -C …` writes `state/stuff/<id>/<stamp>/` with item keys and passages. It does not edit the draft. A factory that wants cites in the body must invent the insert step. — [docs/stuff.md](docs/stuff.md); [paperful/stuff.py](paperful/stuff.py)
4. **Claim check — shipped, read-only.** `ask --claim-check --file <draft> -C …` writes `state/ask-claims/<stamp>/` with supported / mixed / unsupported. No LLM. Does not rewrite sentences. Distinct from `peer-review --lane claims`, which is an intra-doc ledger (and optional held-PDF support for works the draft already cites) and needs `[llm]`. — [docs/rag.md](docs/rag.md); [docs/peer-review.md](docs/peer-review.md)
5. **Style — shipped as lint plus apply, not a standalone verb.** `peer-review --file <draft> --vale` records `vale_*` from `styles/` (or the user’s `.vale.ini`). `rewrite --file <draft> --area style` (after that pack exists) applies glossary/Vale swaps deterministically and may call the model for the rest, writing `state/rewrites/…` and never the source. Prompt file `prompts/rewrite-style.md` is optional specialist text. — [docs/peer-review.md](docs/peer-review.md); [docs/rewrite.md](docs/rewrite.md); [styles/README.md](styles/README.md)
6. **Humanise — missing.** No verb, prompt, or pack. `rewrite --area style` and `styles/PaperfulAi` remove chatbot residue; they do not add a personal voice. Copy sanitizer on rewrite outputs strips hidden Unicode, C2PA, and token trackers and “is not a Turnitin or GPTZero bypass.” — [prompts/rewrite-style.md](prompts/rewrite-style.md); [docs/rewrite.md](docs/rewrite.md)
7. **Structure / citation hygiene on the draft — shipped only after peer-review.** `rewrite --area structure` and `--area cites` edit from findings already in the pack (stubs and locators; no new numbers or cite keys). They are not a first-pass outliner. — [docs/rewrite.md](docs/rewrite.md); [prompts/rewrite-cites.md](prompts/rewrite-cites.md)
8. **Review — shipped on `--file`.** `peer-review --file <draft>` always runs deterministic checkers, prose metrics, and heuristic AI-tells. Optional lanes (`reviewers`, `marg`, `adversary`, `outline`, `claims`, `verify`, `context`, `context-web`), `--vale`, `--ai-model`, and `--forensics` are toggles on that same verb. It writes a pack and refuses score, upload, accept/reject, and cite insertion. `--apply` does not attach a note for a file draft. — [docs/peer-review.md](docs/peer-review.md)

Related tools that are easy to mistake for finishing passes:

- **`evidence`** is a table over held PDFs, not over the draft. Use claim-check for the draft. — [docs/evidence.md](docs/evidence.md)
- **`summarize` / `extract-sections`** describe library items. They do not read the factory draft. — [docs/llm.md](docs/llm.md); [docs/rag.md](docs/rag.md)
- **`export` BibTeX** dumps the library. CSL stays parked at Better BibTeX + Quarto. — [paperful/export_cmd.py](paperful/export_cmd.py); [docs/ROADMAP.md](docs/ROADMAP.md)

A factory that only orchestrates existing tools, after the user has selected a framing, can run passes 3, 4, 5, 7, and 8 on a file — and only after something else has written that file. Passes 1, 2, and 6 are the manuscript generator the comparison page says Paperful does not have.

### Inferences

- Minimal honest pipeline with today’s verbs: user supplies the draft (or the factory invents the writer) → `stuff` → `ask --claim-check` → `peer-review --file --vale` → `rewrite --area style` (and optionally `cites` / `structure`). Humanise stays off because there is nothing to call.
- `rewrite` will not bootstrap itself. The workbench shows “Run Peer review first” when no pack is on disk. — [docs/rewrite.md](docs/rewrite.md)

### Gaps

- Order and failure policy (what to do when claim-check is mostly `unsupported`, or when rewrite exits 3 because every edit was skipped) are not specified as a pipeline. Each verb’s own exit rules were not combined into one runner because no such runner exists.
- `docs/first-fill.md` is about landing missing PDFs (`out/` then attach). It is not a writing pass and was not used above.
