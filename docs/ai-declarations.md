# Generative AI declarations

Many journals ask authors to disclose **generative** AI or AI-assisted
technologies used in **manuscript preparation** (a dedicated section,
Acknowledgements, Methods, and/or the cover letter — follow the target
journal). Policies differ. Paperful cannot be an author. You remain
responsible for every claim, citation, and figure you submit.

This page helps you map Paperful tools to a short disclosure. Feasibility and
honesty for optional model lanes: [AI](ai.md). Setup: [LLM](llm.md). Factory
runs can write `paper/declaration.md` for you (see below).

## Suggested statement

Journals that follow the common Elsevier / publisher template want a **new
section before the reference list** (the statement usually appears in the
published article). Paste from `paper/declaration.md`, or use:

> **Declaration of generative AI and AI-assisted technologies in the
> manuscript preparation process**
>
> During the preparation of this work the author used Paperful to
> [descriptor from the table below]. After using this tool, the author
> reviewed and edited the content as needed and takes full responsibility
> for the content of the published article.

Join several descriptors with commas or “and”. Name the Paperful version or
git tag, and the local or hosted model, if the journal asks for tool version.
If you only used **No** rows below, you usually have **nothing to disclose**
and need not add a section — still check the journal’s wording.

Factory’s auto-text uses this heading and stem. Place it in the submitted
manuscript yourself; Paperful does not inject it into `draft.md`.

## What this usually does and does not cover

Policies in this family typically require disclosure for AI used to **prepare
the manuscript** (drafting, substantive editing, organizing text). They
typically **do not** require a statement for:

- Basic grammar, spelling, punctuation, and reference checkers
- Specialist **disability / accessibility** tools used only for that purpose
- Catalogue and PDF fetch (you end up with a file, not generated prose)

They often **do** require disclosure when an AI tool makes **substantive**
changes to sentence structure or organization (not just copy-editing).
Factory `compose`, LLM `rewrite` areas, and `tell_loop` are in that bucket.

**Research process vs manuscript preparation.** If you used a model to
synthesize literature, scout a field, or answer questions over held PDFs
(`summarize`, `synthesize`, `ask`) and that work is part of the **research**
rather than wording the article, some journals want that described in
**Methods**, not only in the manuscript-prep declaration. If those notes were
copied into the submitted text, treat it as manuscript preparation (**Depends**
in the table; factory auto-declare is cautious).

**Images.** Paperful does not generate figures, blots, or graphical abstracts.
If you used another tool for images, disclose that separately and keep
attribution.

**Sources.** Language models can invent citations. Factory keep-rules and
claim/cite checkers exist so you can verify against held PDFs; you still
check every marker before submission.

**Privacy and terms.** Local Ollama keeps excerpts on the machine; hosted
LiteLLM sends text you prompt. Check the provider’s terms before pasting
unpublished manuscripts. See [AI](ai.md) and [Terms](TERMS.md).

**Not authorship.** Do not list Paperful or any model as a co-author, and do
not cite a chatbot as an author.

## Function table

**Generative** is **Yes**, **No**, or **Depends**:

- **Yes** — a language model produced new prose, outlines, comments, or edits
  that can enter the manuscript path.
- **No** — retrieval, deterministic checkers, fetch, or catalogue hygiene. Also
  **recover / browser agent** and **title / identity metadata helpers**: the
  outcome is a PDF on disk or cleaned catalogue fields, not manuscript AI —
  omit from declarations. Grammar/Vale-only rewrite is in this bucket.
- **Depends** — often outside a manuscript-prep statement when used only to
  **read** held PDFs (`summarize`, `synthesize`, `ask`, and similar). May still
  belong in Methods if it is how you did the research. Docs keep that nuance.
  Factory’s auto-declaration uses a **cautious frame**: any `Depends` feature
  that actually ran is listed as if it were Yes.

