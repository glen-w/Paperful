# How Paperful compares

A plain-language map of where Paperful sits next to Zotero plugins, bibliography
fixers, Mendeley export cleaners, DOI-centric download scripts, and the 2026
cluster of hosted literature / AI-scientist / manuscript tools.

Paperful is a **local research workbench** for a Zotero library: land
literature on this machine, keep watches current, Ask held PDFs, writing
help on a draft you already wrote, plus missing-PDF fill and a restore
ledger. Hosted literature tools own discover and draft over a public corpus;
they do not own campus-proxy fetch, grey playbooks, or that ledger.
Workflow-stage matrix: {ref}`comparison reference <paper-factory-stages>`.

Feature lists for other products are based on public docs and positioning —
not paid pilots or exhaustive release testing.

Vendor-by-vendor notes live in the [comparison reference](comparison-reference.md).
Prefer this page for “is this the right tool?”

## Short answer

| If you need… | Look at… |
|--------------|----------|
| A platform-agnostic **mirror** of the library (backup, and a way out if the citation manager changes). Zotero is the tested catalogue ([adapters](adapters.md)) | **Paperful** `snapshot` / `restore` — [quiet mirror](quiet-mirror.md) |
| Bulk **missing-PDF** fetch for a Zotero library (open access first, campus proxy when you have it), collection-shaped folders, resumable CLI | **Paperful** (this repo) |
| **In-Zotero** “find OA PDF” (plugin UI; optional grey-zone sources on some tools) | [zotero-zotadata](https://github.com/ydeng11/zotero-zotadata); OA-only [Littview OpenAlex PDF](https://github.com/Littview/zotero-openalex-pdf); batch + institutional proxy [ZotFetch](https://github.com/fdossi/zotfetch). Paperful still owns CLI resume, grey playbooks, and the restore ledger |
| **Attachment hygiene** (broken links, rename, stored-to-linked, duplicate files on one parent) | **Paperful** `attachments` (report by default; surgery with a flag and `--apply`). In-app: [StorScan](https://github.com/brian-j-griffith/StorScan), [Attanger](https://github.com/MuiseDestiny/zotero-attanger), [ZotMoov](https://github.com/wileyyugioh/zotmoov) |
| **Citation counts on items you already hold** (sortable column; OpenAlex / Crossref) | **Paperful** [`metrics`](metrics.md) (disk cache + Library). In-Zotero Extra columns remain complementary: [Google Scholar Citation Count](https://github.com/justinribeiro/zotero-google-scholar-citation-count), [Zotero Open Citations](https://github.com/josesiqueira/zotero-open-citations), [AlphaPulse](https://github.com/IrisM6/AlphaPulse) (also alphaXiv likes) |
| **Metadata repair** (DOI/ISBN/arXiv bulk update, parent-from-PDF) | Paperful `lint` / `fix-metadata`, or [ZotMeta](https://github.com/RoadToDream/ZotMeta) |
| **Duplicate parents** in one collection (DOI, then title+year). Review a pack, then merge the PDF, notes, and better fields onto one item. | **Paperful** `dedupe` |
| **Grey literature** landings (UN, FAO, ISA, and similar) kept as real PDFs | **Paperful** playbooks in `direct` / `landing`. Journal-style OA fetch is the row above |
| **Batch notes** from PDFs you already have: one grounded summary per item, then a collection review. Local model, off by default. Scans need `ocr` first. Drop unquoted sentences with `summarize --receipts` | **Paperful** `summarize` / `synthesize` |
| **Sourced comparison table** over PDFs you already hold (design / n / method / finding; quote or `check this`; no LLM) | **Paperful** [`evidence`](evidence.md) — CLI pack, no `--apply` |
| **Hosted OA/preprint companion** (summaries, collection tables, email digests; license-gated full text; OpenAI) | [SummarizePaper](https://www.summarizepaper.com) ([source](https://github.com/summarizepaper/summarizepaper)) — complement. Paperful keeps campus PDFs, the restore ledger, and sourced tables over **held** files |
| **Scriptable library surgery** (merge, enrich, disk GC, two-up scan split) via CLI/MCP | [zotero-agent](https://github.com/alex-roc/zotero-agent) |
| **AI assistant** read/write over the library, including chat and (on some forks) OCR of scans | [54yyyu/zotero-mcp](https://github.com/54yyyu/zotero-mcp) (community default); also [cookjohn](https://github.com/cookjohn/zotero-mcp), [Zoteus](https://github.com/oscardvs/zoteus); quieter forks: [richardjlyon](https://github.com/richardjlyon/zotero-mcp), [mcp-zotero](https://github.com/Xevos117/mcp-zotero) |
| **Semantic search, citation graph, author/trend tools** over the public literature via MCP (hosted corpus; not your Zotero tree) | [Valency MCP Bond](https://www.valency.io/) — see [reference](comparison-reference.md#valency-mcp-bond-and-hub) |
| **Hosted literature search / cited review** over a public corpus (not your Zotero tree) | [Elicit](https://elicit.com/), [Consensus](https://consensus.app/), [Undermind](https://undermind.ai/), [SciSpace](https://scispace.com/), [Scite](https://scite.ai/), [Ai2 Asta](https://asta.allen.ai/), [Paperguide](https://paperguide.ai/) — see [reference](comparison-reference.md#hosted-literature-search) |
| **Hosted AI scientist** — cited reviews over ~175M papers/trials/patents, “has anyone done this?”, optional multi-hour discovery + experimental analysis | [Edison Scientific](https://docs.edisonscientific.com/) (Literature / Precedent / Kosmos). Nearby loops: [Google Co-Scientist](https://deepmind.google/blog/co-scientist-a-multi-agent-ai-partner-to-accelerate-research/) / Labs Hypothesis Generation (hypotheses, not manuscripts), [Sakana AI Scientist](https://github.com/SakanaAI/AI-Scientist) (workshop-grade, not a library helper) — [reference](comparison-reference.md#edison-scientific) |
| **Local research-agent harness** — coding agents (Claude Code / Codex / Cursor / …) search lit, hypothesize, run experiments on local/SSH/Slurm/cloud GPUs, keep logs on disk; not your Zotero tree | [OpenResearch](https://github.com/alphaXiv/OpenResearch) (`orx`; alphaXiv project) — {ref}`reference <openresearch>` |
| **Web Deep Research memo** (cited longform from the open web in minutes; not a journal manuscript) | OpenAI / Gemini / Perplexity Deep Research. Paperful Ask is over **held** PDFs |
| **Systematic-review screening** (dual review, extraction forms, PRISMA counts; usually no discovery corpus) | [Covidence](https://www.covidence.org/), [Rayyan](https://www.rayyan.ai/), [DistillerSR](https://www.distillersr.com/); local [ASReview](https://asreview.nl/). Paperful `sr` can export counts and CSV; it does not replace those tools. Discover Keep/Skip is hop triage, not dual review |
| **Chat with PDFs you upload** (no scholarly search, no Zotero restore) | Scholarcy, Explainpaper, Humata, [Gemini Notebook](https://notebooklm.google/). Hosted OA/preprint chat + collection tables: [SummarizePaper](https://www.summarizepaper.com). In-Zotero AI chat / RAG: [PapersGPT](https://github.com/papersgpt/papersgpt-for-zotero), [SeerAI](https://github.com/dralkh/seerai), [ZotSeek](https://github.com/introfini/ZotSeek). Paperful `ask` / `evidence` use the **same** `out/` tree as fetch |
| **Draft a manuscript with citations** (library ∪ global index; language/LaTeX) | [Jenni](https://jenni.ai/), [Paperpal](https://paperpal.com/), SciSpace Writer, Writefull in [Overleaf](https://docs.overleaf.com/integrations-and-add-ons/ai-features). Living cites without a model: Better BibTeX → Quarto. Paperful writing help is peer-review, suggest edits, and extra-cite suggestions ([stuff](stuff.md) does not insert cites) |
| **Turn idea notes + experimental logs into conference LaTeX** (outline, related work, plots, self-peer-review; not your Zotero tree) | [PaperOrchestra](https://github.com/google-research/paper-orchestra) (Google Cloud AI Research; you run it). Nearby: [Sakana AI Scientist](https://github.com/SakanaAI/AI-Scientist) (idea → experiment → workshop paper). Paperful does not generate manuscripts — {ref}`reference <paperorchestra>` |
| **Apply a pre-submission pack as tracked changes** (hygiene first; no invented numbers or cites) | **Paperful** [`rewrite`](rewrite.md) from a [`peer-review`](peer-review.md) pack. Patterns (not vendored code): PaperOrchestra worklog, ARIES align-then-generate, XtraGPT selected-span prompts |
| **Literature-grounded pre-submission peer-review** (your library, optional OpenAlex; no score or accept/reject) | **Paperful** [`peer-review --lane context`](peer-review.md) / `context-web`. ScholarPeer *ideas* (three-round retrieve, historian, baseline scout, novelty Q then A). Not [open-scholar-peer](https://github.com/amirkiarafiei/open-scholar-peer) and not a venue referee |
| **Claude Code skills** for a referee-style report on *your* LaTeX, a PAP/grant review, paper–code alignment, or a policy brief / explorable deck / paper website | [AI-research-feedback](https://github.com/claesbackman/AI-research-feedback) (Bäckman; MIT). You run `/review-paper` (and cousins) in Claude Code on a project folder. **Paperful** still owns the Zotero mirror, held-PDF checkers, and `rewrite` from a pack — {ref}`reference <ai-research-feedback>` |
| **Grounded Q&A over PDFs you already have** (local index; same collection mirror as fetch) | **Paperful** `rag ingest` / `ask` (`simple` default; `--ask-mode advanced` scores passages then answers) — optional `paperful mcp` (`ask`, `refs_gap`, `gaps`, `snowball_search`, `snowball_trends`, `export`, `proposal_export`). OSS cousins: [PaperQA2](https://github.com/future-house/paper-qa) (you supply the PDFs); [Literature Lab](https://github.com/DriesFaems/literature_lab) (drop-in PDFs, no Zotero) |
| **Local project wiki or two-voice podcast from papers you already hold** (Ollama; no Zotero restore) | Paperful wiki is markdown under `state/wiki/` plus a workbench **Wiki** tab ([wiki.md](wiki.md)). [Literature Lab](https://github.com/DriesFaems/literature_lab) if you want their health-check UI and Kokoro podcast over drop-in PDFs with no Zotero restore. Podcast on Paperful’s side stays on the [roadmap](ROADMAP.md#after-17-wiki-podcast) |
| **Deep forensics on tables, stats, and figures** (GRIM/statcheck/TIVA, spreadsheet digit tests, image duplication, paper-mill graphs) — flags anomalies with innocent explanations, not verdicts | [PaperGuard](https://github.com/exergyleizhou-ux/PaperGuard) (`paperguard scan`). **Paperful** [`peer-review --forensics`](peer-review.md) wraps that CLI when it is on PATH. [`screen`](screen.md) / peer-review cover retractions, PPS fingerprints, and light stdlib stats on **manuscript** text — complement, not a substitute. Later buffet items: {ref}`Research integrity forensics <after-110-research-integrity-paperguard>` |
| **`.bib` normalize / dedupe / upgrade preprints** (no Zotero required) | [bibcite](https://github.com/leo1oel/bibcite), [bibtex-tidy](https://github.com/FlamingTempura/bibtex-tidy), [bibmanager](https://bibmanager.readthedocs.io/) |
| **Mendeley** dedup inside the app; clean **exported** BibTeX | Mendeley Duplicates smart collection; export cleaners such as bibtex-tidy |
| **DOI-list PDF batch** without Zotero | [paperscraper](https://github.com/jannisborn/paperscraper) |
| **Grow the library** from a keyword, one or more DOIs’ references, one or more ORCIDs, a similar-paper hop, or a hybrid hop, then optionally fill PDFs. Hop-0 keyword order is `--prioritize recency` / `popular` / `historical` (citation count by default, not topical relevance). Citation maps such as Research Rabbit link out; Paperful downloads. Re-check later with **watch** (baseline once, then propose new arrivals on disk; you schedule `watch run`) | **Paperful snowball** — dry-run, `approve-each`, `approve-batch`, `--gate auto`, `--fetch-pdfs`, and `watch` ([snowball](snowball.md)). In-app one-hop browsers stay separate ([zotero-snowball](https://github.com/socratic-irony/zotero-snowball), [Citegeist](https://github.com/phdemotions/zotero-citegeist)). General harvesters without the mirror: [findpapers](https://github.com/jonatasgrosman/findpapers), [opencite](https://github.com/neuromechanist/opencite) |
| **People you follow** → their new papers (ORCID / OpenAlex; no hop; corpus `suggest`; briefing with recent works / co-authors; saved social HTML/CSV, no live scrape) | **Paperful authorwatch** ([authorwatch](authorwatch.md)). Distinct from `snowball watch`. |
| **Alert loop / weekly what-cites** (poll watches + citers of `-C` on a cadence; apply into the library; no email; you cron it) | **Paperful keepup** ([keepup](keepup.md)) |
| **Local workbench** over the same CLI (Wanted / Discover / Ask; Advanced Repair, Mirror, Index, Briefs) | **Paperful** `docker compose up` or `paperful serve` — [gui.md](gui.md). Grab fetches to disk and attaches when Zotero 10+ can write. Browser login stays the CLI |
| **Save the page open in Firefox** into the folder copy. Keep the Zotero Connector for saving into Zotero | **Paperful** [Firefox add-on](firefox.md), optional and unsigned. Writes `out/` only. No PDF on the page: HTML snapshot, plus your configured search lanes if you ask. Several selected tabs at once, reviewed before save. Context menu and Alt+Shift+P |
| “Just use what ships in Zotero” | Built-in **Find Available PDF** plus [custom PDF resolvers](https://www.zotero.org/support/kb/custom_pdf_resolvers) |

Paperful’s jobs are library, find, completeness, mirror, and control. Fetch
and lint run on disk; the manager is a write-back adapter (`manager = "zotero"`
is well tested; other managers: [adapters](adapters.md)). `attachments`
reports layout problems and, with a flag plus `--apply`, repairs them from
`out/`. `--link` is that repair. For a full metadata editor, phone sync,
mobile apps, WebDAV, incoming downloads, author folders, or tablet send/get,
use the citation manager or the tools named in the table (Attanger, ZotMoov,
and the `.bib` linters).

Architecture: [architecture.md](architecture.md).

## Where Paperful sits

Most tools in this space optimise one or more of:

1. **Acquire PDFs** — open access, proxy, optional Sci-Hub, Scholar
2. **Fix metadata** — DOI discovery, Crossref/OpenAlex fills
3. **Fix files** — rename, linked paths, broken attachments, duplicate PDFs
4. **Fix `.bib` / exports** — keys, duplicates, Mendeley-specific fields
5. **Automate / agent** — MCP, CLI, batch undo

Those map onto Paperful’s jobs. **Find** is **(1)**: open access, campus
proxy, playbooks, and an opt-in AI browser after the scripted lanes fail.
**Completeness** is **(2)** (`lint` / `fix-metadata`, patches on disk,
`--apply` to the adapter) plus duplicate review (`dedupe`), opt-in
`summarize` / `synthesize`, and CLI `evidence` (quote or `check this`). **Mirror** is the portable disk copy
(`snapshot` / `restore`; `snapshot --pdfs all` also copies PDFs already in
Zotero). **(3)** is `paperful attachments`: a report by default, and
`--fix-broken`, `--merge-files`, `--rename`, or `--link` only with
`--apply`. **(4)** is other tools. **(5)** here is CLI `--format json`
(`paperful.agent.json.v1` + exits) on batch verbs, plus a thin optional
`paperful mcp` for read-only agent tools (`gaps`, snowball keyword dry-run,
scoped `export`, proposal-pack BibTeX/RIS, `refs_gap`, `ask`, `precedent`) — same JSON as
`--format json`. A chat agent that mutates the live Zotero catalogue stays with
zotero-mcp.
Scanned PDFs get a text layer from `paperful ocr`; two-up split and shrink
stay with zotero-agent `pdf-prep`. **Library** is the catalogue you already
have, grown with `snowball` when you ask. **Control** is disk-first
write-back and opt-in sources.

```text
Reference library  →  paperful snapshot  →  out/<collection>/<stem -- KEY>/
                 →  paperful run       →  same folder (PDF)  →  attach (Zotero 10+)
                 →  paperful restore --apply  →  missing items only
                      ↑
        OA / CORE / arXiv / EZProxy / Scholar / htmlpdf / grey playbooks / (opt-in Sci-Hub)

Optional, off until [llm].enabled (needs a text layer; `paperful ocr` adds one):
  summarize · synthesize · recover (browser agent; last run lane after vault browsers fail)

Parallel tracks:
  Metadata: paperful lint/fix-metadata, ZotMeta, zotero-agent
  Duplicates: paperful dedupe (merge onto the keeper, then trash the extra), Zotero’s duplicate UI, zotero-agent
  Attachments: paperful attachments (CLI). In-app: StorScan, Attanger, ZotMoov
  Chat: zotero-mcp. Two-up scan split: zotero-agent pdf-prep
  Text layer for image PDFs: paperful ocr
  Bib CLI (bibcite, bibtex-tidy)
```

## Capability snapshot

Legend: **Yes** = first-class · **Partial** = adjacent or lighter · **No** = absent or out of scope.

| Capability | Paperful | Zotero built-in | zotero-zotadata | StorScan | ZotMeta | zotero-agent |
|------------|----------|-----------------|-----------------|----------|---------|--------------|
| Bulk fetch **missing** PDFs | Yes | Partial | Yes | Partial | No | Partial |
| Collection-scoped batch runs | Yes | No | Partial | Partial | Partial | Yes |
| Resumable manifest / retry | Yes | No | Partial | Partial | Partial | Partial |
| Open-access source stack | Yes | Partial | Yes | Partial | No | Partial |
| Campus **EZProxy** (cookie session) | Yes | No | No | No | No | No |
| **Sci-Hub** (explicit opt-in) | Yes | Partial | Yes | No | No | Partial |
| Metadata verify / lint | Yes | No | Yes | No | Yes | Yes |
| Metadata **apply** to library | Yes (`fix-metadata --apply`) | No | Yes | No | Yes | Yes |
| Broken link / file layout repair | Partial (`attachments`; report by default, surgery with `--apply`) | Partial | Partial | Yes | No | Partial |
| Dedupe / merge items | Yes (`dedupe --apply` merges children and better fields, then trashes the extra; Zotero only) | Partial | No | Partial | No | Yes |
| Runs **outside** Zotero UI (CLI) | Yes | No | No | No | No | Yes |
| Work on disk, then write-back | Yes | No | No | Partial | No | Partial |
| Per-item folder you can restore from | Yes (`snapshot` / `restore`; does not overwrite fields) | No | No | No | No | No |
| Copy PDFs **already in** Zotero onto disk | Partial (`snapshot --pdfs all`) | Partial (File → Export PDFs) | No | No | No | No |
| Grey-literature landing playbooks | Yes | No | No | No | No | No |
| Grounded summary / collection review | Partial (opt-in, local, text layer) | No | No | No | No | Partial (public README: summarize PDFs into notes) |
| OCR for scanned PDFs | Partial (`ocr`, OCRmyPDF text layer on disk) | No | No | No | No | Partial (`pdf-prep`, OCRmyPDF) |

zotero-mcp, Valency, Edison, Elicit/Consensus, SR tools, writers, and BibTeX
columns: [comparison reference](comparison-reference.md#capability-snapshot).
Workflow stages (discover → PDF → screen → write): {ref}`paper factory
stages <paper-factory-stages>`.

## What Paperful does not do today

- Other citation managers: [adapters](adapters.md). EndNote writes are an import bundle (File → Import); Paperful does not edit the `.enl` database
- Author-folder layouts, incoming-download matching, and tablet send/get (`attachments --link` can point a personal library at `out/`; it is off unless you pass it)
- Mendeley and EndNote item merge (`dedupe --apply` is Zotero-only)
- Two-up scan split, or a chat agent over the library (`ocr` adds a text layer; it does not split pages. `summarize` / `synthesize` / `recover` are opt-in and local)
- Hosted multi-user service
- Autonomous AI-scientist runs, experimental-data kernels, or molecular design (use [Edison Scientific](https://docs.edisonscientific.com/), [OpenResearch](https://github.com/alphaXiv/OpenResearch), or similar)
- A journal manuscript, related-work draft, or “overnight PhD” (use Jenni/Paperpal/Overleaf for interactive drafting; [PaperOrchestra](https://github.com/google-research/paper-orchestra) for idea+log → conference LaTeX; Edison/Sakana are not Paperful’s job)
- Literature Lab’s health-check UI, writing desk, or two-voice podcast over drop-in PDFs (Paperful’s collection wiki is markdown under `state/wiki/` plus a **Wiki** tab — [wiki.md](wiki.md); podcast stays on the [roadmap](ROADMAP.md#after-17-wiki-podcast))
- Claude Code skill packs for explorable slides, a digital paper website, grant/PAP reviews, or paper–code reproducibility (use [AI-research-feedback](https://github.com/claesbackman/AI-research-feedback); Paperful does not vendor those skills)
- Systematic-review dual screening and PRISMA-grade recall (use Covidence / Rayyan / ASReview; Discover Keep/Skip is hop triage)
- Jeffersonian transcription or qualitative coding

## Choosing in one glance

```text
Have Zotero, many items without PDFs, want a resumable CLI + folder tree?
  → paperful

Want the files and records on disk, independent of Zotero cloud quota?
  → paperful snapshot (restore recreates only missing items)

Want grounded notes, then one review of a collection, without a chat session?
  → paperful summarize, then synthesize (local model; text-layer PDFs).
  Drop unquoted sentences: summarize --receipts

Want a sourced n / method / finding table over PDFs you already hold (no LLM)?
  → paperful evidence (quote or check this; pack on disk)

Need hosted summaries, collection tables, or email digests over OA and preprints?
  → SummarizePaper. Paperful still owns campus PDFs, the restore ledger, and tables over held files

Library DOI looks wrong but you already have the PDF?
  → paperful lint, then fix-metadata --apply

Want the same job but stay inside Zotero with one plugin?
  → zotero-zotadata (review legal/ToS for its extra sources); OA-only: Littview OpenAlex PDF; batch + proxy: ZotFetch. Paperful still owns CLI resume, grey playbooks, and the restore ledger

Library is messy on disk (broken links, dup PDFs on one item, filenames)?
  → paperful attachments (report). Add --fix-broken, --merge-files, --rename, or --link with --apply to write.
  Author folders, incoming downloads, tablet send/get → StorScan, Attanger, ZotMoov

Only a .bib from Mendeley/Zotero export?
  → bibcite / bibtex-tidy / JabRef

Want a new collection from a keyword, one or more papers’ bibliographies, one or more ORCIDs, or one hop from the top hits?
  → paperful snowball (see snowball.md). Pass several DOIs or ORCID iDs in one command. One-shot PDF fill is --fetch-pdfs with --gate auto

Want new works matching a saved snowball profile, without a discovery daemon?
  → paperful snowball watch (baseline once, then propose). The rollup is `snowball watch digest` or `watch run --digest`. Schedule that yourself ([Watch](snowball.md#watch))

Want new papers from people you already follow (ORCID / OpenAlex ids, no hop)?
  → paperful authorwatch (see authorwatch.md). `suggest -C` ranks corpus people; import CSV or a saved RG/LinkedIn/Academia HTML page (`--file`). No live social scrape.

Just a list of DOIs, no Zotero?
  → paperscraper

Scanned PDFs with no text layer?
  → paperful ocr (disk text layer). Two-up books: zotero-agent pdf-prep

Want a chat agent in the loop?
  → 54yyyu/zotero-mcp (community default), or cookjohn / Zoteus. In-Zotero AI: PapersGPT, SeerAI, ZotSeek

Need semantic search / citation graph / trends across all public papers, not just your library?
  → Valency MCP Bond (or similar lit MCP). Paperful snowball + authorwatch grow *your* collection; `snowball trends` for year histograms on a query; `mcp` / CLI JSON for gaps, dry-run discovery, trends, export, and ask over *your* mirror

Need a hosted cited review, “has this been tried?”, or a Kosmos-style run over a dataset plus the public literature?
  → Edison Scientific (Literature / Precedent / Kosmos). Paperful still owns PDFs, the disk mirror, and Ask over *your* collection

Need a local coding-agent loop that searches papers, runs experiments, and keeps artifacts on disk (not Zotero)?
  → OpenResearch (orx). Paperful still owns campus PDFs, grey playbooks, and the restore ledger if cites should live in your library

Need Elicit/Consensus-style tables over the public record, not campus PDFs?
  → Elicit, Consensus, Undermind, SciSpace, Ai2 Asta, Paperguide. Then snowball / ingest-dois → paperful run

Need dual-review screening and a PRISMA flow?
  → Covidence, Rayyan, DistillerSR, or local ASReview. Paperful fills PDFs and can later export counts

Need a Deep Research memo from the web?
  → OpenAI / Gemini / Perplexity. Not a Zotero collection and not a journal paper

Need a manuscript draft with extra cites from a huge index?
  → Jenni, Paperpal, SciSpace Writer, Overleaf AI. Paperful will not invent BibTeX; extra cites belong in Zotero first. `paperful rewrite` only applies a peer-review pack you already ran

Need idea notes and a lab log turned into CVPR/ICLR-shaped LaTeX?
  → PaperOrchestra (you run it; Semantic Scholar + LLM APIs). Not a Zotero helper. Paperful still owns PDFs and the restore ledger if those cites should live in your library

Need locatable edits from a peer-review pack (hygiene / tracked-changes Word)?
  → paperful rewrite (see rewrite.md). Not a generated paper

Need a literature-grounded pre-submission peer-review of a draft you already have (library first, optional OpenAlex; no score)?
  → paperful peer-review --lane context / context-web (see peer-review.md). ScholarPeer ideas, not a venue referee and not the open-scholar-peer installer

Need a Claude Code /review-paper report, PAP/grant review, paper–code check, or slides/website from a LaTeX project (not Zotero)?
  → AI-research-feedback. Then paperful peer-review / rewrite if the draft should also be checked against PDFs you hold

Need cited Q&A on a folder of PDFs with no Zotero?
  → PaperQA2 (OSS). Paperful when those PDFs should also live in a restore ledger

Need a local project wiki, writing desk, or two-voice podcast from dropped-in PDFs (Ollama; no Zotero)?
  → Literature Lab for their health-check UI and Kokoro podcast. Paperful when fetch, grey playbooks, the restore ledger, and a collection wiki on `state/wiki/` matter; podcast stays on the roadmap

Need a citation map of the public graph (not downloads into your library)?
  → Litmaps / ResearchRabbit (same company) or Connected Papers. Paperful snowball downloads
```

More branches: [comparison reference](comparison-reference.md#choosing-in-one-glance).
How far a snowball hop reaches: [How a hop is cut](snowball.md#how-a-hop-is-cut).

## Related docs

- [architecture.md](architecture.md) — disk-first adapters, circuit breaker, Sci-Hub
- [ROADMAP.md](ROADMAP.md) — contributor map; named packs after the ledger is honest
- [snowball.md](snowball.md) — keyword, multi-DOI / multi-ORCID, collection, and hybrid library building
- [authorwatch.md](authorwatch.md) — people lists → new papers (suggest / accept / import; no hop)
- [comparison-reference.md](comparison-reference.md) — vendor notes and extra tables
- [commands.md](commands.md) — CLI and disk artifacts
- [evidence.md](evidence.md) — sourced comparison table over held PDFs
- [config.md](config.md) — `config.toml` and operations
