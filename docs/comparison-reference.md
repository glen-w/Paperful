# How Paperful compares — reference

Vendor-by-vendor notes and longer capability tables. Most readers only need
[How Paperful compares](comparison.md).

Feature lists for other products are based on public
docs and positioning — not paid pilots.

## Capability snapshot

### Zotero-centric (extended)

Legend: **Yes** · **Partial** · **No**.

| Capability | Paperful | Zotero built-in | zotero-zotadata | StorScan | ZotMeta | zotero-agent | zotero-mcp (typical) |
|------------|----------|-----------------|-----------------|----------|---------|--------------|----------------------|
| Bulk fetch **missing** PDFs | Yes | Partial | Yes | Partial | No | Partial (`pdf-fetch`) | Partial (Unpaywall attach) |
| Collection-scoped batch runs | Yes | No | Partial | Partial | Partial | Yes | Partial |
| Resumable manifest / retry | Yes | No | Partial | Partial | Partial | Partial | No |
| Open-access source stack | Yes | Partial | Yes | Partial | No | Partial | Partial |
| Campus **EZProxy** | Yes | No | No | No | No | No | No |
| **Sci-Hub** (explicit opt-in) | Yes | Partial | Yes | No | No | Partial | No |
| Metadata lint / verify DOI | Yes | No | Yes | No | Yes | Yes | Partial |
| Metadata apply | Yes | No | Yes | No | Yes | Yes | Partial |
| Attachment / disk repair | Partial (`attachments`; report by default, surgery with `--apply`) | Partial | Partial | Yes | No | Partial | No |
| Dedupe / merge items | Yes (`dedupe --apply` merges children and better fields, then trashes the extra; Zotero only) | Partial | No | Partial | No | Yes | Partial |
| CLI / automation | Yes | No | No | No | No | Yes | Yes (MCP) |
| Disk-first then write-back | Yes | No | No | Partial | No | Partial | No |
| Per-item folder you can restore from | Yes | No | No | No | No | No | No |
| Copy PDFs **already in** Zotero onto disk | Partial (`snapshot --pdfs all`) | Partial (File → Export PDFs) | No | No | No | No (`export` is bibliography; `get_item_pdf_path` is a path) | Partial (`get_pdf_path`) |
| Grey-literature landing playbooks | Yes | No | No | No | No | No | No |
| Grounded summary / collection review | Partial (opt-in `summarize` / `synthesize`; `--receipts` drops unquoted sentences; `evidence` is a quote-or-`check this` table, no LLM) | No | No | No | No | Partial (README: summarize PDFs into notes) | Yes (chat reads PDF text; the model writes the summary) |
| OCR for scanned PDFs | Partial (`paperful ocr`, OCRmyPDF text layer on disk) | No | No | No | No | Partial (`pdf-prep`, OCRmyPDF) | Partial (some forks, e.g. Docling OCR pre-step) |

### Zotero version and attach (indicative)

Verify against each project’s latest release before upgrading Zotero.

