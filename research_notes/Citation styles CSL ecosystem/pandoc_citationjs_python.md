# Pandoc citeproc, citation-js, and Python citation libraries (as of 2026)

Research date: 2026-11-28. Goal: practical integration recipes Paperful (Python CLI) could adopt without vendoring Zotero UI: subprocess `pandoc --citeproc`, embed a citeproc, convert Zotero items to CSL-JSON, and round-trip Markdown `[@key]`.

## Exact pandoc `--citeproc` CLI: bibliography formats, `--csl`, `link-citations`, citeproc vs natbib vs biblatex

### Takeaway
Pandoc’s built-in Haskell citeproc is the most practical “do not reinvent CSL” path for a Python CLI: pass `-C/--citeproc`, `--bibliography`, `--csl`, and metadata such as `link-citations`. `--natbib`/`--biblatex` are LaTeX-export hand-offs, not processors, and must not be combined with `--citeproc` or used for Pandoc PDF output.

### Cited Findings
- `-C`, `--citeproc` processes citations, replacing them with rendered citations and adding a bibliography. Processing does not run unless bibliographic data is supplied via `--bibliography`, the `bibliography` metadata field, or a YAML `references` list in CSL YAML. Style is `--csl` or metadata `csl`; if unspecified, Chicago author-date is used. Filters and citeproc run in command-line order. Specifying `--citeproc` disables the writer `citations` extension so citeproc output is used instead of the format’s native citation syntax. — [Pandoc User’s Guide, Citation rendering](https://pandoc.org/MANUAL.html)
- `--bibliography=FILE` may be repeated; URLs are fetched over HTTP; missing files are sought on `--resource-path`. `--csl=FILE` is equivalent to `--metadata csl=FILE`; if not found locally it is sought on the resource path and finally in the `csl` subdirectory of the pandoc user data directory. `--citation-abbreviations=FILE` works the same way. — [Pandoc User’s Guide, Citation rendering](https://pandoc.org/MANUAL.html)
- `--natbib` uses natbib for citations in LaTeX output. It is not for use with `--citeproc` or with PDF output; it produces a `.tex` file meant to be processed with bibtex. `--biblatex` is the same pattern for bibtex or biber. Defaults-file mapping: `--citeproc` → `citeproc: true`; `--natbib` → `cite-method: natbib`; `--biblatex` → `cite-method: biblatex`. `cite-method` only affects LaTeX; to format with citeproc also set `citeproc: true`. — [Pandoc User’s Guide, Citation rendering](https://pandoc.org/MANUAL.html); [Pandoc defaults](https://pandoc.org/MANUAL.html)
- Bibliography file extensions: `.bib` (BibLaTeX, also accepts BibTeX), `.bibtex` (force BibTeX), `.json` (CSL JSON), `.yaml` (CSL YAML), `.ris` (RIS). Use `.bibtex` to force BibTeX interpretation of a `.bib`-like file. — [Pandoc User’s Guide, Specifying bibliographic data](https://pandoc.org/MANUAL.html#citations); [demo 9.1](https://www.pandoc.org/demo/example33/9.1-specifying-bibliographic-data.html)
- Markup inside fields: BibTeX/BibLaTeX → LaTeX; CSL YAML → Pandoc Markdown; CSL JSON → HTML-like (`<i>`, `<b>`, `<sc>`/`small-caps` span, `<sub>`, `<sup>`, `<span class="nocase">`). — [Pandoc User’s Guide](https://pandoc.org/MANUAL.html)
- Conversion (working commands from the manual):
  - `pandoc chem.bib -s -f biblatex -t markdown`
  - `pandoc chem.json -s -f csljson -t markdown`
  - `pandoc chem.bib -s -f biblatex -t csljson`
  - `pandoc chem.yaml -s -f markdown -t biblatex`
  - Format-only bibliography: `pandoc chem.bib -s --citeproc -o chem.html` — [Pandoc User’s Guide](https://pandoc.org/MANUAL.html)
- Title-case failure mode: citeproc stores titles internally in sentence case. For bibtex/biblatex, English titles should be title case; non-English sentence case plus `langid`; protect names and camelCase with braces. For CSL JSON/YAML, titles should already be sentence case; set `language` (conversion to title case happens only if `language` begins with `en` or is empty). — [Pandoc User’s Guide, Capitalization in titles](https://pandoc.org/MANUAL.html)
- Citation syntax (Markdown round-trip source, not formatted output): `[@doe99; @smith2000]`; prefixes/locators/suffixes `[see @doe99, pp. 33-35 and *passim*]`; suppress-author `[-@smith04]`; narrative `@smith04 says blah.` / `@smith04 [p. 33]`. Keys start with letter, digit, or `_`; optional `{braces}` for URL-like keys. Locator terms come from CSL locales (`p.`/`pp.`, `chap.`, etc.; default locator is page). — [Pandoc User’s Guide, Citation syntax](https://pandoc.org/MANUAL.html)
- `link-citations`: if true, citations hyperlink to bibliography entries (author-date and numerical styles only); **defaults to false**. Set as YAML metadata or `--metadata link-citations=true` (there is no dedicated `--link-citations` flag on pandoc itself). `link-bibliography` defaults to **true** (DOI/PMCID/PMID/URL hyperlinks). `lang` is a BCP 47 tag (deprecated alias `locale`). `notes-after-punctuation` defaults true for note styles. `suppress-bibliography: true` skips the works-cited list. `nocite: |` with `@key` or `@*` includes uncited items. Bibliography lands in `::: {#refs} :::` if present, else end of document. Chapter-level ibids: class `reset-citation-positions` on top-level headings. — [Pandoc User’s Guide, Other relevant metadata fields](https://pandoc.org/MANUAL.html)
- CSL files: `--csl` or metadata `csl` / `citation-style`. Override the Chicago default by placing `default.csl` in the pandoc user data directory. — [Pandoc User’s Guide, Specifying a citation style](https://pandoc.org/MANUAL.html)
- Pandoc 3+ embeds [jgm/citeproc](https://github.com/jgm/citeproc/) (Haskell, CSL 1.0.2), successor to `pandoc-citeproc`. Standalone `citeproc` CLI reads JSON `{citations, references, style, abbreviations, lang}` and writes `{citations, bibliography, warnings}`; flags include `--style`, `--references`, `--link-citations`, `--link-bibliography`, `--format=html|json`. Intended “to add citation processing to non-Haskell projects.” License on Hackage/GitHub is BSD-3-Clause for the library (confirm in the repo LICENSE before shipping). — [jgm/citeproc](https://github.com/jgm/citeproc/); [citeproc man page](https://github.com/jgm/citeproc/blob/master/man/citeproc.1.md); [Hackage citeproc](https://hackage.haskell.org/package/citeproc)
- Dependent styles: `parseStyle getIndependentParent styleXml` fetches the `independent-parent` `href`. If you do not resolve parents, dependent journal styles fail. Locale fallback is implemented in `Citeproc.Locale` (primary dialect map, then language, then en-US). — [Citeproc.Style](https://hackage.haskell.org/package/citeproc-0.3.0.8/docs/Citeproc-Style.html); [Locale.hs](https://github.com/jgm/citeproc/blob/c345fafc/src/Citeproc/Locale.hs)

### Inferences
- Paperful recipe A (lowest risk): require a system or bundled `pandoc`, write CSL-JSON (or `.bib`) plus Markdown with `[@key]`, invoke:
  ```
  pandoc input.md -t markdown -s -C --bibliography=refs.json --csl=apa.csl --metadata link-citations=true
  ```
  or HTML/PDF analog. For conversion only, skip `-C`:
  ```
  pandoc refs.bib -s -f biblatex -t csljson -o refs.json
  ```
- Recipe B (embed without Node): ship/call the `citeproc` executable from jgm/citeproc with JSON stdin if you already have citations parsed into clusters; still need a separate Markdown `[@key]` parser.
- `--natbib`/`--biblatex` are the wrong integration for a Python app that wants formatted HTML/Markdown itself; they only emit LaTeX `\cite` for an external TeX toolchain.
- Formatted output is not a round-trip: `--citeproc` disables writing pandoc citation syntax. Keep the Markdown source as the canonical `[@key]` store; treat citeproc output as a preview/export.

### Gaps
- Exact current Pandoc version on a typical user machine was not surveyed; flags above are from the live 2026 User’s Guide, not a pinned `pandoc --version`.
- jgm/citeproc LICENSE text was not re-fetched in this pass; Hackage describes BSD-style terms but Paperful should read the file before bundling.
- Whether newer Pandoc auto-enables citeproc when `bibliography` is present (claimed by a 2026 secondary blog) is not stated as automatic in the official manual; the manual still documents an explicit `--citeproc`. Treat auto-enable as unverified.

## How Quarto wraps CSL (default styles, journal formats)

### Takeaway
Quarto is a thin YAML wrapper around Pandoc citeproc (Chicago author-date default; `csl:` for a file). Journal templates often switch to natbib/biblatex `.bst` styles for PDF; Typst defaults to Typst/hayagriva, not Pandoc, unless `citeproc: true`.

### Cited Findings
- Quarto needs citation Markdown, a bibliography (e.g. `.bib` / `.bibtex`), and optionally a CSL file when not using natbib/biblatex. Default cite method is Pandoc citeproc. Default style is Chicago Manual of Style author-date. `csl: nature.csl` in YAML. CSL styling is only available when `cite-method` is `citeproc`. More than 8,500 CC CSL files via the CSL/Zotero style repositories. Multiple bibliography files via a YAML array. — [Quarto Citations](https://quarto.org/docs/authoring/citations.html)
- PDF: `format: pdf: cite-method: biblatex` (or `natbib`). Extra keys: `biblatexoptions`, `natbiboptions`, `biblio-title`, `biblio-style`. — [Quarto Citations](https://quarto.org/docs/authoring/citations.html); [Quarto PDF options](https://quarto.org/docs/reference/formats/pdf.html)
- Typst: citation processing is Typst’s, not Pandoc, by default. `csl:` may be a path **or** a Typst built-in name such as `apa`. `bibliographystyle` is an alias. To force Pandoc citeproc: `citeproc: true` (then `csl` can even be a URL such as `https://www.zotero.org/styles/apa-with-abstract`). — [Quarto Citations](https://quarto.org/docs/authoring/citations.html)
- Journal article formats (quarto-journals) treat CSL as the HTML/single-source path and often use publisher LaTeX/natbib for PDF. Elsevier template: natbib; `cite-style: number` → `elsarticle-num.bst`; `numbername` → `elsarticle-num-names.bst`; `authoryear` → `elsarticle-harv.bst`. If `cite-method` is `citeproc`, the `csl` option is used instead. — [Journal Articles](https://quarto.org/docs/journals/); [elsevier template.qmd](https://github.com/quarto-journals/elsevier/blob/main/template.qmd)
- Same Markdown `[@key]` / `@key` / `[-@key]` as Pandoc; `#refs` div; `nocite`; `suppress-bibliography`. — [Quarto Citations](https://quarto.org/docs/authoring/citations.html)

### Inferences
- Copy Quarto’s metadata surface (`bibliography`, `csl`, `nocite`, `cite-method`) rather than its renderer. For HTML/Markdown preview, stay on citeproc; do not assume journal CSL files work on LaTeX PDF without `cite-method: citeproc`.
- Typst output is a second engine (hayagriva). Dual-engine documents can diverge (locator handling, incomplete CSL tests).

### Gaps
- Per-journal default `.csl` filenames for ACM/PLOS/ASA/ACS/JSS were not opened individually; only Elsevier’s natbib/`.bst` split is sourced.
- Quarto’s exact bundled default CSL path (whether it ships `chicago-author-date.csl` or relies on Pandoc’s built-in) is not stated beyond “Pandoc will use Chicago author-date.”

## citation-js / citeproc-js on npm / `@citation-js/plugin-csl`

### Takeaway
citation-js is the strongest Node/browser converter (RIS/BibTeX/DOI/Wikidata → CSL-JSON → HTML/text), MIT-licensed, with a documented CLI. Formatting is citeproc-js (`citeproc` npm), which **does** in-text citations **and** bibliographies, but the `citeproc` package is **CPAL-1.0 OR AGPL-1.0**, which is a shipping hazard for a Python CLI if you shell out to Node.

### Cited Findings
- Homepage: converts BibTeX, BibJSON, DOI, Wikidata to CSL-JSON, then to APA/Vancouver/etc. and back to BibTeX and RIS. Modular plugins; Node and browser; CLI; **MIT**. Install example: `npm install @citation-js/core @citation-js/plugin-doi @citation-js/plugin-csl`. `Cite.async('10.7717/peerj-cs.214')` then `data.format('bibliography', { format: 'html', style: 'apa', lang: 'en-US' })`. Paper: Willighagen 2019, PeerJ CS, doi:10.7717/peerj-cs.214. — [citation.js.org](https://citation.js.org)
- Identifier plugins: DOI (Crossref/DataCite content negotiation), ISBN, PubMed/PMC, Wikidata QIDs, GitHub URLs, npm URLs. File formats (I/O): CSL-JSON; BibTeX/BibLaTeX/Bib.TXT; CFF; EndNote `.enw`; Hayagriva YAML; RIS v1 and v2; refer; RefWorks; YAML; Zenodo JSON. CSL formatted bibliographies and citations are **output-only** via `@citation-js/plugin-csl`. BibJSON is input-only. — [citation.js.org](https://citation.js.org)
- `@citation-js/core` npm: **0.9.0**, MIT, updated **2026-09-18**, ~124k weekly downloads. Depends on `@citation-js/date`, `@citation-js/name`, `sync-fetch-undici`. LICENSE copyright 2015–2026 Lars Willighagen, MIT. — [npm @citation-js/core](https://www.npmjs.com/package/@citation-js/core); [LICENSE.md](https://github.com/citation-js/citation-js/blob/main/LICENSE.md)
- `@citation-js/plugin-csl` **0.9.0**, MIT, depends on `citeproc ^2.4.6`. Built-in styles: `apa` (default), `vancouver`, `harvard1`. Locales: `en-US`, `es-ES`, `de-DE`, `fr-FR`, `nl-NL`. Output formats from citeproc-js: `text`, `html`, `rtf`, `asciidoc`, `fo`, `latex`. **Bibliography** format plus **citation** format (`cite.format('citation', { entry: 'a' })`). Extra bib options: `prepend`/`append`, `nosort`, `asEntryArray`. Cite-item fields include `locator`, `label`, `suppress-author`. — [npm @citation-js/plugin-csl](https://www.npmjs.com/package/@citation-js/plugin-csl)
- `citeproc` npm (citeproc-js CommonJS): **2.4.63**, license **CPAL-1.0 OR AGPL-1.0**, based on citeproc-js 1.4.63, updated **2023-04-17**, ~200k weekly downloads. Document-aware API: `processCitationCluster(citation, citationsPre, citationsPost)` plus `previewCitationCluster`; special forms author-only / suppress-author / composite. CSL-M `cs:intext` is outside the official CSL spec. — [npm citeproc](https://www.npmjs.com/package/citeproc); [Running the Processor](https://citeproc-js.readthedocs.io/en/latest/running.html)
- CLI (`npm install --global @citation-js/cli`): `-i/--input`, `-t/--text`, `-o/--output` (omit extension), `--pipe`, `-f/--output-type` `string|html|json` (default json), `-s/--output-style` `csl` (default) | `bibtex` | `citation-*`, `-l/--output-language` (default `en-US`). Preloaded plugins: bibjson, bibtex, csl, doi, ris, wikidata. Example formatted APA in French: `citation-js -t 10.5281/zenodo.1005176 -f string -s citation-apa -l fr-FR`. — [packages/cli](https://github.com/citation-js/citation-js/tree/main/packages/cli)
- Production users listed on the homepage include Forgejo/Gitea (CITATION.cff), NASA GCN (rehype-citation), OSF, PubPub, Scholia, Jupyter Book MyST, Galaxy. — [citation.js.org](https://citation.js.org)

### Inferences
- Paperful recipe C: `npx`/`citation-js` subprocess for **parse/convert** (RIS, DOI, Wikidata → CSL-JSON or BibTeX) without taking a Python CSL dependency. Keep formatting in Pandoc to avoid AGPL/CPAL on the hot path—or treat citation-js formatting as optional and document the `citeproc` license.
- `format('citation')` is **not** a full document cluster processor unless you feed citeproc-js `citationsPre`/`citationsPost`. Expect ibids, collapsing, and note numbering to be weaker than Pandoc/Zotero unless you use `processCitationCluster` directly.
- Only three CSL styles ship in the plugin; production APA/Nature/Chicago need loading extra `.csl` (documented as “add your own”).
- Browser vs Node: same core; DOI/Wikidata plugins need network (`Cite.async` recommended). A Python CLI should not assume offline DOI resolution.

### Gaps
- Exact API for registering a custom `.csl` file in `@citation-js/plugin-csl` was not fetched (tutorial URL 404’d: `https://citation.js.org/api/tutorial-output_plugins.html`).
- Whether CPAL vs AGPL is triggered by linking vs subprocess is a legal question, not answered here; flag it for counsel.
- citation-js markdown `[@key]` round-trip is not a first-class documented feature; it formats citations, it does not parse Pandoc Markdown.

## Python: citeproc-py, manubot, papis, bibtexparser, pybtex, refcliq, 2024–2026 libraries

### Takeaway
citeproc-py is **not** unmaintained as of November 2026 (v0.12.3, CSL 1.0.2 target) but still fails ~40% of the official test suite, including disambiguation—do not use it as a Zotero-class formatter. manubot is the best Python **identifier → CSL-JSON** CLI and then shells out to Pandoc to render. bibtexparser v2 is the parser to use; pybtex is a BibTeX-style engine, not CSL. papis shows a citeproc-py export pattern. refcliq is unrelated co-citation clustering.

### Cited Findings
- **citeproc-py** PyPI **0.12.3** uploaded **2026-11-12**, BSD-2-Clause-Views, Python `>=3.9` on PyPI classifiers vs README “Python 3.11 and up”, depends on `lxml`, extra `citeproc-py-styles`. Aims at **CSL 1.0.2**. Outputs plain text, reStructuredText, HTML. Major version 0 (API not stable). Volunteer-maintained; many 2026 releases (0.10.0–0.12.3). Examples: CSL-JSON (citeproc-js shape) and BibTeX → cite + bibliography. **Passes about 60% of citeproc-test.** Missing: disambiguation/year-suffix; `et-al-subsequent-min` / `et-al-subsequent-use-first`; collapsing; punctuation-in-quote; display. citeproc-js extras not supported: raw dates, static-ordering, literal names. Optional styles package. Last-month downloads ~228k. — [PyPI citeproc-py](https://pypi.org/project/citeproc-py/); [GitHub citeproc-py](https://github.com/citeproc-py/citeproc-py)
- **manubot** PyPI **0.6.1** uploaded **2024-07-20**, BSD 3-Clause, Python `>=3.8`. `manubot cite` emits CSL JSON by default; `--format` `{csljson,cslyaml,plain,markdown,docx,html,jats}`; non-CSL formats **render with Pandoc**. `--csl` is passed through as Pandoc `--csl` (default Manubot style). `--bibliography` matches Pandoc. Keys are `prefix:accession` (`doi:`, `pubmed:`, `pmc:`, `arxiv:`). DOI path: content negotiation `Accept: application/vnd.citationstyles.csl+json`, then URL scrape, then Zotero translation-server. Rendering requires a system Pandoc + compatible panflute. — [manubot GitHub](https://github.com/manubot/manubot); [PyPI manubot](https://pypi.org/project/manubot/); [cite command](https://manubot.github.io/manubot/reference/manubot/cite/cite_command/); [doi module](https://manubot.github.io/manubot/reference/manubot/cite/doi/)
- **bibtexparser** **v2.1.0**, MIT, Python `>=3.10`, recommended over v1 (`bibtexparser~=1.0` for legacy). Entrypoints: `parse_file` / `parse_string` / `write_string`. Middleware includes `SeparateCoAuthors`, `SplitNameParts`. Fault-tolerant splitter. Depends on `pylatexenc`. Does **not** format CSL citations. — [PyPI bibtexparser](https://pypi.org/project/bibtexparser/); [migrate docs](https://bibtexparser.readthedocs.io/en/main/migrate.html)
- **pybtex** **0.26.1**, MIT, Python `>=3.8`. BibTeX-compatible processor (`pybtex foo.aux`); styles are `.bst` or Python, **not CSL**. Inputs: BibTeX, BibTeXML, YAML. Outputs: LaTeX, HTML, markdown, plain (not for legacy bst). High download volume; not a CSL engine. — [PyPI pybtex](https://pypi.org/project/pybtex/)
- **papis** **0.16.1** (2026-09-13), GPL-3.0-or-later, Python `>=3.10`. Document/bibliography manager. v0.15.0 (2026-02-08) added CSL export via **required** citeproc-py: `csl-style = "harvard1"`, `csl-formatter = "plain"`, CLI `papis --set csl-style harvard1 export --format csl <QUERY>`. v0.16.1 adds bibtexparser 2.x (1.x still temporarily supported) and “Fix CSL export for some styles.” This is **library export**, not in-document `[@key]` processing. — [papis releases](https://github.com/papis/papis/releases); [PyPI papis](https://pypi.org/project/papis/)
- **refcliq** 0.1.12 (last PyPI release **2020-05-24**): Web of Science co-citation clustering, not a citation formatter. — [PyPI refcliq](https://pypi.org/project/refcliq/)
- No evidence in this pass of a new 2024–2026 Python CSL processor that replaces citeproc-py or Pandoc. Revival of citeproc-py itself (0.7.0 in 2025-02 after a long gap, then 0.8–0.12 through 2026) is the notable Python-native change.

### Inferences
- Paperful recipe D (Python-native data plane): bibtexparser v2 (or Pandoc) for `.bib` ↔ fields; keep **CSL-JSON as the interchange**; manubot (or raw content negotiation) for DOI/PMID → CSL-JSON; **never** use citeproc-py for author-date disambiguation or Chicago subsequent-author-substitute until the test-suite gap closes.
- papis’s `export --format csl` is the pattern for “format this library,” not for manuscript cite clusters.
- pybtex is useful only if Paperful must emit `.bst`-style LaTeX bibliographies without TeX; it does not help CSL.

### Gaps
- citeproc-py’s exact in-text vs bibliography API (function names in `examples/`) was not re-read from source; README asserts both citations and bibliographies.
- manubot 0.6.1 is 2024; no 2025–2026 PyPI release was listed—maturity of the *package* vs the *manuscript project* may have diverged.
- No PyPI hits in this pass for a dedicated “csljson” converter package besides these.

## WASM citeproc-rs, hayagriva, Python bindings

### Takeaway
citeproc-rs is archived; its WASM build is a 2021/2022 npm package with **no Python/PyO3 bindings and no C FFI**. hayagriva (Typst) is the living Rust CSL-ish processor (MIT OR Apache-2.0, crates.io 0.10.1 in 2026-06) with in-text **and** bibliography APIs, incomplete official CSL tests, and no official Python extension.

### Cited Findings
- **zotero/citeproc-rs**: GitHub status **ARCHIVED**. Goals included replacing citeproc-js via WASM and pandoc-citeproc via a Pandoc filter. README: crate would be on crates.io “at some point”; **no C FFI** (“complex structured data”). WASM `Driver` must be `.free()`d. Last tagged wasm release **wasm-v0.2.0 (2021-12-14)**. License on GitHub listed as “Other”; npm WASM package is **MPL-2.0**. — [zotero/citeproc-rs](https://github.com/zotero/citeproc-rs/); [releases](https://github.com/zotero/citeproc-rs/releases)
- **@citeproc-rs/wasm** 0.2.0, MPL-2.0, updated **2022-04-04**, ~1.2k weekly downloads. Targets Node, Webpack, and native ESM. `new Driver({ style, format: "html"|"rtf"|"plain", fetcher })` then `await driver.fetchLocales()`. — [npm @citeproc-rs/wasm](https://www.npmjs.com/package/@citeproc-rs/wasm)
- Search for Python/PyO3 bindings to citeproc-rs returned none. PyO3 itself is unrelated infrastructure. — this search pass; [PyO3](https://github.com/PyO3/pyo3/)
- **hayagriva** crates.io **0.10.1** (2026-06-14), MIT OR Apache-2.0, ~5.0M total downloads. Features: YAML literature DB, BibTeX via optional `biblatex`, CSL styles from the official repo (“currently over 2,600”), `BibliographyDriver` + `CitationRequest` / `BibliographyRequest`, `citationberg::LocaleFile` + `IndependentStyle`. CLI: `cargo install hayagriva --features cli`; `hayagriva file.yaml reference --style apa`; `hayagriva file.yaml cite --key feminism`; `.bib` → YAML by running with no subcommand. Default Chicago 17 author-date. `archive` feature bundles ~100 styles (CC-BY-SA 3.0). Planned: YAML→BibLaTeX, CSL-M. — [crates.io hayagriva](https://crates.io/crates/hayagriva)
- Hayagriva CSL support shipped in 0.4.0 (2023-10). Tracking issue **#327** (opened 2025-06, still open as of 2026-08 comments) lists many citeproc-test cases that still fail (dates, literals, etc.). — [hayagriva#32](https://github.com/typst/hayagriva/issues/32); [hayagriva#327](https://github.com/typst/hayagriva/issues/327)
- citation-js has `@citation-js/plugin-hayagriva` for Hayagriva YAML I/O. — [citation.js.org](https://citation.js.org)

### Inferences
- Do **not** plan on “WASM citeproc-rs in Pyodide” as a product path: archived upstream, JS-oriented WASM, no Python glue, manual `free()`, stale 2022 npm.
- A future native extension would more realistically wrap **hayagriva** via PyO3/maturin, accepting Typst-level CSL gaps. That is new engineering, not an existing library.
- Quarto `format: typst` already chose hayagriva; Paperful Markdown/HTML should prefer Pandoc’s Haskell citeproc for fidelity to Zotero/CSL tests.

### Gaps
- No documented PyPI `hayagriva` or `citeproc-rs` binding was found; absence of search hits is not a proof that a tiny experimental package does not exist.
- citeproc-rs archive date/reason beyond GitHub “ARCHIVED” was not opened.

## Transform patterns: CSL-JSON ↔ BibTeX ↔ RIS; locales; independent style resolution

### Takeaway
Use Pandoc as the bibliography **codec** (`-f biblatex|csljson|markdown` / `-t csljson|biblatex`) and citation-js when you need RIS, DOI, Wikidata, or CFF. Resolve dependent CSL by fetching `independent-parent`; merge locales with the CSL fallback chain. Zotero items should be exported or mapped to **CSL-JSON**, not Zotero’s internal schema.

### Cited Findings
- Pandoc readers/writers include `biblatex` and `csljson`. Documented conversions cover BibLaTeX ↔ CSL JSON ↔ Markdown YAML `references`. RIS is a **bibliography file** extension for `--bibliography`, not listed in the conversion examples as `-f ris`. — [Pandoc User’s Guide](https://pandoc.org/MANUAL.html)
- citation-js: RIS v1/v2 I/O; BibTeX I/O; default CLI style `csl` (CSL-JSON). — [citation.js.org](https://citation.js.org); [CLI](https://github.com/citation-js/citation-js/tree/main/packages/cli)
- R **handlr** 0.3.1 (CRAN, 2026-05-08), MIT: convert among BibTeX, Citeproc JSON, CFF, RIS, Codemeta, etc. (format conversion, not a citeproc). **rmarkdown::pandoc_citeproc_convert(file, type=c("list","json","yaml"))** wraps Pandoc bibliography conversion to R list/JSON/YAML—useful pattern: “don’t parse BibTeX in-language; call Pandoc.” — [handlr PDF](https://stat.ethz.ch/CRAN/web/packages/handlr/handlr.pdf); [pandoc_citeproc_convert](https://rmarkdown.rstudio.com/docs/reference/pandoc_citeproc_convert.html)
- Independent parent: dependent `.csl` files contain `link rel="independent-parent" href="..."`. jgm/citeproc `parseStyle` requires a fetcher; dummy `\_ -> return mempty` only works if you never load dependent journal styles (the majority of Zotero Style Repository “journal” styles). — [Citeproc.Style](https://hackage.haskell.org/package/citeproc-0.3.0.8/docs/Citeproc-Style.html)
- Locales: XML files; fallback language → primary dialect → en-US; `lang` metadata on the document overrides style `default-locale`. Pandoc `--csl` search path includes user-data `csl/`. citation-js ships five locales only. hayagriva loads `locales-en-US.xml` explicitly in the documented example. — [Pandoc](https://pandoc.org/MANUAL.html); [Locale.hs](https://github.com/jgm/citeproc/blob/c345fafc/src/Citeproc/Locale.hs); [plugin-csl](https://www.npmjs.com/package/@citation-js/plugin-csl); [hayagriva](https://crates.io/crates/hayagriva)
- manubot DOI: `Accept: application/vnd.citationstyles.csl+json` against doi.org / DataCite. Same shape Zotero/citeproc expect. — [manubot doi](https://manubot.github.io/manubot/reference/manubot/cite/doi/)
- Crossref `cr_cn(..., format="citeproc-json")` is another identifier→CSL-JSON pattern (R). — [rcrossref cr_cn](https://cran.r-project.org/web/packages/rcrossref/refman/rcrossref.html)

### Inferences
- Canonical store: **CSL-JSON array** with `id` matching Markdown keys. Convert at the edges:
  1. Zotero/Better BibTeX export CSL JSON, or map Zotero item JSON → CSL (do not invent a third schema).
  2. Incoming `.bib` → `pandoc -f biblatex -t csljson` (title-case caveats).
  3. Incoming RIS → citation-js CLI (`-s csl`) or Pandoc `--bibliography=file.ris` when rendering.
  4. Outgoing BibTeX for LaTeX users → `pandoc -f csljson -t biblatex`.
- Style resolution: cache `citation-style-language/styles` independently; when the file’s `<info>` has `independent-parent`, fetch/cache that parent before calling any processor. Do not assume a path to `apa.csl` is independent (some “APA” variants are dependent).
- Locale pack: vendor `citation-style-language/locales` XML next to styles; pass `lang` through to Pandoc.

### Gaps
- Exact Zotero JS `Zotero.Utilities.Item.itemToCSLJSON` field map was not fetched (belongs to the Zotero translator research track).
- Pandoc RIS **writer** (`-t` RIS) is not documented in the citations chapter; round-trip RIS→CSL→RIS via Pandoc alone is unverified.
- No primary-source confirmation of Better BibTeX’s CSL-JSON export flags in this pass.

## What NOT to reinvent (name parsing, disambiguation, subsequent-author-substitute)

### Takeaway
CSL’s name parsing, cite disambiguation (given names, et-al expansion, year-suffix), collapsing, and `subsequent-author-substitute` are specified algorithms. citeproc-py explicitly does **not** implement several of them. Paperful should call Pandoc/jgm-citeproc or citeproc-js, not reimplement these.

### Cited Findings
- CSL spec disambiguation methods: (1) `disambiguate-add-givenname` + `givenname-disambiguation-rule` (`all-names`, `all-names-with-initials`, `primary-name`, `primary-name-with-initials`, default cite-only); (2) `disambiguate-add-names` (unhide et-al names); (3) `disambiguate="true"` on `cs:choose`; (4) `disambiguate-add-year-suffix` (`2007a`/`2007b`, then `aa`…). Uncited bibliography items must still participate invisibly. — [CSL specification, Disambiguation](https://docs.citationstyles.org/en/stable/specification.html)
- `subsequent-author-substitute` replaces names in a bibliography entry that match the previous entry; `subsequent-author-substitute-rule`: `complete-all` (default), `complete-each`, `partial-each`, `partial-first`. Used for 3-em dash / APA-like repeated-author lists. — [CSL specification](https://docs.citationstyles.org/en/stable/specification.html)
- citeproc-py **missing**: disambiguation/year-suffix; subsequent et-al min/use-first; collapsing; punctuation-in-quote; display. Also missing citeproc-js literal names. — [PyPI citeproc-py](https://pypi.org/project/citeproc-py/)
- Pandoc/citeproc already implement locator-term heuristics from locale files, note-position punctuation, and `reset-citation-positions`. — [Pandoc User’s Guide](https://pandoc.org/MANUAL.html)
- citation-js depends on `@citation-js/name` for name parsing rather than ad-hoc splits. bibtexparser v2 offers `SplitNameParts` middleware as a parser concern, not CSL rendering. — [npm core](https://www.npmjs.com/package/@citation-js/core); [bibtexparser](https://pypi.org/project/bibtexparser/)
- R `{citeproc}`: **no CRAN package** matching Haskell/JS citeproc was found. **RefManageR** is BibTeX/BibLaTeX (`ReadBib`, `NoCite`) and formats via biblatex-ish logic, not CSL—useful only as “parse bib, emit Markdown footnotes,” which rOpenSci already treated as a Pandoc-less blog hack. — [rOpenSci 2020 roundup](https://ropensci.org/blog/2020/05/07/rmd-citations/); this search pass

### Inferences
- Reinventing a formatter that “looks like APA” without year-suffix and subsequent-author-substitute will fail journal styles. That is exactly the citeproc-py 60% gap.
- Name parsing (BibTeX `von`/`Jr`, braces, Unicode) belongs in bibtexparser, `@citation-js/name`, or Pandoc’s biblatex reader—not a Paperful-specific splitter if those libraries already run.
- Document-state (citationsPre/Post, note numbers, ibid, collapse) requires a real engine. Subprocess Pandoc on the whole Markdown file is simpler than embedding citeproc-js clusters.

### Gaps
- Full list of citeproc-py failing test names was not downloaded (`failing_tests.txt`).
- citeproc-js vs jgm/citeproc remaining spec deltas (CSL-M, `cs:intext`) were only sampled from READMEs.

## Practical recipes for Paperful (synthesis)

| Recipe | Command / library | In-text cites? | License hotspot | Failure modes |
| --- | --- | --- | --- | --- |
| Render Markdown/HTML | `pandoc -C --bibliography=refs.json --csl=style.csl --metadata link-citations=true` | Yes | Pandoc (GPL-2.0 for the binary; Haskell citeproc is a library inside it) | Needs Pandoc on PATH; title-case; dependent styles need parent+locales; `--citeproc` destroys `[@key]` on write |
| Convert bib → CSL-JSON | `pandoc -s -f biblatex -t csljson` | N/A | same | `.bib` vs `.bibtex` interpretation; LaTeX in titles |
| DOI/PMID → CSL-JSON | `manubot cite doi:10.…` or citation-js `-t 10.… -s csl` | N/A (manubot render uses Pandoc) | BSD-3 / MIT | Network; CN coverage; manubot last PyPI 2024 |
| RIS/Wikidata/CFF | `@citation-js/cli` | Optional via plugin-csl | MIT wrapper; **CPAL/AGPL citeproc** if you format | Node runtime; 3 built-in styles |
| In-process Python CSL | citeproc-py | Partial | BSD-2-Clause-Views | ~60% tests; no year-suffix/disambiguation |
| Typst-aligned | hayagriva CLI | Yes | MIT OR Apache-2.0; bundled styles CC-BY-SA | Incomplete CSL tests; YAML-native; no Python wheel |
| citeproc-rs WASM | `@citeproc-rs/wasm` | Designed yes | MPL-2.0 | Archived; no Python; 2022 npm |

**Recommended default:** CSL-JSON + Pandoc Markdown `[@key]` as source of truth; subprocess Pandoc for preview/export; citation-js or manubot only at import boundaries; do not vendor Zotero UI or reimplement CSL names/disambiguation.
