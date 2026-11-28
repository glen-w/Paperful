# Citation Style Language processors and language bindings (as of 2026)

Research date: 2026-11-28. Prefer primary repos, licenses, and docs. Versions and dates recorded where found. Do not treat citationstyles.org’s processor table as proof of current maintenance; that page still lists citeproc-rs as a current 1.0.2 processor even though the repo is archived.

## Which processors are still maintained in 2025–2026 and used in production (Zotero, Pandoc, Quarto, Papers, Mendeley)?

### Takeaway
Production citation formatting in 2025–2026 is still dominated by two engines: **citeproc-js** (Zotero, Mendeley, citation-js) and **jgm/citeproc** in Haskell (Pandoc, and therefore Quarto’s default `cite-method: citeproc`). Hayagriva is the live Rust successor used by Typst. citeproc-rs, the Zotero-funded Rust replacement for citeproc-js, is archived and no longer a safe reuse target.

### Cited Findings

#### Spec and official processor list
- Official CSL spec versions: 1.0 (2010-03-22), 1.0.1 (2012-09-03), 1.0.2 (2022-01-02). No later *released* spec is listed. — [citationstyles.org/developers](https://citationstyles.org/developers/)
- CSL 1.0.2 is the current released specification and schema. The developers page lists “CSL 1.0.2-compatible” processors: citeproc-dotnet, citeproc-el, citeproc (Haskell), citeproc-java, citeproc-js, citeproc-php, citeproc-py, citeproc-ruby, citeproc-rs. — [citationstyles.org/developers](https://citationstyles.org/developers/)
- CSL 1.1 was drafted (style XML + input JSON/YAML changes) but not released. As of 2026-05-27 Bruce D’Arcus: “there’s no clear path forward for a CSL 1.1.” — [discourse.citationstyles.org CSL 1.1](https://discourse.citationstyles.org/t/contribute-to-csl-1-1/1935)
- Bruce D’Arcus (2024-04-01, still cited in 2025): “in practice, CSL is frozen, and along with it CSL YAML/JSON.” Draft 1.1 JSON schema exists on a `v1.1` branch but has no approval/release process. — [jgm/pandoc#9617](https://github.com/jgm/pandoc/issues/9617); [CSL meetup context 2022](https://discourse.citationstyles.org/t/upcoming-csl-meetup-context/1767)
- Style XML `version` on `cs:style` remains `"1.0"` even for CSL 1.0.x-compatible styles. — [CSL 1.0.2 spec](https://docs.citationstyles.org/en/master/specification.html)

#### citeproc-js (JavaScript; Zotero / Mendeley / Juris-M)
- Repo: https://github.com/Juris-M/citeproc-js — last GitHub org “last updated” shown as 2026-04-08. Author: Frank Bennett. Docs: https://citeproc-js.readthedocs.io — [Juris-M org](https://github.com/juris-m/); [citeproc-js README via npm](https://www.npmjs.com/package/citeproc)
- License: dual **CPAL-1.0 OR AGPL-3.0-or-later**. Copyright 2009–2019 Frank Bennett. — [LICENSE](https://github.com/Juris-M/citeproc-js/blob/master/LICENSE)
- npm package `citeproc` v2.4.63, “based on citeproc-js 1.4.63”, license CPAL-1.0 OR AGPL-1.0, **last npm publish 2023-04-17**. ~200k weekly downloads, 59 dependents. — [npm citeproc](https://www.npmjs.com/package/citeproc)
- CHANGES.txt documents processor versions through **1.4.61** in the GitHub blob (legal/CSL-M items: `is-multiple`, `cite-form`, docket hyphens, institution abbreviations, parallel cites). GitHub has **no Releases**. — [CHANGES.txt](https://github.com/Juris-M/citeproc-js/blob/master/CHANGES.txt); [releases page](https://github.com/Juris-M/citeproc-js/releases)
- Open PRs in 2025–2026 include work from Zotero developers (`dstillman`, `AbeJellinek`, `zepinglee`): XmlJSON cache (2025-08), Unicode hyphen (2026-01), title-case non-English (2026-01), sort-mode macro cache (2026-04), ignore unknown style attributes (2026-07). — [PRs](https://github.com/juris-m/citeproc-js/pulls)
- README claims it “passes a suite of over 1,300 integration tests” and that in **CSL-M mode** it handles multilingual and legal content “unrivaled by any other tool”; field-tested as the formatter in **Mendeley and Zotero**. — [npm citeproc README](https://www.npmjs.com/package/citeproc)
- Input: **CSL-JSON** (not BibTeX). Cluster API: `processCitationCluster(citation, citationsPre, citationsPost)` returns `[ {bibchange}, [[index, renderedString], ...] ]`. Also `appendCitationCluster`, `previewCitationCluster`, `makeCitationCluster` (test-oriented; no position evaluation). Output formats include HTML, text, RTF (via processor formatters). — [Running the Processor](https://citeproc-js.readthedocs.io/en/latest/running.html)
- **Zotero** vendors the engine at `chrome/content/zotero/xpcom/citeproc.js`. Documented bump: commit 9ce8855 “Update citeproc-js to 1.4.63” (2023-04-19) from Juris-M commit 73bc1b44. `Zotero.Cite.System` supplies items/locales. Word-processor path uses `processCitationCluster`. Bibliography helpers: `makeFormattedBibliography` in HTML, Text, or RTF. — [zotero commit](https://github.com/zotero/zotero/commit/9ce8855fa4d2363d1cb68cd330186e7327c63bbe); [DeepWiki citation processing](https://deepwiki.com/zotero/zotero/5.2-citation-processing-and-styles)
- Zotero web-library downloads that same vendored file from `zotero/zotero` master (`prepare-citeproc-js.mjs`) so web and desktop stay aligned, including Zotero patches not yet upstream. — [prepare-citeproc-js.mjs](https://github.com/zotero/web-library/blob/d0f2ea88/scripts/prepare-citeproc-js.mjs)
- Zotero also has `citeprocRsBridge.js` and pref `cite.useCiteprocRs`; default engine remains citeproc-js. — [DeepWiki](https://deepwiki.com/zotero/zotero/5.2-citation-processing-and-styles)
- **Mendeley** support article updated **2025-05-01**: “Mendeley citation styles, quick citation clipping on catalog pages are powered by CSL and citeproc-js.” Styles fetched from the CSL styles repo. — [Mendeley Support](https://www.elsevier.support/mendeley/answer/what-citation-styles-are-available-in-mendeley)
- Mendeley Desktop 1.19.8 release notes (2021-01-25) also state CSL + citeproc-js; Word plugins use Zotero-derived code. — [Mendeley 1.19.8](https://www.mendeley.com/release-notes/v1_19_8)

#### jgm/citeproc (Haskell; Pandoc / Quarto)
- Repo: https://github.com/jgm/citeproc — Hackage **citeproc-0.14.2**, uploaded **2026-11-10** by John MacFarlane. License **BSD-2-Clause**. Targets **CSL 1.0.2**. — [Hackage citeproc](https://hackage.haskell.org/package/citeproc)
- Successor to **pandoc-citeproc** (unmaintained; last ~2020), itself a fork of **citeproc-hs** (Andrea Rossato, last ~2015). — [jgm/pandoc-citeproc](https://github.com/jgm/pandoc-citeproc/); [citationstyles.org/developers](https://citationstyles.org/developers/)
- Library entry: `citeproc` in module `Citeproc`. Parses styles with `parseStyle`. Input: CSL JSON `Reference`s + `Citation`s. Output parameterized (`CslJson Text` or pandoc `Inlines`). Known failures: **62/818** CSL test-suite tests; many described as corner cases beyond the spec. — [Hackage README](https://hackage.haskell.org/package/citeproc)
- Optional **`citeproc` executable** (`cabal build -fexecutable`): JSON `Inputs` on stdin → JSON `Result` on stdout. Documented for “non-Haskell projects.” Fields: `citations`, `references`, `style`, `abbreviations`, `lang`. Formats: `html` (default) or `json`. Locator fields on citation items: `label`, `locator`, `prefix`, `suffix`, `type` (`normal-cite` | `suppress-author` | `author-only`). — [man/citeproc.1.md](https://github.com/jgm/citeproc/blob/master/man/citeproc.1.md); [issue #9](https://github.com/jgm/citeproc/issues/9)
- **Pandoc** since **2.11 (2020-10-11)** uses built-in `--citeproc` (`-C`) calling this library (`Text.Pandoc.Citeproc.processCitations`), not the old filter. Default style if none given: chicago-author-date. Bibliography formats kept: BibTeX, BibLaTeX, CSL JSON, pandoc YAML/Markdown CSL analogue. Dropped vs old pandoc-citeproc: Copac, EndNote, ISI, MEDLINE, MODS, RIS (convert via bibutils). — [pandoc 2.11 notes](https://github.com/jgm/pandoc/releases/tag/2.11); [pandoc citation rendering](https://www.pandoc.org/demo/example33/3.5-citation-rendering.html)
- **Quarto** “will use Pandoc to automatically generate citations.” YAML `bibliography` + optional `csl`. CSL styling only when `cite-method` is `citeproc` (default). For `format: typst`, **Typst/Hayagriva handles citations by default**; set `citeproc: true` to force Pandoc. — [Quarto citations](https://quarto.org/docs/authoring/citations.html)

#### citeproc-py (Python)
- Repo: https://github.com/citeproc-py/citeproc-py — PyPI **0.12.3** uploaded **2026-11-12**. License **BSD-2-Clause-Views**. Depends on **lxml**. README: Python **3.11+**; PyPI classifiers also say `>=3.9` (conflict). Aims at **CSL 1.0.2**. Changelog: 0.10.0 (2026-07-07) “Upgrade to csl 1.0.2”. — [PyPI](https://pypi.org/project/citeproc-py/); [CHANGELOG](https://github.com/citeproc-py/citeproc-py/blob/master/CHANGELOG.md)
- Outputs: plain text, reStructuredText, HTML. Inputs: CSL-JSON *or* BibTeX (`citeproc.source.bibtex.BibTeX`). API: `CitationStylesStyle`, `CitationStylesBibliography.register` then `.cite` / `.bibliography`. — [examples/bibtex.py](https://github.com/citeproc-py/citeproc-py/blob/master/examples/bibtex.py)
- Passes **about 60%** of citeproc-test. Documented missing: disambiguation/year-suffix, `et-al-subsequent-*`, collapsing, punctuation-in-quote, display. citeproc-js extras not supported: raw dates, static-ordering, literal names. Major version still 0. — [GitHub README](https://github.com/citeproc-py/citeproc-py); [PyPI](https://pypi.org/project/citeproc-py/)
- Recent downloads (PyPI): ~228k last month — used, but not by Zotero/Pandoc. — [PyPI](https://pypi.org/project/citeproc-py/)

#### citeproc-java
- Repo: https://github.com/michel-kraemer/citeproc-java — Apache-2.0. Documented Maven/Gradle version **3.5.3**. Release **3.5.2** dated 24 Aug (year not in snippet). Open issue #323 dated **2026-03-09**. — [GitHub](https://github.com/michel-kraemer/citeproc-java); [releases](https://github.com/michel-kraemer/citeproc-java/releases)
- **3.0.0 rewrite: pure Java, no longer embeds citeproc-js / a JS interpreter.** Author: “does not implement the full CSL specification yet”; **≥422** CSL test-suite tests passing at 3.0.0 announcement; “majority of the specification” implemented. Outputs: html, text, asciidoc, markdown, markdown-pure, fo. Importers: BibTeX, EndNote, RIS. CLI exists. — [michelkraemer.com 3.0.0](https://michelkraemer.com/generate-citations-and-bibliographies-faster-with-citeproc-java-3.0.0/)

#### citeproc-php
- Stewardship moved **2026-04-16** from Sebastian Böttger to **Public Knowledge Project** (OJS “How to Cite” plugin). Repo: https://github.com/pkp/citeproc-php (default branch `develop`). Packagist still `seboettg/citeproc-php`. License **MIT**. README still says **“full-featured CSL 1.0.1 processor”** and HTML output; “supports both bibliographies and citations (**except for Citation-specific Options**)”. v2.7.1 bugfix **2026-02-05**. — [PKP announcement](https://pkp.sfu.ca/2026/04/16/citeproc-php-is-now-managed-by-pkp/); [pkp/citeproc-php](https://github.com/pkp/citeproc-php); [v2.7.1](https://github.com/seboettg/citeproc-php/releases/tag/v2.7.1)
- Original Ron Jerome citeproc-php last updated 2013; abandoned. — [citationstyles.org/developers](https://citationstyles.org/developers/)

#### Hayagriva + citationberg (Rust; Typst)
- Hayagriva repo: https://github.com/typst/hayagriva — crates.io **0.10.1** published **2026-06-14**. License **MIT OR Apache-2.0**. Depends on **citationberg ^0.7.0**. Features: YAML native bib, BibTeX/BibLaTeX (`biblatex` crate), CSL formatting via `BibliographyDriver`. Claims support for **all official CSL styles (2,600+)**. Bundles ~100 styles via `archive` feature (CC-BY-SA 3.0 for bundled styles). CLI: `cargo install hayagriva --features cli`. Planned (not done): CSL-M. — [crates.io hayagriva](https://crates.io/crates/hayagriva); [GitHub README](https://github.com/typst/hayagriva/)
- citationberg: https://github.com/typst/citationberg — crates.io **0.7.0** **2026-06-05**. “A parser for CSL files”, **CSL 1.0.2**, **not a processor**. `Style::from_xml` / `Style::to_xml`. Public `macros: Vec<CslMacro>`, `locale: Vec<Locale>`. — [crates.io citationberg](https://crates.io/crates/citationberg); [docs.rs Style](https://docs.rs/citationberg/latest/citationberg/enum.Style.html)
- Typst uses Hayagriva; Quarto Typst output therefore uses Hayagriva unless `citeproc: true`. — [Quarto citations](https://quarto.org/docs/authoring/citations.html)

#### citeproc-rs (Rust; archived)
- Canonical repo now **https://github.com/zotero/citeproc-rs** (origin cormacrelf). **Status: ARCHIVED.** WIP CSL + CSL-M. Goals: WASM replacement for citeproc-js in Zotero; Pandoc filter; FFI. **Never published the `citeproc` crate to crates.io** (README: “at some point”). WASM npm `@citeproc-rs/wasm` **0.2.0**, MPL-2.0, last npm update **2022-04-04**; GitHub wasm release **2021-12-14**. README: **“currently no way to use citeproc-rs via C FFI”** at that writing; Swift bindings exist at cormacrelf/CiteprocRsKit. — [zotero/citeproc-rs](https://github.com/zotero/citeproc-rs/); [npm wasm](https://www.npmjs.com/package/@citeproc-rs/wasm); [CiteprocRsKit](https://github.com/cormacrelf/CiteprocRsKit)
- Zotero beta (2021-12-25) exposed `extensions.zotero.cite.useCiteprocRs`. Dan Stillman (2023-03-25): Zotero’s bundled build **threw errors on 1.0.2 styles**. Zotero Forums (2025-05): enabling the pref produced **blank item/bibliography panes**; adamsmith: “haven’t seen any work on it, so may have stopped working.” — [CSL discourse beta](https://discourse.citationstyles.org/t/available-for-beta-testing-citeproc-rs-in-zotero/1745); [citeproc-rs#143](https://github.com/zotero/citeproc-rs/issues/143); [Zotero Forums 124469](https://forums.zotero.org/discussion/124469/differences-between-zotero-citation-processor-and-pandoc-citeproc)

#### citation-js (Node wrapper, not a new algorithm)
- `@citation-js/plugin-csl` **0.9.0**, MIT, updated **2026-09-18**. Depends on npm `citeproc` ^2.4.6. “Output generation is done with citeproc-js.” Formats: text, html, rtf, asciidoc, fo, latex. Built-in styles: apa, vancouver, harvard1. Parses BibTeX/RIS/DOI/Wikidata **to CSL-JSON**, then citeproc-js. — [npm plugin-csl](https://www.npmjs.com/package/@citation-js/plugin-csl); [citation.js.org](https://citation.js.org/)
- Wrapper package `citation-js` 0.7.22 published 2025-12-31; maintainers ask to use citation-js/citation-js monorepo. — [npm citation-js](https://registry.npmjs.org/citation-js)

#### Other processors (not Python-relevant, maintenance snapshot)
- **citeproc-ruby** 2.3.0 on RubyGems **2026-10-08**, “CSL 1.0.2 compatible”, Ruby ≥3.1, Sylvester Keil. Maintained. — [RubyGems](https://rubygems.org/gems/citeproc-ruby/versions/2.3.0)
- **citeproc-el** (Emacs, Org-cite): releases through 0.9.5; master updated **2026-01-13**. Adds some **CSL-M** locator-date / locator-extra. — [citeproc-el releases](https://github.com/andras-simonyi/citeproc-el/releases)
- **citeproc-dotnet**: last push **2020-09-07**, CSL **1.0.1**, Unlicense. Explicitly missing disambiguation, cite grouping, citation-specific options, position conditions (as of 2016 notes still on README). **Abandoned.** — [fouke-boss/citeproc-dotnet](https://github.com/fouke-boss/citeproc-dotnet)
- **citeproc-hs** / **pandoc-citeproc**: superseded; do not reuse. — [jgm/pandoc-citeproc](https://github.com/jgm/pandoc-citeproc/)

#### Papers
- Wikipedia (not primary): Papers gained CSL ~2011; historically listed with Zotero/Mendeley as a CSL app. **No 2025–2026 primary source found stating which processor ReadCube Papers uses.** Papers 5.3.1 (2025-07-09) release notes mention Mendeley import only. — [Wikipedia CSL](https://en.wikipedia.org/wiki/Citation_Style_Language); [Papers notes](http://www.samsonpaper.com/index-21.html) (third-party mirror; not the vendor)

### Inferences
- For Paperful (local Zotero library, Python desktop/CLI), **matching Zotero output** means matching **citeproc-js + CSL-JSON**, not Pandoc/Hayagriva. Legal/bilingual styles need **CSL-M**, which is citeproc-js-only in production.
- **Hayagriva is the maintained Rust citeproc**, not citeproc-rs. citeproc-rs should be treated as abandoned for new work.
- citationstyles.org’s processor table is **stale** on citeproc-rs and on citeproc-php authorship/version (still 1.0.1 in the PHP README).

### Gaps
- Exact citeproc-js **version string inside current Zotero 7** as of Nov 2026 (last documented vendor bump is 1.4.63 in 2023; 2026 Zotero-authored PRs exist but merge/vendor status was not fetched from zotero/zotero tree).
- Whether Mendeley Reference Manager (cloud) still ships the same citeproc-js as Desktop 1.19.8; the 2025 support article only says “powered by citeproc-js.”
- Papers / ReadCube processor: no reliable primary source in 2025–2026.
- Full citeproc-java 3.5.x test-suite pass rate after 3.0.0’s “422 tests.”
- Whether `citeproc` Haskell binary is shipped inside stock pandoc installers (library is; standalone `citeproc` executable is a **cabal flag**, not confirmed as a pandoc extra binary).

## What is the canonical citeproc algorithm vs a full CSL parser?

### Takeaway
A **CSL parser** turns `.csl` / locale XML into a tree (elements, macros, options). A **citeproc** *executes* the CSL 1.0.2 rendering algorithm on bibliographic items: variable substitution, names, dates, conditionals, grouping, sorting, **disambiguation**, **collapsing**, subsequent-author/ibid **position**, locators, and bibliography layout. Parsing is necessary but far from sufficient.

### Cited Findings
- CSL is “an XML grammar for expressing the detailed requirements of a citation style. A CSL processor is a tool that generates citations and bibliographies by applying CSL style rules to bibliographic data.” — [citeproc-js README](https://www.npmjs.com/package/citeproc)
- Spec defines `cs:citation` vs `cs:bibliography`, in-text vs note `class`, locales, names, dates, `cs:choose`, macros, and global/inheritable options. Style `version` attribute stays `"1.0"`. — [CSL 1.0.2 spec](https://docs.citationstyles.org/en/master/specification.html)
- citationberg: “deserializes CSL styles from XML into Rust structs… **This crate is not a CSL processor**.” Hayagriva “uses this crate under the hood” to *render*. — [citationberg README](https://github.com/typst/citationberg); [crates.io citationberg](https://crates.io/crates/citationberg)
- citeproc-js cluster API exists because interactive editors need **incremental** re-render: inserting one cite can change earlier cites (disambiguation). `makeCitationCluster` is documented as **insufficient for production** because it lacks position evaluation. — [Running the Processor](https://citeproc-js.readthedocs.io/en/latest/running.html); [attic citeproc-doc](https://github.com/Juris-M/citeproc-js/blob/master/attic/citeproc-doc.rst)
- Official test fixtures drive **citation** vs **bibliography** modes via `makeCitationCluster` / `processCitationCluster` / bibliography generation — i.e. they test the **algorithm**, not XML round-trip. — [citation-style-language/test-suite](https://github.com/citation-style-language/test-suite)
- jgm `citeproc` pipeline: `parseStyle` then `citeproc` options + style + lang + references + citations → `Result` (formatted citations + bibliography + warnings). Pandoc wraps this with locator parsing and note-style punctuation. — [Hackage README](https://hackage.haskell.org/package/citeproc); [DeepWiki pandoc citeproc](https://deepwiki.com/jgm/pandoc/7.1-citeproc-integration-architecture)
- CSL-M (citeproc-js / Juris-M) adds private extensions: multilingual, legal (institutions, parallel cites, `cite-form`, `is-multiple`, etc.). Not part of released CSL 1.0.2. — [CSL-M docs](https://citeproc-js.readthedocs.io/en/latest/csl-m/index.html); [CHANGES.txt](https://github.com/Juris-M/citeproc-js/blob/master/CHANGES.txt)
- Zotero vs Pandoc: “pandoc should be virtually identical on **valid CSL styles**, but when you use unofficial features (such as multilingual formatting in a single style) all bets are off.” — [Zotero Forums, adamsmith 2025-05](https://forums.zotero.org/discussion/124469/differences-between-zotero-citation-processor-and-pandoc-citeproc)
- Input data model for processors is **CSL-JSON** (plus engine-specific BibTeX importers). Zotero field mapping: http://aurimasv.github.io/z2csl/typeMap.xml — [citationstyles.org/developers](https://citationstyles.org/developers/)

### Inferences
- Reusing “a CSL library” for Paperful requires deciding **parse-only** (style editor / locale tweak) vs **execute** (preview citations). Those are different crates/packages.
- There is **no single canonical code** of the algorithm. The spec is the contract; **citeproc-js + the test-suite** are the de facto oracle. Independent reimplementations (Haskell, Java 3.x, Python, Hayagriva) diverge on disambiguation, legal, and bilingual.

### Gaps
- No public, language-neutral “reference algorithm” document besides the human spec and the test fixtures. citeproc-js source is the closest executable spec but is explicitly described by its author as technical-debt-heavy.
- Hayagriva’s exact citeproc-test pass rate was not published on the README/crates page fetched.

## Python options: citeproc-py vs pandoc vs wasm/js vs citeproc-rs FFI vs citation-js via Node

### Takeaway
There is **no high-fidelity native Python citeproc**. citeproc-py is the only in-process Python engine and is maintained (0.12.3, 2026-11) but fails ~40% of tests including disambiguation. For Zotero-like output, call **citeproc-js** (via Node/`citation-js`) or accept **pandoc/jgm-citeproc** JSON CLI differences. **citeproc-rs FFI is not a viable 2026 option.** Hayagriva is CLI/Rust, not a Python binding.

### Cited Findings
- **citeproc-py**: pip-installable, BibTeX + CSL-JSON, HTML/plain/RST, lxml, ~60% tests, missing disambiguation/collapsing. Actively released in 2026. No RTF formatter listed. — [PyPI](https://pypi.org/project/citeproc-py/)
- **Pandoc CLI**: `pandoc -t html --citeproc --bibliography refs.bib --csl style.csl`. Also `pandoc -f bibtex -t csljson` / `-f csljson`. RIS not a first-class pandoc bib format since 2.11. Quarto is the same engine. — [pandoc 2.11](https://github.com/jgm/pandoc/releases/tag/2.11); [Quarto](https://quarto.org/docs/authoring/citations.html)
- **jgm `citeproc` executable**: JSON in / JSON out, explicitly “used to add citation processing to non-Haskell projects.” Must be built with `-fexecutable`; not the same binary as `pandoc`. HTML or structured JSON output. CSL-JSON references only (no BibTeX in this binary; convert first). — [man page](https://github.com/jgm/citeproc/blob/master/man/citeproc.1.md)
- **citation-js / Node**: `plugins.engine(data, style, locale, format)` returns a citeproc-js engine; `updateItems` / `makeBibliography`. Input conversion from BibTeX/RIS is the wrapper’s value. License MIT *plus* the citeproc-js CPAL/AGPL for the processor. npm `citeproc` last published 2023; plugin-csl still depends on it and was updated 2026-09. — [plugin-csl](https://www.npmjs.com/package/@citation-js/plugin-csl)
- **citeproc-js in-process from Python**: no official binding. Would require embedding a JS runtime (not documented by citeproc-js). License CPAL/AGPL applies to the processor code. — [LICENSE](https://github.com/Juris-M/citeproc-js/blob/master/LICENSE)
- **citeproc-rs**: archived; no crates.io `citeproc`; README said no C FFI; WASM package stale (2022). Zotero optional path appears broken in 2025 reports. — [zotero/citeproc-rs](https://github.com/zotero/citeproc-rs/); [Forums](https://forums.zotero.org/discussion/124469/differences-between-zotero-citation-processor-and-pandoc-citeproc)
- **Hayagriva CLI**: `hayagriva file.yaml cite --key X --style apa` / `reference`. Accepts `.bib`. Not a documented Python module. FFI would be custom. — [crates.io hayagriva](https://crates.io/crates/hayagriva)
- **citeproc-java**: JVM; Python would need JPype/subprocess. Post-3.0 is a real processor, not a JS wrapper. Incomplete spec. — [citeproc-java README](https://github.com/michel-kraemer/citeproc-java)
- Zotero items → CSL: mapping at z2csl; Paperful already has a Zotero library, so **CSL-JSON export from Zotero data** is the natural processor input, not RIS/BibTeX (those are lossy for CSL). — [z2csl](http://aurimasv.github.io/z2csl/typeMap.xml)

### Inferences
- Practical Paperful stacks, ranked by fidelity-to-Zotero vs integration cost:
  1. **Node + citation-js or raw citeproc-js** (best match, CPAL/AGPL, extra runtime).
  2. **pandoc --citeproc or jgm citeproc JSON pipe** (BSD, excellent 1.0.2, weak CSL-M/legal/bilingual).
  3. **Hayagriva CLI** (Apache/MIT, Typst-grade, YAML/BibTeX native, not Zotero-identical).
  4. **citeproc-py** (only pure-Python; do not use if author-date disambiguation matters).
- Shipping pandoc as a helper is aligned with how Quarto already works; it does **not** reproduce Zotero Word plugin clusters.

### Gaps
- No documented, maintained **PyO3/cffi bindings** for Hayagriva or citationberg were found.
- No documented **Python WASM** host running `@citeproc-rs/wasm` or citeproc-js; existence of third-party experiments was not searched exhaustively.
- citeproc-py `citeproc-py-styles` extra exists on PyPI; contents/update cadence not fetched.

## Can any library parse and manipulate `.csl` (edit locale, rename macros) vs only execute styles?

### Takeaway
**citationberg is the only maintained library found that parses CSL XML into a typed AST and can write it back (`from_xml` / `to_xml`), including `macros` and style-level `locale` overrides.** Processors (citeproc-js, jgm/citeproc, citeproc-py, Hayagriva driver) consume XML to render; they are not style editors. Generic XML (lxml in citeproc-py) can mutate files but without a CSL schema model.

### Cited Findings
- citationberg `Style::from_xml` / `Style::to_xml`; `IndependentStyle` holds `macros: Vec<CslMacro>` and `locale: Vec<Locale>`; `purge()` strips non-formatting metadata. CSL 1.0.2 only. Dual MIT/Apache. — [docs.rs Style](https://docs.rs/citationberg/latest/citationberg/enum.Style.html); [lib.rs](https://docs.rs/citationberg/latest/src/citationberg/lib.rs.html)
- Hayagriva re-exports citationberg (`hayagriva::citationberg::{LocaleFile, IndependentStyle}`) for load-and-run, not as an editor API. — [hayagriva README](https://github.com/typst/hayagriva/)
- citeproc-rs README: the **`csl` crate** “is already available, if all you wanted to do was parse/validate styles and locales (`Style::from_str(xml)`).” That was the parse-only split of the archived project; current crates.io availability of that `csl` crate was **not re-verified** after archival. — [zotero/citeproc-rs README](https://github.com/zotero/citeproc-rs/)
- citeproc-py uses **lxml** “for parsing and navigating the CSL style and locale files” and converts RelaxNG compact schema (`csl.rnc`) at build time — validation, not a public mutate/rename-macro API. — [citeproc-py README](https://github.com/citeproc-py/citeproc-py); [setup.py](https://github.com/citeproc-py/citeproc-py/blob/master/setup.py)
- Official schema for validation: RELAX NG compact in https://github.com/citation-style-language/schema (authors agreed to MIT relicense; historical files may still show older license text). — [citationstyles.org/developers](https://citationstyles.org/developers/)
- Zotero has `chrome/content/zotero/updateCSL.xsl` (style upgrade XSLT) and `style.js` manager — application-specific, not a reusable CSL AST library. — [DeepWiki](https://deepwiki.com/zotero/zotero/5.2-citation-processing-and-styles)
- Wikipedia notes Zotero/Mendeley/Qiqqa “built-in CSL editor”; that is a UI over XML, not a library Paperful can import. — [Wikipedia CSL](https://en.wikipedia.org/wiki/Citation_Style_Language)
- jgm `parseStyle` returns a Haskell `Style` used for evaluation; no documented pretty-print back to `.csl`. — [Hackage](https://hackage.haskell.org/package/citeproc)

### Inferences
- To **edit** locales/macros in Python: either (a) lxml/ElementTree against the official schema, or (b) wrap citationberg via a small Rust extension. Do not expect citeproc-py or pandoc to round-trip styles.
- Dependent styles (pointer to a parent) require fetching the parent; pandoc does local-then-HTTP; jgm `parseStyle` takes a URL-fetch callback. Editors must handle that split.

### Gaps
- citationberg `to_xml` pretty-printing / comment preservation was not documented on the pages fetched (serde/quick-xml round-trips often drop comments and original attribute order).
- No Python package wrapping citationberg was found.
- citeproc-js XmlJSON optimization PRs imply an internal JSON DOM for styles; no public “rename macro and serialize” API is documented in the running-processor manual.

## Test suites: citeproc-test and official CSL fixtures

### Takeaway
The shared oracle is **citation-style-language/test-suite** (Frank Bennett; originally citeproc-js / “citeproc-test”). Other engines consume it with their own runners. It includes tests **beyond the CSL spec**. Pass rates are the right way to compare engines; they are not all published on the same snapshot.

### Cited Findings
- Official repo: https://github.com/citation-style-language/test-suite — “test suite maintained by Frank Bennett for testing of citeproc-js. … can be used by authors of other CSL processors, but **contains tests that go beyond the scope of the CSL specification**.” — [citationstyles.org/developers](https://citationstyles.org/developers/); [test-suite](https://github.com/citation-style-language/test-suite)
- Fixture format: human-readable sections `MODE`, `CSL`, `INPUT`, `RESULT` (required); optional `CITATION-ITEMS`, `CITATIONS` (selects `makeCitationCluster` vs `processCitationCluster`), `BIBSECTION`, `BIBENTRIES`. Compiled to JSON via `./processor.py`. — [test-suite README](https://github.com/citation-style-language/test-suite)
- citeproc-js: “a little over **1,300** test fixtures”; runner npm **`citeproc-test-runner`** (`cslrun -a`); recursive clone. — [npm citeproc README](https://www.npmjs.com/package/citeproc)
- citeproc-py: submodule + `python tests/citeproc-test.py` / `tox`; **~60%** pass. — [citeproc-py README](https://github.com/citeproc-py/citeproc-py)
- jgm/citeproc: running the suite “less than 4 seconds”; **62/818** failures claimed on Hackage README (different fixture count than citeproc-js’s 1,300 — likely a filtered/standard subset). — [Hackage citeproc](https://hackage.haskell.org/package/citeproc)
- citeproc-java 3.0.0: ≥422 CSL suite tests + additional unit tests (>740 total). — [3.0.0 post](https://michelkraemer.com/generate-citations-and-bibliographies-faster-with-citeproc-java-3.0.0/)
- citeproc-rs had a public test viewer: https://cormacrelf.github.io/citeproc-rs-test-viewer/ (historical; repo archived). — [citeproc-rs README](https://github.com/zotero/citeproc-rs/)
- Schema validation of styles in tests: jing + RelaxNG (`--cranky` in processor.py). citeproc-py converts `csl.rnc` → rng at build. — [test-suite](https://github.com/citation-style-language/test-suite); [citeproc-py setup.py](https://github.com/citeproc-py/citeproc-py/blob/master/setup.py)

### Inferences
- Cite “818” vs “1300” as **different slices**, not a contradiction of quality without checking which fixtures each runner includes (CSL-M extras inflate citeproc-js counts).
- Paperful should treat **citeproc-test fixtures + a golden Zotero HTML dump** as acceptance tests if it implements or wraps a processor.

### Gaps
- test-suite GitHub fetch did not return stars/last-commit metadata (page shell only). Last fixture update date not recorded.
- Hayagriva, citeproc-php, citeproc-ruby, citeproc-el current pass rates vs the same suite were not found on the pages fetched.
- Whether CSL 1.0.2-only fixtures are tagged separately from CSL-M fixtures in test-suite was not confirmed from the README excerpt.

## Engine cheat-sheet (dense, sourced above)

| Engine | Repo | License | Lang | Maintained 2025–26 | CSL target | Input | Output | Python reuse | Production |
|---|---|---|---|---|---|---|---|---|---|
| citeproc-js | Juris-M/citeproc-js | CPAL-1.0 OR AGPL-3+ | JS | Yes (PRs 2026; npm 2023) | 1.0.2 + CSL-M | CSL-JSON | HTML, text, RTF, clusters | via Node / JS runtime | Zotero, Mendeley, citation-js |
| jgm/citeproc | jgm/citeproc | BSD-2-Clause | Haskell | Yes (0.14.2, 2026-11-10) | 1.0.2 | CSL-JSON | HTML/JSON; pandoc AST | pandoc CLI or citeproc JSON pipe | Pandoc, Quarto |
| pandoc-citeproc | jgm/pandoc-citeproc | (legacy) | Haskell | **No** (replaced 2020) | — | — | — | do not use | none |
| citeproc-py | citeproc-py/citeproc-py | BSD-2-Clause-Views | Python | Yes (0.12.3, 2026-11-12) | 1.0.2 (~60% tests) | CSL-JSON, BibTeX | plain, HTML, RST | native | none major |
| citeproc-java | michel-kraemer/citeproc-java | Apache-2.0 | Java | Yes (3.5.x, issues 2026) | 1.0.x incomplete | builders, BibTeX, RIS, EndNote | html, text, asciidoc, md, fo | JVM bridge | unknown |
| citeproc-php | pkp/citeproc-php | MIT | PHP | Yes (PKP 2026) | **1.0.1** (README) | CSL-JSON | HTML | no | OJS |
| citeproc-rs | zotero/citeproc-rs | MPL-2.0 (wasm) | Rust | **Archived** | CSL + CSL-M WIP | CSL-JSON | WASM/JS API | **no viable FFI** | Zotero pref broken |
| Hayagriva | typst/hayagriva | MIT OR Apache-2.0 | Rust | Yes (0.10.1, 2026-06) | 1.0.2 | YAML, BibTeX; CSL XML via citationberg | citations + reference lists | CLI subprocess | Typst, Quarto typst |
| citationberg | typst/citationberg | MIT OR Apache-2.0 | Rust | Yes (0.7.0, 2026-06) | 1.0.2 **parse only** | .csl XML | structs + `to_xml` | none official | Hayagriva/Typst |
| citation-js | citation-js/citation-js | MIT (+ citeproc license) | JS | Yes (plugin-csl 0.9.0, 2026-09) | via citeproc-js | BibTeX, RIS, DOI, Wikidata → CSL-JSON | text, html, rtf, … | Node | various JS apps |
| citeproc-ruby | inukshuk/citeproc-ruby | (see gem) | Ruby | Yes (2.3.0, 2026-10) | 1.0.2 | — | — | no | — |
| citeproc-el | andras-simonyi/citeproc-el | — | Elisp | Yes (2026-01) | 1.0.x + some CSL-M | — | Org/LaTeX | no | Emacs Org-cite |
| citeproc-dotnet | fouke-boss/citeproc-dotnet | Unlicense | C# | **Abandoned** (2020) | 1.0.1 incomplete | — | — | no | — |

Known gap themes (legal, locators, disambiguation, bilingual): **only citeproc-js CSL-M** is documented as covering legal + bilingual well; citeproc-py documents missing disambiguation; citeproc-dotnet documents missing disambiguation; pandoc/jgm skip unofficial multilingual layout; Hayagriva lists CSL-M as a future contribution item.
