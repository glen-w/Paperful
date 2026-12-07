# Collection wiki

A compiled, cite-checked companion for one collection. Markdown lives on
disk under `state/wiki/<slug>/`. Obsidian (or any editor) opens that folder.
The workbench **Wiki** tab is a reader and job panel over the same files —
not a second copy. PDFs stay in `out/`.

Ask remains one-off Q&A. Briefs remain HTML summaries. The wiki is the
**persistent map**.

`wiki ingest` needs `[llm]` (empty PDF text skips: `needs ocr`). It does
not need `[rag]` enabled. When `state/rag/text/<KEY>.json` already holds
pages for that held PDF (same file hash), ingest uses that cache — including
hybrid/OCR extracts — instead of re-running the light parser. It does not
run OCR itself. `[wiki].auto_ingest` also needs `[llm]`; the Ask lane
additionally needs `[rag]`. Those switches stay off until you turn them
on.

## Layout

```text
state/wiki/<slug>/
  AGENTS.md  index.md  overview.md  log.md  dropped.md  wiki.json
  sources/<KEY>.md
  concepts/<slug>.md
  queries/<stamp>.md
  outputs/<kind>-<id>.md
  .history/…
```

Frontmatter schema is `paperful.wiki.page.v1` (`kind`, `key`, `locked`,
`model`, `prompt_sha`, `fingerprint`, `source_keys`). Lock a page so a
later ingest does not overwrite an editor change. History copies live
under `.history/`.

Every kept body sentence must carry a factory marker `[@KEY, p. N]` and
quote text that occurs on a held page (`filter_sentence` + `quote_in_text`).
Empty PDF text skips (`needs ocr`) unless the RAG page cache already has
text for that file. Concept pages exist only when **two**
source pages name the same concept.

## CLI

```text
paperful wiki ingest -C ocean/BBNJ [--item KEY] [--limit N] [--force] [--stale] [--dry-run]
paperful wiki status -C ocean/BBNJ
paperful wiki show sources/KEY.md -C ocean/BBNJ
paperful wiki grep PATTERN -C ocean/BBNJ
paperful wiki history sources/KEY.md -C ocean/BBNJ
paperful wiki lock sources/KEY.md -C ocean/BBNJ
paperful wiki unlock sources/KEY.md -C ocean/BBNJ
paperful wiki health -C ocean/BBNJ [--format json]
```

`wiki ingest` prints a collection preamble, a spinner while it reads the
mirror, then an `n/N` bar per item (title truncated like other long verbs).
`--dry-run` keeps the preamble and count; it does not draw the bar.

`health` writes a list-only pack under `health/<stamp>/` (orphans, missing
`[[wikilinks]]`, sources without concepts, `needs_ocr`, `stale_fingerprint`,
`ungrounded_output`, `dropped_heavy`, cautious `tension` when two quotes
disagree). It does not rewrite pages.

## Workbench

**Wiki** sits on the default nav after Library. The collection chip is
scope. Without a chip, the page coaches you to Library. Ingest enqueues
`wiki ingest` (`?run=` + SSE), same as Ask/Briefs. Lock/Unlock and Health
pack are instant POSTs. The page list is grouped and filterable. Health
findings link to pages. Library item drawers and Ask sources link to
`sources/<KEY>.md` when that file exists.

Obsidian `[[sources/KEY]]` links in the reader become `/wiki?page=…` on
this origin. Unsafe `?page=` values 404. Raw HTML and `javascript:` URLs
stay text.

## Auto-ingest

`[wiki].auto_ingest` is **off** by default and is not `[rag].auto_ingest`
(that flag indexes PDFs). Unknown names in `[wiki].from` are a config
error. Default `from` when the switch is on: `ask`, `summarize`, `digest`,
`factory`. `[wiki].concepts` defaults **on** (concept pages + overview
after `wiki ingest`).

| Lane | What files | Gate |
| --- | --- | --- |
| `ask` | `queries/<stamp>.md` | `[rag]` on; answer must contain `[@key]` markers (page locators in `allowed`). Sentences without a held locator drop. |
| `summarize` | `sources/<KEY>.md` via ingest | Receipts only (`--receipts` or `[summarize].receipts`). No receipts → skip. |
| `digest` | `outputs/digest-<stamp>.md` | keepup / snowball / since digest markdown. Copied as a list if it has no markers (`grounded: false`). |
| `factory` | `outputs/factory-<id>.md` | Working draft copied **as-is** (already keep-or-drop gated) and **locked**. |

Catch-up for papers you hold is still `paperful wiki ingest`. Auto-ingest
never replaces that verb.

For a local machine where you already turned `[llm]` and `[rag]` on, a
typical test setup is:

```toml
[wiki]
auto_ingest = true
from = ["ask", "summarize", "digest", "factory"]
concepts = true

[summarize]
receipts = true   # summarize lane files only when receipts exist
```

Skip when the switch is off, `[llm]` is off, Ask has `[rag]` off, there is
no `-C` / collection chip, the wiki page is locked, the fingerprint is
unchanged, or keep-or-drop left zero sentences. Ask answers without
`[@key]` markers are not filed. A failure never fails the parent verb;
catch up later with `paperful wiki ingest`.
