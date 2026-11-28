# Citation styles: lint, dump, and a parked formatter

2026-11-28

Paperful does not apply citation styles. There is no citeproc, no CSL dropdown, and no restyle of in-text cites plus the reference list when the operator switches APA to Chicago to Vancouver. What exists today is **lint, hygiene, and library interchange**. Living, restyleable bibliographies stay in Zotero (or Better BibTeX → Quarto / Pandoc). That split is a product decision, not an accidental hole: the roadmap parks CSL/Quarto as a Paperful feature until testers ask, and tells people to point at Better BibTeX ([docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)). Processors, schemas, plugin APIs, and licenses that would matter if **apply** were unparked are in the 2026-11-28 CSL ecosystem sections after Sources.

Zotero’s reliability comes from a different loop. Structured item data plus a `.csl` style plus cite keys go through citeproc. The same document restyles when the style file changes. Paperful never runs that loop. Extra cites belong in the manager before `\cite`; `stuff` does not insert them; `rewrite` comments a held item key and does not invent BibTeX ([docs/comparison.md](file:///Users/89298/Documents/paperful/docs/comparison.md); [docs/stuff.md](file:///Users/89298/Documents/paperful/docs/stuff.md)).

This report inventories the shipped surfaces, how deterministic each one is, and what unparking a formatter would have to add. It is a snapshot of this tree, not a build plan. How that engine would sit on `factory` and on CLI/GUI is a companion: [Cite formatting integration.md](file:///Users/89298/Documents/paperful/reports/Cite%20formatting%20integration.md).

## Verdict

| Job | Status |
| --- | --- |
| Dump scoped items as RIS / BibTeX / EndNote XML | Shipped. Interchange, not a journal style |
| Flag numbered vs author–year *family* mismatch on a draft | Shipped as optional Vale packs under `styles/` |
| Flag missing / unused numbered refs, author–year surname+year hygiene, DOI status | Shipped as deterministic peer-review checkers |
| Comment on bibliography locators from an existing pack | Shipped as `rewrite --area cites` (off by default) |
| Homegrown markers in `synthesize` / `ask` | Shipped, fixed in prompts (`[Surname Year]`, `[S1]`) |
| Format in-text cites and a bibliography to APA / Chicago / Harvard / Vancouver / a `.csl` | Not implemented. Parked |
| Switch styles on a manuscript the way Zotero does | Not implemented. Parked |

The deterministic piece is **check**. The missing engine is **apply**. The ecosystem pass does not change this table; it names which citeproc, schema, and Zotero/BBT surfaces a later apply path could call.

## What Zotero does that this tree does not

Zotero (Word / LibreOffice plugins, and Better BibTeX / Pandoc / Quarto) takes:

1. Structured item records (creators, issued date, title, container, DOI, pages, type).
2. A Citation Style Language file from the public style repository, or a local `.csl`.
3. Cite keys or plugin markers in the manuscript.

citeproc then emits the in-text form (`(Smith, 2020)`, `[1]`, a footnote) and a matching bibliography. Changing the style restyles both. Customisation is a `.csl` edit or a fork of a public style, not a regex pack.

Paperful’s manager integration writes and reads Zotero items (and optionally Mendeley / EndNote). It does not replace the reader, does not vendor citeproc, and does not ship CSL. Factory notes still say citation insertion, CSL, and a draft bibliography are work a factory verb would have to add, and that Better BibTeX + Quarto stays the cite path ([reports/Factory verb design plan.md](file:///Users/89298/Documents/paperful/reports/Factory%20verb%20design%20plan.md); [research_notes/Factory verb design plan/constraints_and_precedent.md](file:///Users/89298/Documents/paperful/research_notes/Factory%20verb%20design%20plan/constraints_and_precedent.md)).

## Shipped surfaces

### Library dump: `export`, not a styled bibliography

`paperful export` writes the scoped library to **RIS, BibTeX, or EndNote XML**. `--pdfs` copies files for the XML bundle. MCP `export` returns BibTeX or RIS text in the envelope. `export-proposals` dumps a snowball / authorwatch pack the same way ([docs/commands.md](file:///Users/89298/Documents/paperful/docs/commands.md); [paperful/export_cmd.py](file:///Users/89298/Documents/paperful/paperful/export_cmd.py); [paperful/export_build.py](file:///Users/89298/Documents/paperful/paperful/export_build.py)).

BibTeX write is a small field dump: title, author, year, journal, DOI, URL, abstract, optional PMID / keywords / file. Cite keys are `LastYear_n`. Nested braces in titles are escaped. There is no CSL-JSON, no BibLaTeX datamodel, no `citation-style` flag ([paperful/interop/bibtex.py](file:///Users/89298/Documents/paperful/paperful/interop/bibtex.py)).

That dump is deterministic and incomplete. It is the right input for Pandoc/Quarto or for Better BibTeX to take over. It is not APA 7th or Emerald Harvard prose.

### Vale packs: regex lint on a draft the operator already wrote

Example packs live under [`styles/`](file:///Users/89298/Documents/paperful/styles/README.md) for optional `paperful peer-review --vale`. They are **not** official journal packages. Wire one by copying its `vale.ini.example` to `.vale.ini` (or `[peer_review].vale_config`) with `StylesPath = styles`. Vale is off by default (`[peer_review].vale = false`) and needs `vale` on PATH. Alerts map to `vale_*` findings (`lane=checked`, `source=vale`). Direct quotations are dropped. More than 100 alerts yields `vale_truncated` ([docs/peer-review.md](file:///Users/89298/Documents/paperful/docs/peer-review.md)).

| Pack | Venue tint | Citation behaviour |
| --- | --- | --- |
| [`styles/JMLC`](file:///Users/89298/Documents/paperful/styles/JMLC) | Journal of Money Laundering Control (Emerald) | Harvard author–year hygiene: `and` not `&` between two surnames; `et al.` with a full stop; `pp.` for page ranges; full spans not `175-9`; after a colon in a quoted title, the next letter is lower case. Separate `References.yml` nudges `Vol. X No. Y`, a DOI URL, double-quoted article titles, and a References heading. Vale cannot verify sort order |
| [`styles/JCP`](file:///Users/89298/Documents/paperful/styles/JCP) | Journal of Cleaner Production (Elsevier) | Author–year family. Warns on numbered `[1]`, `[1, 2]`, `[1–3]`, and `et al. [1]` |
| [`styles/MarinePolicy`](file:///Users/89298/Documents/paperful/styles/MarinePolicy) | Marine Policy (Elsevier) | Numbered `[1]` family. Warns on `(Smith, 2020)` and `Smith et al. (2020)` |
| [`styles/PaperfulAi`](file:///Users/89298/Documents/paperful/styles/PaperfulAi) | Promotional / chatbot leftovers | Not venue-specific. Hygiene, not an authorship detector |

Do not enable `JCP` and `MarinePolicy` together; the citation families conflict. Other directories under `styles/` are local house tints and are gitignored. Keep them next to the examples so `StylesPath = styles` still finds them.

These rules **detect** a wrong family or a local Emerald tic. They do not rewrite `(Smith, 2020)` into `[1]`, do not rebuild a reference list, and do not encode hanging indents, *ibid.*, or disambiguation (`2020a`). That is the “customisable” surface today: Vale YAML, not CSL.

`paperful glossary export-vale` writes exact Vale `swap` rules from `state/glossary/` aliases. That is terminology, not citation style ([docs/commands.md](file:///Users/89298/Documents/paperful/docs/commands.md)).

### Peer-review bibliography checkers (always on, no model)

Deterministic checkers in [paperful/peer_review_checks/biblio.py](file:///Users/89298/Documents/paperful/paperful/peer_review_checks/biblio.py) always run. They split body vs bibliography, parse entries, and emit:

| Code | What it does |
| --- | --- |
| `cite_not_in_bibliography` | Numbered in-text cites with no matching `[n]` / `n.` bibliography row; or author–year cites whose first surname token and year digits are missing from the bibliography haystack |
| `bibliography_not_cited` | Numbered bibliography rows never used in the body (info) |
| `cited_not_in_library` | Cited DOIs not in the scoped library (info; needs `-C` / `--library`) |
| `citation_age` / `citation_newest_age` | Bibliography years vs the item year (`[peer_review]` age cut) |
| `cited_retracted` / `cited_withdrawn` / `cited_expression_of_concern` | Crossref / OpenAlex status on bibliography DOIs (online; cap 80) |
| `unresolved_doi` | DOI did not resolve at Crossref |
| `self_citation` | Author-surname overlap rate on resolved cited works (info) |
| `doi_status_skipped_offline` | Online cite checks skipped |

Numbered matching expands ranges (`[1–3]`). Author–year hygiene is a substring test (`surname.lower() not in hay or year[:4] not in hay`), not CSL name parsing. A paper cited as `(van der Meer, 2019)` can miss or false-hit depending on how the bibliography line is written. That is reliable for “does this marker have a row?” and not for “is this Nature / APA 7 / Emerald Harvard?”

Optional `--lane claims` with a library scope maps in-text cites to held items and scores `state/rag/text` pages. Status is `supported` / `thin` / `unsupported` / `not_in_library` / `no_text`. That is passage support, not style ([docs/peer-review.md](file:///Users/89298/Documents/paperful/docs/peer-review.md)).

### Rewrite cites area: locators, not restyle

`paperful rewrite` is apply-from-peer-review. Default area is **style** (Vale, glossary, prose, discourse). **`cites` is opt-in.** The cites prompt may insert a bibliography line only if the cited key is already in the body; unused entries get a comment, not a silent drop; retracted / withdrawn / expression-of-concern cites are comments, never deletes. It must not invent a citation key, DOI, or author–year ([prompts/rewrite-cites.md](file:///Users/89298/Documents/paperful/prompts/rewrite-cites.md); [docs/rewrite.md](file:///Users/89298/Documents/paperful/docs/rewrite.md)).

Glossary `suggested` and obvious Vale swaps are deterministic and run with `[llm]` off. LLM is required only when a selected area still has findings without a deterministic replacement. Overlap comments name a held item key and pages; they do not insert `\cite{}`.

Post-edit, [paperful/rewrite_check.py](file:///Users/89298/Documents/paperful/paperful/rewrite_check.py) rejects a body edit that introduces a new glossary / Vale hit or a cite key that is not already in the manuscript. [paperful/rewrite_grounding.py](file:///Users/89298/Documents/paperful/paperful/rewrite_grounding.py) `cites_ok` requires every LaTeX `\cite{…}` / Pandoc `[@key]` in the edit to appear (casefold) in the full text. That freeze is **key identity**, not formatted style.

### Homegrown markers in generated text

No shipped verb inserts a journal-styled citation into a user draft ([reports/Paper generator pipelines.md](file:///Users/89298/Documents/paperful/reports/Paper%20generator%20pipelines.md)). Nearby verbs use fixed marker conventions:

| Verb | Marker | Bibliography |
| --- | --- | --- |
| `synthesize` | `[Surname Year]` only, from summary notes | Appended Sources list: key, DOI, source note’s model and date; unmatched `[Surname Year]` called out ([paperful/synthesize.py](file:///Users/89298/Documents/paperful/paperful/synthesize.py); [paperful/synthesis_layouts.py](file:///Users/89298/Documents/paperful/paperful/synthesis_layouts.py)) |
| `ask` | `[S1]` (and siblings) in the answer | Sources lines with title, pages, library item key. Unused passages listed as retrieved, not cited |
| `ask --claim-check` | none inserted | Quote + item key + pages on the sentence |
| `stuff` | none inserted | Pack rows: `item_key`, pages, passage, DOI, year. Banner: extra cites belong in Zotero before `\cite`; the pack does not invent BibTeX |
| Factory plan (not shipped) | Item key plus page or `abstract` | CSL still parked; a human restyles later |

Those formats are prompt contracts. They are not a style setting and they do not restyle when the operator changes venue.

## Reliability

| Job | Mechanism | How reliable |
| --- | --- | --- |
| Dump metadata as `.bib` / RIS / EndNote XML | Field map from item JSON | Deterministic. Incomplete BibTeX. No CSL |
| Catch numbered vs author–year family mismatch | Vale existence tokens | Deterministic regex. False positives/negatives on odd punctuation, legal cites, software versions |
| Catch missing / unused numbered refs | Set difference of integers | Deterministic and fairly solid when the bibliography uses `[n]` or `n.` lines |
| Catch author–year vs bibliography | Surname token + four-digit year in list | Heuristic. Weak on particles, corporate authors, two-author “and”, `2020a` |
| Catch cited DOI not in library / retracted | DOI parse + Crossref/OpenAlex | Deterministic given network and cache. Existence ≠ support |
| Freeze rewrite so new `\cite` / `[@key]` cannot appear | `cites_ok` | Deterministic for those two syntaxes. Ignores `(Smith, 2020)` and `[1]` |
| Format a bibliography to a journal | — | Not implemented |
| Switch APA ↔ Vancouver on a manuscript | — | Not implemented |
| Custom style as a first-class object | Vale YAML under `styles/` | Customisable lint only |

Vale + the biblio rules are the deterministic path. They are lint. Applying a style is the missing engine. Prompting a model to “make this APA” is the unreliable path this tree already refuses for keys and DOIs; it would be worse for punctuation, italics, and hanging indents.

## Product decision: park CSL, point at Better BibTeX

Roadmap rows, still current:

- Borrow table: “Point at Better BibTeX + Quarto (do not vendor CSL)” — Write / export — Parked until testers ask ([docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md) After 1.1 buffet).
- Parked list: “CSL / Quarto export — point people at Better BibTeX.”
- Sequence item 6 (Writing & export): CSL / BibLaTeX / Quarto sync and git-friendly CSL-JSON dumps remain later; **park CSL/Quarto as a Paperful feature**.
- `stuff` non-goals: generating citation keys or CSL; rewriting the draft.

Intended cite path:

1. Keep items in Zotero (Paperful writes parents and PDFs; it does not replace the reader).
2. Style and insert with Zotero’s CSL (Word / LibreOffice) or Better BibTeX → Quarto / Pandoc (`[@key]` + a `.csl` file).
3. Use Paperful to **check** the draft (`peer-review --vale`, biblio codes, `stuff` for extra library hits, `rewrite --area cites` for locator comments).

Comparison copy already routes “living cites without a model” to Better BibTeX → Quarto, and writing help to peer-review, suggest edits, and extra-cite suggestions ([docs/comparison.md](file:///Users/89298/Documents/paperful/docs/comparison.md)). Hosted writers (Jenni, SciSpace) expose a style dropdown over a vendor bibliography; that is a different product. Paperful’s empty factory cell on citation injection is insertion-plus-CSL, not a Vale pack ([reports/Factory verb design plan.md](file:///Users/89298/Documents/paperful/reports/Factory%20verb%20design%20plan.md)).

## If a formatter were unparked

Zotero-like apply inside Paperful is new work, not an extension of Vale YAML. A style engine that is actually deterministic would need:

1. **Structured cite data** from the library / mirror (`record.json` plus creators), not regex over prose.
2. **A real processor**: citeproc (Rust `citeproc-rs`, JavaScript `citeproc-js`, or shell-out to `pandoc --citeproc`), not an LLM restyle.
3. **A style object**: a CSL id from the public repository, or a local `.csl` path. That is the customisable surface testers already know from Zotero.
4. **Markers in the draft** that bind to item keys (`[@zotero-key]`, `\cite{key}`, or a Paperful span). Homegrown `[Surname Year]` is a display form, not a stable key.
5. **Round-trip restyle**: changing the style rewrites in-text forms and the bibliography together.
6. **Keep Vale as second-pass lint** for venue tics the CSL file does not encode (JMLC `and` vs `&`, highlights, word counts).

What not to do: vendor a handful of hardcoded APA/Harvard printers; ask the rewrite model to restyle; treat `export` BibTeX as a formatted bibliography; mix JCP and MarinePolicy Vale packs and call that a style switch.

A thin unpark that stays honest: emit CSL-JSON (or a Better BibTeX-friendly `.bib`) from `export`, document `pandoc --citeproc --csl …`, and leave Word restyle in Zotero. That is “point at Better BibTeX” with a cleaner dump, not a second citeproc. A thick unpark: embed citeproc and a style picker on `rewrite` / a future factory draft. The roadmap waits for testers to ask before either.

## Sources in this tree

- [styles/README.md](file:///Users/89298/Documents/paperful/styles/README.md) and the four packs (`JMLC`, `JCP`, `MarinePolicy`, `PaperfulAi`)
- [paperful/peer_review_checks/biblio.py](file:///Users/89298/Documents/paperful/paperful/peer_review_checks/biblio.py)
- [paperful/interop/bibtex.py](file:///Users/89298/Documents/paperful/paperful/interop/bibtex.py), [paperful/export_cmd.py](file:///Users/89298/Documents/paperful/paperful/export_cmd.py)
- [prompts/rewrite-cites.md](file:///Users/89298/Documents/paperful/prompts/rewrite-cites.md), [docs/rewrite.md](file:///Users/89298/Documents/paperful/docs/rewrite.md), [paperful/rewrite_grounding.py](file:///Users/89298/Documents/paperful/paperful/rewrite_grounding.py)
- [paperful/synthesize.py](file:///Users/89298/Documents/paperful/paperful/synthesize.py), [paperful/synthesis_layouts.py](file:///Users/89298/Documents/paperful/paperful/synthesis_layouts.py)
- [docs/peer-review.md](file:///Users/89298/Documents/paperful/docs/peer-review.md), [docs/commands.md](file:///Users/89298/Documents/paperful/docs/commands.md), [docs/comparison.md](file:///Users/89298/Documents/paperful/docs/comparison.md), [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)
- [reports/Factory verb design plan.md](file:///Users/89298/Documents/paperful/reports/Factory%20verb%20design%20plan.md), [reports/Paper generator pipelines.md](file:///Users/89298/Documents/paperful/reports/Paper%20generator%20pipelines.md)
- [research_notes/Factory verb design plan/writing_finishing.md](file:///Users/89298/Documents/paperful/research_notes/Factory%20verb%20design%20plan/writing_finishing.md), [research_notes/Factory verb design plan/constraints_and_precedent.md](file:///Users/89298/Documents/paperful/research_notes/Factory%20verb%20design%20plan/constraints_and_precedent.md)

## CSL ecosystem, 2026-11-28

This pass answers the second question: which CSL processors, specs, Zotero plugins, and Python/Node recipes would make **parse / manipulate / transform** deterministic in this CLI, without replacing the inventory above. Notes: [citeproc_engines.md](file:///Users/89298/Documents/paperful/research_notes/Citation%20styles%20CSL%20ecosystem/citeproc_engines.md), [csl_spec_and_data.md](file:///Users/89298/Documents/paperful/research_notes/Citation%20styles%20CSL%20ecosystem/csl_spec_and_data.md), [zotero_plugins.md](file:///Users/89298/Documents/paperful/research_notes/Citation%20styles%20CSL%20ecosystem/zotero_plugins.md), [pandoc_citationjs_python.md](file:///Users/89298/Documents/paperful/research_notes/Citation%20styles%20CSL%20ecosystem/pandoc_citationjs_python.md).

Production formatting in 2025–2026 is still **citeproc-js** (Zotero, Mendeley, citation-js) and **jgm/citeproc** in Haskell (Pandoc, Quarto’s default `cite-method: citeproc`). There is no high-fidelity native Python citeproc. **citeproc-rs is archived** and is not a reuse target. Matching Zotero Word output means matching citeproc-js on CSL-JSON, not Pandoc or Hayagriva. Legal and bilingual styles need **CSL-M**, which is citeproc-js-only in production ([citationstyles.org/developers](https://citationstyles.org/developers/); [Juris-M/citeproc-js](https://github.com/Juris-M/citeproc-js); [jgm/citeproc](https://github.com/jgm/citeproc); [zotero/citeproc-rs](https://github.com/zotero/citeproc-rs/)).

A CSL **parser** turns `.csl` / locale XML into a tree. A **citeproc** executes the 1.0.2 algorithm: names, dates, conditionals, grouping, sorting, disambiguation, collapsing, subsequent-author / ibid position, locators, bibliography layout. Parsing is not enough to restyle a manuscript. The spec is the contract; **citeproc-js plus citation-style-language/test-suite** is the de facto oracle. Independent reimplementations diverge on disambiguation, legal, and bilingual layout ([CSL 1.0.2 spec](https://docs.citationstyles.org/en/stable/specification.html); [test-suite](https://github.com/citation-style-language/test-suite)).

## Processors: citeproc-js and Haskell still run production; citeproc-py does not match Zotero

| Engine | License (as recorded) | CSL target | Python reuse | Use in this tree |
| --- | --- | --- | --- | --- |
| citeproc-js ([Juris-M/citeproc-js](https://github.com/Juris-M/citeproc-js); npm `citeproc` 2.4.63, published 2023-04-17) | GitHub LICENSE: **CPAL-1.0 OR AGPL-3.0-or-later**; npm: CPAL-1.0 OR AGPL-1.0 | 1.0.2 + CSL-M | Node / JS runtime only | Best Zotero match. Cluster API `processCitationCluster`. `makeCitationCluster` skips position / disambiguation and is **not production** ([running the processor](https://citeproc-js.readthedocs.io/en/latest/running.html)) |
| jgm/citeproc Hackage **0.14.2** (2026-11-10) | Hackage **BSD-2-Clause**; recipes note also records BSD-style terms and asks to read LICENSE before bundling | 1.0.2 | `pandoc --citeproc` or optional `citeproc` JSON stdin/stdout (`cabal -fexecutable`) | Quarto/Pandoc path already named in the roadmap. **62/818** suite failures claimed on a smaller fixture slice than citeproc-js’s ~1,300 ([Hackage citeproc](https://hackage.haskell.org/package/citeproc); [man/citeproc.1.md](https://github.com/jgm/citeproc/blob/master/man/citeproc.1.md)) |
| Pandoc 2.11+ built-in `-C` / `--citeproc` | Pandoc **binary GPL-2.0**; engine is the Haskell library | 1.0.2 | subprocess | Default Chicago author-date. Inputs `.bib` / `.bibtex` / `.json` / `.yaml` / `.ris`. `--natbib` / `--biblatex` are LaTeX hand-offs, not processors, and must not be combined with `--citeproc` ([Pandoc User’s Guide](https://pandoc.org/MANUAL.html)) |
| citeproc-py **0.12.3** (2026-11-12) | BSD-2-Clause-Views | 1.0.2, **~60%** of citeproc-test | native (`lxml`) | Maintained, not Zotero-class. Missing disambiguation / year-suffix, `et-al-subsequent-*`, collapsing, punctuation-in-quote, display ([PyPI citeproc-py](https://pypi.org/project/citeproc-py/)) |
| citation-js `@citation-js/plugin-csl` **0.9.0** (2026-09-18) | MIT wrapper; formatting still npm `citeproc` CPAL/AGPL | via citeproc-js | Node CLI | Converter (BibTeX/RIS/DOI/Wikidata → CSL-JSON) plus optional format. Built-in styles: apa, vancouver, harvard1 ([citation.js.org](https://citation.js.org/); [npm plugin-csl](https://www.npmjs.com/package/@citation-js/plugin-csl)) |
| Hayagriva **0.10.1** (2026-06-14) + citationberg **0.7.0** | MIT OR Apache-2.0 | 1.0.2; CSL-M planned, not done | CLI; no official Python wheel | Typst / Quarto Typst default. citationberg is **parse-only** (`Style::from_xml` / `to_xml`, macros and locale overrides). Hayagriva still fails many citeproc-test cases ([crates.io hayagriva](https://crates.io/crates/hayagriva); [docs.rs Style](https://docs.rs/citationberg/latest/citationberg/enum.Style.html)) |
| citeproc-rs | archived; WASM npm MPL-2.0, last 2022 | CSL + CSL-M WIP | **no viable FFI** | Zotero pref `cite.useCiteprocRs` is obsolete (dstillman, 2026-08: no longer developed; will be removed) ([zotero/citeproc-rs](https://github.com/zotero/citeproc-rs/); [Zotero Forums](https://forums.zotero.org/discussion/133515/the-style-you-have-selected-does-not-appear-to-be-valid)) |
| citeproc-java 3.5.x | Apache-2.0 | incomplete 1.0.x; ≥422 tests at 3.0.0 rewrite (pure Java, no JS) | JVM | Not a Python default |
| citeproc-php (PKP, 2026) | MIT | README still **1.0.1** | no | OJS |
| pandoc-citeproc / citeproc-hs / citeproc-dotnet | superseded or abandoned | — | do not use | — |

citationstyles.org’s processor table still lists citeproc-rs as a current 1.0.2 engine; that page is **stale** on archival and on citeproc-php authorship. Style XML `version` stays `"1.0"` even for 1.0.2-compatible files. citeproc-js `version="1.1mlz1"` is **CSL-M**, not unreleased CSL 1.1 ([CSL 1.1 discourse](https://discourse.citationstyles.org/t/contribute-to-csl-1-1/1935); [citeproc-js testing](https://citeproc-js.readthedocs.io/en/draft/testing.html)).

Zotero vendors citeproc-js at `chrome/content/zotero/xpcom/citeproc.js` (documented bump to **1.4.63**, 2023-04-19). Wrappers: `cite.js` (`Zotero.Cite.System`), `style.js` (`Zotero.Styles`), `integration.js` for Word fields. There is no public module named `citationProcessor.js`. Do not vendor that tree ([zotero/zotero](https://github.com/zotero/zotero); [commit 9ce8855](https://github.com/zotero/zotero/commit/9ce8855fa4d2363d1cb68cd330186e7327c63bbe)).

## Spec and data: pin CSL 1.0.2, validate RNC, map Zotero via schema.json

Released spec is **CSL 1.0.2** (2022-01-02; schema tag `v1.0.2` 2020-09-06). Styles/locales switched 2022-01-01. **CSL 1.1 is an unreleased draft** on schema branch `v1.1` (object-root JSON, title objects, EDTF). Bruce D’Arcus: CSL is frozen in practice. A Python app should not wait on 1.1 ([CSL 1.0.2 spec](https://docs.citationstyles.org/en/stable/specification.html), CC BY-SA 4.0; [schema v1.0.2](https://github.com/citation-style-language/schema/releases/tag/v1.0.2); [jgm/pandoc#9617](https://github.com/jgm/pandoc/issues/9617)).

Validate `.csl` / locale XML against **RELAX NG Compact** `csl.rnc` plus Schematron `csl.sch`. **No official XSD.** Schema repo is **MIT**. Jing ignores embedded Schematron, so two passes. Python path recorded in the notes: Trang / `rnc2rng` → lxml RelaxNG, then Schematron if macro checks matter. `xmllint` does RNG XML, not `.rnc`, and not CSL Schematron ([schema README](https://raw.githubusercontent.com/citation-style-language/schema/master/README.md); [csl.rnc](https://github.com/citation-style-language/schema/blob/master/schemas/styles/csl.rnc); [validator.citationstyles.org](https://validator.citationstyles.org/)).

CSL-JSON is JSON Schema draft-07 (`csl-data.json`, `csl-citation.json`) and is **not fully normative**. Processors consume CSL-JSON; BibTeX and RIS are exchange formats. 1.0.1 vs 1.0.2 **data** is not fully compatible (`event` vs `event-title`, `software` type); processors cannot tell 1.0.1 from 1.0.2 from `version="1.0"` on the style. Citation.js 0.8.0 (2026-07-05) defaults plugin-csl to 1.0.2 with `downgradeCsl` for older styles ([primer](https://docs.citationstyles.org/en/stable/primer.html); [Citation.js 0.8 CHANGELOG](https://github.com/citation-js/citation-js/blob/main/CHANGELOG.md)).

Pin integrators to GitHub branch **`v1.0.2`**, not `master`. `styles-distribution` is deprecated (November 2020). Filenames are slugs; style IDs are `http://www.zotero.org/styles/<slug>` (http, not https). Independent styles hold citation / bibliography / macros. Dependents live under `dependent/`, metadata only, `rel="independent-parent"`. There is **no official `style-modules` repo**; closest artifacts are `cs:macro`, the **journals** codegen repo, and locales. Styles and locales are **CC BY-SA 3.0**: credit citationstyles.org, keep author/contributor lists, ShareAlike on modified styles ([styles README](https://raw.githubusercontent.com/citation-style-language/styles/master/README.md); [STYLE_REQUIREMENTS.md](https://raw.githubusercontent.com/citation-style-language/styles/master/STYLE_REQUIREMENTS.md); [locales README](https://raw.githubusercontent.com/citation-style-language/locales/master/README.md)).

Machine catalog: `https://www.zotero.org/styles-files/styles.json` (`dependent` 0|1, `href` `https://www.zotero.org/styles/<name>`). That is **not** `api.zotero.org`. Web API `format=bib` / `include=citation` with `style=` formats library items; it does not list the repository. Practical alternative to vendoring the full tree: ship a small core; GET catalog then XML; resolve parents before citeproc ([Zotero Web API v3](https://www.zotero.org/support/dev/web_api/v3/basics)).

Zotero type/field maps: **`https://api.zotero.org/schema`** top-level `csl` (gzip + ETag). Human table generated 2026-11-16 from schema **version 45** (Journal Article → `article-journal`, Book Section → `chapter`, Software → `software`, Preprint → `article`). Older [z2csl typeMap.xml](http://aurimasv.github.io/z2csl/typeMap.xml) is still linked from citationstyles.org; Dan Stillman (2024-09-29) says the live schema makes the old plugin unnecessary. Forum gaps still recorded: `citationKey` not mapped to CSL `citation-key` for all types; `country` not `jurisdiction`; `place` maps to both `publisher-place` and `event-place` ([zotero-schema](https://github.com/zotero/zotero-schema/); [zot2csl](https://pobrien333.github.io/zot2csl/)).

Edit/compile tools are XML-centric: [editor.citationstyles.org](http://editor.citationstyles.org/about/), Zotero reference test pane, Jing/RNV, XSLT `utilities/update.xsl` (0.8.1 → 1.0). citationberg is the only maintained library found that round-trips `.csl` to a typed AST. citeproc-py’s lxml is validation/navigation, not a public rename-macro API. Dependent styles need a parent fetch callback (jgm `parseStyle`).

## Zotero and plugins: restyle is cluster JSON plus BBT HTTP, not Vale

A live Word citation is an `ADDIN ZOTERO_ITEM CSL_CITATION {…}` field: `citationID`, `citationItems[]` (`id`, `uris[]` to `http://zotero.org/users/…/items/ITEMKEY`, often full `itemData` CSL-JSON), schema URI for `csl-citation.json`. Style lives in `ZOTERO_PREF_*`; bibliography in `ZOTERO_BIBL` / `CSL_BIBLIOGRAPHY`. Refresh re-runs citeproc over stored clusters. Manual edits freeze a field. Unlink is irreversible. LibreOffice uses ReferenceMarks; Google Docs shards `NamedRange` names (`Z_F` / `Z_D` / `Z_B`). Mendeley adopted a related embedded CSL object; ReadCube SmartCite does not share Zotero field codes ([Word plugin usage](https://www.zotero.org/support/word_processor_plugin_usage/); [zotero-word-for-windows-integration](https://github.com/zotero/zotero-word-for-windows-integration/) **AGPLv3**).

Reproducing the **on-disk field format** from public docs is interop. Copying Word-integration source into this tree is AGPL. Paperful should not drive the COM/AppleScript picker.

Better BibTeX ([retorquere/zotero-better-bibtex](https://github.com/retorquere/zotero-better-bibtex/), **MIT**): citekeys for markdown/LaTeX/Quarto. Latest BBT tracks **Zotero 8 native citation keys**; latest BBT no longer supports Zotero 7. Loopback **`http://127.0.0.1:23119/better-bibtex/`** (Juris-M **24119**). Three surfaces:

1. **CAYW** `GET …/cayw?format=pandoc` (`[@key]`), also natbib/biblatex/typst/scannable-cite/json (locator/prefix/suffix). Browser blocked since Zotero 5.0.71; curl still works. `probe` → `ready`.
2. **Pull / auto-export**: Better CSL JSON (pandoc-compatible, with citation keys), Better BibLaTeX/BibTeX, CSL YAML. Maintainer: prefer Better CSL JSON over BibTeX because Zotero stores sentence-case titles.
3. **JSON-RPC** `POST …/json-rpc`: `item.export`, `item.bibliography`, `item.citationkey`, `item.pandoc_filter` (for [zotero.lua](https://github.com/retorquere/zotero-better-bibtex/blob/master/pandoc/zotero.lua)).

None of these is `http://localhost:23119/api/`. Stock local/Web API `format=csljson` wraps `{"items":[…]}` with an internal `id` (library id + item key), historically **not** the citekey ([Local API](https://www.zotero.org/support/dev/web_api/v3/local_api); [dataserver#119](https://github.com/zotero/dataserver/issues/119); [CAYW](https://retorque.re/zotero-better-bibtex/citing/cayw/)).

pyzotero ([urschrei/pyzotero](https://github.com/urschrei/pyzotero), Blue Oak 1.0.0): `Zotero("0", "user", local=True)`, `content='csljson'` → dicts. Right for item CRUD. Wrong sole source for Quarto citekeys. papis (GPL-3) is the mature Python manager that imports Zotero and runs **citeproc-py** export (`papis --set csl-style harvard1 export --format csl`) — library dump, not document clusters; v0.15 notes not all styles are supported. qnotero and archived zotero-mdnotes do not restyle. `zotero-command-line` can emit a CSL bibliography via Web API / sqlite, still not a manuscript processor.

RTF Scan `{Smith, 2009}` needs a verify UI and is the wrong draft language. ODF/DOCX Scan already accepts Pandoc `[@citekey]` or Scannable Cite with `zu:LIBID:ITEMKEY`. Markdown editors (Obsidian Citations / Citation Links / Citation Extended, Logseq citation-manager, VS Code [mblode/vscode-zotero](https://github.com/mblode/vscode-zotero) CAYW, PandocCiter) almost never store CSL clusters: they insert `[@key]` over a BBT file and restyle at compile. `zotero.lua` is the live-Word exception and must not be combined with `--citeproc` on that export path.

Juris-M: same APIs, port 24119, CSL-M styles, BBT `client: jurism`. Do not aim for Mendeley/SmartCite field compatibility.

## Pandoc, citation-js, and Python recipes

Canonical store if apply is ever thin-unparked: **CSL-JSON array** whose `id` matches Markdown keys; manuscript source stays `[@key]` (prefixes/locators `[see @doe99, pp. 33-35]`, suppress-author `[-@key]`). `--citeproc` **disables** writing citation syntax; formatted output is preview/export, not round-trip ([Pandoc citation syntax](https://pandoc.org/MANUAL.html)).

| Recipe | Command / library | In-text? | License hotspot | Failure modes recorded |
| --- | --- | --- | --- | --- |
| Render Markdown/HTML | `pandoc input.md -t markdown -s -C --bibliography=refs.json --csl=apa.csl --metadata link-citations=true` | Yes | Pandoc GPL-2.0 binary | PATH; title-case (BibTeX vs sentence-case CSL-JSON); dependent styles need parent + locales; `link-citations` is metadata, not a dedicated flag |
| Convert bib → CSL-JSON | `pandoc -s -f biblatex -t csljson` | N/A | same | `.bib` vs `.bibtex`; LaTeX in titles |
| DOI/PMID → CSL-JSON | `manubot cite doi:…` (PyPI 0.6.1, 2024-07-20, BSD-3) or `citation-js -t 10.… -s csl` | manubot render uses Pandoc | BSD / MIT | Network; manubot last PyPI 2024 |
| RIS / Wikidata / CFF | `@citation-js/cli` | optional plugin-csl | MIT wrapper; **CPAL/AGPL** if you format | Node; three built-in styles |
| In-process Python CSL | citeproc-py | Partial | BSD-2-Clause-Views | ~60% tests; no year-suffix / disambiguation |
| Library CSL export pattern | papis `export --format csl` | No | GPL-3 + citeproc-py | Not manuscript clusters |
| Parse `.bib` only | bibtexparser **v2.1.0** MIT; pybtex **0.26.1** is `.bst`, not CSL | No | MIT | pybtex does not help CSL |
| Typst-aligned | `hayagriva file.yaml cite --key … --style apa` | Yes | MIT OR Apache-2.0; bundled styles CC BY-SA | Incomplete tests; YAML-native |
| citeproc-rs WASM | `@citeproc-rs/wasm` 0.2.0 | designed yes | MPL-2.0 | Archived; no Python |

Quarto copies Pandoc metadata (`bibliography`, `csl`, `nocite`, `cite-method`). Journal templates often switch PDF to natbib/biblatex `.bst` (Elsevier `elsarticle-num.bst` etc.). Typst defaults to Hayagriva unless `citeproc: true`. Dual-engine documents can diverge ([Quarto citations](https://quarto.org/docs/authoring/citations.html)).

Do not reinvent CSL name parsing, given-name / et-al / year-suffix disambiguation, collapsing, or `subsequent-author-substitute` (`complete-all` default). Uncited bibliography items still participate in disambiguation. That is the citeproc-py 60% gap and why an LLM restyle is already refused for keys ([CSL disambiguation](https://docs.citationstyles.org/en/stable/specification.html)).

## Licenses

| Layer | License | Constraint on this tree |
| --- | --- | --- |
| Zotero client, Word Windows integration | AGPLv3 | Talk over HTTP. Do not vendor `integration.js`, `citeproc.js` from zotero/zotero, or the Word plugin |
| citeproc-js / npm `citeproc` | CPAL-1.0 OR AGPL-3+ (GitHub) / AGPL-1.0 (npm) | Shipping a Node formatter is a legal review item even as a subprocess; conversion-only citation-js is MIT until you format |
| jgm/citeproc library | BSD-2-Clause on Hackage | Prefer this engine via Pandoc rather than embedding JS |
| Pandoc binary | GPL-2.0 | Helper on PATH, same as Quarto users already run |
| citeproc-py | BSD-2-Clause-Views | Safe to depend; unsafe as the restyle oracle |
| BBT | MIT | Protocols (CAYW, pull, JSON-RPC, zotero.lua) are the reuse surface |
| pyzotero | Blue Oak 1.0.0 | Local `/api/` client |
| papis | GPL-3.0-or-later | Do not copy papis into the tree for a CSL exporter |
| citationberg / Hayagriva | MIT OR Apache-2.0 | Parse/AST (citationberg) or Typst-grade render |
| CSL schema | MIT | RNC / JSON Schema |
| CSL spec | CC BY-SA 4.0 | Documentation |
| Styles and locales | **CC BY-SA 3.0** | Credit https://citationstyles.org/; keep author lists; ShareAlike on forks. Do not vendor the full `v1.0.2` tree without attribution, parent resolution, and pin. Hayagriva `archive` feature already bundles ~100 styles under the same terms |
| Loopback 23119 | not a license | Local API and BBT must not be forwarded off-box |

## Borrow versus stay out

**Borrow (patterns, not source forks):**

- Keep Vale packs as **lint**. JMLC / JCP / MarinePolicy stay family-mismatch detectors; they are not a style switch.
- Keep items in Zotero via the existing manager path; pyzotero `local=True` for CRUD if a future verb needs stock `csljson` without citekeys.
- Citekeys and Better CSL JSON from **BBT HTTP** (auto-export, pull, or JSON-RPC `item.export`), not from Paperful’s current BibTeX dump (`LastYear_n`, no CSL-JSON) and not from stock `/api/?format=csljson` as the Quarto file.
- Draft language: Pandoc/Quarto `[@key]` with locators in Pandoc syntax. That is already what `rewrite_grounding.cites_ok` freezes. Do not promote `synthesize`’s `[Surname Year]` to a restyle key.
- Restyle at compile: `csl:` in Quarto or `pandoc -C --bibliography --csl`. Default Chicago if `--csl` omitted.
- Optional insert: CAYW like vscode-zotero (`format=pandoc`). File-watch bibliography like Obsidian/Zettlr so Zotero can be down while writing.
- Validate operator `.csl` with official RNC + Schematron; fetch dependents via `styles.json` + parent `href`; pin `v1.0.2`.
- Map Zotero types through `api.zotero.org/schema` `csl`. Bridge `event`/`event-title` if mixed-age JSON appears.
- Convert at edges: Pandoc for BibLaTeX ↔ CSL-JSON; citation-js CLI for RIS/DOI/Wikidata **to JSON**, not as the document formatter; manubot-style `Accept: application/vnd.citationstyles.csl+json` for DOI.
- If a style editor is ever needed: citationberg AST or lxml against schema — not citeproc-py as an editor, not Zotero’s `updateCSL.xsl`.
- Acceptance tests if a processor is wrapped: citeproc-test fixtures **plus** a golden Zotero HTML dump. Treat 818 vs 1,300 as different slices (CSL-M extras inflate citeproc-js).

**Stay out:**

- Vendoring AGPL Zotero Word / LibreOffice / Google Docs integration, `cite.js` / `style.js` / `integration.js`, or Juris-M client code.
- citeproc-rs / `@citeproc-rs/wasm` as a product path.
- citeproc-py (or papis’s exporter) as the engine that restyles APA ↔ Vancouver on a manuscript.
- Homegrown APA/Harvard printers; LLM “make this APA”; treating `paperful export` BibTeX as a formatted bibliography.
- RTF Scan `{Author, year}` as the draft marker language.
- Mixing JCP and MarinePolicy Vale packs and calling that a style switch (already in the original unpark list).
- Wire-compatibility with Mendeley Cite or SmartCite fields.
- Bundling thousands of CC BY-SA styles without credit, author-list preservation, and dependent-parent resolution.
- Wrapping `makeCitationCluster` for live documents.
- Combining `zotero.lua` with `--citeproc` on the same export.
- Assuming stock `format=csljson` `id` is the Better BibTeX citekey (unconfirmed whether Zotero 8 native keys now appear as CSL `citation-key` on `/api/`).

## Revised unpark ladder

The original six-point list above still holds: structured data, a real processor, a `.csl` object, stable markers, round-trip restyle, Vale as second-pass lint. The ecosystem pass ranks **how** to unpark without pretending citeproc-py or Vale YAML is that processor.

1. **Stay parked (current product).** Items in Zotero. Style in Zotero Word/LibreOffice or BBT → Quarto. Paperful **checks** (`peer-review --vale`, biblio codes, `rewrite --area cites` locators). Document Better CSL JSON + `[@key]` as the intended hand-off. This already matches the markdown-editor mainstream.

2. **Thin dump, still no citeproc in-tree.** Emit CSL-JSON (or call BBT Better CSL JSON / JSON-RPC) from `export` so Pandoc/Quarto does not start from incomplete `LastYear_n` BibTeX. Map types from Zotero `schema.json`. Resolve `citation-key` explicitly. Document `pandoc -C --bibliography=refs.json --csl …`. Leave Word restyle in Zotero. Roadmap already named this as “point at Better BibTeX” with a cleaner dump.

3. **Optional helper subprocess.** If testers want a Paperful preview: require Pandoc on PATH; run `-C` on a markdown copy; never overwrite source `[@key]`. Fetch `https://www.zotero.org/styles/<slug>` and parent + `locales-xx-XX.xml` (CC BY-SA 3.0 attribution in UI/docs). Do not vendor the full styles repo. CAYW insert is this rung’s editor sugar, not a formatter.

4. **Thick apply (only if testers ask for Zotero-identical clusters).** Node + citeproc-js `processCitationCluster` (CPAL/AGPL review) **or** live Word `ADDIN` fields / `zotero.lua` talking to a running client. Haskell citeproc JSON pipe is the BSD-licensed 1.0.2 alternative and will still diverge on CSL-M / unofficial multilingual layout (adamsmith, 2025-05: pandoc should match on **valid CSL**; unofficial features are off the table). citationberg only if the product is a style editor. Hayagriva only if the product is Typst-aligned and accepts incomplete tests.

Rungs 3–4 stay gated on testers. Vale remains lint. The unreliable path is still prompting a model to restyle punctuation, italics, and hanging indents.

## Sources for the ecosystem pass

- [research_notes/Citation styles CSL ecosystem/citeproc_engines.md](file:///Users/89298/Documents/paperful/research_notes/Citation%20styles%20CSL%20ecosystem/citeproc_engines.md)
- [research_notes/Citation styles CSL ecosystem/csl_spec_and_data.md](file:///Users/89298/Documents/paperful/research_notes/Citation%20styles%20CSL%20ecosystem/csl_spec_and_data.md)
- [research_notes/Citation styles CSL ecosystem/zotero_plugins.md](file:///Users/89298/Documents/paperful/research_notes/Citation%20styles%20CSL%20ecosystem/zotero_plugins.md)
- [research_notes/Citation styles CSL ecosystem/pandoc_citationjs_python.md](file:///Users/89298/Documents/paperful/research_notes/Citation%20styles%20CSL%20ecosystem/pandoc_citationjs_python.md)
- Primary URLs cited from those notes: [citationstyles.org/developers](https://citationstyles.org/developers/), [CSL 1.0.2 spec](https://docs.citationstyles.org/en/stable/specification.html), [citation-style-language/schema](https://github.com/citation-style-language/schema), [citation-style-language/styles](https://github.com/citation-style-language/styles), [citation-style-language/locales](https://github.com/citation-style-language/locales), [citation-style-language/test-suite](https://github.com/citation-style-language/test-suite), [Juris-M/citeproc-js](https://github.com/Juris-M/citeproc-js), [citeproc-js running docs](https://citeproc-js.readthedocs.io/en/latest/running.html), [jgm/citeproc](https://github.com/jgm/citeproc), [Hackage citeproc](https://hackage.haskell.org/package/citeproc), [Pandoc User’s Guide](https://pandoc.org/MANUAL.html), [Quarto citations](https://quarto.org/docs/authoring/citations.html), [citeproc-py](https://pypi.org/project/citeproc-py/), [citation.js.org](https://citation.js.org/), [typst/hayagriva](https://github.com/typst/hayagriva/), [typst/citationberg](https://github.com/typst/citationberg), [zotero/citeproc-rs](https://github.com/zotero/citeproc-rs/), [zotero-schema](https://github.com/zotero/zotero-schema/), [Zotero Web API v3](https://www.zotero.org/support/dev/web_api/v3/basics), [Zotero local API](https://www.zotero.org/support/dev/web_api/v3/local_api), [retorque.re BBT](https://retorque.re/zotero-better-bibtex/), [pyzotero](https://pyzotero.readthedocs.io/en/stable/), [manubot](https://github.com/manubot/manubot)
