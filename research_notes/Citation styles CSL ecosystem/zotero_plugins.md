# Zotero/CSL plugins: citation insert, restyle, BibTeX/Quarto export (as of 2026)

Scope: architecture and APIs of tools that sit on Zotero and CSL, for reuse in Paperful (Python, talks to local Zotero API, currently parks CSL and points at Better BibTeX + Quarto). Licenses noted. Client plugin vs web API vs local Better BibTeX HTTP are distinguished throughout.

## How does the Zotero Word plugin store citation objects (field codes, CSL JSON clusters) so restyle is deterministic?

### Takeaway
A live Zotero citation in Word is not formatted text. It is a Word `ADDIN` field whose instruction payload is a CSL *citation cluster* JSON (`CSL_CITATION`) plus, separately, document-level style prefs (`ZOTERO_PREF_*`) and a bibliography field (`ZOTERO_BIBL` / `CSL_BIBLIOGRAPHY`). Refresh re-runs citeproc over those stored clusters against the current library and the selected CSL style, which is why restyle is deterministic as long as the fields stay intact.

### Cited Findings
- Official Word plugin actions include Add/Edit Citation, Add/Edit Bibliography, Document Preferences (change style), Refresh (re-render from library + style), and Unlink Citations (strip field codes irreversibly). Document prefs also choose Fields vs Bookmarks; Fields are the default and recommended unless collaborating with LibreOffice. — [Using the Zotero Word Plugin](https://www.zotero.org/support/word_processor_plugin_usage/)
- A citation field instruction is of the form `ADDIN ZOTERO_ITEM CSL_CITATION {…JSON…}`. The JSON envelope includes `citationID`, `properties`, `citationItems[]` (each with `id`, `uris[]` pointing at `http://zotero.org/users/…/items/ITEMKEY`, and often full `itemData` CSL-JSON), and a `schema` URI for `csl-citation.json`. Homegrown generators that omit the trailing `s` on that schema URL, or omit `ZOTERO_PREF`, produce docs where Refresh silently does nothing or errors. — [yauhenifutryn/citeground](https://github.com/yauhenifutryn/citeground); [RogerAylagas/Zotero-MCP](https://github.com/RogerAylagas/Zotero-MCP); [KarlHegbloom CSL-Citation.md](https://github.com/KarlHegbloom/zotero-texmacs-integration/blob/master/CSL-Citation.md)
- Multiple cited works in one cluster go in one field’s `citationItems` array (one grouped citation). A bibliography is a separate `ADDIN ZOTERO_BIBL … CSL_BIBLIOGRAPHY` field. Style binding lives in hidden `ADDIN ZOTERO_PREF_1…N` fields / document properties (style id such as `http://www.zotero.org/styles/apa`). — [RogerAylagas/Zotero-MCP](https://github.com/RogerAylagas/Zotero-MCP); [oscardvs/zoteus word-documents.md](https://github.com/oscardvs/zoteus/blob/main/docs/word-documents.md)
- The Word-for-Windows integration is a C++ OLE Automation library + js-ctypes wrapper + Word template; it talks to the Zotero client over a private COM/DLL channel, not a public HTTP API. The insert picker (`ZoteroInsertCitation`) is interactive. License for that repo is AGPLv3 (same family as the Zotero client). — [zotero/zotero-word-for-windows-integration](https://github.com/zotero/zotero-word-for-windows-integration/); [COPYING](https://github.com/zotero/zotero-word-for-windows-integration/blob/main/COPYING)
- LibreOffice default storage is ReferenceMarks, not Word fields. Bookmarks are the cross-Word/LibreOffice compatibility mode; they do not work with footnote styles and can corrupt. Fields (Word) / ReferenceMarks (LibreOffice) are lost if you save in the wrong container format (`.docx` vs `.odt`) or open in an unsupported processor. Official transfer path is Document Preferences → “Switch to a Different Word Processor…”. — [LibreOffice plugin usage](https://www.zotero.org/support/libreoffice_writer_plugin_usage/); [Moving documents between word processors](https://www.zotero.org/support/kb/moving_documents_between_word_processors); [Existing citations not detected](https://www.zotero.org/support/kb/existing_citations_not_detected)
- Google Docs cannot use Word fields. The official integration stores serialized field codes and doc prefs as Google Docs `NamedRange` names, sharded because range names are capped at 255 characters. Prefixes: `Z_F` (fields), `Z_D` (data), `Z_B` (bibliography). Connector front-end inserts placeholders (Apps Script has no cursor when deployed as API executable). Transfer-to-other-editor format is hyperlinked text containing `ITEM CSL_CITATION {…}` with anchors used as start/end markers. — [zotero/zotero-google-docs-integration](https://github.com/zotero/zotero-google-docs-integration/); [Zotero Forums: Google Docs transfer](https://forums.zotero.org/discussion/84182/google-docs-moving-items-between-word-processors)
- Manual edits to visible citation text cause Zotero to freeze that field (no further automatic updates for ibid./disambiguation). — [Using the Zotero Word Plugin](https://www.zotero.org/support/word_processor_plugin_usage/)
- Mendeley independently adopted the same CSL Embedded Citation Object idea: Word `wdFieldAddin` / OO ReferenceMarks containing `csl-citation.json` plus optional `mendeley.previouslyFormattedCitation` / `manualFormatting`. That overlap is why Zotero/Mendeley field JSON looks related. — [CSL discourse: Embedded CSL fields in Mendeley](https://discourse.citationstyles.org/t/embedded-csl-fields-in-mendeley-word-oo-documents/968); [schema wiki Processor input JSON](https://github-wiki-see.page/m/citation-style-language/schema/wiki/Processor-input-(JSON))

### Inferences
- Deterministic restyle = (1) persistent cluster identity (`citationID` + item `uris`/`itemData`), (2) document-level style id, (3) a processor that can rebuild *all* citations together (numeric order, year disambiguation, ibid.). Caching `formattedCitation` in the field is display-only until Refresh.
- Paperful should not drive the Word plugin’s COM/AppleScript picker. If it ever emits live Word citations, it should write `ADDIN ZOTERO_*` fields (citeground / Zoteus / Zotero-MCP pattern) or stay in markdown citekeys and hand off to `zotero.lua`.
- Copying Zotero Word-integration source into Paperful would be AGPL-contaminated. Reproducing the *on-disk field format* from public docs is a data-interop pattern, not a source fork.

### Gaps
- Exact current `integration.js` field-serialization code in zotero/zotero was not fetched line-by-line in this pass (DeepWiki and third-party reconstructors agree on the envelope; official field-format spec as a standalone document was not found).
- LibreOffice adopting a Word-field `.docx` without the official transfer tool is untested by the third-party writers cited (Zoteus notes this explicitly).

## Better BibTeX: citekeys, auto-export, CAYW, JSON/CSL-JSON, Pandoc/Quarto, repo, license, APIs

### Takeaway
Better BibTeX (BBT) is the MIT-licensed Zotero/Juris-M plugin that makes Zotero usable as a citekey source for markdown/LaTeX/Quarto. In 2026 the latest BBT tracks Zotero 8’s *native citation key field*; its HTTP surface on `127.0.0.1:23119/better-bibtex/` (CAYW, pull export, JSON-RPC) is the integration API editors actually call. It is not the Zotero Web API and not `/api/`.

### Cited Findings
- Repo: [retorquere/zotero-better-bibtex](https://github.com/retorquere/zotero-better-bibtex/). License: MIT. Docs: [https://retorque.re/zotero-better-bibtex/](https://retorque.re/zotero-better-bibtex/). As of the current README: with Zotero 8, items have a native citation key field that replaced the BBT Extra-field key; pinning is gone (keys always pinned); latest BBT no longer supports Zotero 7 (BBT 8.0.25 still ran on 7.0.32 but receives no further updates); keys now sync. Integrations that read the BBT SQLite table must read Zotero’s store instead. — [retorquere/zotero-better-bibtex README](https://github.com/retorquere/zotero-better-bibtex/)
- Bundled export translators with auto-export support: Better BibLaTeX, Better BibTeX, **Better CSL JSON** (pandoc-compatible CSL-JSON *with citation keys* and Extra parsing), Better CSL YAML, Collected Notes. Quick Copy translator emits `\cite{key}` / `[@key]`. — [Bundled translators](https://retorque.re/zotero-better-bibtex/installation/bundled-translators/)
- Auto-export: right-click library/collection → Export → format (e.g. Better CSL JSON) → “Keep updated”. Pref `autoExport` default `immediate`; `autoExportDelay` default 5s; `on idle` option for slow machines. This is the file-watch pattern Zettlr, Obsidian Citation Links, and similar tools rely on. — [preferences.yaml](https://github.com/retorquere/zotero-better-bibtex/blob/30110a42/content/Preferences/preferences.yaml); [Zettlr reference manager integration](https://docs.zettlr.com/en/guides/reference-manager-integration.html); [Obsidian Citation Links](https://community.obsidian.md/plugins/citation-links)
- **CAYW** (Cite as You Write): `GET http://127.0.0.1:23119/better-bibtex/cayw?format=…`. Browser access blocked since Zotero 5.0.71; `curl`/editor HTTP still works. `probe` returns `ready` without opening the picker. Formats include `pandoc` (`brackets=1` → `[@key]`), `natbib`/`biblatex`, `typst`, `scannable-cite`, `formatted-citation` / `formatted-bibliography` (Quick Copy CSL style), `translate` (run a translator, e.g. `translator=csljson`), `json` (full pick payload including locator/prefix/suffix/suppress-author). Juris-M uses port **24119**. — [Cite as you Write](https://retorque.re/zotero-better-bibtex/citing/cayw/)
- **Pull export**: `http://127.0.0.1:23119/better-bibtex/collection?[collectionID].[format]` (also library export URLs; right-click “Download Better BibTeX export…”). Formats: `bib`/`biblatex`, `bibtex`, `json`/`csljson`, `yaml`/`cslyaml`, `jzon` (debug), or any translator ID. Query flags: `exportNotes`, `useJournalAbbreviation`. Same 5.0.71 browser-block. — [Pull export](https://retorque.re/zotero-better-bibtex/exporting/pull/)
- **JSON-RPC**: `POST http://localhost:23119/better-bibtex/json-rpc`. Methods include `api.ready()`, `item.export(citekeys, translator, libraryID)`, `item.bibliography(citekeys, format, library)`, `item.citationkey(item_keys)`, `item.pandoc_filter(citekeys, asCSL, …)` (tailored for the pandoc zotero filter), `item.search`, `item.attachments`, `autoexport.add`, `collection.scanAUX`. — [JSON-RPC docs](https://retorque.re/zotero-better-bibtex/exporting/json-rpc/)
- Pandoc/Quarto: BBT author explicitly recommends **Better CSL JSON**, not BibTeX, as the bibliography file for pandoc-citeproc because Zotero stores sentence-case titles and BibTeX round-trips through heuristic title-casing. Markdown → live Word/LibreOffice: Lua filter [pandoc/zotero.lua](https://github.com/retorquere/zotero-better-bibtex/blob/master/pandoc/zotero.lua) (`pandoc --lua-filter=zotero.lua`; needs Zotero+BBT running). YAML: `zotero.csl-style`, `zotero.client: zotero|jurism`, `zotero.scannable-cite`, `sorted`. LibreOffice does not read Zotero citations in DOCX (use ODT). Filter talks to BBT HTTP, not `/api/`. — [Markdown/Pandoc](https://retorque.re/zotero-better-bibtex/exporting/pandoc/)
- Quarto citations are Pandoc citations: `[@key]`, `bibliography:` (`.bib` / CSL JSON / etc.), `csl:` path or Zotero style URL, default `cite-method: citeproc`. PDF can switch to `natbib`/`biblatex`. Typst defaults to Typst’s own processor unless `citeproc: true`. — [Quarto Citations](https://quarto.org/docs/authoring/citations.html)

### Inferences
- Paperful’s “park CSL, point at BBT + Quarto” matches the text-toolchain mainstream: drafts hold `[@citekey]`; BBT auto-export or pull/JSON-RPC supplies Better CSL JSON or `.bib`; Quarto/Pandoc restyles via `csl:`.
- Three BBT HTTP surfaces to keep distinct: (1) CAYW picker for *insert*, (2) pull export / auto-export file for *library dump*, (3) JSON-RPC for *citekey-addressed* export (`item.export`, `item.pandoc_filter`). None of these is `http://localhost:23119/api/`.
- For Pandoc-quality CSL-JSON, use BBT’s Better CSL JSON translator, not Zotero’s stock `format=csljson`.

### Gaps
- Exact Better CSL JSON extra fields (`citation-key` vs `id`) were not sampled from a live export in this pass; docs and maintainer comments say objects include citation keys and that `id` in stock Zotero CSL-JSON is not the citekey.
- BBT 8 vs Zotero 8 KeyManager schema change: “read Zotero database instead of BBT database” is documented at README level; the new table/column names were not verified against source.

## zotero-better-bibtex vs zotero-api vs pyzotero for pulling CSL-JSON

### Takeaway
Three different pipes: (A) Zotero Web API `https://api.zotero.org` and the **local** clone `http://localhost:23119/api/` (stock translators, `format=csljson`, no BBT citekeys); (B) BBT HTTP `/better-bibtex/` (citekeys, Better CSL JSON); (C) pyzotero as a Python client of (A), including `local=True`. For Paperful citekey + Quarto workflows, (B) is the right CSL-JSON source; (A)/(C) are right for item CRUD and library search.

### Cited Findings
- Local API: desktop client serves Web API v3 from the local DB at `http://localhost:23119/api/` when Settings → Advanced → “Allow other applications on this computer to communicate with Zotero” is on (else 403). Reads unauthenticated; writes (Zotero 10+) need a locally granted key. User id `0` or the real user id. No rate limits, not paginated by default. Must not be forwarded off-box. — [Zotero Local API](https://www.zotero.org/support/dev/web_api/v3/local_api); [Web API v3 basics](https://www.zotero.org/support/dev/web_api/v3/basics)
- Stock item export formats (usable as `format`, `include`, or Atom `content`): `bibtex`, `biblatex`, `csljson`, `ris`, `mods`, etc. `format=bib` is *formatted XHTML bibliography* (citeproc, max 150 items), not CSL-JSON. `include=citation` / `include=bib` with `style=` returns HTML snippets. — [Web API v3 basics, Item Export Formats](https://www.zotero.org/support/dev/web_api/v3/basics)
- Web API `format=csljson` wraps items in `{"items":[…]}`, uses an internal `id` (library id + item key), and historically omitted CSL `citation-key` because that field was a BBT Extra convention, not a Zotero field (this is changing with Zotero 8 native keys; the 2022 bug report predates that). dstillman: “the `id` is a GUID, and there's no reason to expect it to be the citation key.” — [dataserver#119](https://github.com/zotero/dataserver/issues/119)
- pyzotero ([urschrei/pyzotero](https://github.com/urschrei/pyzotero), Blue Oak 1.0.0, v1.17.0): `Zotero(library_id, library_type, api_key)` or `Zotero("0", "user", local=True)`. `content='csljson'` is parsed to a list of dicts; other export formats return strings; `format='bibtex'` returns a `BibTeX` object with `.text` / `.entries`. Optional CLI extra `pyzotero[cli]`. Local writes need `authorize`. — [pyzotero docs](https://pyzotero.readthedocs.io/en/stable/); [PyPI pyzotero](https://pypi.org/project/pyzotero/); [LICENSE.md](https://github.com/urschrei/pyzotero/blob/main/LICENSE.md)
- BBT pull: `…/better-bibtex/collection?/0/COLLECTIONID.csljson` or library JSON; objects include citation keys. JSON-RPC `item.export(citekeys, "csljson"|"json"|translator GUID)`. Maintainer: “When working with Zotero you should always use CSL where you can.” — [Pull export](https://retorque.re/zotero-better-bibtex/exporting/pull/); [BBT discussion #3163](https://github.com/retorquere/zotero-better-bibtex/discussions/3163)

### Inferences
- Mapping for Paperful:
  - Library browse / PDF / notes / write items → pyzotero `local=True` against `/api/`.
  - Citekeys, Better CSL JSON, CAYW insert, pandoc live fields → BBT `/better-bibtex/`.
  - Remote group libraries when Zotero is not running → Web API + API key (stock CSL-JSON, weaker citekey story unless Zotero 8 keys sync into Extra/native field and the translator emits them).
- Do not treat “zotero-api” as a separate Python package name in this research; the documented surfaces are the official Web/Local HTTP API. A PyPI project named `zotero-api` was not used as a source here.

### Gaps
- Whether Zotero 8 native citation keys now appear in stock `/api/?format=csljson` as `citation-key` was not verified against a live 8.x client (BBT README says keys moved into a native field and sync; stock translator behavior is unconfirmed).
- Byte-level differences between local API and Web API CSL-JSON (dataserver#119 was Web vs *desktop export*, not local `/api/`).

## RTF Scan / ODF scan: marker in, formatted out — a pattern Paperful could copy for markdown drafts?

### Takeaway
Yes as a *pipeline shape* (plain markers in the draft → resolver binds them to library items → citeproc emits formatted output or live fields), but **not** by copying RTF Scan’s `{Smith, 2009}` syntax. That format is ambiguous and needs a verify UI. For markdown, the ecosystem already standardized on Pandoc `[@citekey]` (unique, git-friendly) or ODF-Scan’s URI-bearing Scannable Cite. Paperful should keep citekeys in drafts and resolve at export.

### Cited Findings
- Built-in **RTF Scan** (Tools → RTF Scan): author writes `{Smith, 2009}`, `{Smith et al., 2009}`, `{Smith, "Title", 2009}`, clusters with `;`, `{Bibliography}` pin. Zotero maps markers, shows a Verify Cited Items screen for ambiguous hits, then writes a new RTF with formatted citations + bibliography for a chosen style. Footnote styles only work in a real word processor. Docs themselves point to RTF/ODF-Scan as “more robust.” — [RTF Scan](https://www.zotero.org/support/rtf_scan)
- **ODF/DOCX Scan** plugin: plain-text markers → live Zotero citations in `.odt`/`.docx`. Two marker languages: (1) Scannable Cite `{prefix | Author, (year) | locator | suffix |zu:LIBID:ITEMKEY}` with suppress-author via `-` on the author field; adjacent markers merge into one cluster; (2) Pandoc `[@citekey]` using Zotero’s Citation Key field. After scan, open in LibreOffice/Word, Set Document Preferences, Refresh. Aimed at Scrivener and other processors without a Zotero plugin. — [ODF/DOCX Scan overview](http://zotero-odf-scan.github.io/zotero-odf-scan/)
- Markdown practice: Quick Copy Scannable Cite into `.md`, Pandoc to `.odt`, then ODF Scan “ODF (to citations)”. That is a *scan* path, not restyle-in-markdown. — [Simon Coll, references in Markdown](https://www.simondcoll.com/blog/references-markdown-zotero/)
- BBT CAYW can emit `format=scannable-cite` or `format=pandoc`. BBT `zotero.lua` skips the scan plugin: it resolves `[@key]` via BBT HTTP and writes live fields directly. — [CAYW](https://retorque.re/zotero-better-bibtex/citing/cayw/); [Markdown/Pandoc](https://retorque.re/zotero-better-bibtex/exporting/pandoc/)

### Inferences
- Copy for Paperful markdown drafts: **stable unique keys in source**, not fuzzy author-year. `[@key]` is already Quarto’s language. Optional richer markers (locator, prefix, suffix, suppress-author) are already in Pandoc citation syntax (`[see @key, p. 12]`, `[-@key]`).
- If Paperful later needs Word with *live* Zotero fields, prefer `zotero.lua` or writing `ADDIN` fields over reimplementing RTF Scan.
- RTF Scan’s verify-UI is the honest cost of non-unique markers; Paperful should not reintroduce that class of ambiguity.

### Gaps
- Current maintenance status of ODF/DOCX Scan vs Zotero 7/8 was not independently verified beyond the project site still describing `.xpi` install.
- Whether Scannable Cite `zu:LIBID:ITEMKEY` still matches Zotero 8 library ids was not tested.

## Zotero 7 citationProcessor / citeproc-js location in the zotero client source

### Takeaway
There is no public module literally named `citationProcessor.js`. The bundled engine is **citeproc-js**, vendored at `chrome/content/zotero/xpcom/citeproc.js`. The integrator wrappers are `chrome/content/zotero/xpcom/cite.js` (`Zotero.Cite.System`) and `chrome/content/zotero/xpcom/style.js` (`Zotero.Styles` / `Zotero.Style`). Word-processor orchestration lives in `xpcom/integration.js`. An optional Rust engine (`citeproc-rs`) exists but as of 2026 is obsolete and should not be enabled.

### Cited Findings
- Zotero client source: [github.com/zotero/zotero](https://github.com/zotero/zotero). License: **AGPLv3** except where files say otherwise. Third-party citeproc-js listed at [github.com/juris-m/citeproc-js](https://github.com/juris-m/citeproc-js); CSL styles/locales are separate repos. — [Zotero Source Code](https://www.zotero.org/support/dev/source_code)
- Historical updates write citeproc-js into `chrome/content/zotero/xpcom/citeproc.js` (e.g. update to 1.4.63). — [commit 9ce8855](https://github.com/zotero/zotero/commit/9ce8855fa4d2363d1cb68cd330186e7327c63bbe)
- Architecture map (generated from the tree): default engine citeproc-js; `Zotero.Cite.System` supplies `retrieveItem` / locale callbacks (`cite.js`); `Zotero.Style` caches engines keyed by locale/output format/abbreviations (`style.js`); word-processor field I/O in `integration.js`; RTF Scan UI in `chrome/content/zotero/rtfScan.js`; Quick Copy in `xpcom/quickCopy.js`; local HTTP API in `xpcom/server/server_localAPI.js`. Optional `cite.useCiteprocRs` initializes citeproc-rs. — [DeepWiki: Citation Processing and Styles](https://deepwiki.com/zotero/zotero/5.2-citation-processing-and-styles)
- citeproc-js is Frank Bennett’s processor; CSL-M mode is the Juris-M extension set; the README still states it drives word-processor integration in Zotero and (historically) Mendeley. Built artifacts: `citeproc.js`, `citeproc_commonjs.js`; sources in `src/`. — [Juris-M/citeproc-js](https://github.com/Juris-M/citeproc-js)
- `extensions.zotero.cite.useCiteprocRs`: dstillman (31 Aug 2026, Zotero 10.0.1) said the pref “hasn’t been touched in years and is no longer being developed or tested” and will be removed; users who enabled it got “style does not appear to be valid.” [zotero/citeproc-rs](https://github.com/zotero/citeproc-rs/) is archived. — [Zotero Forums, Aug 2026](https://forums.zotero.org/discussion/133515/the-style-you-have-selected-does-not-appear-to-be-valid); [forums May 2025](https://forums.zotero.org/discussion/124469/differences-between-zotero-citation-processor-and-pandoc-citeproc)
- Privileged JS API for Quick Copy formatted bibliographies: `Zotero.QuickCopy.getContentFromItems(items, format)` — not a substitute for document-level citeproc (no cluster state). Docs explicitly say RTF Scan source is a place to look for citation-management code. — [Zotero JavaScript API](https://www.zotero.org/support/dev/client_coding/javascript_api)

### Inferences
- Paperful should **not** vendor `citeproc.js` from the Zotero tree (AGPL). Independent citeproc-js is a separate license (“Other” on GitHub; treat as needing a license read before bundling). For Python, `citeproc-py` is BSD-2-Clause-Views. For the parked-CSL strategy, skip in-process CSL entirely and use Quarto/Pandoc citeproc.
- “citationProcessor” in informal talk maps to `Zotero.Style` + citeproc-js, invoked from `integration.js` during Refresh.

### Gaps
- Live `citeproc.js` version string on current `main` was not grepped in a clone (DeepWiki still mentioned 1.4.61; commit history shows 1.4.63 in 2023).
- Full license text of Juris-M/citeproc-js (SPDX “Other”) was not opened.

## Python projects that already wrap Zotero+CSL (zotero-cli, pyzotero, qnotero, papis, zotero-mdnotes)

### Takeaway
pyzotero is the maintained Python client for Web/Local API (export formats including `csljson`/`bibtex`, but not BBT citekeys). papis (GPL-3) is the only mature Python bibliography manager that both imports Zotero and runs a CSL exporter (`citeproc-py`). qnotero and zotero-mdnotes do not implement CSL restyle. A newer `zotero-cli` (`zotero-command-line` on PyPI) can emit a CSL-styled bibliography via the Web API / sqlite, still not a document processor.

### Cited Findings
- **pyzotero** — API wrapper, Blue Oak 1.0.0, Python ≥3.10. Local API, CSL-JSON as dicts, BibTeX object, optional CLI/MCP. Does not embed a CSL processor for document restyle. — [urschrei/pyzotero](https://github.com/urschrei/pyzotero); [docs](https://pyzotero.readthedocs.io/en/stable/)
- **papis** — GPL-3.0-or-later. v0.15.0 (tag dated 2026-02-08) requires citeproc-py for CSL export: `csl-style` / `csl-formatter` config; `papis --set csl-style harvard1 export --format csl`. **papis-zotero** imports from `zotero.sqlite` (`papis zotero import --from-sql-folder`) or Zotero BibTeX. That is library import + citeproc on papis’s own DB, not live Zotero document fields. — [papis/papis](https://github.com/papis/papis); [v0.15.0 notes](https://github.com/papis/papis/releases/tag/v0.15.0); [papis-zotero](https://github.com/papis/papis-zotero); [papis configuration](https://papis.readthedocs.io/en/latest/configuration.html)
- **citeproc-py** — BSD-2-Clause-Views, CSL 1.0.2 aim, outputs plain/html/rst. API still major 0. — [citeproc-py on PyPI](https://pypi.org/project/citeproc-py/)
- **qnotero** — GPL-3, PyQt tray search over local Zotero, open PDF/URL, copy DOI/title/authors/abstract. Not a CSL/document tool. Original [smathot/qnotero](https://github.com/smathot/qnotero) archived; fork [ealbiter/qnotero](https://github.com/ealbiter/qnotero) last Snap update 2023. — [qnotero site](https://ealbiter.github.io/qnotero/)
- **zotero-mdnotes** — GPL-3, [argenos/zotero-mdnotes](https://github.com/argenos/zotero-mdnotes/), **archived**, explicitly incompatible with Zotero 7; author recommends Obsidian Zotero Integration. Exports metadata/notes as markdown, not CSL clusters. Better BibTeX listed as a recommended companion.
- **zotero-command-line** (CLI name `zotero-cli`; PyPI name is not the old unused `zotero-cli`) — MIT, Python ≥3.11. Web API plus `--offline` sqlite. Can export collections as BibTeX/RIS/Markdown or “formatted bibliography in any CSL style.” Not a Word-field writer. — [PyPI zotero-command-line](https://pypi.org/project/zotero-command-line/)
- Privileged in-client JS (not Python) remains the only first-party way to call `Zotero.QuickCopy` / `Zotero.Styles` directly. — [JavaScript API](https://www.zotero.org/support/dev/client_coding/javascript_api)

### Inferences
- Closest Python reuse for Paperful: pyzotero for local library I/O + BBT HTTP for citekeys/CSL-JSON + Quarto for restyle. papis+citeproc-py is the alternative if Paperful ever wants in-process CSL without AGPL (accept GPL-3 if copying papis; citeproc-py alone is BSD).
- Do not depend on qnotero or mdnotes for citation architecture.

### Gaps
- The older PyPI package actually named `zotero-cli` (unrelated, abandoned) was not audited.
- papis CSL exporter coverage vs citeproc-js (legal styles, locators, note styles) is acknowledged as incomplete in the v0.15 notes (“Not all styles are supported”).

## LibreOffice, Google Docs, Juris-M, Mendeley, Papers — restyle patterns beside Word

### Takeaway
Every GUI citation manager that can restyle a document stores a **cluster object + style id** in whatever bookmark/field primitive the host editor provides, then re-runs a CSL processor. Markdown/Quarto instead stores **citekeys** and restyles at compile time. Juris-M is a Zotero fork on port 24119 with CSL-M. Mendeley and ReadCube Papers/SmartCite are CSL consumers with their own Word add-ins, not Zotero-field compatible.

### Cited Findings
- LibreOffice: ReferenceMarks default; Bookmarks for Word sharing; same Refresh/Document Preferences model as Word. — [LibreOffice plugin](https://www.zotero.org/support/libreoffice_writer_plugin_usage/)
- Google Docs: NamedRange sharding; Connector + Apps Script backend; not a public insert API. — [zotero-google-docs-integration](https://github.com/zotero/zotero-google-docs-integration/)
- Juris-M: fork of Zotero for legal/multilingual citations; HTTP port 24119; CSL-M styles (IndigoBook, OSCOLA, McGill, etc.). BBT supports it “in principle.” — [Juris-M/zotero](https://github.com/Juris-M/zotero); [port commit](https://github.com/Juris-M/zotero/commit/d28d53540a3865dd700221b19d1852839ef19147); [CSL-M styles](https://juris-m.github.io/styles/); [CAYW footnote](https://retorque.re/zotero-better-bibtex/citing/cayw/)
- Mendeley Cite: restyle = pick CSL in the Cite panel → Update citation style; custom styles via Mendeley CSL Editor. Older Desktop Word plugin embedded the shared CSL citation JSON. Schema-mismatch errors appear when field schema versions diverge. — [Mendeley Cite style guide](https://sdungan.github.io/mendeleycitehelp/guide/setstyle.html); [CSL discourse](https://discourse.citationstyles.org/t/embedded-csl-fields-in-mendeley-word-oo-documents/968); [Superuser schema error](https://superuser.com/questions/1264493/mendeley-word-plugin-pops-up-with-issue-on-csl-citation-schema)
- ReadCube Papers **SmartCite**: Office/Google add-in, CSL repository styles, Upload Style for custom `.csl`, Update Bibliography to restyle. Not Zotero field codes. — [MWU SmartCite guide](https://library.midwestern.edu/papers/smartcite); [ReadCube: styles in SmartCite](https://readcubesupport.freshdesk.com/support/solutions/articles/30000024601-what-citation-styles-are-available-in-smartcite-)

### Inferences
- Paperful should not try to be wire-compatible with Mendeley/SmartCite fields. Interop with Zotero users is either (live `ADDIN` fields) or (Pandoc citekeys + Better CSL JSON).
- Juris-M support, if ever needed, is “same APIs, port 24119, CSL-M styles, BBT `client: jurism`.”

### Gaps
- SmartCite’s on-disk Word field payload format is not publicly specified in the sources opened here (likely proprietary content controls, not `ADDIN ZOTERO_ITEM`).
- Mendeley Cite (cloud add-in) vs Mendeley Desktop plugin field compatibility in 2026 was not re-verified.

## Obsidian / Logseq / vscode-citation / pandoc-zotero filters

### Takeaway
Markdown tools almost never store CSL clusters. They insert Pandoc citekeys via CAYW or fuzzy search over a BBT-exported `.bib`/CSL-JSON file (Zotero need not be running after export), then restyle with Pandoc/Quarto. The live-Zotero exception is BBT’s `zotero.lua`. There is no single canonical package named `vscode-citation`; the maintained Zotero picker is mblode’s Citation Picker (CAYW).

### Cited Findings
- Obsidian **Citations** (classic): watch BBT auto-exported `.bib`, hotkey fuzzy insert `[@key]`. Same keys as Quarto. — [alkvi, 2025-09-23](https://alkvi.github.io/blog/2025/obsidian-pandoc-zotero/)
- Obsidian **Citation Links**: desktop-only; folder of Better CSL JSON files; Zotero not required at render time; MIT; bundles citeproc-js for in-app rendering. — [Citation Links](https://community.obsidian.md/plugins/citation-links)
- Obsidian **Citation Extended**: MIT; sources include `.bib`, CSL-JSON, Hayagriva YAML, BBT pull-export, **and Zotero 7+ local API without BBT** (native citation keys, groups, collections); inserts Pandoc citations; annotation import via `zotero://`. — [Citation Extended](https://community.obsidian.md/plugins/citation-extended)
- Logseq **logseq-citation-manager**: local `.bib` (optionally Better CSL JSON); BBT “Keep updated”; templates for literature notes; not a CSL restyler. — [sawhney17/logseq-citation-manager](https://github.com/sawhney17/logseq-citation-manager/)
- VS Code **Citation Picker for Zotero** ([mblode/vscode-zotero](https://github.com/mblode/vscode-zotero), MIT): default URL `http://127.0.0.1:23119/better-bibtex/cayw?format=pandoc`; formats pandoc/biblatex/natbib/typst/formatted-*; Juris-M port 24119. This is the CAYW editor pattern.
- VS Code **PandocCiter** ([notZaki/PandocCiter](https://github.com/notZaki/PandocCiter), MIT): `@` autocomplete from YAML `bibliography:` `.bib` files — no Zotero process. Marketplace “Pandoc Citation Preview” uses citation-js on `.bib`/CSL-JSON in the Markdown preview. — [Pandoc Citation Preview](https://marketplace.visualstudio.com/items?itemName=ncukondo.vscode-pandoc-citation-preview)
- pandoc-zotero filter: BBT `pandoc/zotero.lua` fetches citekeys through JSON-RPC/`item.pandoc_filter`, writes live fields. Requires running Zotero+BBT. Do not combine with `--citeproc` on that export path. — [zotero.lua](https://github.com/retorquere/zotero-better-bibtex/blob/master/pandoc/zotero.lua); [BBT Pandoc docs](https://retorque.re/zotero-better-bibtex/exporting/pandoc/)

### Inferences
- Two editor patterns Paperful can copy:
  1. **File-watch bibliography** (Obsidian/Zettlr/PandocCiter): BBT auto-export Better CSL JSON, insert `[@key]`, restyle in Quarto. Zotero can be down while writing.
  2. **CAYW insert** (vscode-zotero, vim snippets): Zotero must be up for insert only.
- In-app preview (Citation Links bundling citeproc-js) is optional sugar; Paperful can keep preview as Quarto render.
- “vscode-citation” as a search term does not resolve to one official Zotero plugin; treat mblode.zotero + PandocCiter as the 2026 pair.

### Gaps
- Logseq ZotLit vs logseq-citation-manager feature overlap was only seen in secondary roundups ([zubairkhalid.com 2026](https://www.zubairkhalid.com/blog/research-skills/the-7-best-plugins-for-connecting-zotero-with-note-taking-apps-in-2025)); ZotLit’s repo was not opened.

## License and reuse constraints for Paperful

### Takeaway
Talk to Zotero over HTTP. Do not copy client/plugin source. Prefer MIT BBT protocols and Pandoc citekeys. If Paperful ever ships a CSL engine, use citeproc-py or call Pandoc—not Zotero’s AGPL tree.

### Cited Findings
- Zotero client and Word Windows integration: AGPLv3. Trademark on the name. — [Source code licensing](https://www.zotero.org/support/dev/source_code); [Word integration COPYING](https://github.com/zotero/zotero-word-for-windows-integration/blob/main/COPYING)
- BBT: MIT. — [BBT repo](https://github.com/retorquere/zotero-better-bibtex/)
- pyzotero: Blue Oak 1.0.0 (permissive, formerly MIT). — [pyzotero LICENSE](https://github.com/urschrei/pyzotero/blob/main/LICENSE.md)
- papis: GPL-3.0-or-later. citeproc-py: BSD-2-Clause-Views. — [papis LICENSE](https://github.com/papis/papis/blob/main/LICENSE); [citeproc-py LICENSE](https://github.com/citeproc-py/citeproc-py/blob/master/LICENSE)
- Local `/api/` and `/better-bibtex/` are loopback services; Zotero docs forbid exposing 23119. — [Local API](https://www.zotero.org/support/dev/web_api/v3/local_api)

### Inferences
- Safe Paperful architecture (matches current “park CSL” choice):
  1. pyzotero `local=True` for items/PDFs/notes.
  2. BBT auto-export or JSON-RPC for Better CSL JSON / `.bib`.
  3. Manuscript citations as Pandoc/Quarto `[@key]` (locator/prefix in Pandoc syntax).
  4. Restyle = change `csl:` in Quarto, not a Paperful citeproc.
  5. Optional later: CAYW for interactive insert; `zotero.lua` or `ADDIN` fields only if users demand live Word+Zotero.
- Unsafe: forking `integration.js` / `citeproc.js` from zotero/zotero; scraping Word COM; implementing RTF `{Author, year}` as the draft language.

### Gaps
- Paperful’s own license vs AGPL network-use (if a future hosted service wrapped a modified Zotero) is a legal question, not answered here.
