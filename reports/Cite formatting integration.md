# Cite formatting can sit on factory first, then a thin cite verb

2026-11-28

This is an integration assessment, not a ship decision. It sits beside [Citation styles.md](file:///Users/89298/Documents/paperful/reports/Citation%20styles.md) (what exists, which processors, licenses) and [Factory verb design plan.md](file:///Users/89298/Documents/paperful/reports/Factory%20verb%20design%20plan.md) (what `factory` would write). Roadmap still parks CSL until testers ask. If that park lifts, **do not grow a Word plugin**. Cover “fully featured” as two products that share one engine:

1. **Phase 1, machine-facing.** The planned `factory` verb emits a working paper whose in-text cites and bibliography already match a style the operator named once. The operator never sees citeproc, Pandoc, Better BibTeX ports, or style XML. Plumbing is config, doctor, and files under `state/factory/<id>/`.
2. **Phase 2, user-facing.** A small `cite` verb plus one Advanced workbench page, covering the high-leverage moves that Zotero Word, Better BibTeX, and markdown editors actually use: pick a style, insert a key, restyle a draft you already have, dump CSL-JSON. Not a visual CSL editor, not COM field codes, not 10,000 bundled styles.

“Fully featured” here means **deterministic restyle of a manuscript that still traces to held keys**. It does not mean matching every Zotero Word button, CSL-M legal layout, or editor.citationstyles.org. Those stay out.

## Verdict

| Question | Answer |
| --- | --- |
| Can factory show APA/Vancouver without a style UI? | Yes, if style is a silent input (prompt token, `[factory].csl`, or a local `.csl`) and citeproc runs **once after** the finishing loop |
| Can the writer emit `(Smith, 2020)` as it drafts? | No. Canonical markers must survive rewrite, claim-check, and the tell loop. Format last |
| Native Python citeproc as the engine? | No. citeproc-py is not Zotero-class. Phase 1 should subprocess **Pandoc `--citeproc`** (Haskell citeproc, BSD library / GPL binary). Zotero-identical clusters are a later, licensed Node path |
| Same engine for phase 2? | Yes. CLI/GUI must call the same render helper factory uses. Two processors would diverge |
| Zotero Word feature parity in phase 2? | No. Cover markdown `[@key]` restyle, insert, and dump. Leave live `ADDIN` fields and Unlink to Zotero |
| Does this unpark the roadmap by itself? | Phase 1 is the first honest unpark: apply, not lint. Phase 2 is optional surface. Vale packs stay lint |

## Constraint from this tree

Factory already specifies a marker that is a **trace**, not a style ([Factory verb design plan.md](file:///Users/89298/Documents/paperful/reports/Factory%20verb%20design%20plan.md)):

- A kept sentence ends with a marker that resolves to a retrieved passage: **item key plus page**, or `abstract` when there is no PDF.
- `draft.md` currently: markdown headings, kept paragraphs, a references list from `record.json` (author, year, title, DOI, item key). **CSL stays parked.** A human restyles in Better BibTeX later.
- Finishing must not invent keys. The tell loop keeps a copy only when **citation markers still resolve**. Rewrite `cites_ok` already freezes `\cite{…}` and `[@key]` ([paperful/rewrite_grounding.py](file:///Users/89298/Documents/paperful/paperful/rewrite_grounding.py)).
- `cite_insert` is `grounded`: stuff may add one quoted sentence from an allowed key; similarity without a quote stays in the pack.
- Unread / public-metadata works sit under “Not read” and do not get page cites.
- `config check` rejects `[factory]` until it is in `KNOWN_SECTIONS`. A style key belongs there, next to `cite_insert`, not as a hidden default in the prompt.

If formatted APA is written **during** `write.py` or **before** rewrite, every later pass that looks for `[@key]` or an item key will see `(Smith, 2020)` and either fail closed or treat the surname as a new key. That is the integration bug this plan exists to avoid.

Hosted writers (Jenni, SciSpace) restyle a vendor bibliography in the editor. Paperful’s honesty bar is the opposite: the key must already be in `-C`, the passage on disk, then a processor paints the string. Style is paint. The locator is the claim.

## Shared engine (both phases)

One helper, call it `paperful.cite_render` in spirit (module name is not a ship ticket). Inputs and outputs stay files. No GUI in this layer.

| Piece | What to use | Why |
| --- | --- | --- |
| Canonical draft | Markdown with Pandoc cites: `[see @Citekey, p. 12]` / `[-@Citekey]` | Already what `cites_ok` freezes; git-friendly; Quarto-native |
| Bibliography data | CSL-JSON array whose `id` (or explicit `citation-key`) matches those keys | Better CSL JSON from BBT, or a Paperful mapper from `record.json` + `api.zotero.org/schema` `csl`. Do not start from `export`’s `LastYear_n` BibTeX |
| Style | CSL 1.0.2 file: local path, or slug fetched from `https://www.zotero.org/styles/<slug>` plus independent-parent and `locales-xx-XX.xml` | Pin `v1.0.2`. Do not vendor the full CC BY-SA tree. Credit citationstyles.org in docs/UI copy |
| Processor | `pandoc -t markdown -s -C --bibliography=refs.json --csl=style.csl` on a **copy** | Production 1.0.2 path already in the ecosystem report. `--citeproc` disables writing citation syntax: formatted output is display, not round-trip |
| Fail closed | Pandoc missing, style 404, dependent parent unresolved, key not in JSON | Record in `notes.md` / doctor amber. Still write the canonical `[@key]` draft. Never LLM-restyle |
| Vale | Second pass on the **display** copy if a house pack is on | Family lint (numbered vs author–year), not a formatter |

**Key identity.** Factory’s writer thinks in Zotero **item keys**. Pandoc thinks in bibliography **ids**. Phase 1 must pick one public id and map:

1. Prefer Better BibTeX JSON-RPC / pull **Better CSL JSON** when Zotero+BBT is up (citekeys, sentence-case titles).
2. Else map `record.json` through Zotero `schema.json` `csl`, set `id` to a stable slug (item key is acceptable if every `[@…]` uses that same slug). Document that it will not match the user’s Quarto keys until BBT is in the loop.
3. Never assume stock `/api/?format=csljson` `id` is the Better BibTeX citekey.

**Citekey vs item key in the factory marker.** The factory plan’s “item key plus page” is the support trace (`2WZ8G7GW`, p. 14). Display APA should not print the item key. Canonical markdown can carry both: `[see @Smith2020, p. 14]` in the sentence, and a sidecar `cites.jsonl` row `{item_key, citekey, pages, doi}` so claim-check and stuff still join on the library. If citekeys are unavailable, `[@2WZ8G7GW]` is legal Pandoc and ugly APA; that is honest.

**Display vs source.** Always keep:

```text
state/factory/<id>/paper/draft.md          # canonical [@key] + locators; finishing loop reads/writes this
state/factory/<id>/paper/refs.json         # CSL-JSON for cited keys only
state/factory/<id>/paper/style.csl         # resolved independent style (cached)
state/factory/<id>/paper/draft.styled.md   # citeproc output the human opens
state/factory/<id>/paper/cites.jsonl       # item_key ↔ citekey ↔ pages
```

`draft.md` remains the file rewrite and claim-check see. `draft.styled.md` is what “the draft paper in APA” means. The factory banner on both files says the styled copy is generated; editing it without Refresh (phase 2) freezes punctuation the way a manual Word-field edit does.

Pandoc on PATH is the same class of optional binary as Vale. `doctor` already ambers missing extras. Add a cite/Pandoc row. Missing Pandoc is not a factory abort if the canonical draft exists; it is `citeproc_skipped` in `notes.md`.

Do not embed citeproc-js in phase 1 (CPAL/AGPL review, Node runtime). Do not use citeproc-py as the restyle oracle. Do not call `makeCitationCluster`. Legal/bilingual CSL-M stays “use Zotero”.

## Phase 1 — factory paints, operator does not plumb

### Where the style comes from (no picker)

The operator already types a factory prompt and may have a `[factory]` table. Style is one more silent field, resolved in this order (first win):

1. CLI `--csl PATH` or `--style apa` on `factory` / `factory continue` (power users; still not a GUI).
2. `[factory].csl` — path to a `.csl` file — or `[factory].style` — Zotero slug (`apa`, `vancouver`, `elsevier-harvard`, a Marine Policy numbered style).
3. A token in the prompt the option validator already understands, e.g. a venue the framing named. If the prompt says “Journal of Cleaner Production”, map to a **known slug table** in config (small, operator-edited), not to a guessed download.
4. Default: **do not silently pick Chicago**. If nothing is set, skip citeproc, leave `[@key]` + the `record.json` references list (today’s parked behaviour), and say so in the draft banner.

A prompt cannot set `[factory].enabled`; it also cannot download an arbitrary URL as a style. Only slugs from the Zotero catalog or a local path. `config check` rejects unknown `[factory]` keys and `plots = true` as today; add `style` / `csl` to that table.

Workbench: factory is planned as CLI-first; GUI after the verb exists. Phase 1 must not wait on a style dropdown. If `/factory` ships later, a single optional “Citation style” field on the option-continue screen is still phase 1 (one string, no preview of XML).

### Where citeproc sits on the factory clock

Insert **after** the finishing gamut that must see markers, **before** the human is handed the folder.

| Stage (existing plan) | Marker form | Citeproc? |
| --- | --- | --- |
| `write.py` one section at a time | Canonical `[@citekey, p. N]` plus `cites.jsonl` | No |
| Grounded `stuff` insert | Same | No |
| `ask --claim-check` | Joins via sidecar / keys | No |
| `peer-review --file` / Vale / rewrite / sanitizer / tell loop | Must keep `[@key]` | No |
| **New: `cite_render`** | Reads `draft.md` + `refs.json` + `style.csl` | Yes, onto `draft.styled.md` only |
| Pack listing | Banner: styled copy, engine, style id, Pandoc version | — |

If the tell loop reverts, re-run render on the kept canonical file. Do not render twice into the same path without replacing.

`refs.json` is cited keys only, plus any `nocite` the plan does not have (factory has no minimum cite count). Uncited library items must not enter the JSON: they still participate in CSL disambiguation if present, which would change `2020a` suffixes for papers the draft did not cite.

### What the operator sees

They asked for a JMLC-shaped paper, or they set `style = "emerald-harvard"` once. They open `draft.styled.md` (and later a tracked copy of that file if rewrite outputs are re-applied after render — prefer: rewrite on canonical, render last, so tracked Word is optional and **styled** only as a download). They do not run `pandoc`. They do not choose citeproc vs natbib. They do not install a CSL editor.

Honesty lines that must stay on the styled file:

- Machine-written from held passages; not a submission.
- Style id and whether the engine was Pandoc citeproc (and that it will not match Zotero Word on CSL-M).
- Abstract-only cites and “Not read” still labelled; they are not dressed up as page cites.
- Retracted keys: comments, never deleted, including in the bibliography.

### How full is phase 1 relative to Zotero?

| Zotero / plugin behaviour | Phase 1 |
| --- | --- |
| In-text + bibliography in the chosen CSL | Yes, on the styled copy |
| Restyle by changing Document Preferences | No. Re-run factory finish or phase 2 `cite render` |
| Locator, prefix, suppress-author | Yes if the writer emits Pandoc syntax (`p. `, `see`, `-@`) |
| Disambiguation, collapsing, `et al.` | As good as Pandoc’s citeproc (not citeproc-js) |
| Ibid. / note styles | Fragile in markdown; prefer author–date and numbered for factory venues |
| Live Word Refresh when the library changes | No |
| Insert extra cite from picker | No (stuff remains grounded insert) |
| Custom `.csl` macros | Only if the operator pointed `[factory].csl` at a file |

That is enough for “the factory draft looks like the journal’s cites.” It is not a reference manager.

### Implementation sketch (modules, not a ticket pile)

- Extend `[factory]` with `style` / `csl` / `citeproc` (`pandoc` \| `off`). Default `citeproc = pandoc` only when style is set.
- `factory/write.py`: emit Pandoc cites from `cites.jsonl`, not `[Surname Year]` and not raw item keys in the visible sentence if a citekey exists.
- `factory/finish.py`: last step `cite_render`; skip recorded.
- Shared `cite_render(draft, refs, csl) -> styled`.
- `export` growth can wait for phase 2, but phase 1 still needs **cited-key CSL-JSON**. Prefer BBT when present; else a mapper next to `interop/bibtex.py` (CSL-JSON writer, not a new APA printer).
- Tests: golden `draft.md` + tiny `refs.json` + `apa.csl` fixture (CC BY-SA, attributed) → snapshot of styled markdown. A second style (`vancouver`) proves restyle without rewriting `write.py`. Pandoc missing → skip + `citeproc_skipped`. Rewrite on canonical must not see `(Author, year)` as a new key.

`paperful all` stays out of this path. Factory does not inherit `apply = true`.

## Phase 2 — a minimal cite surface, not a plugin clone

Phase 2 starts only if testers use the styled factory output and then ask to restyle **their own** drafts, insert keys, or dump CSL-JSON without Quarto. It reuses `cite_render`. It does not add a second engine.

### What existing plugins actually do (the feature list to cover)

Compressed from the ecosystem notes. Phase 2 aims at the **markdown/Quarto cluster**, not the Word COM cluster.

| Capability | Where it lives today | Leverage for Paperful users |
| --- | --- | --- |
| Change style and Refresh | Zotero Word Document Preferences | High — restyle `draft.md` they already have |
| Insert citation with locator | Word picker; BBT CAYW `format=pandoc`; vscode-zotero | High — one insert that writes `[@key]` |
| Bibliography file that Pandoc understands | BBT Better CSL JSON auto-export / pull | High — `export --format csljson` |
| Citekeys | BBT / Zotero 8 native keys | High — without this, factory keys are ugly |
| Scan `{Author, year}` | Zotero RTF Scan | Low — ambiguous; do not copy |
| Unlink fields | Word Unlink | Low — no fields in markdown |
| Switch Word ↔ LibreOffice | Official transfer tool | Out — AGPL, not our file types |
| Visual CSL editor | editor.citationstyles.org | Out — not this product |
| `zotero.lua` live Word from markdown | BBT Lua filter | Optional later; must not mix with `--citeproc` |
| Validate / compile `.csl` | RNC, citationberg | Low until testers author styles |

### CLI: one verb, four subcommands

Name: `paperful cite`. Not a second `export`. Fail closed without Pandoc where render is requested. `--dry-run` prints the plan.

| Subcommand | Job | Maps to plugin |
| --- | --- | --- |
| `cite export` | Scoped library or `-C` → `refs.json` (Better CSL JSON if BBT answers; else mapped CSL-JSON). Optional `--keys` from a draft scan | BBT pull / JSON-RPC `item.export` |
| `cite style` | `get SLUG` caches independent `.csl` + parent + locale under `state/csl/`. `show` prints id and title. No `edit` | Zotero style URL fetch; not the 10k repo in-tree |
| `cite render --file draft.md --style apa` | Writes `draft.styled.md` (default) or `--in-place` only with `--backup`. Never overwrites without an explicit flag | Document Preferences + Refresh |
| `cite insert` | If BBT `cayw?format=pandoc` is ready, print `[@key]` (locator in the picker). Else search the scoped library and print a key. Does not open Word | CAYW / vscode-zotero |

Out of phase 2 CLI: `cite unlink`, `cite compile-csl`, `cite word-fields`, `cite rtf-scan`, a style marketplace, natbib/biblatex emitters (`--natbib` is a LaTeX hand-off, not a formatter).

`export` gains `csljson` as a format alias that calls the same exporter, so MCP `export` can return CSL-JSON without a new MCP write tool. Factory phase 1 can call that exporter internally without exposing `cite` yet. **Phase 2 is when humans get the flags.**

### GUI: one Advanced page

Default nav stays Wanted / Discover / Ask. Advanced already has Peer review, Suggest edits, Stuff ([docs/gui.md](file:///Users/89298/Documents/paperful/docs/gui.md)). Add **Cites** (or a strip on Suggest edits — worse; restyle is not apply-from-peer-review).

Minimal page:

1. File picker (same upload pattern as peer-review `--file`).
2. Style: slug search against cached `styles.json` plus “local `.csl`”.
3. Render → download `draft.styled.md` (and optional `tracked.docx` of the **styled** copy, Playwright/print path already used by rewrite).
4. Export CSL-JSON for `-C`.
5. Insert: button that calls CAYW if `probe` is `ready`, else a typeahead on collection keys. Copies markdown to clipboard. No COM.

Do not put a CSL XML editor in the workbench. Do not preview ten thousand styles as formatted dummy bibliographies on first paint; preview **this draft’s** first cluster after render.

Factory GUI, when it exists, reuses the same style field widget. One widget, two pages.

### How full is phase 2 relative to “existing plugins”?

| Plugin family | Covered in phase 2 | Explicitly not |
| --- | --- | --- |
| Better BibTeX (MIT) | Export CSL-JSON, CAYW insert, citekeys if BBT is up | Auto-export daemon (Zotero already does “Keep updated”); AUX scan; zotero.lua |
| Markdown editors (Obsidian, VS Code, Quarto) | `[@key]` in, styled markdown out, bibliography file | In-editor live preview, YAML `csl:` writing into the user’s Quarto project (optional later: print a snippet, do not rewrite their `_quarto.yml` unless `--apply`) |
| Zotero Word | Restyle + bibliography content | Add/Edit dialog, Refresh of `ADDIN` fields, Unlink, Bookmarks vs Fields |
| citation-js | Optional later for RIS/DOI → JSON at ingest edges | In-app formatter (CPAL/AGPL if you format) |
| citationberg / CSL editor | — | Style authoring |
| papis / citeproc-py | — | Do not copy |

That is a **minimal set** that covers the main manipulation features **this user base already has a path for** (Quarto/Pandoc/BBT). It is not feature-complete Zotero.

## Sequencing and honesty

```text
today     lint + RIS/BibTeX dump + parked CSL
phase 1   factory canonical [@key] → optional styled copy (Pandoc)
phase 2   paperful cite + Advanced Cites page (same helper)
later     only if testers need Zotero-identical Word: Node citeproc-js
          processCitationCluster or zotero.lua — separate legal review
```

Phase 1 does **not** require phase 2. Shipping `cite` flags before factory would invert the request (user-facing plumbing first). Shipping factory styled output that calls an ad hoc `os.system("pandoc")` without a shared helper makes phase 2 a second formatter.

Still refuse:

- LLM “make this APA”.
- Vale JCP+MarinePolicy as a style switch.
- Nearest-title / copied API BibTeX as a cite (factory already refuses).
- `context-web` bibliography rows.
- Silent delete of retracted cites when restyling.
- Vendoring AGPL Word integration or `citeproc.js` from zotero/zotero.
- Bundling the full styles repo.
- Mixing `zotero.lua` and `--citeproc` on one export.
- Letting a tell-loop or rewrite model edit `draft.styled.md` instead of `draft.md`.

## Completeness score (what “fully featured” can mean here)

| Layer | Phase 1 | Phase 2 | Never in this product |
| --- | --- | --- | --- |
| Passage-grounded keys | Required | Uses the same keys | Invented keys |
| Author–date / numbered CSL 1.0.2 | Yes if Pandoc + style | Restyle any markdown draft | CSL 1.1 (unreleased) |
| Locators | Writer emits `p.` | Insert via CAYW | RTF `{Smith, 2009}` |
| Disambiguation | Pandoc-grade | Same | Guarantee vs Zotero Word |
| CSL-M legal / bilingual | Skip / notes.md | Same | Juris-M |
| Style fetch / local `.csl` | Silent resolve | `cite style` + GUI | In-app CSL IDE |
| Bibliography dump | Cited keys only | Full `-C` CSL-JSON | Treat BibTeX dump as styled |
| Word live fields | No | No | AGPL plugin |
| House-style lint | Vale after paint | Peer-review `--vale` | Vale as citeproc |

Phase 1 plus phase 2 is **fully featured for a local markdown factory**: the machine can dress a grounded draft, and a human can restyle, insert, and dump without leaving Paperful or learning Pandoc flags. It is **not** fully featured as a Zotero replacement. That remains the point of the park: Zotero is the reader and the Word field engine; Paperful is the library, the passages, and (if unparked) a citeproc helper on files.

## Sources

- [reports/Citation styles.md](file:///Users/89298/Documents/paperful/reports/Citation%20styles.md)
- [reports/Factory verb design plan.md](file:///Users/89298/Documents/paperful/reports/Factory%20verb%20design%20plan.md)
- [research_notes/Factory verb design plan/writing_finishing.md](file:///Users/89298/Documents/paperful/research_notes/Factory%20verb%20design%20plan/writing_finishing.md)
- [research_notes/Citation styles CSL ecosystem/citeproc_engines.md](file:///Users/89298/Documents/paperful/research_notes/Citation%20styles%20CSL%20ecosystem/citeproc_engines.md)
- [research_notes/Citation styles CSL ecosystem/zotero_plugins.md](file:///Users/89298/Documents/paperful/research_notes/Citation%20styles%20CSL%20ecosystem/zotero_plugins.md)
- [research_notes/Citation styles CSL ecosystem/pandoc_citationjs_python.md](file:///Users/89298/Documents/paperful/research_notes/Citation%20styles%20CSL%20ecosystem/pandoc_citationjs_python.md)
- [paperful/rewrite_grounding.py](file:///Users/89298/Documents/paperful/paperful/rewrite_grounding.py), [docs/gui.md](file:///Users/89298/Documents/paperful/docs/gui.md), [docs/ROADMAP.md](file:///Users/89298/Documents/paperful/docs/ROADMAP.md)
