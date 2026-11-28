# Factory verb: constraints and precedent

Constraint memo for a proposed `factory` verb (plain-language prompt → base collection → one human choice among outlines / framings → automated RAG, ask, web search, citation snowball, style pass, humanise, and similar tools). This is not a design. Dates: **current docs** are the tree as read for this memo (ROADMAP live map through **1.9.10, 2026-11-26**). **Prior research** is the October 2026 factory pass (`research_notes/AI academic paper factories/*.md`, headers dated **2026-10-26**; `reports/AI academic paper factories.md`, “As of October 2026”) and the **2026-11-26** competitor-landscape report. No new web research was done. The October internal inventory `paperful_factory_gaps.md` is **stale** against the current tree (it still says `stuff`, precedent, PRISMA counts, and conflicting-evidence briefs are unshipped). Where they conflict, current docs plus the 2026-11-26 landscape note win.

The proposed verb was judged against those sources. It was not redesigned here.

---

## Which ROADMAP / why.md / comparison.md statements forbid or park autonomous paper generation, AI-scientist loops, novelty claims, systematic-review screening, or “AI fetch everything”? Which would a local, dry-run-default, one-human-gate factory still violate?

### Takeaway

Current docs already park an auto manuscript generator, Kosmos-class scientist loops, absence/novelty claims, a default AI screener, and “AI fetch everything.” Local + dry-run + one outline choice does **not** bring “write the paper after the user picks a framing” inside that fence. Dry-run saves only the steps that stay preview-until-`--apply`. One outline gate does not replace the corpus-accept gate, the cite-insert gate, or the “draft you already wrote” rule.

### Cited Findings

**Product jobs and control (current docs).**