| Function | Generative? | Descriptor (for the statement) | Notes |
| --- | --- | --- | --- |
| [`factory`](factory.md) (write / compose / finish prose) | Yes | draft passage-grounded working-paper prose | Rough draft from held passages; human revision still required |
| [`factory`](factory.md) options (framings / outlines) | Yes | propose passage-grounded outlines for a working draft | You pick an option before write |
| [`factory`](factory.md) query distill | Depends | distill search queries with a language model | Collect aid; cautious auto-declare when it ran |
| [`rewrite`](rewrite.md) (LLM areas: cites, structure, comments, or non-hygiene style) | Yes | propose locatable edits from a peer-review pack | Substantive sentence/organization changes — disclose |
| [`rewrite`](rewrite.md) style with glossary / Vale / overlap comments only | No | — | Grammar / house-style / reference hygiene; often exempt |
| [`peer-review`](peer-review.md) `--lane` / `--llm` / `--advanced` | Yes | generate suggested peer-review comments | Suggested only; not a referee mark |
| [`peer-review`](peer-review.md) deterministic checkers, metrics, overlap, Vale | No | — | Structure, cites, stats heuristics, house style |
| Heuristic AI-prose tells / optional detectors on peer-review | No | — | Detector, not authorship proof ([honesty](ai.md#honesty)); `--all` may still name the detector lane |
| [`summarize`](llm.md) | Depends | produce grounded reading notes from held PDFs | Reading / research aid; Methods if research process; declare if notes enter the manuscript |
| [`synthesize`](llm.md) | Depends | draft a collection review from existing summary notes | Same reading nuance |
| [`ask`](rag.md) (chat / advanced) | Depends | answer questions over held PDFs with cited passages | Same reading nuance |
| [`ask --claim-check`](rag.md#claim-check) | No | — | Per-sentence support labels; no chat model |
| [`ask --cite-support`](rag.md#cite-support) | No | — | Per-cite TRACE vs held pages |
| [`stuff`](stuff.md) | No | — | Extra cite suggestions from the index (reference aid) |
| [`evidence`](evidence.md) | No | — | Sourced quote / `check this` table |
| [`rag ingest`](rag.md) / [`rag search`](rag.md) | No | — | Index and retrieve; embeddings are not generative prose |
| [`rag questions`](rag.md) with `--llm` | Depends | propose research questions from the index | Reading / planning aid |
| [`extract-sections --llm`](commands.md) | Depends | fill section extracts with a language model | Without `--llm`, extract is deterministic / GROBID |
| [`recover`](browser-agent-models.md) / browser agent on `run` | No | — | PDF fetch aid — not manuscript AI |
| Title / identity helpers when `[llm]` is on | No | — | Catalogue hygiene — not manuscript AI |
| PDF fetch / attach / lint / dedupe / screen / metrics | No | — | Catalogue and file hygiene |
| Discover / snowball / people / web / keepup / research pack | No | — | Grow the library |

## Factory auto-declaration

Finished factory runs write `state/factory/<id>/paper/declaration.md` (and
`llm_ledger.json`) from what actually ran. Default is `--simple`. Copy the
section into the manuscript before the reference list if the journal wants
it in the file.

| Flags | Statement shape |
| --- | --- |
| (default) / `--simple` | Heading + `During the preparation… used Paperful…` + responsibility clause |
| `--simple --generative` | Stem + `to …` descriptors for generative/`Depends` features that ran |
| `--simple --all` | Stem + `to …` for every LLM-involved feature that ran |
| `--complete` / `--complete --generative` | Heading + Paperful + listed generative/`Depends` features and models |
| `--complete --all` | Heading + every LLM-involved feature that ran and models |

`--simple` and `--complete` are mutually exclusive; `--generative` and
`--all` are mutually exclusive. Config: `[factory] declaration_detail`,
`declaration_scope`. See [Factory](factory.md).

## See also

| Doc | Role |
| --- | --- |
| [AI](ai.md) | Honesty, feasibility, hosted vs local |
| [LLM setup](llm.md) | Install and verb behaviour |
| [Factory](factory.md) | Passage-grounded working draft |
| [Peer review](peer-review.md) | Deterministic pack + optional model lanes |
| [Rewrite](rewrite.md) | Apply a pack as locatable edits |
| [Terms](TERMS.md) | Product terms |