| Tool | Typical Zotero | Notes |
|------|----------------|-------|
| Paperful | 7–9 download; **10+** attach and `fix-metadata --apply` | Local HTTP API |
| Attanger | **7–10** | Plugin `.xpi` |
| ZotMeta 2.1 | **7–10** | Plugin `.xpi` |
| StorScan | **9** (not 10) | Plugin `.xpi`; low adoption |
| zotero-zotadata | **8–10** (older build for 7.x) | Plugin `.xpi` |
| zotero-agent | **7+** | Bridge plugin + CLI |
| ZotFile | **≤6** | [Not maintained for Zotero 7+](https://github.com/jlegewie/zotfile/issues/674) |
| Built-in Find Available PDF | **6+** | Custom resolvers in Config Editor |

### BibTeX / export fixers

| Capability | bibcite | bibtex-tidy | bibmanager | bibtex-cleaning-agent | JabRef |
|------------|---------|-------------|------------|----------------------|--------|
| Dedupe entries | Yes | Yes | Yes | Yes | Yes |
| Resolve DOI/arXiv/title → BibTeX | Yes | No | Partial (ADS) | Yes (LLM + APIs) | Partial |
| Stable citation keys | Yes | Partial | Yes | Yes (patterns) | Yes |
| Upgrade arXiv → published | Yes | No | Yes | Partial | Partial |
| Mendeley export cleanup | Partial | Partial | Partial | Partial | Yes (import) |
| Zotero library sync | No | No | No | No | Yes |
| Batch PDF download | No | No | Partial (ADS) | No | Partial |

### DOI-centric downloaders

| Capability | Paperful | paperscraper | pyzotero + custom scripts |
|------------|----------|--------------|----------------------------|
| Needs a library manager | Adapter (Zotero now) | No | Optional |
| Input | Library items / collections | DOI JSONL / dict | API keys or local DB |
| Publisher TDM APIs | No | Yes (Elsevier/Wiley, etc.) | DIY |
| Attach back to items | Yes | No | DIY |
| EZProxy / Sci-Hub | Yes / opt-in | No / DIY | DIY |

### Hosted literature MCP (global corpus)

Legend: **Yes** · **Partial** · **No**. Valency rows reflect public positioning for
[MCP Bond](https://www.valency.io/) (not a hands-on product audit). Edison
rows reflect [public docs](https://docs.edisonscientific.com/) (2026-11-26),
not a paid pilot.

| Capability | Paperful | Valency MCP Bond | Edison Scientific | zotero-mcp (typical) |
|------------|----------|------------------|-------------------|----------------------|
| Semantic search over **public** papers / preprints | Partial (`snowball` keyword / similar hops; OpenAlex-backed discovery — not a single “ask the whole web” MCP) | Yes | Yes (Literature / PaperQA3 over 175M+ papers; also trials and patents) | Partial (search library + sometimes Unpaywall) |
| Semantic search over **your** PDFs | Yes (`rag ingest` + `ask`; GUI Ask) | No | Partial (upload / workspace files; not your Zotero tree) | Yes (chat reads attached PDFs) |
| Citation graph (corpus-scale, both directions) | Partial (`snowball` `refs` / `cites` / `both`; Discover map of one queue, not the whole public corpus) | Yes | Yes (Literature: native citation-graph understanding) | Partial |
| Author profiles / co-author networks | Partial (`paperful network` ORCID ego + Discover People map; `authorwatch briefing`, `suggest -C`) | Yes | Partial (via literature search, not a dedicated author MCP) | Partial |
| Keyword / publication **trends** | Partial (`snowball trends`, MCP `snowball_trends`; OpenAlex filters in snowball) | Yes | Partial (reviews, not a trends MCP) | No |
| Novelty / “has anyone done this?” | Partial (`refs gap`, similar hops, `ask --focus gaps` — never claims absence) | No | Yes (**Precedent**, formerly Has Anyone) | No |
| Cited literature **synthesis** / conflicting evidence | Partial (opt-in `synthesize` / Ask over held PDFs) | Partial (search/export, not a review agent) | Yes (Literature; `LITERATURE_HIGH` reasoning mode) | Partial (chat) |
| Bulk **missing-PDF** fetch into a collection | Yes | No | No | Partial |
| Disk mirror + **restore** ledger | Yes | No | No | No |
| Campus EZProxy / grey-lit PDF playbooks | Yes | No | No | No |
| Experimental-data analysis / molecular design | No | No | Yes (**Analysis**, **Molecules**; **Kosmos** joins literature + code) | No |
| Programmatic API | Partial (`paperful mcp` + `--format json`; writes stay CLI `--apply`) | Yes (MCP) | Yes (`edison-client` jobs; Kosmos **not** on the public API) | Yes (MCP) |
| MCP tools (indicative breadth) | Partial (read-only: `gaps`, `snowball_search`, `snowball_trends`, `export`, `proposal_export`, `refs_gap`, `ask`, `precedent`; no `--apply`) | Yes (positioning: large tool surface) | No (Python/REST client; chat sessions) | Yes (varies by fork) |
| Runs **local** / library stays on disk | Yes | No | No (hosted platform; academic free tier) | Yes |
| Corpus freshness (vendor SLA) | Partial (`snowball watch`, `authorwatch run` — you schedule polls) | Yes (positioning: index within hours) | Yes (hosted index; SLA not audited here) | N/A (local library) |

Valency **Hub** (publish, fork, public review) is a separate product; Paperful does not host papers.
Edison **Kosmos** is a separate autonomous-scientist job, not an MCP Bond analogue.
Docs say Literature covers **175M+** works; Edison’s February 2026 PaperQA3 post says **150M+** with figures — do not reconcile those numbers in a customer table.

(paper-factory-stages)=
### Research-workflow stages

Nobody ships discover → campus PDF → dual screen → extract → synthesize →
novelty → journal manuscript → keep current, **and** local/offline Zotero
restore. Hosted tools saturate discover/synthesize. Paperful 1.x owns **get
PDF** (proxy + grey + provenance) and the **restore ledger**. Scores are
public-docs positioning (2026-11-26), not a paid audit.

Legend: **Yes** · **Partial** · **No**. **Novelty** is split from synthesize
on purpose (Edison Literature vs Precedent). **Write MS** means a
submission-shaped draft, not a Deep Research memo. Independent 2025 work
found Elicit Pro Review-mode sensitivity ~40% vs traditional searches
~95% — do **not** mark Elicit **screen** as Yes.

| Platform | Discover | Get PDF | Screen | Synthesize | Novelty | Write MS | Keep current | Local | Zotero |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **Paperful 1.x** | Partial (`snowball` / `authorwatch`) | **Yes** (OA, CORE, EZProxy, grey; Sci-Hub opt-in) | Partial (`screen`; Discover Keep/Skip ≠ dual review) | Partial (`summarize` / `synthesize` / `ask` / `evidence` on held PDFs) | Partial (`refs gap`; never claims absence) | Partial (`stuff` CLI pack; no auto-insert) | Yes (you cron `keepup`) | **Yes** | **Yes** |
| Edison Literature | Yes (hosted PaperQA3) | Partial (OA/licensed corpus; no campus fetch) | No | Yes | No (that is Precedent) | Partial (cited report) | Partial (hosted index) | No | No |
| Edison Precedent | Yes | Partial | No | No | **Yes** (not a legal prior-art search) | No | Partial | No | No |
| Edison Kosmos | Partial (inside the run) | No | No | Yes (reports; paper: interpretation weaker than quotes) | Partial | Partial (report, not a Zotero MS) | No | No | No |
| Elicit | Yes (~138M) | Partial (upload / OA) | Partial (SR UI; low independent recall) | Yes | No | Partial (report templates) | Partial | No | Yes (import) |
| Consensus | Yes (~400M+ scholarly index) | Partial (OA + uploads; LibKey = **links**) | Partial | Yes | No | Partial (Deep Review / Literature Review Skill = structured **report**, not a journal MS workspace) | Partial | No | Yes (one-way) |
| Undermind | Yes | Partial | No | Yes | No | No | **Yes** (alerts) | No | No |
| SciSpace | Yes | Partial | Partial (claimed SLR) | Yes | No | Yes (AI Writer) | No | No | Partial |
| Scite | Yes | No | No | Partial | Partial (supporting/contrasting) | No | No | No | No |
| Ai2 Asta | Yes (108M+ abstracts / 12M+ full text) | Partial (OA corpus; no campus fetch) | No | Yes | Partial | Partial (cited report) | Partial | No | No |
| Paperguide | Yes | Partial | Partial | Yes | No | Yes (AI writer) | Partial | No | Partial |
| Valency Bond | Yes | Partial (Hub = OA) | No | No | No | No | Yes | No | No |
| Covidence / Rayyan | No | Partial (imported PDFs) | **Yes** | Partial / No | No | No | No | No / Partial | Yes / Partial |
| ASReview | No | No | **Yes** (local active learning) | No | No | No | No | **Yes** | Partial |
| Jenni / Paperpal | Partial (200–300M + uploads) | Partial | No | Partial | No | **Yes** (drafting workspace) | No | No | Jenni: one-way |
| OpenAI / Gemini / Perplexity DR | Yes | Partial (web / uploads) | No | Yes (**report**) | No | No | No | No | No |
| Sakana AI Scientist | Partial | No | No | Partial | Partial | Yes as **workshop-grade LaTeX** | No | Partial (you run it; LLM APIs) | No |
| OpenResearch (orx) | Yes (alphaXiv / OpenAlex / bioRxiv / PubMed; no key for search) | No (reads reports / abstracts / full text for agents; no campus fetch into Zotero) | No | Partial (lit grounding for hypotheses; not a review product) | Partial (agent-driven; not Precedent) | Partial (LaTeX templates / `orx-paper` skill; experiment artifacts, not a Zotero MS) | No | **Yes** (local app + SQLite + git experiment tree; optional managed GPUs) | No |
| PaperOrchestra | Yes (Google Search → Semantic Scholar; cites for the MS, not your library) | No (abstracts / metadata; no campus fetch) | No | Yes (Intro + Related Work from collected papers) | Partial (cutoff-date concurrent-work rule; not Precedent) | **Yes** (idea + experimental log → conference LaTeX + optional plots) | No | Partial (you run it; LLM + Semantic Scholar APIs) | No |
| PaperQA2 (OSS) | No (you supply PDFs) | Partial | No | Yes (cited Q&A) | No | No | No | **Yes** | Partial (`paper-qa[zotero]`; last test is old) |
| Literature Lab | No (you drop PDFs in) | No | No | Yes (wiki + Ask + writing desk; page refs) | No | Partial (lit-review draft; not a journal MS) | No | **Yes** | No |
| AI-research-feedback | No | No | No | Partial (multi-agent review of *your* draft; not a corpus review) | Partial (flags unverified “first to…” claims; does not search the literature) | Partial (policy brief / explorable deck / paper website from a finished paper; not idea+log → MS) | No | Partial (you run Claude Code on the project folder) | No |
| Gemini Notebook / Humata | No | No | No | Yes (on uploads) | No | Partial | No | No | No |
| SummarizePaper | Partial (OA / preprint search + collections) | Partial (license-gated full text from DOI / journal / preprint pages; FAQ forbids PDF upload; no campus fetch) | No | Yes (hosted summaries, chat, collection tables) | Partial (scoop / missed / citation alerts) | Partial (press kit, journal club; not a Zotero MS) | Yes (email digest / saved searches) | No (hosted Django + OpenAI) | Partial (web API sync; not a restore ledger) |

Sources and caveats: repo `reports/AI academic paper factories.md` (Oct 2026) and
`reports/Paperful competitor landscape 2026.md` (Nov 2026).

(paperguard)=
### PaperGuard (research integrity screener)

- **Sites:** [GitHub](https://github.com/exergyleizhou-ux/PaperGuard) · [PyPI](https://pypi.org/project/paperguard/) · [live demo](https://huggingface.co/spaces/exergyleizhou/paperguard-demo)
- **Fit:** Offline-first **anomaly screener** for tabular data, reported statistics,
  images, and manuscript metadata. ~41 built-in detectors (GRIM/GRIMMER/SPRITE,
  statcheck, TIVA/P-curve, Carlisle RCT imbalance, tortured phrases, stylometry,
  opt-in AI-text classifiers, paper-mill citation-graph subgraph, image pHash /
  splice forensics, EXIF/rsid checks, Retraction Watch / PubPeer / ORI cross-checks).
  Batch CLI, HTML/JSON reports, optional Web UI and LLM `explain`. MIT license.
- **Epistemic line:** flags **statistical anomalies**, mandatory innocent
  explanations, no “fraud” wording in reports — aligned with Paperful
  [`screen`](screen.md) / [`peer-review`](peer-review.md) copy.
- **With Paperful:** Paperful owns **Zotero mirror, fetch, and light manuscript
  packs**; PaperGuard owns **deep forensics on files** (especially supplementary
  CSV/XLSX and raster figures). Overlap is narrow: retraction/PubPeer/tortured
  phrases — Paperful `screen` + peer-review `pps_*` on PDF text; PaperGuard adds
  full statcheck, table digit tests, and image duplication. `paperful peer-review
  --forensics` subprocesses `paperguard` when it is on PATH. Collection batch
  and workbench HTML deep-links remain
  {ref}`roadmap <after-110-research-integrity-paperguard>`.
- **Not a substitute for:** Missing-PDF fetch, snowball discovery, Ask/RAG over
  your library, or institutional integrity investigations.

| Capability | Paperful | PaperGuard |
| --- | --- | --- |
| Retraction / EoC on **library items** | Yes (`screen`, peer-review cited works) | Yes (DOI cross-check) |
| PPS tortured phrases on PDF text | Yes (`screen`, peer-review extract) | Yes (T4 dictionary + M1 graph) |
| GRIM / statcheck on **manuscript** inline stats | Partial (stdlib subset in peer-review) | Yes (full statcheck + GRIMMER/SPRITE) |
| Spreadsheet / table fabrication tests | No | Yes (A1/A3/A5, Benford, …) |
| Image duplication / splice forensics | No | Yes (F1–F6; raster supplements) |
| TIVA / P-curve / Carlisle | No | Yes |
| Pre-submission structure / refs / overlap pack | Yes (`peer-review`) | No |
| Zotero write-back / mirror restore | Yes | No |

## Complementary: Zotero plugins and built-ins

### Paperful

- **Sites:** [GitHub](https://github.com/glen-w/Paperful) · this repo
- **Fit:** Research helper for a reference library: clean records, find missing PDFs, summarise papers, keep a platform-agnostic mirror. Routed OA stack (including CORE with API key), campus EZProxy, optional Scholar cookies, opt-in Sci-Hub, user playbooks for grey literature and field-specific hosts, and an opt-in AI browser after scripted lanes fail. Collection-mirrored `out/` tree (`snapshot` / `restore`, including `snapshot --pdfs all` for PDFs already in Zotero, `manifest.jsonl`), attach on Zotero 10+. Identifier verify (Crossref/OpenAlex/PubMed) + lint + `fix-metadata` on disk, then adapter write-back. `dedupe` writes a review pack and, with `--apply`, merges the extra parent's PDF, notes, and better fields onto the keeper, then trashes that parent (DOI, then title+year; Zotero only). `gaps` counts missing PDFs and DOIs. Optional local `summarize` / `synthesize` and `recover` (last `run` lane after Scholar / EZProxy / htmlpdf fail, or `recover --item`; text layer from the PDF or from `paperful ocr`; not a chat agent). **Zotero is the well-tested adapter.** Mendeley (REST) and EndNote (read-only database plus an import bundle) are seeking testers.
- **With others:** `paperful attachments` for a CLI report (and flagged repairs from `out/`); StorScan or Attanger when you want the work inside Zotero, including incoming downloads; zotero-agent for disk GC or a two-up scan split; zotero-mcp when the work is a conversation.
- **Not a substitute for:** In-app plugin UX, `.bib` hygiene tools, or two-up scan splitting.

### Zotero built-in

- **Sites:** [Zotero](https://www.zotero.org/) · [custom PDF resolvers](https://www.zotero.org/support/kb/custom_pdf_resolvers)
- **Fit:** Per-item **Find Available PDF**, identifier lookup, duplicate merge UI, File → Export PDFs (a one-off dump of files already on disk, not a restore ledger).
- **With Paperful:** Built-in capture on save; Paperful for batch backfill and for `snapshot` / `restore` when Zotero file storage is the wrong warehouse.

### zotero-zotadata

- **Sites:** [GitHub](https://github.com/ydeng11/zotero-zotadata)
- **Fit:** Plugin combining attachment validation, multi-source PDF retrieval, and metadata updates. Current line targets **Zotero 8–10** (older build for 7.x). Nearby OA/batch peers: [Littview OpenAlex PDF](https://github.com/Littview/zotero-openalex-pdf) (legal OA attach), [ZotFetch](https://github.com/fdossi/zotfetch) (batch OA → Unpaywall → S2 → OpenAlex → CORE → DOI landing → institutional proxy).
- **With Paperful:** Overlapping PDF mission; zotodata / ZotFetch / Littview stay in Zotero. Paperful owns CLI resume, grey playbooks, and the restore ledger.

### StorScan

- **Sites:** [GitHub](https://github.com/brian-j-griffith/StorScan)
- **Fit:** Attachment operations — scan, fix misplaced linked files, merge duplicate files.
- **With Paperful:** Paperful `attachments` reports broken links, ghosts, and same-file duplicates, and can repair them from `out/` when you pass a flag and `--apply`. StorScan is the in-app scan.

### ZotMeta

- **Sites:** [GitHub](https://github.com/RoadToDream/ZotMeta)
- **Fit:** Bulk metadata from DOI, ISBN, arXiv; PDF cache identifier extraction.
- **With Paperful:** Overlaps `lint` / `fix-metadata`; ZotMeta is in-app.

### Attanger and ZotMoov

- **Sites:** [Attanger](https://github.com/MuiseDestiny/zotero-attanger) · [ZotMoov](https://github.com/wileyyugioh/zotmoov)
- **Fit:** ZotFile-era workflows on Zotero 7+ — match downloads, rename/move linked files.
- **With Paperful:** Incoming-file organisation and tablet send/get. `paperful attachments --rename` and `--link` cover the mirror-stem rename and a stored-to-linked cutover under `out/`, and they stay off until `--apply`.

### zotero-agent

- **Sites:** [GitHub](https://github.com/alex-roc/zotero-agent)
- **Fit:** Local-first CLI and MCP via bridge plugin — search, dedupe, merge, enrich, `pdf-fetch`, PDF notes, and `pdf-prep` OCR (OCRmyPDF) for scans. `export` writes bibliography formats, not a PDF folder tree.
- **With Paperful:** Agent for hygiene and merge; Paperful for collection runs with a manifest, a disk text layer (`ocr`), EZProxy, grey-lit playbooks, and a folder you can restore from. zotero-agent `pdf-prep` still owns two-up page splits.

### zotero-mcp ecosystem

- **Sites:** [54yyyu/zotero-mcp](https://github.com/54yyyu/zotero-mcp) (community default) · [cookjohn/zotero-mcp](https://github.com/cookjohn/zotero-mcp) · [Zoteus](https://github.com/oscardvs/zoteus) · quieter: [richardjlyon/zotero-mcp](https://github.com/richardjlyon/zotero-mcp) · [mcp-zotero](https://github.com/Xevos117/mcp-zotero)
- **Fit:** LLM-facing search, PDF text, create items, sometimes Unpaywall attach. Some forks OCR scans (Docling) or write reading notes from chat. In-Zotero AI chat / RAG (not MCP): [PapersGPT](https://github.com/papersgpt/papersgpt-for-zotero), [SeerAI](https://github.com/dralkh/seerai), [ZotSeek](https://github.com/introfini/ZotSeek).
- **With Paperful:** MCP / in-app AI when a person is in the loop; Paperful for unattended collection runs, the disk ledger, `ocr` on image PDFs, and batch `summarize` / `synthesize`.

### Scholar MCP (hosted-corpus MCP + library sync)

- **Sites:** [scholar-mcp on PyPI](https://pypi.org/project/scholar-mcp/) · [GitHub](https://github.com/Liyux3/scholar-mcp)
- **Fit:** Multi-source academic search, citation traversal, `read_paper` / `download_paper`, and a local SQLite paper library under `~/.scholar-mcp/`. **v0.11** (Nov 2026) continues the Zotero connector: `scholar-mcp library sync zotero --collection … --apply` via **web API** keys (`ZOTERO_API_KEY`, `ZOTERO_LIBRARY_ID`), not the Zotero local HTTP API. Optional institutional EZProxy for licensed PDFs. PolyForm noncommercial license.
- **With Paperful:** Scholar MCP when the job is “search the public graph and chat-read papers” inside an MCP client. Paperful when the job is **your Zotero tree on disk**: local API, bulk missing-PDF `run`, collection manifests, grey playbooks, and `out/` restore. Typical stack: Scholar for wide discovery → save keepers → Paperful `ingest-dois` / snowball → `run` so PDFs and provenance live in the ledger.
- **Not a substitute for:** unattended attach from a collection-scoped manifest, Sci-Hub opt-in stack, or mirror-first write-back without a separate SQLite library.

### Valency MCP Bond and Hub

- **Sites:** [valency.io](https://www.valency.io/)
- **Fit:** **MCP Bond** — hosted semantic access to a very large public paper/preprint corpus (marketing **500M+**; ChemRxiv notes ~**45M** OA/preprint works indexed against a larger citation graph; ~36 MCP tools in public docs) for LLM clients. **Hub** — open publishing, versioning, and review; out of scope for Paperful’s library/mirror jobs.
- **With Paperful:** Bond when the question is “what does the literature say?” across hundreds of millions of works. Paperful when the question is “fill, fix, mirror, and reason over **my** collection” — `run`, `snapshot`, `snowball` / `authorwatch` to grow it, `ask` / `precedent` / `refs_gap` / `gaps` / dry-run `snowball_search` / `snowball trends` / `export-proposals` (and optional `paperful mcp` with the same JSON envelopes) over the on-disk index. Typical stack: Bond (or similar) for discovery → snowball / `ingest-dois` / manual save → Paperful for PDFs and disk-first hygiene.
- **Not a substitute for:** EZProxy-backed fetch, grey-literature playbooks, collection-shaped `out/` restore, or unattended batch attach.

### Edison Scientific

- **Sites:** [docs.edisonscientific.com](https://docs.edisonscientific.com/) · [platform.edisonscientific.com](https://platform.edisonscientific.com) · FutureHouse spinout
- **Fit:** Hosted agents that *do research*, not a Zotero helper. Split the jobs in copy: **Literature** (PaperQA3) is cited review over a licensed public corpus (docs 175M+; a 2026 blog says 150M+ with figures). **Precedent** (formerly Has Anyone) is novelty, not a second Literature call. **Kosmos** is UI-only (not on the public task API): ~1,500 papers and ~42k lines of code per run, shared world model, traces; the Kosmos paper’s expert eval is weaker on *interpretation* than on quotes. Academic credits moved between 2025–2026 posts — treat pricing as policy, not SLA. **Analysis** / **Molecules** are lab/chem. Local OSS cousin is **PaperQA2** (`paper-qa`); hosted Literature is **not** “chat with my Zotero.”
- **With Paperful:** Edison when the question is a public-corpus review, a novelty search, or a Kosmos/Analysis run on a dataset. Paperful when the question is “fill, fix, mirror, and Ask **this** library.” Local analogue of Precedent is `paperful precedent` (held PDFs + OpenAlex metadata, stamped `held` vs `public-metadata-only`; never “nobody has done this”). Typical stack: Edison Literature or Precedent → snowball / `ingest-dois` → `run` / Wanted → local `ask`. Do not treat their workspace as the quiet mirror. Do not borrow their paper-scraper lane as a default (their own docs flag publisher ToS grey).
- **Not a substitute for:** missing-PDF fetch, EZProxy / grey playbooks, `snapshot` / `restore`, collection-scoped RAG that never leaves the machine, or unattended attach.
- **Nearby (not Edison):** Google Co-Scientist / Labs Hypothesis Generation (hypotheses, not manuscripts); [OpenResearch](#openresearch) (local coding-agent harness + experiment tree; lit search without a 175M hosted corpus); [PaperOrchestra](#paperorchestra) (idea + lab log → conference LaTeX; not a discovery loop); Sakana AI Scientist (workshop-grade auto-papers; authors documented citation errors); OpenAI / Gemini / Perplexity Deep Research (web memos; vendors warn about hallucinated cites).
- **Roadmap borrow (not a clone):** [ROADMAP — Hosted AI scientists](ROADMAP.md#hosted-ai-scientists-edison-scientific) and {ref}`v2 factory packs <after-110-paper-factory>`.

(openresearch)=
### OpenResearch (alphaXiv)

- **Sites:** [GitHub](https://github.com/alphaXiv/OpenResearch) · [docs](https://openresearch.sh/docs) · [openresearch.sh](https://openresearch.sh/)
- **Fit:** Local-first **research-agent harness**, not a Zotero helper. Wraps coding agents (Claude Code, Codex, OpenCode, Cursor, Google Antigravity; local models via OpenCode) so they search literature, form hypotheses, run experiments, and keep logs/metrics/artifacts on disk. Lit sources (no account/API key for search): **alphaXiv** (full-text keyword + semantic; paper reports), OpenAlex, bioRxiv (via OpenAlex), PubMed. Experiment model is a **git tree + local SQLite**: immutable nodes once a run answers, children for new hypotheses, fixed run command across siblings. Compute: local, SSH, Slurm, Kubernetes, Modal, Ray, Hugging Face Jobs, optional managed GPUs (account). Desktop app + `orx` CLI; loopback dashboard by default. MIT. Opt-out coarse analytics in official builds.
- **With Paperful:** OpenResearch when the job is “agent proposes and runs experiments grounded in public lit.” Paperful when the job is fill, fix, mirror, and Ask **this** library. Cites an agent finds are not in Zotero until you `ingest-dois` / snowball and `run`. Do not treat their project tree as the quiet mirror. Typical stack: OpenResearch (or Edison/Sakana) for the experiment loop → ingest keepers → Paperful for PDFs and restore.
- **Not a substitute for:** missing-PDF fetch, EZProxy / grey playbooks, `snapshot` / `restore`, collection-scoped RAG, unattended attach, dual-review screening, or a hosted 175M PaperQA corpus.
- **Useful to watch (do not vendor):** hop-0 `--prioritize` (Wave 5, shipped);
  later: MCP filter knobs, optional `discover` facade, ID router, measured
  PubMed/alphaXiv search adapters. Detail:
  [ROADMAP — Discover surface](ROADMAP.md#literature-discovery-complement-waves).
  Experiment-tree discipline and GPU orchestration stay out (no autonomous
  AI-scientist). Date bounds already exist on snowball (`year_from` / `year_to`).

| Capability | Paperful | OpenResearch |
| --- | --- | --- |
| Lit search for agents (alphaXiv / OpenAlex / PubMed) | Partial (`snowball` OpenAlex hops grow **your** collection) | Yes (`orx discover`; no key for search) |
| Bulk missing-PDF fetch / EZProxy / grey playbooks | Yes | No |
| Disk mirror + restore ledger | Yes | No (git + SQLite experiment store; different job) |
| Grounded Q&A over **held** PDFs | Yes (`ask` / `synthesize`) | Partial (agents read paper reports / full text for hypotheses) |
| Hypothesize → run experiment → keep artifacts | No | Yes |
| Zotero write-back | Yes | No |
| Runs on this machine | Yes | Yes (optional managed compute) |

(ai-research-feedback)=
### AI-research-feedback (Claude Code skills)

- **Sites:** [GitHub](https://github.com/claesbackman/AI-research-feedback) · [DOI 10.5281/zenodo.24380120](https://doi.org/10.5281/zenodo.24380120) · [AI workshop](https://claesbackman.com/ai_workshop/index.html)
- **Fit:** MIT **Claude Code skill pack** (Bäckman, 2026) for feedback on writing you already have, plus communication of a finished paper. Review skills (`review-paper`, `review-paper-light`, `review-paper-checks`, `review-pap`, `review-grant`) spawn specialised subagents, write dated reports under `reviews/`, and default to **explicit `/` invocation** (`disable-model-invocation`). `review-paper` is a seven-agent econ-flavoured referee plus a verification pass; recognised targets are top-5 / finance / macro journals. `review-paper-checks` is mechanical (spelling, internal consistency, unsupported claims) and may offer to patch unambiguous `.tex` fixes. Adjacent skills: paper–code alignment (`review-paper-code`), `explain-diff` HTML, `paper-version` (policy brief / 1-page / 5-page), explorable Quarto/Beamer decks, `paper-website`, `voice-builder`, `pdf-to-markdown`. Positioning from the public README (pushed 2026-11-23), not a paid audit.
- **With Paperful:** AI-research-feedback when the job is “Claude Code, review *this* LaTeX (or PAP/grant) and maybe turn it into slides or a site.” Paperful when the job is fill, fix, mirror, Ask **this** library, and a **grounded** pre-submission pack (`peer-review` checkers + optional lanes → `rewrite`). Their reports are not a `paperful.peer_review.pack.v1`. Typical stack: `/review-paper` on the project → Paperful `peer-review --file` against `-C` so quotes, overlap, and cited-work status hit held PDFs → `rewrite` for locatable edits. Do not vendor the skill markdown; do not become a Claude Code installer.
- **Not a substitute for:** missing-PDF fetch, EZProxy / grey playbooks, `snapshot` / `restore`, collection-scoped RAG, unattended attach, dual-review screening, or a venue accept/reject score. Paperful also does not emit explorable decks or a digital paper website.

| Capability | Paperful | AI-research-feedback |
| --- | --- | --- |
| Pre-submission pack on a draft you already have | Yes (`peer-review`; checkers always; optional LLM lanes) | Yes (`/review-paper` and cousins; Claude Code only) |
| Ground quotes / overlap against **held** PDFs | Yes (`quote_not_in_source`, `text_overlap`, `-C`) | No (reads the project’s own `.tex` / tables / `.bib`) |
| Mechanical text↔table / cross-ref / overclaim check | Partial (abstract numbers, floats, bib, stdlib stats, discourse) | Yes (`/review-paper-checks`; LaTeX include-graph + table `.tex`) |
| Journal / funder **persona** (AER, ERC, …) | No (no score or accept/reject; Vale house style is separate) | Yes (named journal/registry/funder targets) |
| PAP / grant proposal review | No | Yes (`/review-pap`, `/review-grant`) |
| Paper–code reproducibility | No | Yes (`/review-paper-code`; Stata/R/Python) |
| Apply findings as locatable edits | Yes (`rewrite` from a pack; never overwrites the source) | Partial (optional unambiguous `.tex` patches after checks) |
| Policy brief / explorable slides / paper website | No | Yes (`paper-version`, `explorable-*`, `paper-website`) |
| Bulk missing-PDF fetch / EZProxy / grey / restore ledger | Yes | No |
| Zotero write-back | Yes | No |
| Runs on this machine | Yes | Partial (Claude Code + your files; hosted Claude) |

### Hosted literature search

- **Sites:** [Elicit](https://elicit.com/) · [Consensus](https://consensus.app/) · [Undermind](https://undermind.ai/) · [SciSpace](https://scispace.com/) (formerly Typeset) · [Scite](https://scite.ai/) · [Ai2 Asta](https://asta.allen.ai/) · [Paperguide](https://paperguide.ai/)
- **Fit:** Semantic search and cited tables/reviews over Semantic Scholar / OpenAlex / PubMed remixes. MCP is spreading (Elicit exposes API/MCP; Bond remains MCP-first for the global corpus). Consensus LibKey **link-resolves**; it does not ingest LibKey full text. Consensus Deep Review / Literature Review Skill write a structured **report** over a **400M+** scholarly index — not a journal manuscript workspace. Elicit’s SR UI is **not** PRISMA-grade recall in independent 2025 comparisons. Scite (Oct 2026): Collection Files, rebuilt Assistant preview, Scite MCP → Collections. Nearby UIs: Anara; Logically (ex-Afforai).
- **With Paperful:** public-record question → their tool; then snowball / `ingest-dois` → `run` / Wanted for PDFs you intend to own. Overlaps Valency Bond on “ask the corpus”; Bond is MCP-first, these are researcher UIs.

### Citation maps

- **Sites:** [Litmaps](https://www.litmaps.com/) · [ResearchRabbit](https://www.researchrabbit.ai/) (same company as Litmaps) · [Connected Papers](https://www.connectedpapers.com/)
- **Fit:** Visual citation neighbourhoods and seed-paper exploration. **Two-way Zotero collection sync** is becoming table stakes here: ResearchRabbit **RR+** shipped ↔ Zotero sync in the [2026-11-05 major release](https://www.researchrabbit.ai/releases/major-release-2026-11-05); Litmaps already positioned two-way sync on some plans (same company). They **link out** or sync metadata/collections; they do not run Paperful’s missing-PDF fetch, campus/grey playbooks, or disk **restore ledger**.
- **With Paperful:** map first if you want the graph; then snowball / `ingest-dois` → `run` when the keepers should live in your collection.

(summarizepaper)=
### SummarizePaper (hosted OA companion)

- **Sites:** [summarizepaper.com](https://www.summarizepaper.com) · [GitHub](https://github.com/summarizepaper/summarizepaper) (MIT Django)
- **Fit:** Hosted summaries, chat, and collection comparison tables over arXiv / bioRxiv / medRxiv / journals. Full text when the license allows (CC BY family / CC0); abstract otherwise. Claims are checked against passages. Email digest, saved searches, rising topics. OpenAI on Heroku. Zotero web-API sync is an integration, not a disk restore ledger. Not campus EZProxy, not grey playbooks, not Sci-Hub.
- **With Paperful:** SummarizePaper when the job is a hosted companion on OA/preprint text. Paperful when the job is fill, fix, and **held** PDFs: [`evidence`](evidence.md) (quote or `check this`, no LLM) and `summarize --receipts` (drop unquoted sentences). Do not clone the hosted digest/email surface.

| Capability | Paperful | SummarizePaper |
| --- | --- | --- |
| Summaries / chat over **held** campus PDFs | Yes (`summarize` / `ask`; `--receipts` opt-in) | No (OA / preprint / journal pages; license-gated; FAQ forbids PDF upload) |
| Collection comparison table | Yes (`evidence`; quote or `check this`; no LLM) | Yes (Premium collection table; LLM) |
| Bulk missing-PDF fetch / EZProxy / grey playbooks | Yes | No |
| Disk mirror + restore ledger | Yes | No |
| Email digest / field alerts | No (you cron `keepup`; no email) | Yes |
| Zotero | Local API + restore | Web API sync (both ways; no `out/`) |
| Runs on this machine | Yes | No (hosted; OpenAI) |

### Systematic-review screening

- **Sites:** [Covidence](https://www.covidence.org/) · [Rayyan](https://www.rayyan.ai/) · [DistillerSR](https://www.distillersr.com/) · [ASReview](https://asreview.nl/) (local OSS)
- **Fit:** Import → dual screen → extraction forms → audit / PRISMA counts. Usually **no** discovery corpus and **no** campus PDF fetch.
- **With Paperful:** they screen; Paperful fills PDFs and writes Zotero. Discover Keep/Skip is hop triage. Interop (export queue / import `included.csv`) is the SnowBallSLR lesson, not vendoring Covidence.

### Manuscript assist

- **Sites:** [Jenni](https://jenni.ai/) · [Paperpal](https://paperpal.com/) · SciSpace AI Writer · Writefull in [Overleaf](https://docs.overleaf.com/integrations-and-add-ons/ai-features)
- **Fit:** Draft + cite from library ∪ a 200–300M index. Mitigations are mostly **existence** checks (real DOIs), not “this sentence is supported by that passage.” Elsevier’s 2026 author factsheet still wants a human intellectual contribution and forbids fabricating references.
- **With Paperful:** do **not** become Jenni. Extra cites belong in Zotero before `\cite` ({ref}`stuff <stuff-later-extra-citations-from-the-library>`). Living reviews without a model: Better BibTeX → Quarto. For a local multi-agent LaTeX writer from idea notes (not a writing workspace), see [PaperOrchestra](#paperorchestra).

(paperorchestra)=
### PaperOrchestra (Google Research)

- **Sites:** [GitHub](https://github.com/google-research/paper-orchestra) · [project page](https://yiwen-song.github.io/paper_orchestra/) · [arXiv:2604.05018](https://arxiv.org/abs/2604.05018)
- **Fit:** Open multi-agent **paper writer**, not a library helper. Input is unconstrained pre-writing material (idea summary + experimental log) plus a conference LaTeX template. Agents: outline, literature review, section writing, content refinement, optional plotting. The literature agent searches the web, enriches candidates on **Semantic Scholar**, writes `references.bib` + a citation map, then fills Introduction and Related Work from that checklist only (cutoff-date concurrent-work rule; do not claim SOTA unless the log evaluated that paper). Authors report a 50–68% win-margin vs single-agent and AI Scientist-v2 on literature-review quality in an 11-researcher side-by-side, with a remaining gap to human ground truth. **PaperWritingBench** (200 reverse-engineered CVPR/ICLR 2025 packets) is **not** in the code repo; the dataset is on Hugging Face (`yiwen-song/PaperWritingBench`). README disclaimer: not an officially supported Google product. You supply LLM keys (Gemini / Vertex / OpenAI) and a Semantic Scholar key.
- **With Paperful:** PaperOrchestra when the job is “turn this idea and these numbers into conference LaTeX.” Paperful when the job is fill, fix, mirror, and Ask **this** library. Cites it puts in the manuscript are not in Zotero until you ingest them (`ingest-dois` / snowball) and `run`. [`rewrite`](rewrite.md) borrows the **worklog / align-then-generate / selected-span** patterns; it does **not** vendor the pipeline and will not emit a paper from a lab notebook. Typical stack: Paperful for PDFs you own → human draft or PaperOrchestra for a first LaTeX pass → Paperful `peer-review` / `rewrite` on a file you already have.
- **Not a substitute for:** missing-PDF fetch, EZProxy / grey playbooks, `snapshot` / `restore`, collection-scoped RAG, or unattended attach. Not Sakana (no experiment loop) and not Edison Literature (no 175M hosted corpus).

| Capability | Paperful | PaperOrchestra |
| --- | --- | --- |
| Idea + experimental log → conference LaTeX | No | Yes |
| Plots / conceptual diagrams from the log | No | Yes (optional plotting agent) |
| Related work from **web search + Semantic Scholar** | No (OpenAlex hops grow **your** collection) | Yes (abstracts; citation checklist) |
| Related work / Q&A from **held PDFs** | Yes (`synthesize` / `ask`; text layer) | No |
| Pre-submission hygiene as tracked changes | Yes (`peer-review` → `rewrite`) | No (refinement agent rewrites the draft) |
| Bulk missing-PDF fetch / EZProxy / grey playbooks | Yes | No |
| Disk mirror + restore ledger | Yes | No |
| Zotero write-back | Yes | No |
| Runs on this machine | Yes | Partial (you run it; needs LLM + S2 APIs) |

### PaperQA2 (local OSS)

- **Sites:** [future-house/paper-qa](https://github.com/future-house/paper-qa)
- **Fit:** Cited Q&A over **PDFs you supply**. This is the cloneable pattern (chunk → retrieve → refuse if missing). Hosted PaperQA3 / Edison Literature is a different product (licensed corpus + figures).
- **With Paperful:** Paperful already owns get-PDF + mirror + Zotero write-back. Ask `--ask-mode advanced` is the score-then-answer path on the **local** index (not a vendored `paper-qa`, no 175M corpus). Do not wrap their Zotero extra (maintainers note it has been a while since they tested it).

### Literature Lab (local OSS)

- **Sites:** [DriesFaems/literature_lab](https://github.com/DriesFaems/literature_lab)
- **Fit:** Local per-project manager for PDFs you drop in. Ollama reads each paper, CrossRef fills metadata (DOI or title only; can be switched off), and the app maintains a Karpathy-style linked markdown wiki (paper pages, concepts, overview, health check). Ask answers from page-level passages. A writing desk can emit a comparison table, literature-review draft, gaps, or a two-voice podcast (Kokoro on CPU). Own SQLite + `data/projects/`; no Zotero adapter. MIT. Public repo as of 6 Dec 2026; positioning from the README, not a paid audit. Generated wiki pages, reviews, and page numbers can be wrong — the README says so.
- **With Paperful:** Literature Lab when the job is their health-check UI or podcast over a folder you already have. Paperful when the job is fill, grey playbooks, keepup, a restore ledger into Zotero, and a collection wiki that shares `state/wiki/` with Obsidian ([wiki.md](wiki.md)). Ask over **held** PDFs overlaps; do not flatten the two. Podcast stays {ref}`on the live map <after-17-wiki-podcast>`.
- **Not a substitute for:** missing-PDF fetch, EZProxy / grey playbooks, `snapshot` / `restore`, factory’s passage-tied `[@key]` keep-or-drop, or CSL citeproc.

| Capability | Paperful | Literature Lab |
| --- | --- | --- |
| Drop-in PDF project + CrossRef metadata | Partial (`inbox` / snapshot from Zotero) | Yes |
| Linked project wiki (paper / concept / overview) | Yes (`state/wiki/`, Wiki tab) | Yes |
| Wiki health check (gaps, contradictions, orphans) | List-only pack (`wiki health`) | Yes |
| Ask with page-level passage refs | Yes (`ask` / RAG) | Yes |
| Lit-review / comparison / gaps draft | Partial (`synthesize` / `evidence` / `factory`) | Yes (writing desk) |
| Two-voice podcast from chosen papers | No (roadmap) | Yes (Kokoro) |
| Bulk missing-PDF fetch / EZProxy / grey | Yes | No |
| Disk mirror + restore ledger / Zotero write-back | Yes | No |

### ZotFile (legacy)

- **Sites:** [zotfile.com](https://zotfile.com/)
- **Status:** Not compatible with Zotero 7+. Use Attanger / ZotMoov.

## BibTeX, Mendeley, and scripts

### bibcite and bibtex-tidy

- **Sites:** [bibcite](https://github.com/leo1oel/bibcite) · [bibtex-tidy](https://flamingtempura.github.io/bibtex-tidy/)
- **Fit:** Resolve papers to canonical BibTeX, dedupe, tidy, upgrade preprints.
- **With Paperful:** Orthogonal until a bib-file `LibraryBackend` exists.

### bibmanager

- **Sites:** [Read the Docs](https://bibmanager.readthedocs.io/)
- **Fit:** Unified BibTeX database, ADS integration, optional PDF fetch from ADS.

### Mendeley

- **Fit:** Reference Manager **Duplicates** smart collection; Desktop merge UI. Paperful can set `manager = "mendeley"` (REST, OAuth). That adapter is **seeking testers**. Zotero is the well-tested path.

### paperscraper

- **Sites:** [GitHub](https://github.com/jannisborn/paperscraper)
- **Fit:** Python metadata + `save_pdf` from DOIs; publisher TDM API keys.
- **With Paperful:** paperscraper when the input is a DOI list, not a collection tree.

## Choosing in one glance

```text
Need PDFs already in Zotero copied into a collection-shaped tree, with a record per item?
  → paperful snapshot --pdfs all

Need a one-off dump of those PDFs from the Zotero UI?
  → File → Export PDFs

Need tablet send/get after ZotFile died?
  → ZotMoov custom menus (+ Attanger)

Need a text layer on a scanned PDF?
  → paperful ocr. Two-up books: zotero-agent `pdf-prep`

Need LLM to fix one paper’s metadata while writing?
  → 54yyyu/zotero-mcp (or cookjohn / Zoteus)

Need in-Zotero chat / RAG over attached PDFs?
  → PapersGPT, SeerAI, or ZotSeek. Paperful ask when those PDFs should also live in the restore ledger

Need a grounded summary of many text-layer PDFs, then one collection review?
  → paperful summarize, then synthesize. Drop unquoted sentences: summarize --receipts

Need a sourced n / method / finding table over PDFs you already hold (no LLM)?
  → paperful evidence

Need hosted OA/preprint summaries, collection tables, or email digests?
  → SummarizePaper. Paperful still owns campus PDFs, the restore ledger, and tables over held files

Need reproducible .bib for a paper submission?
  → bibcite fix / bibtex-tidy

Chat agent needs the whole public literature (graph, trends, author intel), not just Zotero?
  → Valency MCP Bond (complement Paperful for *your* PDFs and mirror)

Need a hosted cited review, “has anyone done this?”, or Kosmos on a dataset?
  → Edison Scientific. Keep Paperful for PDFs, the disk ledger, and Ask over held papers

Need a local coding-agent loop (lit → hypothesis → experiment → artifacts on disk)?
  → OpenResearch (orx). Then ingest cites you want to keep into Zotero and fill PDFs with Paperful

Need Elicit/Consensus tables over the public record?
  → Elicit, Consensus, Undermind, SciSpace, Ai2 Asta, Paperguide — then Paperful for PDFs you will own

Need a citation map of the public graph (not downloads)?
  → Litmaps / ResearchRabbit / Connected Papers. Paperful snowball downloads

Need dual-review SR screening?
  → Covidence / Rayyan / DistillerSR / ASReview

Need a web Deep Research memo?
  → OpenAI / Gemini / Perplexity. Not Zotero

Need a manuscript draft?
  → Jenni / Paperpal / Overleaf. Paperful does not write the paper

Need idea notes + an experimental log turned into CVPR/ICLR LaTeX?
  → PaperOrchestra. Then ingest cites you want to keep into Zotero and fill PDFs with Paperful

Need a Claude Code referee report, PAP/grant review, paper–code check, or slides/website from a LaTeX project?
  → AI-research-feedback. Paperful peer-review / rewrite when the same draft should also be checked against PDFs you hold

Need local cited Q&A on a folder, no Zotero?
  → PaperQA2. Paperful when the folder should also restore into a manager

Need a local wiki, writing desk, or two-voice podcast from dropped-in PDFs?
  → Literature Lab for the writing desk and podcast. Paperful when those files should also restore into a manager and you want `state/wiki/` (Wiki tab)

Already have a reading list on disk and want gaps vs what your PDFs cite?
  → paperful refs gap (CLI or MCP refs_gap)
```

## Related docs

- [comparison.md](comparison.md) — short routing tables
- [architecture.md](architecture.md) — Paperful internals
- [config.md](config.md) — configuration and operations
