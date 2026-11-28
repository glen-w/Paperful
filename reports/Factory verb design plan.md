# Factory writes a draft a human can edit

This file is the high-level concept: a maximal reference for what `factory` would be if every stage on the generator shelf were filled under Paperful’s passage rules. It is not the first-wave build plan. That plan lives elsewhere, and it may ship a thinner verb.

`factory` is a paper generator. The user writes a plain-language prompt. Paperful builds a capped base collection, proposes a few grounded options, and stops. The user picks one. Paperful writes a full draft from passages it actually holds, then runs the manuscript tools that already exist: retrieval, claim-check, peer-review lanes, Vale, discourse, rewrite, and the copy scrub. The result is a referenced, style-checked working paper plus the packs, for a human to revise. It is a submission in no sense.

The tree can collect, retrieve, check, and restyle. It cannot yet propose options or expand one option into a manuscript. Those two modules are the new work. They sit on the packs below. They do not replace them. The roadmap still parks an auto manuscript generator. This plan takes that job and binds it to held passages, so the draft can be long and finished-looking without being free prose.

Paper generators that can be read from a repo, a paper, or a product doc share seven stages, and only those seven show up in at least two systems: literature retrieval, outline, plot generation, section writing, citation injection, content refinement, and review ([Paper generator pipelines](file:///Users/89298/Documents/paperful/reports/Paper%20generator%20pipelines.md)). Automatic writers move from stage to stage without asking anyone to approve the outline. Jenni and SciSpace wait for a person at a heading, a sentence, or a cite. Citegeist stops at one related-work section. PaperQA2 stops at a cited answer. Sakana and Agent Laboratory also run experiment loops; factory never does. **Humanise** is the shipped hygiene stack, plus one factory-only rewrite loop. Vale and discourse run on the draft. Chatbot leftovers marked `drop` are deleted. The copy sanitizer strips invisible Unicode, C2PA, and token-tracker channels. Stock-phrase AI-tells, which Suggest edits currently skips, are applied in a second rewrite, then Binoculars rescores the copy. The loop keeps that copy only when the cites still resolve and the score did not get worse.

## What the tree can already call

The October 2026 factory report marked Paperful’s manuscript cell empty because `stuff` was treated as unshipped. That cell is stale. The current tree has a real `paperful stuff` command (schema `paperful.stuff.pack.v1`, zero prose, zero manager writes), a `precedent` pack that stamps held passages against OpenAlex rows labeled `public-metadata-only`, and PRISMA-style counts on snowball summaries plus `sr status` files `prisma.json` and `prisma.svg` ([docs/stuff.md](file:///Users/89298/Documents/paperful/docs/stuff.md); [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md); [literature collection notes](file:///Users/89298/Documents/paperful/research_notes/Factory%20verb%20design%20plan/literature_collection.md)). What remains empty is the writer. The comparison page still says Paperful does not generate manuscripts, and writing help is peer review, suggest-edits, and extra-cite suggestions ([docs/comparison.md](file:///Users/89298/Documents/paperful/docs/comparison.md)). Mapped onto the seven-stage shelf, retrieval, refinement, and review are partial; outline, plot, section writing, and citation injection are missing. `synthesize` is an HTML review of summary notes. `ask` is a cited answer. `citation_graph.json` is a reading-list graph. `sr`’s SVG is a screening diagram. None of those four missing stages is filled by an existing verb ([paperful verbs note](file:///Users/89298/Documents/paperful/research_notes/Paper%20generator%20pipelines/paperful_verbs.md)).

From a prompt string alone, the discovery verbs that accept the text are `snowball search`, `snowball hybrid`, `snowball trends` (counts only), grey `search` when a SearXNG URL is configured, and `precedent`. DOI, ORCID, collection, authorwatch, network, `ingest-dois`, coverage, `refs gap`, and keepup all need a seed the prompt does not contain. Snowball itself stays off until `[snowball].enabled = true`, which defaults to false. A keyword search with `--depth` omitted stays at depth 0 even when the config depth is 1, so the first queue is a hit list, and citation expansion is a second stage that needs DOIs the first search just found ([docs/snowball.md](file:///Users/89298/Documents/paperful/docs/snowball.md); [paperful/snowball/expand.py](file:///Users/89298/Documents/paperful/paperful/snowball/expand.py)). Grey search exits 2 when SearXNG is unset, which is a missing tool, and the factory should record “grey search skipped” and continue. `precedent` before any mirror text returns no held passages with reason `rag_unavailable` and still runs the public half; an empty public list means OpenAlex returned nothing for the query and budget ([paperful/precedent.py](file:///Users/89298/Documents/paperful/paperful/precedent.py)).

Discovery writes a queue on disk (`state/snowball/<run-id>/candidates.jsonl`). Metadata parents appear only through a writing gate: `snowball apply` of rows with `keep=true`, `--gate auto` on the crawl, `ingest-dois --apply`, `search --apply`, or authorwatch / keepup / `collections add` with `--apply`. A dry-run crawl leaves `keep` as null, and apply then errors with “No keep=true rows.” `--gate auto` creates every unlabeled new row, and `auto_apply_max` defaults to 0, which means that path does not abort on volume. PDFs are a later `run`. Ingest never downloads them. Bare `paperful run` fetches; `--dry-run` is a flag the operator must pass. Paywalled `not_found` is exit 0. The missing list from `gaps --list-missing` is the honest end of the fetch, and the product’s own line is that it never promises every paywalled PDF ([docs/research-pack.md](file:///Users/89298/Documents/paperful/docs/research-pack.md); [paperful/snowball/apply.py](file:///Users/89298/Documents/paperful/paperful/snowball/apply.py); [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)).

`ask` and `stuff` need `[rag].enabled = true` (default false) and a built index from `rag ingest` over `out/`. A missing or empty index fails closed. A thin mirror does not: `[rag].abstracts` defaults true, so items with no PDF are indexed from their abstract and `ask` will answer from those passages. Zero retrieved hits returns the fixed sentence “Nothing in the index matches that question.” and does not call the model. `rag_auto_ingest` defaults false, so `run` does not index by itself. `stuff` also needs `--item` or `--file`, a draft that already exists, and it does not need `[llm]`. `ask` needs `[llm].enabled`, which defaults false. Docs already warn that a local 7B can over-claim when passages exist. The model is told to say when excerpts are insufficient, and `rag_insufficient_retries` defaults to 0, so there is no automatic second pass. That warning is a honesty limit. It does not block the answer ([docs/rag.md](file:///Users/89298/Documents/paperful/docs/rag.md); [paperful/rag/answer.py](file:///Users/89298/Documents/paperful/paperful/rag/answer.py)).

On the writing side every nearby verb is shipped and every one of them stops short of a paper. `stuff` writes `state/stuff/<id>/<stamp>/pack.json` with item key, pages, and passage, under a banner that similarity is not proof and that the pack does not invent BibTeX. `ask` writes a run report and, for a batch, `state/ask-batch/<stamp>/`. `ask --claim-check` writes labels `supported`, `mixed`, and `unsupported` with no model and no inserted cite. `summarize` writes one HTML note per held item. `synthesize` is the only multi-paper prose: an HTML review of those notes at `state/reports/<slug>.html`, citing `[Surname Year]` plus a Sources list of keys and DOIs. It reads summary notes, and it does not take an outline file or a framing id. `evidence` is a quote table. `extract-sections` is IMRaD JSON. `rag questions` extracts questions already in indexed papers. `rag answered` verdicts those questions. `precedent` is a discovery pack and is always dry-run ([writing toolchain notes](file:///Users/89298/Documents/paperful/research_notes/Factory%20verb%20design%20plan/writing_finishing.md)).

`rewrite` is shipped. It applies an existing peer-review pack to a manuscript the operator already has, writes under `state/rewrites/`, and never overwrites the source or the reference manager. Style is its default area, plus Vale packs under `styles/` and four prompt files. The style prompt keeps an academic voice and forbids first-person “soul,” anecdotes, and invented specifics. `peer-review --file` accepts a pdf, markdown, docx, and the other formats in its table, so a file on disk can be reviewed. The verb checks a manuscript. It does not create one. Overlap action `cite` is a finding label. Suggest-edits comments the copy with an item key and does not insert `\cite{}` ([docs/rewrite.md](file:///Users/89298/Documents/paperful/docs/rewrite.md); [docs/peer-review.md](file:///Users/89298/Documents/paperful/docs/peer-review.md)).

Orchestration today is a fixed list, not a graph. `paperful all` runs `gaps → run → lint → fix-metadata → summarize` in-process, and its builtin policy turns `apply` on unless the operator passes `--dry-run` or `--no-apply`. The research-pack sequence is a documented shell recipe with a human read between dry-run packs and `--apply`. It is not a command. `paperful jobs` only lists verbs. The workbench’s mid-flow choice is Preview, then a review token, then Apply, one verb at a time. Discover’s choice is Keep/Skip, then metadata create, then a switch to Wanted for PDFs. Nothing stores “waiting for operator” inside `all`, and nothing reads a pack to skip completed steps ([docs/workflows.md](file:///Users/89298/Documents/paperful/docs/workflows.md); [orchestration notes](file:///Users/89298/Documents/paperful/research_notes/Factory%20verb%20design%20plan/orchestration_surface.md)).

| Already callable | What a factory verb would have to add |
| --- | --- |
| Dry-run `snowball search` from a prompt, digest, apply of `keep=true` rows, optional grey dry-run, `run` under a preset, `gaps`, `rag ingest`, `rag status` | One command that threads a single prompt through them and writes one found/missing menu |
| `precedent`, `stuff`, `ask --claim-check`, `peer-review --file`, deterministic Vale/glossary swaps, `screen` as a report | A cursor that knows which of those have run, and a checkpoint object the operator can select |
| Per-ledger resume: `state/manifest.jsonl`, `snowball resume`, ask-batch `by-hash/` | A cross-stage cursor. Packs list child reports and do not store the next step |
| In-process `run_*` dispatch, as `all_cmd.py` already does | `factory_cmd.py`. The research pack is not an undocumented hidden command |
| Profiles, presets `oa` and `eoi`, `[llm]`, `[rag]`, `[stuff]`, prompt files, Vale packs | A `[factory]` table. `config check` rejects unknown sections today; `factory` is absent from `KNOWN_SECTIONS` |
| | A proposer of outlines, framings, approaches, or options. No verb emits them |
| | A writer that consumes the selection and emits a manuscript. No verb does this |
| Vale, discourse, and heuristic AI-tells on a file the operator already has | A factory stage that runs them together after the draft exists. Discourse is on by default. Vale is opt-in today (`[peer_review].vale = false`) and needs `vale` on PATH |
| | Citation insertion, CSL, and a draft bibliography. Export is a library dump. Better BibTeX + Quarto stays the cite path |
| | A plot, table, or graphical abstract. `citation_graph.json` and `prisma.svg` are not manuscript figures |

The composition hole is the research-pack spine, plus a proposer, plus a writer that is allowed to emit sentences only when a retrieved passage backs them. `paperful all` stays fill, tidy, and summarize. `factory` is a new verb beside it. Shipping the name is new. The parked “auto manuscript” row in the roadmap is the job this verb takes, with the passage rule as the difference from a free generator ([docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)).

## Seven stages: what factory fills and what it leaves empty

The pipelines report is a shelf, not a clock. Factory occupies that shelf as a local, passage-bound writer. It does not become PaperOrchestra, STORM, AutoSurvey, or Sakana.

| Stage | Factory | Why that shape |
| --- | --- | --- |
| Literature retrieval | Fill. Prompt → snowball window → match the library → copy held PDFs → capped new parents → OA `run` → `gaps` miss list → `rag ingest` → precedent stamps | Other systems search the web or a vendor index and then write. Factory gathers into `-C` first, then writes only from the mirror. Grey search is optional and dry-run. Scholar and Sci-Hub stay out |
| Outline | Fill, with a human pick. Three grounded options, validator, `needs_human`, then `factory continue --option` | Almost every automatic writer emits one outline and continues. Jenni and SciSpace insert one heading structure after a mode click. Factory is the system that shows competing framings and waits |
| Plot generation | Empty on purpose. No figures, tables, diagrams, or graphical abstracts | PaperOrchestra’s PaperBanana, SurveyX’s graph module, and SurveyGen-I’s table pass sit here. Roadmap stay-out already names genAI blots. `prisma.svg` is screening, not a paper figure |
| Section writing | Fill. `write.py` walks the revised outline, one section at a time, from retrieved passages | This is the missing verb. It is not `synthesize`, not `ask`, and not a conference-template fill |
| Citation injection | Fill, grounded. Marker is item key plus page or `abstract`. Stuff may add one quoted sentence from an allowed key | Existence checks (fuzzy title, nearest FAISS title, copied API BibTeX) are not the support bar. Page locators from held chunks are |
| Content refinement | Fill, on a copy. Rewrite, sanitizer, discourse drops, tell loop with a revert | PaperOrchestra keeps a rewrite when AgentReview’s overall score rises. Factory keeps a tell-loop copy when cites still resolve and Binoculars did not get worse. Scores are not a venue |
| Review | Fill as comments and labels, never as Accept/Reject | `peer-review` has no overall grade. Sakana’s reviewer stores Accept and does not stop the run. Factory does not add a score just to look like that loop |

Sakana v1, Sakana v2, and Agent Laboratory also run experiment loops (code, plots, notes, then a manuscript). Factory uses only the manuscript loop. There is no `notes.txt`, no Aider, no tree search, no Hugging Face dataset stage, and no “Research Report:” scaffold with author “Agent Laboratory.”

## Clock: retrieve, then outline, then write

Two clocks hide under the same seven names. STORM, Co-STORM, AutoSurvey, SurveyX, and SurveyGen-I gather sources and then build the outline from what came back. PaperOrchestra writes the outline first, and that outline is the search agenda the literature agent executes. Sakana fills a template. Agent Laboratory invents a fixed eight-section scaffold and then fills it. GPT Researcher and Citegeist skip an outline artifact and choose headings or paragraphs in the same call that writes prose.

Factory uses the survey clock, not PaperOrchestra’s:

1. Collect and index (snowball, grey if configured, match library, `run`, ingest).
2. Stamp precedent and extract questions.
3. Propose options from the corpus card.
4. Human picks one.
5. Strengthen that plan (stuff + outline-lane review).
6. Write sections.
7. Inject grounded cites, claim-check, review, refine.

The outline is not allowed to send the verb back to the open web for new bibliography. Extra retrieval after the pick is `rag search` and `stuff` over keys already in `-C`. SurveyGen-I may flag a subsection for another Semantic Scholar fetch; factory may not. PaperOrchestra’s `citation_hints` that become live Google Search queries are the same leak, named as a search agenda. If a section is thin, the honest move is to omit it or label it, not to crawl again.

A venue cutoff month (PaperOrchestra’s November 2024 / October 2024) is not a factory setting. Year filters already live on snowball. Post-cutoff “do not beat this paper as SOTA” is an experimental-log rule for a scientist writer. Factory has no experimental log and does not claim SOTA.

## One human stop: pick an option, then the verb writes

The live docs still describe writing help as something done to a draft the operator already brought, and they park an automatic manuscript generator. This plan changes that job on purpose. The quality bar replaces the ban. A factory paper is grounded, referenced, clean, and style-checked, and it is explicitly a draft a human then works on. Elsevier’s contribution point stays as a banner on the draft, not as a reason to refuse the file.

The one required stop is the option menu. Corpus creation is capped and automatic so the user is not asked to Keep/Skip and then asked again to pick a framing. That is a product choice against Jenni’s sentence-level Accept and against Agent Laboratory co-pilot (Y/N after every subtask). It is also thinner than Elsevier’s bar: picking a framing is not the author’s intellectual contribution to every sentence. The draft banner has to say that. New parents land only in the collection the user named with `-C`. Papers already in the library are matched first, and a PDF the user already holds is copied onto the mirror instead of fetched again. The factory does not invent a collection. Open-access `run` is only for rows that still have no file. Paywalled misses stay on `gaps` and in a “not read” list. Sci-Hub and Scholar stay out. An empty precedent list is never written up as “nobody has done this.” `dedupe --apply` stays out because it trashes. `paperful all` stays out so the factory does not inherit `apply = true` and a metadata rewrite.

GPT Researcher’s two awaits (`conduct_research` then `write_report`) are the nearest “inspect context, skip the draft” split. Factory’s split is the option menu. SurveyX’s separate scripts (`03_gen_outlines.py` then `04_gen_content.py`) are the same idea with files. STORM can skip a module with a flag and load the previous result. Factory resume is `cursor.json`, not a programmer switch inside a module.

| Moment | Who | What it unlocks |
| --- | --- | --- |
| Name `-C` on the command | Human, up front | Which shelf receives the new parents |
| Option menu | Human, once | Prose for that option’s keys and sections only |
| Everything else | Factory | Match the library, copy held PDFs, create only the new parents, then the draft |

## Match the library before any download

Snowball already labels a candidate `exists` when its DOI, ISBN, or title and year match a library item, and it stores `exists_match.item_key`. Apply skips those rows, so the factory does not create a second parent. That label does not say whether the PDF is on disk.

Before `run`, the factory splits the queue with the catalogue flag `has_pdf` and the mirror lookup `pdf_for_key`:

| Bucket | Rule | What happens |
| --- | --- | --- |
| Held | `exists`, and the mirror already has the PDF, or the item has an imported file | Copy the manager file onto the mirror when the mirror is missing it. Add the key to `-C` if it is not already there. Do not download it |
| Held, no file | `exists`, and there is no imported PDF. A linked URL counts as no file | Keep the parent. Open-access `run` may fill it |
| New | `status = new` | Create a parent, under the cap, then the same `run` |

`[factory].cap` defaults to 100 and is the setting to change. It counts new parents only. A paper the user already owns does not spend a slot. The snowball window stays at its shipped 200, or at `cap` when that is higher, because the window counts papers already in the library together with new ones. A window of 100 would fill up on held items and never reach 100 new parents. AutoSurvey’s released defaults ask for 1500 outline abstracts and 60 papers per subsection from a 530k CS dump; Citegeist’s breadth is 5–20 papers from ~2.6M arXiv abstracts. Factory’s cap is a local library, not those indexes. The corpus card shows the three counts. Held keys are eligible as passages for the options. `rag ingest` reads the mirror, so a PDF that lives only in the reference manager is copied in this step or the index never sees it.

Jenni’s Library rule is the same honesty: a record without an attached PDF can be cited and is withheld from autocomplete until the file exists. Factory is stricter on the prose path: no page cite without a held passage. A metadata-only parent may appear in “Not read.” It may not appear as a page marker.

A thin mirror is allowed to proceed and is labeled. Sections that only have abstracts say so in the citation. Sections with no retrieved passage are omitted, not filled from the model’s memory. That is the support bar the Kosmos **57%** interpretation figure and the AutoSurvey **77.41%** citation-precision figure were warning about: resolve the DOI, then still require a passage ([arXiv 2511.02824](https://arxiv.org/html/2511.02824); [AutoSurvey](https://arxiv.org/html/2406.10252v2)). AutoSurvey’s released writer still puts abstracts in the prompt under the label `paper_content`. Factory must not relabel an abstract as a body. Citegeist summarizes `depth` pages to five sentences, then synthesizes from those summaries: two removes from the page. Factory’s writer sees the retrieved passage, not a summary of a summary.

PaperQA2 is the local-PDF pattern: the open repo does not search a hidden corpus; hitting a step limit still answers. Factory fails closed on an empty index and does not “just write anyway.” GPT Researcher’s maintainer said empty context now refuses; the fetched `write_report` on the research date did not show that sentence. Factory’s refusal is code in preflight and in the sentence filter, not a prompt hope.

## Options are a meta plan, not a title list

Nothing in the tree emits framings. `rag questions` extracts other people’s questions. `peer-review --lane outline` critiques a plan that already exists. The factory adds `paperful/factory/options.py`, which writes the plan the writer will obey.

After ingest, precedent, `rag questions`, and `rag answered`, the module builds a corpus card: held PDFs, library items still missing a file, new parents, year span, the missing-PDF list, precedent rows split into `held` and `public-metadata-only`, extracted questions, and answered/partial/not_found counts. `extract-sections` JSON, when present, may fill the card with IMRaD labels of held papers. It is not a draft. One JSON call then proposes three options. Each option is `state/factory/<id>/options/<n>.md` plus `<n>.json` (`paperful.factory.option.v1`):

- `title` and `approach` (`review`, `argument`, `methods`, `policy`)
- the question this option actually answers
- sections, in order, each with a one-sentence job
- for each section, the item keys and passage locators that support it, copied from retrieval, not typed by the model as free text
- `will_not_claim`: absence, unread PDFs, and any public-metadata row
- `thin`: true when a section has no passage

Approaches are not Agent Laboratory’s fixed Abstract-through-Discussion list, and they are not Sakana’s conference template. A methods option is allowed only when held passages actually describe methods. A review option is the honest default when the corpus is other people’s papers and there is no experimental log.

A validator drops any option whose sections do not point at passages that were retrieved for that question. If fewer than two options survive, the verb stops `needs_human` with the corpus card and does not draft. The menu the user sees is those files. `factory continue <id> --option 2` writes `selection.json` (`paperful.factory.selection.v1`): the option id, its file hash, `allowed_keys` copied from the option, `public_metadata_dois` kept beside them and excluded from page cites, and `authorizes_prose: true`. A stale library fingerprint refuses, the same idea as the workbench’s HTTP 409.

STORM’s `return_draft_outline` is a programmer switch, not a menu. AutoSurvey merges chunk outlines internally and never shows the candidates. SurveyX writes one `outlines.json`. Factory’s three files are the difference, and they are only as honest as the validator.

The selected option is the outline the next stage strengthens. It may not gain a work outside its allowed keys. It may gain a section only when the outline review names a gap and retrieval has a passage for it.

## Strengthen the outline before any prose

Peer review and stuff each run twice. The first pair works on the chosen option, while it is still a plan. The second pair works on `draft.md`.

**Stuff, outline lane.** `stuff --file options/<n>.md --lane outline` writes one retrieval row per section. Those quotes are attached to the section in the option JSON. A row without a quote is kept in the pack and not attached. This is the evidence the outline review and the writer both use. The later manuscript-lane stuff is a different cut: sentences of the draft, not headings of the plan. SurveyGen-I’s optional extra retrieval per subsection is this pack, bounded by `allowed_keys`.

**Peer review, outline lane.** `peer-review --file` on that same option, with `--lane outline` only. That lane treats the file as a plan. It returns `outline_claim`, `outline_warrant`, `outline_gap`, `outline_scope`, `outline_balance`, `outline_evidence`, `outline_audience`, and `outline_sequence`, plus the deterministic heading skeleton and `outline_thin` when a named section has almost no body. Reviewer, marg, adversary, claims, and verify wait for the draft. They assume a paper.

**Apply the pack to the plan.** The factory rewrites the option, not the prose:

- `outline_gap` adds a section when a retrieved passage can fill it. No passage means the gap is recorded in `notes.md` and no empty heading is invented.
- `outline_evidence` and the stuff rows attach locators the option did not already have, still inside `allowed_keys`.
- `outline_balance` and `outline_sequence` may reorder sections.
- `outline_scope` and `outline_claim` may narrow the question. They may not replace it with a new one. The selection hash is updated and stored as `outline_revised`.

SurveyGen-I’s MGSR may merge, delete, rename, reorder, or add headings that are not yet written, after some sections already exist. Factory does not. After `selection.json`, the approach and the question stay frozen. Only passage-backed gaps and reordering are allowed. Co-STORM’s mind map splitting when a node holds more than K pieces is the same class of silent restructure; factory’s outline is a file, not a live map.

The writer then obeys `outline_revised`, not the menu file the user first saw. The user’s choice of approach and question still stands. What changed is the section list and the passages under it.

## The writer drafts from passages, then the draft is reviewed again

`paperful/factory/write.py` walks the revised outline serially. Parallel subsection drafts (AutoSurvey, SurveyGen-I’s SAWC) and best-of-N with an LLM picker stay out. One section, one retrieval, one keep-or-drop filter is auditable. For each section it retrieves passages from the option’s keys (`rag search` over the mirror). Prior kept sections may sit in the prompt as already-written context so the next heading does not repeat them. They are not a license to cite a key that is not in this section’s locator list.

STORM packs up to five snippets and 1500 words per section, and it skips headings named introduction, conclusion, or summary (the polish pass writes the lead later). Factory writes every named section that has passages, including introduction and closing, and it does not invent a lead from the whole article. Sakana v1 fills a human `template.tex` one section at a time and leaves related work as comments until citation rounds. Factory has no template and no citation-free first pass: markers go in when the sentence is kept. Sakana v2 writes one full LaTeX file from experiment summaries and forbids results that are not in the logs. Factory’s equivalent forbid is: no number, DOI, or BibTeX key that is not in a retrieved passage or in `record.json` for a cited key.

The draft sentence is kept only when it ends with a marker that resolves to one of those passages: item key plus page, or `abstract` when the mirror has no PDF. A sentence with no marker, or a marker outside that set, goes to `state/factory/<id>/paper/dropped.md` and stays out of `draft.md`. PaperQA2’s sample answer cites `Qian2011Neural pages 1-2` and says when excerpts do not support a point. That is the marker shape. ARIES’s generation prompt allows placeholders or reasonable guesses when experiments are missing. Factory drops the sentence instead.

`draft.md` is markdown: the option’s headings, the kept paragraphs, and a references list built from `record.json` for the cited keys (author, year, title, DOI, item key). CSL stays parked. The marker is the trace. A human can restyle it in Better BibTeX later. Unread and public-metadata works go in a short “Not read” note under the references. They are not given page cites. Conference LaTeX, `pdflatex`, and a blank ICML skeleton are Sakana’s job. Factory does not compile.

## Citation injection is a passage, not an existence check

What other systems call a citation check is usually a bibliographic existence test or a prompt. Factory’s check is a locator in a held chunk.

| Pattern | What it actually verifies | Factory |
| --- | --- | --- |
| PaperOrchestra fuzzy title (Levenshtein >70, abstract non-empty, date) then local keys and a `.bib` with no DOI | The title exists in Semantic Scholar | Do not snap a typed title onto a neighbor. Keys come from the library |
| AutoSurvey bracketed title → nearest FAISS title | Some database row exists, even if it was not in the subsection prompt | Forbidden. Nearest-title is how a wrong real paper enters cleanly |
| Sakana copies API BibTeX and tells Aider to cite the key | The record is the API’s record | The Goodfellow 2016 / LSTM failure is this pattern. Factory never attaches a work the index did not retrieve for that sentence |
| Citegeist `filter_citations` keeps a list row whose second token appears in the paragraph | An author string occurs in the prose | Does not rewrite the section and does not test support. Skip |
| STORM remaps `[n]` onto retrieved URLs; Mistral entailment is evaluation-only | Indexes point at stored snippets | Marker remap is fine; an offline judge is not a generation gate |
| SurveyX / SurveyGen-I rewrite may add and drop citations from RAG trees | Another generation pass | Factory insert is one quoted sentence from an allowed key, or the row stays in the stuff pack |
| Jenni Claim Confidence shows excerpts after the cite exists | Human-run support review | `ask --claim-check` is the automatic cousin: labels, no model, no insert |
| Paperpal Reference Checker | DOI integrity, retractions, self-citation against a 250M database | `screen` plus rewrite comments. Not span support |
| GPT Researcher markdown hyperlink of the source URL | The URL was in the crawl context | Factory cites item keys, not scrapes |

`cite_insert` is `grounded`. After the first draft, `stuff --file draft.md --lane manuscript` runs. A stuff row is inserted only when it carries a passage quote and a key already in the allowed set, and only as one added sentence that includes that quote. Similarity without a quote stays in the stuff pack. That is the stuffed citation the product already warns about, left in the pack, not in the prose. Cap is the stuff default `k`. PaperOrchestra’s 90% checklist is a density prompt, not a support test. Factory has no minimum cite count. Thin sections omit.

`context-web` may not add a bibliography entry. That is the stay-out “draft-then-stuff extra cites from the open web without a Zotero queue.” Indirect citation tracing (SurveyGen-I resolving “[3]” in a retrieved passage through Semantic Scholar) stays out unless that second work is already an allowed key with a held passage.

`ask --claim-check --file draft.md` then labels sentences `supported`, `mixed`, and `unsupported` with no model. `unsupported` moves to `dropped.md`. `mixed` stays in the draft and is listed in `notes.md` for the human. Retraction, withdrawal, and expression-of-concern findings become comments. They are deletes in no path, which is the rewrite rule already.

## Finishing: refine and review without a score gate that lies

Then the finishing gamut, in order, on that file. Missing optional binaries are recorded and the rest continues.

| Pass | Call | What it does to the draft |
| --- | --- | --- |
| Evidence | `evidence -C` | Quote table beside the paper. Does not edit the draft |
| Stuff, again | `stuff --file draft.md --lane manuscript` | Second stuff. Grounded insert only, as above. The outline-lane stuff already ran |
| Claim-check | `ask --claim-check --file` | Strips `unsupported` into `dropped.md` |
| Screen | `screen -C` | Retraction report on the collection. Comments later, no silent delete |
| Peer review, again | `--file --vale`, discourse on, `--ai-model` and `--forensics` when the extra is present, lanes `reviewers`, `marg`, `adversary`, `claims`, `verify`, `context`, and `context-web` when SearXNG is set | Second peer review, on the paper. `outline` already ran on the plan. `context-web` may not add a bibliography entry. No overall score, no Accept/Reject |
| Rewrite | `--area style,cites,structure,comments`, comments `substantive`, critic on | First tracked copy. Never overwrites `draft.md`. Structure may add a heading plus a one-line stub; it does not invent results. Cites area comments locators already in the extract. It does not invent a DOI |
| Scrub | the rewrite sanitizer, default on | Invisible Unicode, homoglyphs, C2PA, closed-class tracker swaps at rate 0.08, and `tracker_prose` when `[llm]` is on |
| Discourse drops | `chatbot_residue` findings with `drop: true` | Those phrases are deleted. Weasel, hype, closers, and scaffolds become comments |
| Coherence | rewrite pass told not to add, drop, or rewrite a citation marker | AutoSurvey splits citation-only edits from a coherence pass that must leave `[]` alone. Factory’s markers are the same class of token. Neighbor sections may be shown; new keys may not |
| Tell loop | phrase-level `ai_tell`, then Binoculars | Second rewrite. Kept only when cites survive and the score does not get worse |

PaperOrchestra’s content refinement rewrites the full LaTeX and keeps it when AgentReview’s overall score rises, or ties without a net sub-score loss, else reverts, at most three reflections. Then one layout-only pass if the PDF compiles. Factory copies the revert, not the score-as-truth: Binoculars and tell-phrase counts are the numeric test, and they do not become a “passed peer review” stamp. Sakana v2’s reflection can replace the whole template and exit on “I am done”; the later LLM and VLM reviews are files that do not rewrite. Factory’s critic may only drop edits. Agent Laboratory keeps an EDIT when a reward score is higher; compilation, when on, drops a broken TeX file. Factory does not compile and does not chase a reward model.

XtraGPT revises a paragraph the human already selected. Factory rewrite is pack-driven over the whole draft copy. It does not ask the model to find the weak paragraph, and it does not wait for a per-span Y/N. Jenni AI Editing does wait. That wait is the product the human uses after factory returns the files.

Suggest edits skips `ai_tell` on purpose (`rewrite_areas.SKIP_CODES`, and `test_ai_tell_is_skipped`). That skip is right for the general verb: a stock-phrase hit is not proof of authorship, and an open rewrite aimed at a detector will sand the prose down. The factory loop is narrower than lifting that skip everywhere.

What can be applied is the phrase row. `peer_review_checks/style.py` emits `ai_tell` with `quote` set to a stock phrase (`delve into`, `tapestry`, `it is important to note`, and the rest of that list), capped at five. Those are the same class of leftover as chatbot residue. The second rewrite deletes or replaces that quote and leaves the citation marker in the sentence. `ai_tell_summary` and `ai_tells_abstain` stay unapplied: one is a document statistic (burstiness), the other means the draft is under 150 words. Burstiness is not a span, and asking the model to “vary sentence length” is how the voice goes flat.

Binoculars cannot be applied as an edit. `run_ai_model` returns `{backend, score}` for the whole extract. The finding’s loc is `model`. There is no quote and no replacement. The loop uses it as the check: score the copy, apply the phrase edits, score again. Keep the second copy when every citation marker still resolves, claim-check has no new `unsupported` sentence, and the Binoculars score moved toward the human side or the tell-phrase count fell. Otherwise discard the loop’s edits and keep the first rewrite. One retry if phrase hits remain and the first retry was kept. Two is the cap. The factory does not chase a threshold it would then call “passed.” SciSpace’s AI Detector is a human-started report on the academic-writing page. Factory does not print “not AI.”

PaperfulAi remains the Vale default when the operator has no `.vale.ini`. Vale missing from the image records `vale_unavailable`. Discourse does not depend on it. `paperguard_` findings stay reported. They are still skipped as edits.

`summarize` and `synthesize` stay off this path. They review notes of papers. The draft’s unit is a retrieved passage. Running them would produce a second prose artifact and would not bind a sentence to a page.

Plot generation stays off this path. PaperOrchestra’s plotting is optional and off in the Python CLI; SurveyX and SurveyGen-I add graphs and tables after the body. Factory writes no image, no generated table of results, and no conceptual diagram. If the human already has a figure in the collection, the draft may mention the item key. It may not draw.

The human receives `state/factory/<id>/paper/`: `draft.md`, the tracked copy, `dropped.md`, `notes.md` (thin sections, abstract-only cites, mixed claims, remaining tells, retraction comments), and paths to the option, the selection, and every child pack. The draft header states that the file is machine-written from held passages, that it is not a submission, and that a human has to revise it. Sakana’s license requires a prominent machine-generated disclosure. Factory’s banner is the same class of honesty, without importing that license.

## Shape of the verb

Dispatcher in `paperful/factory_cmd.py`, same in-process shape as `all`, registered beside it. New modules: `factory/options.py`, `factory/write.py`, `factory/finish.py`. No MCP write. Workbench comes after the CLI has been used on a real collection. Resume is `state/factory/<id>/cursor.json`, written before and after each stage, because `all` does not skip finished stages and Ctrl-C inside `run` returns normally so later steps would otherwise start. Status `needs_human` exits 0 at the option menu. `factory continue` is what starts the writer.

| Key | Default | Meaning |
| --- | --- | --- |
| `enabled` | `false` | Master switch. A prompt cannot turn it on |
| `collection` | required `-C` | Empty refuses before any parent |
| `cap` | `100` | New parents to create. Papers already in the library do not count. Configurable. `0` is a config error here, because snowball’s shipped `0` means “do not abort” |
| `max_candidates` | `max(200, cap)` | Search window. Shipped snowball default is 200, and that window counts held and new together |
| `auto_apply` | `true` | Create parents for new rows only. `exists` rows are not created again |
| `preset` | `oa` | PDF step. `eoi` needs a campus login and is refused unattended |
| `grey` | `if_configured` | Dry-run web search. Unset SearXNG is a recorded skip |
| `options` | `3` | How many framings to propose. Validator may keep fewer |
| `write` | `true` | The point of the verb, after a selection |
| `cite_insert` | `grounded` | Quote plus allowed key, or the row stays in the stuff pack |
| `plots` | `false` | Figures and generated tables. `true` is a config error |
| `lanes` | the full peer-review list | Skip a lane only when its extra is missing, and record why |
| `hygiene` | `true` | Vale, discourse, both peer reviews, both stuff lanes, sanitizer, coherence, tell loop |
| `ai_model` / `forensics` | `if_available` | Binoculars rescores the tell loop. PaperGuard stays a report. Missing extras are recorded |
| `critic` | `true` | Existing rewrite critic. It may only drop edits |
| `resume` | `true` | Cursor across stages |

Preflight requires `[snowball].enabled`, `[rag].enabled`, and `[llm].enabled`. Without a model there is no option list and no draft, and the verb exits 1 before the crawl rather than emitting an empty paper. It does not flip those switches itself.

## What we refuse to copy

These are the pipelines’ failure modes, named so factory does not reimplement them as features.

| Borrow that looks tempting | Why factory does not |
| --- | --- |
| Outline first, then web search as the agenda (PaperOrchestra) | Turns the pick into “AI fetch everything” and draft-then-stuff from the web |
| One outline, no menu (almost everyone) | The one human stop would disappear |
| Fixed eight-section scaffold (Agent Laboratory) | Disallows a review or policy paper the corpus can actually support |
| Conference template fill (Sakana) | No experimental log, no `notes.txt`, no LaTeX compile |
| Abstracts labeled `paper_content` (AutoSurvey released writer) | Relabels unread body as read |
| Nearest-title / fuzzy-title / copied API BibTeX as “the cite is real” | Real paper, wrong claim (Goodfellow / LSTM) |
| 90% citation-density checklist | Density is not support |
| Best-of-N subsection picker | Unauditable; factory already has claim-check |
| MGSR or mind-map splits after the human picked | Changes the question they authorized |
| AgentReview / NeurIPS-style Accept as a keep gate | Paperful review does not score; a 6/10 is not a venue |
| Reflection that ignores missing experiments and still rewrites (PaperOrchestra App. F.1 is the right refuse; ARIES placeholders are the wrong one) | No log means no invented ablation |
| Generated figures (PaperOrchestra PlotOn, SurveyX graphs) | Roadmap stay-out; no factuality check on images |
| Scholar crawler, Google Search grounding, hidden 200M index | Local library plus OpenAlex metadata stamps |
| `paperful all` as the spine | Inherits `apply = true` |
| Experiment loops | Kosmos / Sakana / Agent Laboratory stay routed out |

What stays refused, because it makes a sloppy or dishonest paper: a sentence with no retrieved passage; a page cite for a work that was not read; an absence claim from an empty precedent list; a bibliography entry from `context-web` that never entered the collection; a silent delete of a retracted cite; a tell-loop edit that breaks a citation marker; rewriting toward a Binoculars threshold; Sci-Hub; Scholar; `dedupe --apply`; inventing a collection; calling `paperful all`; drawing a figure; snapping a title onto the nearest database row.

Paperpal’s help center is separate tools with no numbered writer pipeline. Factory is a numbered pipeline. It should still leave claim-check, screen, and rewrite as their own verbs, so a human who already has a draft never has to enter `factory` to use them.

## Conclusion

`factory` takes a prompt, matches the queue against the library, copies PDFs the user already holds, creates only the new parents, and stops on a menu of two or three options. That is the survey-generator clock with a human pick other systems skip. The user picks one. Stuff and an outline-lane peer review strengthen that plan before any section is drafted. The verb then writes `draft.md` from the revised passages, cites only those keys with page or abstract markers, and drops what claim-check cannot support. A second stuff and a second peer review run on the paper, then rewrite, a coherence pass that must not touch markers, the copy scrub, and a tell loop that cuts stock phrases and keeps the result only when Binoculars did not get worse and the cites still resolve. Plots, experiment loops, nearest-title cites, and Accept/Reject scores stay out. The human gets that working paper and the packs.
