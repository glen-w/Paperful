# Citation Style Language specification, data formats, repositories, and tooling (as of 2026)

Notes for a Python project that needs to fetch styles, validate `.csl`, convert CSL-JSON, map Zotero item types to CSL types, handle locales, and distinguish independent vs dependent styles. Primary sources are the CSL spec, GitHub `citation-style-language` org, schema repo, and Zotero style repository docs.

## CSL 1.0.1 vs 1.0.2 vs 1.1: what changed, what processors implement

### Takeaway
Production styles and processors still target **CSL 1.0.2** (schema tagged 2020-09-06; full styles/locales cutover 2022-01-01). Style XML still declares `version="1.0"`. **CSL 1.1 remains an unreleased draft** on the schema `v1.1` branch; citeproc-js’s `1.1mlz1` is **CSL-M**, not CSL 1.1.

### Cited Findings
- The current published specification is **CSL 1.0.2**; principal authors include Rintze M. Zelle, Brenton M. Wiernik, Frank G. Bennett, Jr., Bruce D’Arcus, Denis Maier; spec licensed **CC BY-SA 4.0**. — [CSL 1.0.2 Specification](https://docs.citationstyles.org/en/stable/specification.html)
- Official release timeline on the project site: 0.8 (2009-03-21), 0.8.1 (2010-02-01), 1.0 (2010-03-22 / spec update 2010-05-30), **1.0.1 (2012-09-03)**, **1.0.2 (2022-01-02)**. No 1.1 row. — [Developers - Citation Style Language](https://citationstyles.org/developers/)
- Schema git tag `v1.0.2` was published **2020-09-06**. CSL 1.0.2 is described as a minor update adding item types, variables, terms, locators, plus small behavior changes, bug fixes, and schema-framework updates. — [schema release v1.0.2](https://github.com/citation-style-language/schema/releases/tag/v1.0.2)
- Styles/locales repositories fully switched to 1.0.2 on **2022-01-01**: master accepts 1.0.2; new work goes to a `v1.0.2` branch; **`v1.0.1` is frozen**. Validator default was to move to 1.0.2; visual editor was expected to lag. 1.0.2 is stated **backwards compatible at the style-schema level**: any valid 1.0.1 style is valid 1.0.2. Several major processors (including citeproc-js and pandoc’s citeproc) were already compatible. — [Announcing CSL 1.0.2 release](https://discourse.citationstyles.org/t/announcing-csl-1-0-2-release-january-1-2022/1744)
- New 1.0.2 **item types**: `classic`, `collection`, `document`, `event`, `hearing`, `performance`, `perdiodical` (typo in release notes), `regulation`, `software`, `standard`. New date var `available-date`. Many new name vars (`chair`, `compiler`, `contributor`, `curator`, `executive-producer`, `guest`, `host`, `narrator`, `organizer`, `performer`, `producer`, `script-writer`, `series-creator`). New number vars `part-number`, `printing-number`, `supplement-number`. New string vars including `part-title`, `volume-title`, `archive_collection`, `citation-key`, `division`, **`event-title` (rename of `event`)**, `language`, `license`, `reviewed-genre`. Locator types and terms expanded (e.g. `preprint`, `working-paper`, `timestamp`). JSON Schema for input moved to **draft-07**; `date-parts` `minItems` 1. Schematron updated (ISO Schematron; duplicate-macro check). `editor-translator` can be called/tested like other name variables. Page-range: `chicago-15` (= old `chicago`), `chicago-16`; in 1.0.2 `chicago` aliases `chicago-15`, planned to alias `chicago-16` in 1.1. Several former string vars moved to number vars (`citation-number`, `locator`, `page`, `section`, `version`, etc.). `event` deprecated (remove in 1.1). Field-category terms removed; `sub verbo` renamed `sub-verbo`. — [schema release v1.0.2](https://github.com/citation-style-language/schema/releases/tag/v1.0.2)
- **Data vs style version skew**: 1.0.1 input is not fully compatible with 1.0.2 styles (and vice versa) without processor mapping, because of `event` vs `event-title` and the `software` type. Styles still say `version="1.0"`, so processors cannot distinguish 1.0.1 vs 1.0.2 from the style file. — [Upcoming CSL meetup context](https://discourse.citationstyles.org/t/upcoming-csl-meetup-context/1767) (Lars Willighagen, 2022-07-16)
- Draft **1.1 style XML** intended: independent title/subtitle formatting; independent in-text vs parenthetical author lists (APA); richer EDTF dates (intervals, times); related-items. Draft **1.1 input JSON/YAML**: root becomes an **object** with required `version`, optional metadata, `references` array (not a bare array); titles as object `{main, sub}`; prefer EDTF date strings; related-items; experimental rich text. PR #420 merged to `v1.1` on 2022-06-03. — [schema PR #420](https://github.com/citation-style-language/schema/pull/420); [Upcoming CSL meetup context](https://discourse.citationstyles.org/t/upcoming-csl-meetup-context/1767)
- As of **2020-10**, maintainers stated CSL 1.1 had **not been released** and **no processor supported it**. — [Processor support for CSL-JSON 1.1?](https://discourse.citationstyles.org/t/processor-support-for-csl-json-1-1/1692)
- The 1.1 meetup thread (2022-07) still treated 1.1 as unreleased, asked whether to call it 1.1 or 2.0, and noted labor/sync problems across processors, styles, and docs. No later official 1.1 release appears on [citationstyles.org/developers](https://citationstyles.org/developers/) as of this research pass (2026).
- **citeproc-js CSL-M** uses style `version="1.1mlz1"`, not CSL 1.1. Official CSL 1.0 uses `version="1.0"`. — [citeproc-js testing docs](https://citeproc-js.readthedocs.io/en/draft/testing.html)
- Official list of **CSL 1.0.2-compatible** open-source processors: citeproc-dotnet, citeproc-el, **citeproc (Haskell / pandoc)**, citeproc-java, **citeproc-js** (Zotero, Mendeley, …), citeproc-php, **citeproc-py**, citeproc-ruby, citeproc-rs. **pandoc-citeproc is deprecated** (last updated 2020); pandoc now uses Haskell `citeproc`. — [Developers](https://citationstyles.org/developers/)
- Citation.js 0.6 (2022-05-31) moved internal data from CSL-JSON 1.0.1 to **1.0.2**, with `upgradeCsl` / `downgradeCsl`; plugin-csl auto-downgrades for older styles. Citation.js **0.8.0 (2026-07-05)** makes plugin-csl **default to CSL 1.0.2** (`downgradeCsl` option for 1.0.1 styles) and updates bundled styles/locales. — [Citation.js 0.6 notes](https://larsgw.blogspot.com/2022/05/citationjs-version-06-csl-v102.html); [citation-js CHANGELOG](https://github.com/citation-js/citation-js/blob/main/CHANGELOG.md)
- RELAX NG still constrains style `version` to the token **`"1.0"`** even on current master `csl.rnc`. — [csl.rnc on master](https://github.com/citation-style-language/schema/blob/master/schemas/styles/csl.rnc)
- Spec: independent `cs:style` `version` “Must be “1.0” for CSL 1.0-compatible styles.” — [CSL 1.0.2 Specification](https://docs.citationstyles.org/en/stable/specification.html)

### Inferences
- A Python app should treat **1.0.2 + `version="1.0"` XML** as the production contract, implement `event`↔`event-title` and `book`/`software` type bridging when ingesting mixed-age CSL-JSON, and **not** wait on 1.1.
- citeproc-js `1.1mlz1` must not be confused with CSL 1.1 when validating or compiling styles.

### Gaps
- Exact 2024–2026 processor feature matrices (which citeproc-py / citeproc-rs / citeproc-java builds implement every 1.0.2 type/term) were not audited version-by-version.
- Whether CSL 1.1 will ship as 1.1 or 2.0 is unresolved in the 2022 governance discussion; no later primary announcement was confirmed in this pass.

## Official schema/RNG/XSD for `.csl`; JSON Schema for CSL-JSON

### Takeaway
Validate `.csl` / locale XML against **RELAX NG Compact** (`csl.rnc` + includes) plus extracted **Schematron** (`csl.sch`). There is **no official XSD**. CSL-JSON is **JSON Schema draft-07** (`csl-data.json`, `csl-citation.json`) and is **not fully normative**. Schema repo is **MIT**.

### Cited Findings
- CSL is defined by the human-readable spec plus a computer-readable schema in **RELAX NG compact syntax**. Schema authors agreed to relicense the schema under **MIT**; an open issue remains to update license text in **past** schema releases. — [Developers](https://citationstyles.org/developers/)
- Schema repo README (current layout): style/locale schema files:
  - `schemas/styles/csl.rnc` (entry point; includes the rest)
  - `schemas/styles/csl-categories.rnc`
  - `schemas/styles/csl-terms.rnc`
  - `schemas/styles/csl-types.rnc`
  - `schemas/styles/csl-variables.rnc`
  Validate styles and locales against `csl.rnc`. Jing ignores embedded Schematron, so a separate `csl.sch` is provided for a second pass (macro existence/duplicates). — [schema README](https://raw.githubusercontent.com/citation-style-language/schema/master/README.md)
- Exact current raw URL for the compact schema: `https://raw.githubusercontent.com/citation-style-language/schema/master/schemas/styles/csl.rnc` (also the `v1.0.2` tag: `https://github.com/citation-style-language/schema/tree/v1.0.2`). Older Validator.nu docs still point at the **pre-reorg** path `https://github.com/citation-style-language/schema/raw/v1.0.1/csl.rnc`. — [schema README](https://raw.githubusercontent.com/citation-style-language/schema/master/README.md); [STYLE_DEVELOPMENT.md](https://raw.githubusercontent.com/citation-style-language/styles/master/STYLE_DEVELOPMENT.md)
- `csl.rnc` metadata: `dc:license` MIT; namespace `http://purl.org/net/xbiblio/csl`; start symbols: independent style, dependent style, or locale file. Independent styles require `class` (`in-text` | `note`), `version`, `info`, `citation`, optional `bibliography`/`macro`/`locale`. Dependent styles: `version` + `info` only. — [csl.rnc](https://github.com/citation-style-language/schema/blob/master/schemas/styles/csl.rnc)
- XML namespace URI: `http://purl.org/net/xbiblio/csl`. — [CSL 1.0.2 Specification](https://docs.citationstyles.org/en/stable/specification.html)
- CSL-JSON files:
  - `schemas/input/csl-data.json` — bibliographic items (also usable to validate YAML)
  - `schemas/input/csl-citation.json` — wraps items plus citation context (order, clustering, locators)
  Origin: citeproc-js “citeproc-JSON”. **“At this point the CSL-JSON schema is not yet fully normative.”** JSON Schema updated to **draft-07** in 1.0.2. — [schema README](https://raw.githubusercontent.com/citation-style-language/schema/master/README.md); [v1.0.2 notes](https://github.com/citation-style-language/schema/releases/tag/v1.0.2)
- Raw CSL-JSON URLs (master): `https://raw.githubusercontent.com/citation-style-language/schema/master/schemas/input/csl-data.json` and `.../csl-citation.json`. — [schema README](https://raw.githubusercontent.com/citation-style-language/schema/master/README.md)
- Official validator site: `https://validator.citationstyles.org/` (repo `citation-style-language/csl-validator`, MIT, uses vnu/xml validation). Alternatives documented: `http://simonster.github.io/csl-validator.js/` (1.0.1 schema), Validator.nu with RNC URL, local **Jing** / **RNV**, Emacs nXML, jEdit. — [STYLE_DEVELOPMENT.md](https://raw.githubusercontent.com/citation-style-language/styles/master/STYLE_DEVELOPMENT.md); [csl-validator](https://github.com/citation-style-language/csl-validator/)
- Utilities convert RNG↔Schematron via **Trang** + **Saxon** + **Jing** (`java -jar jing.jar -c csl.rnc …`). — [update-styles-0.8.1-to-1.0.sh](https://github.com/citation-style-language/utilities/blob/master/update-styles-0.8.1-to-1.0.sh)
- Spec and primer: item metadata for processors is **CSL JSON / citeproc JSON**; BibTeX and RIS are exchange formats used by reference managers, not the processor input model. — [Primer](https://docs.citationstyles.org/en/stable/primer.html)

### Inferences
- Python validation path: convert `csl.rnc` → RNG XML with **Trang** (or `rnc2rng`), validate with **lxml** RelaxNG, then apply Schematron (`csl.sch`) if macro checks matter. **xmllint** can validate `.rng` (RelaxNG XML), not `.rnc` compact, and does not run the CSL Schematron rules.
- Do not expect an official `.xsd`. Generating XSD via Trang is lossy relative to RNC+Schematron.
- Treat CSL-JSON schema as a **compatibility target**, not a guarantee that citeproc-js / Zotero / pandoc accept every construct.

### Gaps
- Exact on-disk path of `csl.sch` on current master (README names the file; directory after the styles/input split was not re-fetched).
- Whether anyone publishes a maintained XSD conversion.

## citation-style-language/styles repo: pin, naming, dependent styles, style-modules

### Takeaway
Pin integrators to the **`v1.0.2` branch**, not `master`. Files are slug filenames + `http://www.zotero.org/styles/<slug>` IDs. Dependents live under `dependent/` and point at a parent via `rel="independent-parent"`. There is **no official repo named `style-modules`**; dependents are generated from the **`journals`** metadata repo. Styles are **CC BY-SA 3.0**.

### Cited Findings
- Official styles repo: `https://github.com/citation-style-language/styles` (3942 GitHub stars listed on the org page). Locales: `https://github.com/citation-style-language/locales`. — [citation-style-language org](https://github.com/citation-style-language); [styles README](https://raw.githubusercontent.com/citation-style-language/styles/master/README.md)
- **Versioning for integrators:** only `master` is actively maintained for the latest CSL. After each CSL release, `master` is copied to a version branch (`v1.0.2`, `v1.0.1`, `v1.0`). Old branches go dormant. From `v1.0.1` onward, version branches: (1) update from master only if tests pass; (2) rewrite `<updated>` timestamps to git modification dates; (3) strip testing/superfluous files. **“you are encouraged to obtain your CSL styles from the appropriate version branch (e.g. "v1.0.2" for CSL 1.0.2 styles).”** Same regimen for locales. — [styles README](https://raw.githubusercontent.com/citation-style-language/styles/master/README.md)
- **`styles-distribution` is deprecated as of November 2020** and no longer receives updates. The developers page still lists it as a Travis-gated mirror; the styles README is the later, controlling statement. — [styles README](https://raw.githubusercontent.com/citation-style-language/styles/master/README.md); contradicted in part by the still-listed [Developers](https://citationstyles.org/developers/) bullet
- **License (styles):** Creative Commons **Attribution-ShareAlike 3.0 Unported**. Redistributors must (1) clearly mention the CSL project and link **https://citationstyles.org/**; (2) keep author/contributor listings as-is. Required `<rights>` text in each style: `license="http://creativecommons.org/licenses/by-sa/3.0/"` with the sentence “This work is licensed under a Creative Commons Attribution-ShareAlike 3.0 License”. — [styles README](https://raw.githubusercontent.com/citation-style-language/styles/master/README.md); [STYLE_REQUIREMENTS.md](https://raw.githubusercontent.com/citation-style-language/styles/master/STYLE_REQUIREMENTS.md)
- **Filename:** lowercase `a-z`, digits, single hyphens, `.csl`. Slugify from title: lowercase, `&`→`and`, spaces/apostrophes→hyphens, drop diacritics (für→fur not fuer), usually drop parentheticals, no subtitles. — [STYLE_REQUIREMENTS.md](https://raw.githubusercontent.com/citation-style-language/styles/master/STYLE_REQUIREMENTS.md)
- **Style ID and self link** must both be `http://www.zotero.org/styles/<file-name-without-.csl>` (http, not https, in the identifier). — [STYLE_REQUIREMENTS.md](https://raw.githubusercontent.com/citation-style-language/styles/master/STYLE_REQUIREMENTS.md)
- Indentation: 2 spaces; official formatter `http://formatter.citationstyles.org/`. — [STYLE_REQUIREMENTS.md](https://raw.githubusercontent.com/citation-style-language/styles/master/STYLE_REQUIREMENTS.md)
- Independent vs dependent in the spec: both use `.csl`. Independent files contain citation/bibliography/macros. Dependent files are **aliases**: metadata only, plus optional overriding `default-locale`. Journals sharing a publisher style (e.g. Nature family) point at one independent parent. In dependents, `cs:link` **must** use `rel="independent-parent"` with parent URI; `rel="template"` is forbidden on dependents. Independent `cs:style` children: `info`, `citation`, optional `bibliography`, `macro*`, `locale*`. Dependent `cs:style` has **only** `info`. — [CSL 1.0.2 Specification](https://docs.citationstyles.org/en/stable/specification.html)
- Repo layout from conversion tooling assumes a `dependent/` subdirectory of `.csl` files. — [update-styles-0.8.1-to-1.0.sh](https://github.com/citation-style-language/utilities/blob/master/update-styles-0.8.1-to-1.0.sh)
- **`journals` repo:** “Tools and journal metadata for generating dependent CSL styles”; developers page: used to generate **most** dependent styles. — [citation-style-language/journals](https://github.com/citation-style-language/journals); [Developers](https://citationstyles.org/developers/)
- Org also lists `documentation` (spec source), `schema`, `locales`, `utilities`, `test-suite`, `csl-editor`. — [org](https://github.com/citation-style-language); [Developers](https://citationstyles.org/developers/)

### Inferences
- **style-modules:** no GitHub repo or spec construct by that name was found. Closest official artifacts: (1) `cs:macro` reuse inside a style; (2) **`journals`** codegen for dependents; (3) **locales** as shared localization modules. Treat “style-modules” as a non-official term unless another researcher finds it.
- Git submodule or sparse checkout of `v1.0.2` is the supported pin. Cloning `master` can move ahead of processors.
- ShareAlike 3.0 plus mandatory author-list preservation is the main legal constraint on bundling/modifying ~10k styles (see vendoring section under Zotero API).

### Gaps
- Exact current file count (independent vs dependent) was not retrieved from the repo or `styles.json` in this pass; the user-assumed “10k” is plausible given “thousands” of styles plus a large `dependent/` tree but is **not a sourced statistic here**.
- `journals` README raw URL 404’d (`master/README.md`); default branch or README location not confirmed.

## citation-style-language locales, schema, documentation repos

### Takeaway
Fetch locales from `citation-style-language/locales` on the **same version branch as styles** (`v1.0.2`). Files are `locales-xx-XX.xml`. License **CC BY-SA 3.0**. Spec/docs live in `documentation` and are published at docs.citationstyles.org. Schema is MIT.

### Cited Findings
- Locale files: `locales-xx-XX.xml` (e.g. `locales-en-US.xml`). Each contains term translations, localized date formats, grammar options for one dialect. Styles may embed overriding `cs:locale`. Independent styles still **rely on locale files for default localization**. — [CSL 1.0.2 Specification](https://docs.citationstyles.org/en/stable/specification.html)
- Locales README: official repo `https://github.com/citation-style-language/locales`; wiki at `https://github.com/citation-style-language/locales/wiki`. License **CC BY-SA 3.0 Unported**. Software using these locales must mention the CSL project and link CitationStyles.org; translator listings in locale metadata must be kept. — [locales README](https://raw.githubusercontent.com/citation-style-language/locales/master/README.md)
- Version branches for locales follow the styles regimen (`master`, `v1.0.2`, …). — [styles README](https://raw.githubusercontent.com/citation-style-language/styles/master/README.md)
- `documentation` repo: source of the CSL specification (Read the Docs: `https://docs.citationstyles.org/en/stable/specification.html`, primer at `.../primer.html`). — [Developers](https://citationstyles.org/developers/)
- `schema` repo: MIT; RNC + JSON Schema as above. — [schema README](https://raw.githubusercontent.com/citation-style-language/schema/master/README.md)
- `utilities`: maintenance scripts including **XSLT** `update.xsl` (0.8.1 → 1.0). — [update.xsl](https://github.com/citation-style-language/utilities/blob/master/update.xsl)
- `test-suite`: Frank Bennett’s citeproc-js tests; includes tests **beyond** the spec. — [Developers](https://citationstyles.org/developers/)
- `csl-editor`: “cslEditorLib - A HTML 5 library for searching and editing CSL styles” (211 stars on org listing). — [org](https://github.com/citation-style-language)
- Spec license: **CC BY-SA 4.0**. — [Specification](https://docs.citationstyles.org/en/stable/specification.html)
- Project home: `https://citationstyles.org/`; forum: `https://discourse.citationstyles.org/`. — [schema README](https://raw.githubusercontent.com/citation-style-language/schema/master/README.md)
- Governance: design decisions on Discourse; GitHub issues for tracking; CSL is independent of Zotero though historically close. — [Developers](https://citationstyles.org/developers/)

### Inferences
- A Python app should vendor or fetch **locales XML separately** from styles (same CC BY-SA 3.0 terms). citeproc-js `retrieveLocale(lang)` is the processor hook.
- Locale wiki is the practical list of dialect codes for `default-locale`.

### Gaps
- Count of locale files and the full fallback algorithm details were not copied from the spec’s “Locale Fallback” section in this pass (the TOC lists it).

## Tools that edit or compile CSL (not just running citeproc)

### Takeaway
Editing/validation is XML-centric: **editor.citationstyles.org** (visual), Zotero **style editor / reference test pane**, `validator.citationstyles.org`, Jing/RNV/xmllint+RNG, and **XSLT** for 0.8→1.0. citeproc-js `makeCitationCluster` is a **non-production** renderer that skips sort/disambiguation; use `processCitationCluster` for real documents.

### Cited Findings
- **CSL Visual Editor:** `http://editor.citationstyles.org/about/`; user guide `https://github.com/citation-style-editor/csl-editor/wiki/User-guide-for-the-CSL-Editor`; search-by-example `http://editor.citationstyles.org/searchByExample/`. Developed with Mendeley and Columbia University Library. STYLE_DEVELOPMENT still points here as the primary GUI. 1.0.2 announcement said the visual editor would **likely lag** the 1.0.2 schema. — [STYLE_DEVELOPMENT.md](https://raw.githubusercontent.com/citation-style-language/styles/master/STYLE_DEVELOPMENT.md); [1.0.2 announcement](https://discourse.citationstyles.org/t/announcing-csl-1-0-2-release-january-1-2022/1744)
- Library behind the editor: `citation-style-language/csl-editor` (cslEditorLib). — [org](https://github.com/citation-style-language)
- **Zotero built-in CSL Style Editor** (live preview while editing XML): `https://zotero.org/support/dev/citation_styles/reference_test_pane`. — [STYLE_DEVELOPMENT.md](https://raw.githubusercontent.com/citation-style-language/styles/master/STYLE_DEVELOPMENT.md)
- Manual XML editors recommended: VS Code, oXygen, Emacs nXML, jEdit. — [STYLE_DEVELOPMENT.md](https://raw.githubusercontent.com/citation-style-language/styles/master/STYLE_DEVELOPMENT.md)
- **CSL Validator:** `http://validator.citationstyles.org/` (URL, upload, or paste). Fallback: simonster `csl-validator.js` (explicitly **CSL 1.0.1**), Validator.nu + RNC URL, local Jing/RNV. — [STYLE_DEVELOPMENT.md](https://raw.githubusercontent.com/citation-style-language/styles/master/STYLE_DEVELOPMENT.md)
- **formatter.citationstyles.org** for canonical 2-space indent. — [STYLE_REQUIREMENTS.md](https://raw.githubusercontent.com/citation-style-language/styles/master/STYLE_REQUIREMENTS.md)
- **XSLT compile/upgrade:** `citation-style-language/utilities/update.xsl` rewrites 0.8.1 styles to 1.0 (`version="1.0"`, `xml:lang` → `default-locale`, other structural moves). Driven by `update-styles-0.8.1-to-1.0.sh` (Jing validate 0.8.1, Trang RNC→RNG, extract Schematron, Saxon XSLT, rename `.csl.xml` → `.csl`). — [update.xsl](https://github.com/citation-style-language/utilities/blob/master/update.xsl); [shell wrapper](https://github.com/citation-style-language/utilities/blob/master/update-styles-0.8.1-to-1.0.sh)
- Historical upgrade notes URL still cited: `http://citationstyles.org/downloads/upgrade-notes.html#updating-csl-0-8-styles`. 0.8.1 vs 1.0 distinguished by presence of `version` on `cs:style`. — [STYLE_DEVELOPMENT.md](https://raw.githubusercontent.com/citation-style-language/styles/master/STYLE_DEVELOPMENT.md)
- **citeproc-js Engine:** `new CSL.Engine(sys, style, lang, forceLang)` with `sys.retrieveLocale` and `sys.retrieveItem` (item = CSL-JSON with `id` + `type`). — [Running the Processor](https://citeproc-js.readthedocs.io/en/latest/running.html)
- **`processCitationCluster(citation, citationsPre, citationsPost)`:** production API for documents; maintains registry (disambiguation, sort, first-reference). Returns `[dataObject, [[index, string], …]]` for citations that need rewriting. — [same](https://citeproc-js.readthedocs.io/en/latest/running.html)
- **`makeCitationCluster(idList)`:** “generate citations without the burden of registry adjustments.” **Does not** perform citation sort, disambiguation, or contextual style rules. “primarily useful for writing simplified test fixtures. **It should not be relied on in production.**” — [same](https://citeproc-js.readthedocs.io/en/latest/running.html)
- citeproc-js can ingest style as serialized XML (`xmldom.js`) or as a JavaScript object (`xmljson.js`) — i.e. a compile-to-JSON path exists inside the processor, not as a public CSL-XML compiler product. — [same](https://citeproc-js.readthedocs.io/en/latest/running.html)

### Inferences
- For a Python app: **do not wrap `makeCitationCluster`** if the product shows real citations; use a processor that implements the cluster/registry model (citeproc-js via JS bridge, pandoc citeproc, citeproc-py if it matches needs).
- “Compiling” CSL in the ecosystem means (a) XSLT version upgrades, (b) citeproc-js XML→JSON parse, (c) journals metadata → dependent `.csl` generation — not a bytecode compiler.

### Gaps
- Current 1.0.2 support status of editor.citationstyles.org was not re-verified live (announcement predicted lag in 2022).
- Internal `xmljson.js` object schema is not documented in the fetched running.html excerpt beyond “JavaScript object”.

## CSL-JSON vs BibTeX vs RIS vs citekeys: mapping libraries

### Takeaway
CSL-JSON is the processor-native item format. **Citation.js** is the most complete open converter (BibTeX/BibLaTeX, RIS, plus others) and already speaks 1.0.2. **Zotero’s live mapping** is `https://api.zotero.org/schema` → `csl`. Better BibTeX is a Zotero citekey/export layer on top of that, not a CSL spec component. `citation-key` is a first-class CSL 1.0.2 variable.

### Cited Findings
- Primer: processors consume **CSL JSON / citeproc JSON**; BibTeX and RIS are common **exchange** formats. citeproc-js introduced the JSON; other processors adopted it. — [Primer](https://docs.citationstyles.org/en/stable/primer.html)
- CSL-JSON schema is “not yet fully normative”; `csl-data.json` = items; `csl-citation.json` = clustered cites + locators/prefixes. — [schema README](https://raw.githubusercontent.com/citation-style-language/schema/master/README.md)
- **Citation.js** (`https://citation.js.org/`): converts BibTeX, BibJSON, DOI, Wikidata, … → CSL-JSON → APA/Vancouver/etc. or back to BibTeX/RIS. Plugins: `@citation-js/plugin-bibtex`, `plugin-ris`, `plugin-csl` (citeproc-js rendering), `plugin-cff`, `plugin-enw`, `plugin-hayagriva`, `plugin-refer`, etc. Internal format is CSL-JSON. — [citation.js.org](https://citation.js.org/)
- Citation.js 0.6: CSL v1.0.2 data; `event`→`event-title`; `software` type; `util.upgradeCsl` / `downgradeCsl`; `.format('data', { version: '1.0.1' })`; plugin-csl auto-downgrades for styles. RIS and BibLaTeX mappings expanded for 1.0.2. — [0.6 blog](https://larsgw.blogspot.com/2022/05/citationjs-version-06-csl-v102.html)
- Citation.js 0.8.0 (2026-07-05): plugin-csl **defaults to 1.0.2**; unknown style names throw; bundled styles patched for 1.0.2. — [CHANGELOG](https://github.com/citation-js/citation-js/blob/main/CHANGELOG.md)
- **Zotero schema (authoritative mapping):** `https://api.zotero.org/schema` and `https://github.com/zotero/zotero-schema` / `schema.json`. Top-level `csl` holds type, field, and creator maps between Zotero data and CSL-JSON. Download with `Accept-Encoding: gzip`; cache `ETag` / `If-None-Match`. Dan Stillman (Zotero Team, 2024-09-29): mapping info is in that schema; the old z2csl plugin is unnecessary. — [zotero-schema README](https://github.com/zotero/zotero-schema/); [Zotero forums](https://forums.zotero.org/discussion/23402/zotero-to-csl-type-and-field-mappings/p2)
- Human-readable table generated **2026-11-16** from Zotero schema **version 45**: e.g. Journal Article→`article-journal`, Book Section→`chapter`, Software→`software`, Preprint→`article`, Podcast/Radio/TV→`broadcast`, Webpage→`webpage`, Dataset→`dataset`, Standard→`standard`, Hearing→`hearing`. Source: `https://raw.githubusercontent.com/zotero/zotero-schema/master/schema.json`. — [zot2csl](https://pobrien333.github.io/zot2csl/)
- Older HTML/XML mapping: `https://aurimasv.github.io/z2csl/typeMap.xml` (still linked from citationstyles.org/developers). — [Developers](https://citationstyles.org/developers/); [aurimasv/z2csl](https://github.com/aurimasv/z2csl)
- Forum (2024-10): several Zotero fields still unmapped (`citationKey` not yet mapped to CSL `citation-key` for all types; `country` not mapped to `jurisdiction`). `shortTitle`/`journalAbbreviation` are mapped via `form="short"` rather than CSL names `title-short` / `container-title-short`. `place` is mapped to **both** `publisher-place` and `event-place`. — [Zotero forums](https://forums.zotero.org/discussion/23402/zotero-to-csl-type-and-field-mappings/p2)
- CSL 1.0.2 added string variable **`citation-key`**. — [schema v1.0.2](https://github.com/citation-style-language/schema/releases/tag/v1.0.2)
- citeproc-js `retrieveItem(id)` returns CSL-JSON; citation objects in `csl-citation.json` carry locator/prefix/suffix. — [Running the Processor](https://citeproc-js.readthedocs.io/en/latest/running.html)
- Official processors page still lists **citeproc-py** (Brecht Machiels) as 1.0.2-compatible. Pandoc uses Haskell **citeproc**, not pandoc-citeproc. — [Developers](https://citationstyles.org/developers/)
- Mendeley field mapping is a separate Elsevier support article (linked from developers page). — [Developers](https://citationstyles.org/developers/)

### Inferences
- Python options: call **Citation.js** (Node) for BibTeX/RIS↔CSL-JSON; parse **Zotero `schema.json` `csl`** for type maps; optionally use citeproc-py only after checking it understands 1.0.2 types you need.
- Citekeys: store as CSL `citation-key` and/or item `id`. Do not assume Zotero `citationKey` is exported until schema maps it.
- Better BibTeX is widely used in the Zotero ecosystem for citekeys and BibLaTeX/CSL-JSON export, but this pass did not fetch BBT’s own mapping docs; do not treat BBT as a CSL authority.

### Gaps
- Primary Better BibTeX documentation (citekey formulas, `exportNotes`, CSL JSON exporter internals) was not retrieved.
- Pandoc’s exact CSL-JSON / YAML bibliography schema vs 1.0.2 / draft 1.1 object-root was not compared line-by-line (PR #420 claimed alignment with pandoc YAML).
- Zotero translator JS (`Zotero.Utilities.Item.itemToCSLJSON`) source was not opened; schema.json is the published contract.

## Independent vs dependent styles; Zotero Style Repository API

### Takeaway
Dependents are metadata aliases with `rel="independent-parent"`. Zotero’s machine index is **`https://www.zotero.org/styles-files/styles.json`**; each style body is **`https://www.zotero.org/styles/<name>`**. `dependent: 0|1` in the index. This is **not** the authenticated `api.zotero.org` library API.

### Cited Findings
- Spec independent vs dependent as summarized above; dependents may override locale via `default-locale` on `cs:style`; other independent-only attributes on dependents are allowed but ignored. — [Specification](https://docs.citationstyles.org/en/stable/specification.html)
- Human style repository UI: `https://www.zotero.org/styles`. Example source view used in STYLE_DEVELOPMENT: `https://www.zotero.org/styles/chicago-notes-bibliography?source=1`. Self IDs use `http://www.zotero.org/styles/<slug>`. — [STYLE_DEVELOPMENT.md](https://raw.githubusercontent.com/citation-style-language/styles/master/STYLE_DEVELOPMENT.md); [STYLE_REQUIREMENTS.md](https://raw.githubusercontent.com/citation-style-language/styles/master/STYLE_REQUIREMENTS.md)
- Machine-readable catalog used by Zotero’s own web library build: `https://www.zotero.org/styles-files/styles.json`, cached ~24h in that script. Each record includes `title`, `name` (filename slug), `dependent` (0 independent / 1 dependent), `categories` (`format`, `fields`), `updated`, `href` (`https://www.zotero.org/styles/<name>`). — [zotero/web-library build-styles-json.mjs](https://github.com/zotero/web-library/blob/d0f2ea88/scripts/build-styles-json.mjs); [Patchouli CslStyleCatalogTests](https://github.com/kwadraten/patchouli/blob/dc5ab6de/tests/Patchouli.Tests/CslStyleCatalogTests.cs)
- Fetching a style: GET `href` (e.g. `https://www.zotero.org/styles/apa`) returns the CSL XML. Same slug as GitHub `apa.csl`.
- **api.zotero.org** is the user-library Web API. `format=bib` / `include=citation` take `style=` as either a repository filename without `.csl` (e.g. `apa`) **or a remote CSL URL**, plus `locale=` from available CSL locales. Default style `chicago-note-bibliography`. This formats **library items**, it does not list the style repository. — [Zotero Web API v3](https://www.zotero.org/support/dev/web_api/v3/basics)
- Zotero data schema (types/fields/CSL maps), gzip + ETag: `https://api.zotero.org/schema`. — [zotero-schema](https://github.com/zotero/zotero-schema/)

### Inferences — vendoring ~10k styles
Blockers / costs, all grounded in the licenses and distribution rules above:
1. **CC BY-SA 3.0 ShareAlike** on every style and locale: modified styles must stay BY-SA 3.0; you must keep `<author>`/`<contributor>` lists; user-facing software must credit the CSL project and link citationstyles.org. Combining with GPL-incompatible or CC-BY-SA-incompatible app licenses is a legal review item.
2. **Pinning:** use git branch `v1.0.2` (or a commit on it), not an unbounded `master` clone; `styles-distribution` is dead.
3. **Dependent resolution:** bundling only independent styles breaks journal-named entries unless you rewrite IDs or fetch parents. Catalog `dependent` flag + `independent-parent` link are required at install/runtime.
4. **Size/churn:** thousands of XML files, rewritten `<updated>` stamps on the version branch, continuous crowd-sourced PRs on master — a full vendor copy will drift unless updated often.
5. **Schema/spec licenses differ** (MIT schema, CC BY-SA 4.0 spec, CC BY-SA 3.0 styles/locales) — mixing into one “data pack” needs attribution for each layer.
6. **Practical alternative:** ship a small core set; at runtime GET `styles.json` then GET `https://www.zotero.org/styles/<name>`; cache; resolve dependents to parent XML before citeproc.

### Gaps
- No official OpenAPI/docs page for `styles-files/styles.json` was found; behavior is inferred from Zotero web-library and third-party clients plus live URL convention.
- Rate limits, CORS, and whether `styles.json` includes every GitHub style were not confirmed from Zotero staff docs.
- Exact byte size / file count of a full `v1.0.2` checkout was not measured.

## Practical checklist for a Python project (derived)

### Takeaway
Use 1.0.2 RNC + Zotero/GitHub fetch + Zotero `schema.json` maps + Citation.js or explicit converters; do not vendor the full style tree without BY-SA compliance and dependent-parent resolution.

### Cited Findings
- Processors listed as 1.0.2-capable include **citeproc-py**. — [Developers](https://citationstyles.org/developers/)
- Validation entry points: Jing `-c` on `csl.rnc`, then `csl.sch`; or `validator.citationstyles.org`. — [schema README](https://raw.githubusercontent.com/citation-style-language/schema/master/README.md); [STYLE_DEVELOPMENT.md](https://raw.githubusercontent.com/citation-style-language/styles/master/STYLE_DEVELOPMENT.md)
- Style pin: `v1.0.2` branch. — [styles README](https://raw.githubusercontent.com/citation-style-language/styles/master/README.md)
- Type maps: `api.zotero.org/schema` `csl` object. — [zotero-schema](https://github.com/zotero/zotero-schema/)
- Format conversion: Citation.js plugins (JS), with 1.0.2 default as of 0.8.0 (2026). — [CHANGELOG](https://github.com/citation-js/citation-js/blob/main/CHANGELOG.md)

### Inferences
- Suggested Python architecture: (1) HTTP client for `styles.json` + style XML + locales XML; (2) lxml + RNG from Trang for validate; (3) JSON Schema (`fastjsonschema`/`jsonschema`) against `csl-data.json` with a warning that it is non-normative; (4) load Zotero `csl` maps; (5) subprocess or JS runtime for Citation.js if BibTeX/RIS round-trip is required; (6) citeproc via citeproc-py or an embedded JS citeproc-js, always `processCitationCluster`-class APIs.

### Gaps
- No first-party Python CSL validator library was identified in this pass (beyond generic RelaxNG).
- citeproc-py feature completeness vs citeproc-js 1.0.2 was not benchmarked.