- Jobs are “library, find, completeness, mirror, and control”: one disk mirror, citation-manager adapters, and “fetch / lint / attach / summarise as the core loop.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (opening)
- “Paperful is a local research workbench for a reference library you already keep. It lands literature on this machine, tracks new works … answers questions over PDFs you hold, and offers writing help on a draft you already wrote.” — [docs/why.md](file:///Users/89298/Documents/paperful/docs/why.md)
- “Control. Disk first. … Dry-run before a big fetch. Scholar and the local model are opt-in. … PDFs keep a provenance stamp.” — [docs/why.md](file:///Users/89298/Documents/paperful/docs/why.md)
- “`snowball` proposes new works; parents are created only when the gate says so.” — [docs/why.md](file:///Users/89298/Documents/paperful/docs/why.md)
- Optional AI “is instant, grounded, critical feedback over files you already hold — not a mark, not a referee, not a paper generator.” “Language models invent, skip, and flatten.” “Suggest edits never overwrites the source. Stuff suggests extra library cites; it does not insert them into the manuscript.” — [docs/ai.md](file:///Users/89298/Documents/paperful/docs/ai.md) (Honesty)

**“AI fetch everything” and fetch stance (current docs).**

- “Still not a full-text reading index, not a WebDAV client, and not ‘AI fetch everything.’” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (opening; also repeated in the v2 stay-out list)
- Launch pitch: “Never promise ‘every paywalled PDF’. … Do not promise a journal manuscript from scratch.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (Findability and launch)
- `since` is “Always dry-run” and “Do not download in `since`.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (Habit: one report of what changed)
- Legal/fetch page (current docs): open access first; campus/EZProxy “replay your institution’s access”; “Whether a download is permitted … is the operator’s call”; “Sci-Hub is opt-in only, off by default”; “No CAPTCHA bypass”; “No telemetry.” The page does **not** discuss manuscript generation or authorship. — [docs/legal-privacy.md](file:///Users/89298/Documents/paperful/docs/legal-privacy.md)

**Autonomous scientists and the parked manuscript generator (current docs).**

- Comparison, “What Paperful does not do today”: “Autonomous AI-scientist runs, experimental-data kernels, or molecular design”; “A journal manuscript, related-work draft, or ‘overnight PhD’”; “Systematic-review dual screening and PRISMA-grade recall.” Short-answer row: “Paperful does not generate manuscripts.” Choosing-glance: “Paperful will not invent BibTeX; extra cites belong in Zotero first. `paperful rewrite` only applies a peer-review pack you already ran”; “`paperful rewrite` … Not a generated paper.” — [docs/comparison.md](file:///Users/89298/Documents/paperful/docs/comparison.md)
- Parked or hold: “Kosmos-class autonomous scientist (multi-hour world-model runs … experimental pipelines; molecular design).” Separately: “Auto manuscript / related-work generator (Jenni/STORM/Sakana/PaperOrchestra job). `stuff` may queue extra cites into Zotero; it does not write the paper. `rewrite` is apply-from-peer-review … not this parked generator.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (Parked or hold)
- Edison non-goals, “park, do not spike”: hosting or wrapping Kosmos, Analysis, or Molecules; “A shared world model, code-execution kernel, or ‘6 months of a PhD’ overnight run”; “Uploading the quiet mirror into a vendor workspace as the Ask path”; “Claiming completeness of ‘the literature’ from OpenAlex metadata.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (Hosted AI scientists). Docs reviewed date stated there: **2026-10-26**.
- Bigger bets: “Do **not** take the other Edison bet: a hosted Kosmos-class loop that reads 1,500 papers and runs analysis code for hours.” “Do not run a second bet beside” systematic review. — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)
- v2 framing (contributor-only, “not user-facing launch copy”): “A strict factory — manuscript + real citations + novelty check + (for reviews) PRISMA + code/data — does not exist as a reliable public product.” “Factory here means a sequence of dry-run verbs (`research-pack.md` already: `refs gap` → ingest → `run` → `dedupe` → optional `summarize`/`ask`). `paperful all` is fill + tidy + summarize, **not** a scientist.” “1.x stays Wanted. … Do not grow 1.x into a second product.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (v2 paper factory)
- Same section, stay-out list (verbatim targets): “hosted multi-user as the product; Kosmos world model / unattended 12-hour code / ‘overnight PhD’; … publisher-gray scraping or Sci-Hub/LibGen as **default** or in marketing; uploading `out/` to a vendor as Ask; auto manuscript in public copy; ‘has never been done’; replacing Zotero as reader; CAPTCHA bypass; ‘AI fetch everything’; draft-then-stuff extra cites from the **open web** without a Zotero queue; genAI blots / graphical abstracts.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)
- Allowed borrow that is easy to over-read: “Deepen `rewrite` from PaperOrchestra patterns (allowed-facts worklog, citation checklist, fail-closed critic). … Still pack-required; critic may only reject or comment; local `[llm]`; no web search from rewrite.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (v2 borrow table)
- Elsevier constraint adopted into that section: “Elsevier’s June 2026 author factsheet allows literature overview and language help and forbids writing substantive parts without the author’s intellectual contribution, fabricating references, and generating primary images.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md). The factsheet itself is prior research, not re-fetched here: [writing_manuscript_tools.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/writing_manuscript_tools.md) (2026-10-26) citing the Elsevier policies page and the June 2026 factsheet PDF.

**Novelty claims (current docs).**

- Precedent analogue: “`paperful precedent` (held vs `public-metadata-only`; never ‘nobody has done this’).” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (Hosted AI scientists table)
- Borrow bar: “Split **novelty pack** from **synthesis** before any outline.” “Stamp `held` vs `public-metadata-only`; never ‘nobody has done this’.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (v2 borrow table)
- “Do not guess a topic from the title.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (OpenAlex topics)
- Peer-review context lane is “novelty Q then A,” “no score or accept/reject,” and “Not a venue referee.” — [docs/comparison.md](file:///Users/89298/Documents/paperful/docs/comparison.md); [docs/ai.md](file:///Users/89298/Documents/paperful/docs/ai.md)

**Systematic-review screening (current docs).**

- “Do not ship a default ‘AI screener.’” SR-5 ranking “is the only ASReview-shaped slice” and “built to be killed.” “Non-goals. Accounts and blinding, … robot exclusion, auto-exclude from a score, replacing Rayyan’s collaboration, pulling SR into `paperful all`.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (Systematic review)
- “Interoperate with Covidence, Rayyan, and ASReview. Do not replace them. Do not claim a recall percentage.” Screening “does not attach PDFs and does not create parents.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)
- “Discover Keep/Skip is hop triage, not dual review.” — [docs/comparison.md](file:///Users/89298/Documents/paperful/docs/comparison.md)
- “Do not claim Elicit-like SR recall; independent 2025 work put that UI far below traditional search.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (Bigger bets). The numeric result behind that sentence is prior research (below), not restated as a percentage in ROADMAP.

**What the existing “factory” is allowed to be (current docs).**

- `docs/research-pack.md`: “Each verb stays honest: dry-run first, `--apply` writes, PDFs come from `run` / handoff / inbox, not from ingest. This is not `paperful all`.” Seed papers “live in the collection before you start.” — [docs/research-pack.md](file:///Users/89298/Documents/paperful/docs/research-pack.md)
- Safe internal subtitle: “after the Wanted list is honest, grow the collection, keep it current, and ask **your** PDFs.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)

### Inferences

A **local, dry-run-default, one-human-gate** factory (gate = pick one outline/framing; then the verb writes the paper and runs fetch, snowball, web search, RAG, style, humanise) still violates these current-doc rules:

- **Auto manuscript.** The write step is the parked “Auto manuscript / related-work generator.” `why.md` limits writing help to “a draft you already wrote.” `ai.md` says the AI is “not a paper generator.” Comparison says Paperful “does not generate manuscripts.” Stay-out includes “auto manuscript in public copy.” Dry-run and locality do not move that row. One menu choice is also thinner than the Elsevier bar the roadmap already copied: substantive prose still needs the author’s intellectual contribution, not only a selected framing.
- **“AI fetch everything.”** “Builds a base literature collection” from a prompt, if it creates parents or downloads PDFs after the outline click, skips the rule that snowball “parents are created only when the gate says so” and that big fetches are dry-run first. The outline gate is a different decision from the ingest/`run` gate. `research-pack.md` keeps those as separate accepts. Paywalled completeness stays forbidden (“Never promise every paywalled PDF”).
- **Draft-then-stuff from the web.** Automating web search and citation snowball *inside the write* matches the stay-out “draft-then-stuff extra cites from the open web without a Zotero queue,” and the rewrite-deepen bar “no web search from rewrite.”
- **Novelty wording on the chosen framing.** Proposing approaches is close to the allowed “split novelty from synthesis before any outline,” but any framing that reads as “nobody has done this” / “has never been done” is forbidden. Stamps `held` vs `public-metadata-only` are required; a single selected title does not apply them.
- **Screening as a hidden stage.** If the verb decides which papers count as the review, that is a default AI screener and a second annual bet beside SR. Keep/Skip is hop triage. SR non-goals include auto-exclude from a score and pulling SR into `paperful all`.
- **Second product.** “Do not grow 1.x into a second product.” A prompt-to-manuscript verb is that second product. The allowed factory is “a sequence of dry-run verbs,” and `paperful all` is explicitly “not a scientist.”

What that constrained shape does **not** have to violate, if it actually stays there: Kosmos / code kernel / Molecules (no experiment loop); hosted multi-user (local); Sci-Hub or LibGen as a **default** (presets stay OA / EOI; Sci-Hub remains opt-in and off marketing — do not make it a factory default); uploading `out/` (local `[llm]`, no vendor Ask path); replacing Zotero’s reader; a recall percentage; CAPTCHA bypass; generated figures.

Dry-run-default **does** satisfy the fetch half only when library writes and PDF bytes stay behind their own `--apply` / Grab accept. Folding those into the outline click makes the dry-run label false.

### Gaps

- No current-doc sentence uses the token `factory` as a user-facing verb. “Factory” in ROADMAP is contributor framing for named packs.
- `docs/legal-privacy.md` constrains fetch and privacy, not authorship or automated prose. Publisher disclosure rules enter only via the ROADMAP paraphrase of the Elsevier factsheet.
- The October inventory’s “explicitly out of near-term scope” heading was not re-located as a live heading in the current ROADMAP opening; the live homes are Parked, Edison non-goals, comparison “does not do,” and the v2 stay-out list. Treat the inventory’s heading name as historical.

---

## What did the prior reports conclude Paperful is missing versus Edison, literature-review platforms, writing tools, and autonomous AI scientists? What changes the factory design?

### Takeaway

October 2026 research: nobody ships a reliable full factory; Paperful’s empty cells that justify it are get-PDF (campus, grey, provenance) and the Zotero restore ledger, not discover/synthesize/write. The design-changing conclusion is to **route** scientist loops, public-corpus search, dual screening, and interactive drafting elsewhere, and to keep any local “factory” as gated packs over held PDFs. By 2026-11-26 several of those packs exist (`stuff` CLI, precedent, rewrite, PRISMA counts). The missing piece that would change a `factory` verb is still **manuscript generation**, and the reports say not to add it.

### Cited Findings

**Market split and “no full factory” (prior research, October 2026).**

- “The phrase ‘academic paper factory’ in 2026 marketing covers four different artifacts: an analyst memo, a Wikipedia-like survey, a workshop-grade ML manuscript, and a hypothesis memo.” “None of them own the full factory” of discover → PDF → screen → extract → synthesize → novelty → journal manuscript → keep current, with a local Zotero restore ledger. — [reports/AI academic paper factories.md](file:///Users/89298/Documents/paperful/reports/AI%20academic%20paper%20factories.md)
- Sakana’s workshop paper “was withdrawn by prior agreement”; internal review “said none of the three papers would pass”; authors documented a false LSTM citation attributed to Goodfellow instead of Hochreiter & Schmidhuber. — [reports/AI academic paper factories.md](file:///Users/89298/Documents/paperful/reports/AI%20academic%20paper%20factories.md); detail in [autonomous_ai_scientists.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/autonomous_ai_scientists.md) (2026-10-26)
- Google Co-Scientist / Labs Hypothesis Generation “outputs hypotheses and protocols” and “does not release source.” Deep Research products are “analyst memo” factories and “do not … produce submission-ready journal articles.” — [autonomous_ai_scientists.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/autonomous_ai_scientists.md); summarized in the October report
- Report’s proposed v2 row, explicitly “not a promise”: Write manuscript = “Partial (`stuff` queue; **no** auto manuscript).” Novelty = precedent pack with `held` vs `public-metadata-only`. Screen = “Partial (PRISMA **counts**; SR mode only if that year’s big bet).” — [reports/AI academic paper factories.md](file:///Users/89298/Documents/paperful/reports/AI%20academic%20paper%20factories.md)

**Versus Edison (prior research, 2026-10-26; ROADMAP already absorbed the borrow list).**

- Edison is biology-first and hosted. Literature is PaperQA3 over a public corpus (docs **175M+**; PaperQA3 blog **150M+** with figures — “do not reconcile”). Precedent is a separate novelty job. Kosmos is “not available via API,” ~1,500 papers and ~42,000 lines of code, up to ~12 hours. Expert eval in the Kosmos paper: **79.4%** of 102 statements accurate, **57%** on interpretation. ACU grant “requires human validation of Kosmos findings before publication.” — [edison_futurehouse.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/edison_futurehouse.md); percentages repeated in [reports/AI academic paper factories.md](file:///Users/89298/Documents/paperful/reports/AI%20academic%20paper%20factories.md). Not re-fetched for this memo.
- Design split the notes insist on: “Literature vs Precedent is a useful split: synthesis vs novelty/gap finding. A paper factory should not collapse those into one ‘write a review’ call.” Borrow “refuse to write when evidence is thin” (`has_successful_answer`). “Refuse … Autonomous discovery reports as papers without human claim-by-claim audit.” Hosted Literature is “not ‘chat with my Zotero library’.” PaperQA2 is the local-PDF pattern. — [edison_futurehouse.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/edison_futurehouse.md)
- Current docs already encode that analogue table and the “borrow shapes, do not vendor, do not become the hosted product” line. Do not add a second Edison table. — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (Hosted AI scientists)

**Versus literature-review platforms (prior research, 2026-10-26).**

- “No hosted product owns the full factory.” Screening tools and synthesis tools “remain two markets.” — [literature_review_platforms.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/literature_review_platforms.md)
- Elicit Pro Review-mode sensitivity **39.5%** (range 25.5–69.2%) vs original searches **94.5%** in a four-review comparison; Bernard et al. found searches **not repeatable** (246 / 169 / 172; 3 papers in common with an umbrella review). Notes label these independent, not marketing. — [literature_review_platforms.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/literature_review_platforms.md) (Lau & Golder, PMC12483133; Bernard et al., BMC Med Res Methodol). The November landscape report says keep Elicit/SciSpace Screen as **Partial** for this reason, and “Replacing dual review with Discover Keep/Skip” is a SKIP. — [reports/Paperful competitor landscape 2026.md](file:///Users/89298/Documents/paperful/reports/Paperful%20competitor%20landscape%202026.md) (as of 2026-11-26)
- “Hosted tools consistently link or analyze full text they already licensed or that is OA; they do not implement a researcher’s campus proxy.” Consensus LibKey “doesn’t use full text from LibKey.” Grey literature is largely absent. None offer a library-object restore ledger. — [literature_review_platforms.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/literature_review_platforms.md)
- October report: “The empty columns that justify Paperful’s existence in a factory table are get PDF (proxy + grey + provenance) and Zotero restore ledger. Hosted AI already saturates discover/synthesize/cite.” — [reports/AI academic paper factories.md](file:///Users/89298/Documents/paperful/reports/AI%20academic%20paper%20factories.md)

**Versus writing tools (prior research, 2026-10-26).**

- Commercial writers ground in “your PDFs **and** a global index” (Jenni “200M+”, Paperpal “300M+”, SciSpace “280M+” — vendor claims). “Pure local grounding is the exception.” Language tools “mostly edit your text and then stuff extra cites from the open web.” — [writing_manuscript_tools.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/writing_manuscript_tools.md)
- Jenni: “Sources without an attached PDF can still be cited, but they are not available for AI Chat or autocomplete until a PDF is attached.” — same note
- Overleaf citation-review chats “will use an LLM” and “are not verified against an authoritative source”; suggestions come from Dimensions. — same note
- Mitigations “mostly prevent bibliographic ghosts (non-existent venues/DOIs), not semantic ghosts (real paper, wrong claim).” “None of the products claim they prove the cited paper supports the attached claim at the span level.” — same note
- AutoSurvey at 64k tokens: citation precision **77.41%** (human baseline on their NLI metric 77.78%). “That is not submission-safe.” — same note
- “Stuff extra cites after drafting is treated as a known integrity failure mode, not a feature.” Publishers assign “authorship, novelty argument, claim verification, image integrity, and confidentiality exclusively to humans.” — same note
- Zotero import into Jenni/SciSpace is **one-way**. Better BibTeX + Quarto is the non-generating cite path. The October report says point at it, do not vendor CSL. — [writing_manuscript_tools.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/writing_manuscript_tools.md); [reports/AI academic paper factories.md](file:///Users/89298/Documents/paperful/reports/AI%20academic%20paper%20factories.md)

**Versus autonomous AI scientists (prior research, 2026-10-26) — design points only.**

- Sakana v1/v2 are ML code loops (idea → experiment → LaTeX → LLM review), workshop-grade, citation integrity “not guaranteed.” Humans still pick topics and which PDFs to submit. — [autonomous_ai_scientists.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/autonomous_ai_scientists.md)
- Agent Laboratory: “human feedback at each stage significantly improves quality” (authors’ claim on arXiv:2501.04227). — same note
- An AutoResearch prototype’s four-step bibliographic check cut invalid citations from **31%** to **3.5%** in the authors’ annotation (n=500 each). Authors “deny being a fully autonomous scientist.” — same note; repeated in the October report as evidence that “unverified factories routinely hallucinate bibliography.”
- Ai2 CodeScientist: humans supplied papers and code; **>50%** of experiments failed in debugging; 6 of 19 flagged discoveries passed human soundness plus incremental novelty. — [autonomous_ai_scientists.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/autonomous_ai_scientists.md)

**What changed between the October inventory and current docs (do not design from the stale inventory).**

- `paperful_factory_gaps.md` (internal, no date of its own; same October folder) marks Write as roadmap because “`stuff` is roadmap only,” precedent as Wave 4 roadmap, PRISMA counts as unshipped, conflicting-evidence synthesize as roadmap. — [paperful_factory_gaps.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/paperful_factory_gaps.md)
- Current tree: `paperful stuff` is a shipped CLI pack (“no Ask narrative, no invented BibTeX, and no library write”; “`--apply` and stance labels stay later”). — [docs/stuff.md](file:///Users/89298/Documents/paperful/docs/stuff.md). ROADMAP marks precedent, `--layout conflict` / `review`, PRISMA counts, claim-check, and rewrite as shipped. — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)
- Landscape report, **2026-11-26**: “The October 2026 paper-factory report marked Paperful Write MS as **No** because `stuff` was then treated as unshipped; current comparison docs mark **Partial (`stuff` CLI pack)** … Treat comparison docs + Nov 2026 notes as authoritative for `stuff` / Write MS; do not reintroduce the factory report’s older No cell.” Consensus has since moved into structured lit-review reports (Write MS should not stay a flat No). “The differentiator that still survives … is not chat or semantic search — it is the disk-first restore ledger with campus and grey fetch.” “Leave … cloning Kosmos” out. Social/GitHub pressure “lands on fetch and MCP, not on the mirror.” — [reports/Paperful competitor landscape 2026.md](file:///Users/89298/Documents/paperful/reports/Paperful%20competitor%20landscape%202026.md)

### Inferences

Design-changing points only:

- Do not define the verb as the missing full factory. The reports’ conclusion is that the full chain is unowned **because it is unreliable**, and Paperful’s hole versus Edison / Elicit / Jenni is get-PDF plus the ledger, which a manuscript verb does not fill.
- Keep Literature-style synthesis and Precedent-style novelty as separate packs with `held` / `public-metadata-only` stamps. Do not let one prompt collapse them into “the paper.”
- Refuse Kosmos-shaped unattended synthesis: 57% interpretation accuracy and a grant that still wants human validation are the reason “trace to code or a passage, else do not write the sentence” is a copy test, not a license to emit a paper.
- A write stage that cites a 200M index, or that drafts then attaches web cites, copies the integrity failure the writing-tools note names. The local bar those notes support is Jenni’s missing-PDF rule plus PaperQA’s “no answer if the PDF is missing,” which current Ask/`stuff` already implement as fail-closed on an empty index.
- Bibliographic existence checks are not enough (31% → 3.5% still leaves semantic ghosts; AutoSurvey ~77% precision). A factory that only resolves DOIs has not met the support bar.
- SR automation is the wrong borrow. Elicit’s dedicated UI still failed recall and repeatability in the 2025 studies the notes cite. Dual review stays Covidence/Rayyan/ASReview.
- November landscape: do not build this verb because competitors “started writing reviews.” The comparison architecture is “route hosted discover and AI-scientist jobs out.” `stuff` as a **pack** is the settled Write cell (Partial), not a step toward auto-manuscript.
- Ignore `paperful_factory_gaps.md` wherever it says `stuff` / precedent / PRISMA / conflict layout are unshipped.

### Gaps

- Primary papers (Kosmos arXiv 2511.02824, Lau & Golder, AutoSurvey, Sakana blog, Elsevier factsheet) were not re-fetched. Figures above are only as the October notes recorded them.
- No prior note measures how often a **local 7B** Paperful Ask run fabricates on this repo’s libraries beyond the current-doc warning that “Local 7B can over-claim” (October inventory citing [docs/rag.md](file:///Users/89298/Documents/paperful/docs/rag.md)).
- Edison “your private PDFs only” quality was an explicit gap in the Edison note.
- The November landscape report did not re-litigate manuscript factories; its factory-relevant conclusion is the `stuff` cell correction plus “don’t clone Kosmos.”

---

## What quality-failure modes matter if this runs with one user choice?

### Takeaway

With one outline choice, every later failure is unsupervised. The modes that current docs and the October notes already name — thin or paywalled corpus, similarity treated as support, smooth prose over unsupported sentences, retracted cites, web cites that never entered Zotero — are the ones that fire. “Humanise” is not a Paperful verb; a generative restyle would add fabrication and citation loss that today’s style lane only partly constrains. Scope drift from the prompt is not a named mode; the nearest controls are queue identity, topic non-guessing, and rewrite’s file-hash drift warning.

### Cited Findings

**Thin corpus.**

- Ask and `stuff` “Fail closed if the index is missing or empty.” `stuff` “Needs `[rag].enabled` and a built index.” — [docs/stuff.md](file:///Users/89298/Documents/paperful/docs/stuff.md); same fail-closed rule for claim-check in [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (Ask, only as a claim check)
- RAG “Reads `out_dir` only.” Coverage “depends on `[mirror].pdfs`.” — October inventory citing [docs/rag.md](file:///Users/89298/Documents/paperful/docs/rag.md), still consistent with current [docs/ai.md](file:///Users/89298/Documents/paperful/docs/ai.md) (“Ask / RAG | After `rag ingest`”)
- October writing note: Jenni will not chat or autocomplete a source until a PDF is attached, even if the record can be cited. — [writing_manuscript_tools.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/writing_manuscript_tools.md)
- Edison borrow already in ROADMAP: “no answer if the PDF is missing.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (v2 borrow table)
- OpenAlex precedent hits are “`public-metadata-only`,” not held full text. — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)

**Citation stuffing.**

- “Similarity is not proof the source supports the sentence.” `pack.md` “leads with an honesty banner: hits are in-library similarity, not proof of support.” “Not auto-insert into the manuscript. `--apply` and stance labels stay later.” — [docs/stuff.md](file:///Users/89298/Documents/paperful/docs/stuff.md)
- ROADMAP: “`--apply` into Zotero and auto-insert into the manuscript stay parked.” “Similarity alone stays unlabelled.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (claim-check / `stuff` labels)
- Stay-out: “draft-then-stuff extra cites from the open web without a Zotero queue.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)
- October notes: existence checks ≠ span support; AutoSurvey citation precision 77.41% at 64k; Overleaf LLM citation chats are “not verified against an authoritative source.” — [writing_manuscript_tools.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/writing_manuscript_tools.md)

**Unsupported claims.**

- “Ask can cite a passage. It can also write a smooth paragraph that hides which sentence was unsupported.” Claim-check “refuses the smooth paragraph: no LLM, no rewritten sentence, no inserted citation.” Labels: **supported** (quote + item + page), **mixed** (“passages that touch the topic and do not state the claim”; “fixed phrase, not a generated hedge”), **unsupported** (“no passage above the retrieve threshold”). “A sentence with no hit is `unsupported`, never a guessed citation.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)
- “`summarize --receipts` drops unquoted sentences.” — [docs/why.md](file:///Users/89298/Documents/paperful/docs/why.md)
- “Language models invent, skip, and flatten.” — [docs/ai.md](file:///Users/89298/Documents/paperful/docs/ai.md)
- Kosmos paper interpretation accuracy **57%** (prior research, 2026-10-26). ROADMAP’s paraphrase: “Kosmos’s paper is weaker on **interpretation** than on quoted statements.” — [edison_futurehouse.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/edison_futurehouse.md); [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)
- Sakana documented a false citation (Goodfellow 2016 vs Hochreiter & Schmidhuber 1997). — [autonomous_ai_scientists.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/autonomous_ai_scientists.md) (2026-10-26)
- Post-hoc Crossref/retraction check: “Existence ≠ claim support.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (v2 borrow table)

**Style pass and citations.**

- Rewrite default area is `style`: Vale, glossary, discourse comments. “Overlap comments name a held item key and pages; they do not insert a cite.” `cites` area (off by default): “Cite keys only from the extract/pack. Retracted / withdrawn / EoC cites are comments, never deletes.” “No invented results” on structure. — [docs/rewrite.md](file:///Users/89298/Documents/paperful/docs/rewrite.md)
- “LLM rewrites return a **whole paragraph**; Paperful diffs it to a span.” Style-only glossary/Vale swaps need no model; an LLM is used when a finding has no deterministic replacement. — [docs/rewrite.md](file:///Users/89298/Documents/paperful/docs/rewrite.md)
- “AI-tell codes stay skipped so Suggest edits is not a detector scrubber.” Sanitizer strips invisible Unicode, C2PA, and token-tracker channels **on the copy**. “This is not a Turnitin or GPTZero bypass.” — [docs/rewrite.md](file:///Users/89298/Documents/paperful/docs/rewrite.md)
- ROADMAP rewrite row: “never overwrite the source; no invented numbers/cites.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)
- Docs do **not** say the style paragraph rewrite preserves citation tokens. That preservation is not a documented test.

**Humanise.**

- Repo search of `*.md`, `*.py`, and `*.toml` found **no** `humanise` / `humanize` verb, config, or doc. Closest current behavior is discourse hygiene plus the copy sanitizer, which are defined as not an authorship detector and not a detector bypass. — [docs/ai.md](file:///Users/89298/Documents/paperful/docs/ai.md) (“Heuristic AI-prose tells … are not proof of authorship or of AI use”); [docs/rewrite.md](file:///Users/89298/Documents/paperful/docs/rewrite.md)
- Elsevier factsheet, as adopted in ROADMAP: language help is allowed; “writing substantive parts without the author’s intellectual contribution” is not; fabricated references and primary images are not. October note: substantive sentence-structure changes “must be disclosed.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md); [writing_manuscript_tools.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/writing_manuscript_tools.md) (2026-10-26)

**Paywalled holes.**

- “Never promise ‘every paywalled PDF’.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)
- Campus download rights “are the operator’s call; Paperful does not grant rights it does not hold.” — [docs/legal-privacy.md](file:///Users/89298/Documents/paperful/docs/legal-privacy.md)
- October lit-review note: hosted tools do not run the campus proxy; they analyze OA or licensed text. A miss therefore looks like silence, not “unavailable.” — [literature_review_platforms.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/literature_review_platforms.md)
- `public-metadata-only` is the stamp for OpenAlex hits not in the library. Using that text as if it were a held PDF collapses the stamp. — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)

**Retraction.**

- `screen` reports retraction / expression of concern / withdrawal. Peer-review marks `cited_retracted` (major) and withdrawn / EoC (warn) using the same Crossref/OpenAlex cache. — [docs/comparison.md](file:///Users/89298/Documents/paperful/docs/comparison.md) (forensics row); [docs/peer-review.md](file:///Users/89298/Documents/paperful/docs/peer-review.md) as cited from the comparison row
- Rewrite: retracted cites are “comments, never deletes.” — [docs/rewrite.md](file:///Users/89298/Documents/paperful/docs/rewrite.md)
- “Do not merge the tools into one ‘integrity score.’” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (PaperGuard section)

**Scope drift.**

- Not a named failure mode in current docs or the October factory notes.
- Nearest controls: research-pack seeds “live in the collection before you start” — [docs/research-pack.md](file:///Users/89298/Documents/paperful/docs/research-pack.md). SR `screen` “refuses an identity that is not on the queue unless `--allow-extra` (so a typo does not become a silent include).” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md). “Do not guess a topic from the title.” — same file, OpenAlex topics. Rewrite warns and records `drift` when the file hash does not match the pack, and still realigns. — [docs/rewrite.md](file:///Users/89298/Documents/paperful/docs/rewrite.md). Rewrite-deepen borrow: “no web search from rewrite”; critic “may only reject or comment.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)
- Kosmos blog caveat recorded in the Edison note: longer runs “more likely to chase spurious correlations”; “rabbit holes.” — [edison_futurehouse.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/edison_futurehouse.md) (2026-10-26)

### Inferences

Under **one** user choice (the outline), these modes are not reviewed again:

- A prompt-built corpus that is mostly OpenAlex metadata or missing PDFs will either fail closed (honest, empty paper) or, if the verb writes anyway, produce a paper from abstracts and titles. That is the thin-corpus failure. Paywalled items become silent holes and bias the paper toward OA unless the human sees the miss list (Wanted) before prose exists.
- Running `stuff` or web cite-attach after prose, without a human looking at each hit, is citation stuffing by the product’s own definition (similarity ≠ support; auto-insert parked).
- A single generated related-work section reintroduces the “smooth paragraph that hides which sentence was unsupported.” Receipts and claim-check exist specifically to refuse that paragraph. They are filters, not a substitute for reading, and they only work on an index of held text.
- Today’s **style** lane does not document citation stripping. The risky mechanism is already in rewrite: an LLM style edit returns a **whole paragraph**. A factory that runs that unattended can drop a cite inside the span. Retracted cites must stay as comments, not disappear. Deterministic Vale/glossary swaps are the part that can stay unattended.
- A **humanise** pass has no home in the product. Adding one to “make it sound human” conflicts with “not a detector scrubber” and with “models invent, skip, and flatten.” It is the likely place fabricated hedges, dropped cites, and undisclosed substantive rewrites enter. Do not treat discourse lint or the Unicode sanitizer as that pass.
- Retraction flags are comments and report rows. One outline click does not read them. A factory that cites a retracted paper because it was in the snowball queue has ignored `cited_retracted`.
- Scope drift: web search, extra snowball hops, and ask-with-a-widened question will move the paper off the selected framing unless that framing is a frozen allowed-fact list and later stages cannot add identities the human did not accept. That freeze is an inference from the queue-refusal and “no web search from rewrite” rules, not an existing `factory` check.

### Gaps

- No measured rate, in this repo, for citation loss under rewrite’s paragraph diff.
- No doc describes a humanise model, prompt, or failure case. The failure mode is prospective.
- “Scope drift from the prompt” has no fixture or named metric in the sources read.
- Independent 2026 rates for Jenni/Paperpal “page and paragraph” accuracy were a gap in the October writing note and stay a gap.

---

## What modularity already exists that a factory config should reuse?

### Takeaway

Scope, fetch policy, model, prompt, style, and citation-suggestion knobs already live in profiles, presets, `[llm]`, `[rag]`, prompt files, Vale packs, and `[stuff]`. A factory config should point at those. It should not invent a second profile system, a second prompt store, or a chain that aliases `paperful all` (that builtin turns `apply` on).

### Cited Findings

**Profiles and presets (current docs).**

- A profile is “one SCOPE plus the fetch/write flags,” stored as `[profiles.<name>]` or `profiles/<name>.toml` (file wins per key). It is “not a grey-lit playbook and not a pack.” — [docs/config.md](file:///Users/89298/Documents/paperful/docs/config.md)
- `--preset oa`: “Open-access sources only (the default list without `ezproxy`).” `--preset eoi`: “OA + EZProxy; no Scholar, no Sci-Hub.” — [docs/config.md](file:///Users/89298/Documents/paperful/docs/config.md)
- Snowball profiles are `kind = "snowball"`. “`run` and `all` refuse it.” — [docs/config.md](file:///Users/89298/Documents/paperful/docs/config.md)
- Builtin `all` policy, when a profile omits a key: steps `gaps`, `run`, `lint`, `fix-metadata`, `summarize`; and “`try_all`, `retry_failed`, `upgrade_linked`, and `apply` true.” A bare `paperful run --profile` does not inherit those flags. — [docs/config.md](file:///Users/89298/Documents/paperful/docs/config.md)
- Profile keys already include `collections`, years, types, `sources`, `preset`, `scihub`, `apply`, `promote` (`gated` | `auto`), `htmlpdf` (`off` | `gated` | `auto`). Comment in the same file: playbook `promote = "auto"` “may promote a fluke.” — [docs/config.md](file:///Users/89298/Documents/paperful/docs/config.md)
- `paperful all` is “gaps → find → lint → fix → summarise,” not snowball, not peer-review, not the research-pack spine. — [docs/why.md](file:///Users/89298/Documents/paperful/docs/why.md); [docs/research-pack.md](file:///Users/89298/Documents/paperful/docs/research-pack.md)

**LLM and RAG (current docs).**

- `[llm].enabled` default **false**. `provider` is `ollama` or `litellm`. `allow_remote` default false. Keys stay in the environment. Hosted path “sends metadata + PDF text excerpts.” Commands “print a yellow notice when text leaves the machine.” — [docs/config.md](file:///Users/89298/Documents/paperful/docs/config.md); [docs/ai.md](file:///Users/89298/Documents/paperful/docs/ai.md)
- `[rag].focus`: `default`, `questions`, `gaps`, `methods`, `answered`, `conflict`. `[rag].prompt` “when set, overrides `focus`.” Ask/batch can override per run with a file “under `state/prompts/`.” — [docs/config.md](file:///Users/89298/Documents/paperful/docs/config.md)
- `[summarize].prompt_template`: `default` or a path; “its SHA is stamped in the note footer.” — [docs/config.md](file:///Users/89298/Documents/paperful/docs/config.md)
- `[[peer_review.reviewers]]`: `prompt` is `default` or “a path relative to the config file, then shipped `prompts/`.” Optional per-reviewer `model` and `max_tokens`. — [docs/config.md](file:///Users/89298/Documents/paperful/docs/config.md)
- `[[rewrite.specialists]]`: same prompt-path pattern, separate from `areas`. — [docs/config.md](file:///Users/89298/Documents/paperful/docs/config.md)
- `[rag].enabled` is off by default (v2 borrow table: “`[rag]` off by default; never call the manager from Ask”). — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)

**Style packs (current docs).**

- Example Vale packs: `styles/JMLC`, `styles/JCP`, `styles/MarinePolicy`, `styles/PaperfulAi`. Other directories under `styles/` “are local house tints and are gitignored.” Wired by `[peer_review].vale` (default false) and `[peer_review].vale_config`. PaperfulAi is “Promotional / chatbot leftovers (not an AI detector).” — [docs/peer-review.md](file:///Users/89298/Documents/paperful/docs/peer-review.md); [docs/config.md](file:///Users/89298/Documents/paperful/docs/config.md)
- Journal desk in the roadmap: those packs are “Not a new style product.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)

**Citation pack knobs (current docs).**

- `[stuff]`: `k` (default 3), `min_sentence_words` (8), `lane` = `manuscript` | `outline`, `max_units` (200). No LLM. — [docs/stuff.md](file:///Users/89298/Documents/paperful/docs/stuff.md)
- CSL/Quarto “parked until testers ask”; “Point at Better BibTeX + Quarto (do not vendor CSL).” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)

**Gates already named as config, not as a new framework.**

- Snowball stopping rule “off by default”; profile can store it. — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (Snowballing)
- Exclude/protect collections are “global safety policy — not a run profile.” — [docs/config.md](file:///Users/89298/Documents/paperful/docs/config.md)
- Research-pack sequence is the existing ordered playbook (`refs gap` → `ingest-dois` dry-run → `--apply` → `run` dry-run → `run` → misses via handoff/inbox). — [docs/research-pack.md](file:///Users/89298/Documents/paperful/docs/research-pack.md)

### Inferences

Reuse, do not invent:

- Fetch/scope: a named profile with `preset = "oa"` or `"eoi"`, explicit `collections` / years / types, `apply` left false. Do not set `scihub` true in that profile. Do not set playbook `promote = "auto"`.
- Do not store a snowball seed inside a `run` profile. The config layer already refuses that mix.
- Do not implement `factory` as `paperful all` or as a profile whose omitted keys inherit `apply = true`.
- Models: `[llm]` plus existing per-function overrides (`[rag].model`, reviewer `model`, rewrite specialist `model`). Default remains local Ollama and off until enabled.
- Prompts: `[rag].focus` / `[rag].prompt`, `state/prompts/`, `[summarize].prompt_template`, `prompts/` reviewer and rewrite files. A factory-specific prompt dialect would fork the SHA-stamped prompt story.
- Style: point `[peer_review].vale_config` at an existing pack. PaperfulAi is leftover-phrase lint, not a humanise model.
- Extra cites: `[stuff]` lanes and `k`. Output stays a pack.
- Bibliography formatting: Better BibTeX + Quarto, not a new CSL exporter.
- The ordered spine to call, if anything is chained, is `research-pack.md`, with each verb’s own dry-run / `--apply`.

### Gaps

- No config table named factory, pipeline, or outline-choice exists in `docs/config.md`.
- Shipped files under `prompts/` were not enumerated in this pass; the resolution rule (config-relative path, then install `prompts/`) is what the designer needs.
- Whether workbench review tokens can front a multi-verb chain was not specified beyond Wanted Preview/Grab and ingest Preview → Apply in `research-pack.md`.

---

## Which minimum human gates keep the verb inside the control philosophy, and which stages can stay fully automatic?

### Takeaway

The control philosophy is disk-first, dry-run before writes, opt-in model, fail closed, and writing help only on a draft the human already wrote. One outline choice is a real gate and it is not sufficient. Minimum additional gates are: accept the corpus before any parent or PDF write; accept cites into Zotero before any `\cite`; read claim-check / retraction flags before prose is treated as a manuscript. Substantive paper generation stays parked, so it is not a stage that becomes automatic after those gates. Retrieval, packs, lint, and receipt filters on **held** files can stay automatic.

### Cited Findings

Gates already required by current docs (the recommendation below only restates them):

- Parents “only when the gate says so.” Dry-run before a big fetch. Scholar and the local model opt-in. — [docs/why.md](file:///Users/89298/Documents/paperful/docs/why.md)
- Research-pack: dry-run `refs gap` and `ingest-dois`, then a separate `--apply` for parents, then a separate `run` for PDFs. “PDFs come from `run` / handoff / inbox, not from ingest.” — [docs/research-pack.md](file:///Users/89298/Documents/paperful/docs/research-pack.md)
- “Factory here means a sequence of dry-run verbs.” `paperful all` “is not a scientist.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)
- Auto manuscript generator is parked. `stuff` “does not write the paper.” Rewrite “does not overwrite the source,” requires a peer-review pack, default area style, “no invented numbers/cites,” “no web search from rewrite,” critic “may only reject or comment.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md); [docs/rewrite.md](file:///Users/89298/Documents/paperful/docs/rewrite.md)
- “Stuff **suggests** extra library cites; it does not insert them.” `--apply` “stay parked.” Extra cites “belong in Zotero first.” — [docs/ai.md](file:///Users/89298/Documents/paperful/docs/ai.md); [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md); [docs/comparison.md](file:///Users/89298/Documents/paperful/docs/comparison.md)
- “If we cannot click through, we do not write the sentence.” Claim-check and `--receipts` are the shipped forms of that test. — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md); [docs/why.md](file:///Users/89298/Documents/paperful/docs/why.md)
- “Do not ship a default ‘AI screener.’” No auto-exclude from a score. No recall percentage. Keep/Skip is not dual review. — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md); [docs/comparison.md](file:///Users/89298/Documents/paperful/docs/comparison.md)
- Never “nobody has done this” / “has never been done.” Stamp `held` vs `public-metadata-only`. Split novelty from synthesis before any outline. — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)
- “No generated artwork, no graphical abstract.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (claim-check unlock list)
- CAPTCHA: stop and “solving the challenge is a human action.” Sci-Hub not a default. — [docs/legal-privacy.md](file:///Users/89298/Documents/paperful/docs/legal-privacy.md)
- Prior research (2026-10-26) that the roadmap already treats as binding: Edison’s own grant requires human validation before publication; Agent Laboratory authors report human feedback at each stage improves quality; unverified bibliography hallucination is routine. — [edison_futurehouse.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/edison_futurehouse.md); [autonomous_ai_scientists.md](file:///Users/89298/Documents/paperful/research_notes/AI%20academic%20paper%20factories/autonomous_ai_scientists.md)

Stages current docs already allow to run without a per-sentence human (still opt-in where noted):

- `rag ingest` / `rag search` on the mirror; never calls the manager. — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) (v2 borrow)
- `extract-sections` rules (LLM fill is a separate opt-in). — October inventory citing current command surface; `[extract_sections].llm` default false in [docs/config.md](file:///Users/89298/Documents/paperful/docs/config.md)
- `stuff` pack and `ask --claim-check` (no LLM, no insert, fail closed). — [docs/stuff.md](file:///Users/89298/Documents/paperful/docs/stuff.md); [docs/ai.md](file:///Users/89298/Documents/paperful/docs/ai.md)
- `summarize --receipts` drops unquoted sentences on notes, not on a manuscript. — [docs/why.md](file:///Users/89298/Documents/paperful/docs/why.md)
- `screen` report; retraction comments rather than silent deletes. — [docs/rewrite.md](file:///Users/89298/Documents/paperful/docs/rewrite.md)
- Snowball **dry-run** proposal; precedent pack with stamps. — [docs/why.md](file:///Users/89298/Documents/paperful/docs/why.md); [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)
- Deterministic Vale/glossary swaps and discourse **comments** on an existing draft; AI-tell rows skipped. — [docs/rewrite.md](file:///Users/89298/Documents/paperful/docs/rewrite.md)
- PRISMA SVG “built only by placing those integers in fixed boxes. No illustrated diagram, no model in the loop.” — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)

### Inferences

Recommendation, grounded only in the constraints above. Not a verb design.

**Gates that stay human (minimum):**

1. **Corpus accept, before parents or PDF bytes.** Show the dry-run queue (snowball / `refs gap` / `ingest-dois`). The human passes `--apply` for metadata parents. A second accept runs fetch (`run` / Grab) under `preset oa` or `eoi`. Misses stay on Wanted. This gate is not the outline click. Without it, the verb is “AI fetch everything.”
2. **Framing accept (the proposed gate).** Choose among outlines only after novelty hits are stamped `held` vs `public-metadata-only`, and worded so they cannot be read as “has never been done.” The choice freezes the question and the allowed identities. It does not authorize prose.
3. **Cite accept.** `stuff` may list held hits. Inserting a citation, or creating the Zotero item that a `\cite` would point at, stays manual / parked `--apply`. Web or snowball candidates that are not already in that accepted queue do not enter the draft.
4. **Claim and retraction read, before any generated sentence is kept.** Automatic filters may drop or label (receipts, claim-check `unsupported` / `mixed`, `cited_retracted` comments). The human sees the pack. A smooth paragraph is not a substitute. This matches “if we cannot click through, we do not write the sentence,” which still leaves the human as the reader of what was dropped.
5. **No AI include/exclude.** If the paper is a review, screening reasons stay on `sr screen` (human string, on-list reasons) or in Covidence/Rayyan/ASReview. Do not add a default ranker.

**Do not automate, even after those gates:** substantive manuscript or related-work generation from the prompt; humanise; web search from the write step; cite insertion; genAI figures; Sci-Hub or CAPTCHA; absence claims; uploading `out/` to a hosted model as the path of record; `paperful all` with inherited `apply = true`.

**May stay fully automatic:** dry-run discovery packs; RAG index and search over PDFs already on disk; `extract-sections` without LLM; `stuff` and claim-check packs; receipt dropping on **notes**; retraction **lookup and comment**; deterministic style lint and discourse comments on a draft the human already wrote; PRISMA boxes filled from counts the human already decided; precedent **stamps**.

If a later design still emits prose, the constraints leave no reading where one gate is enough. The October sources and the roadmap require claim-level traceability, a human intellectual contribution for substantive parts, and human validation before anything is treated as publishable. That is a per-claim gate, which this memo is not specifying.

### Gaps

- Current docs never list a numbered “minimum gates for a factory verb,” because they park the generator. The five gates above are a reading of existing gates, not a shipped UX.
- No source ranks these gates by user effort or says which single extra click testers would tolerate.
- SR dogfood gate (“a synthetic queue of fifty famous DOIs does not” qualify) is about building SR, not about this verb. It does say fixture corpora are not evidence the screen works. — [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)
