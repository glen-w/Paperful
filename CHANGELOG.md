# Changelog

All notable user-facing changes. **1.0.0** locks the trust contract: required
`paperful.run_report.v1` and `paperful.item.v1` keys are frozen (extra keys
may still be added). See [releases](docs/releases.md).

## Unreleased

- **Inbox bibliography drops.** `inbox watch` / `drain` ingest `.bib` / `.ris` / `.csv` / `.tsv` / EndNote XML in `[inbox].dir` (same settle + seen ledger as PDFs). Each row is matched against the library, then filed with the fingerprint / RAG / LLM lanes. New works use `[inbox].create` (`attach_only` writes gated proposals so a RIS drop is not a no-op). Existing works use `[inbox].file_existing` (off still proposes add). Local PDF paths on a record attach when present; the bibliography file itself is never attached.

## 1.9.13 — 2026-12-09

- **Inbox drop-folder routing.** `inbox watch` / `drain` file unmatched PDFs with fingerprint (IDF per collection), RAG neighbors, and optional LLM. Two lanes agreeing, or one unique winner, picks existing folders (`[inbox].max_collections`). `route = auto` always lands somewhere: chosen path(s) or `[inbox].uncategorised` (default `paperful_uncategorised`). `file_existing` adds membership instead of a second parent. Handoff watch still pins `-C` + FIFO; last-scope and snowball recency do not apply to a library-wide drop. Never invents a topical path.
- **Peer review LaTeX include-graph.** `--file` `.tex` follows `\input` / `\include` / `\subfile` (skips comments, `\todo{}`, `old/` / `reviews/`). Checkers: `dangling_ref`, `duplicate_label`, `text_table_mismatch`, `sample_drift`, `spec_text_mismatch`, `unverified_priority`.
- **Peer review `discipline` lane.** Suggested claim-discipline JSON turn (design as given; no score). LLM comment quotes must occur in the excerpt; duplicate spans collapse.
- **Docs.** Comparison routing for [AI-research-feedback](https://github.com/claesbackman/AI-research-feedback) (Claude Code review / PAP / grant / communication skills).
- **`wiki ingest` live progress.** Collection preamble, mirror-read spinner, then `n/N` per-item bar (same helpers as `rag ingest`). `--dry-run` stays count-only.
- **Wiki ingest reuses RAG page cache.** `wiki ingest` (and other `pdf_pages_for` verbs) read `state/rag/text/<KEY>.json` when that extract matches the held PDF’s SHA-256, instead of re-parsing with the light extractor. Scans that index already OCR’d no longer skip as `needs ocr` solely because native PDF text is empty. Wiki still does not run OCR and still does not require `[rag].enabled`.

## 1.9.12 — 2026-12-07

- **Collection wiki.** Markdown under `state/wiki/<slug>/` (Obsidian-readable). CLI `paperful wiki ingest|status|show|grep|history|lock|unlock|health`. Workbench **Wiki** tab after Library. Receipt bar fail-closed (empty hay, unmarked overview). Health pack is list-only (`needs_ocr`, stale, ungrounded, tensions). Opt-in `[wiki].auto_ingest` files Ask (`[@key]` or unique `(Author, p. N)` from RAG pages), receipt-backed summarize, digest, and factory drafts (copied as-is and locked) without failing the parent verb. Read-only MCP `wiki_list` / `wiki_get`. See [wiki.md](docs/wiki.md).
- **`twenty ocean-sync` per-author checkpoint.** One author is planned, then written, then appended to `state/twenty-sync/<slug>.csv` and the jsonl ledger. A bad extractor or HTTP miss no longer aborts the rest of the folder. `--apply` without `--yes` confirms once (scripts must pass `--yes`). Library load uses the usual spinner; the People loop uses `_item_progress` (current name). Create/enrich/error lines and a 30s heartbeat go to **stderr** so `--format json` keeps stdout as the agent envelope.
- **`twenty ocean-sync` cursor file.** Worklist is `state/ocean-twenty-cursor.json` (migrates from the legacy `nightshift-ocean-twenty-cursor.json` name). Operator cron notes belong in local `docs/ocean-sync.md` (gitignored).

## 1.9.11 — 2026-12-03

- **`paperful factory`.** Prompt plus collection → collect (snowball, grey, admit PDFs), framing options, passage-grounded draft with resolving `[@key]` cites, finish hygiene, and optional `--gates` pauses. `continue`, `list`, and `status` subcommands; `[factory]` config table. See [factory](docs/factory.md).
- **PDF correspondence emails (Twenty + reachout).** `owned_emails` and `reachout` read the first two pages of `state/rag/text/<key>.json` when ingest cached them (Frontiers-style `*CORRESPONDENCE` blocks). Zotero `extra`/`abstract`/`mailto:` still win. Reachout `email_source` may be `rag_text`.
- **`paperful twenty ocean-sync`.** One Zotero collection (default: next descendant of `ocean/` via `state/ocean-twenty-cursor.json`) → Twenty People. Unique match enriches; unique miss creates. Keywords include `zotero:<slug>`. `recentActivity` is the three newest items in that folder (Paperful-owned markdown; foreign text is left alone). Stamp `paperful-ocean-sync/YYYY-MM-DD` on `enrichmentModel` (REST does not write the SELECT `enrichmentStatus`). `--refresh` (default) skips People whose pubs hash already matches the ledger unless email or listing URL enrichment is still owed. Cursor advances only when apply has zero HTTP errors. No mail.
- **Ask trace.** CLI `ask` can persist retrieval/trace sidecars for context debugging (`--trace`).
- **TLS on macOS / agents.** Shared `httpx` client drops missing `SSL_CERT_*` env paths and prefers the system trust store (`truststore`) so Twenty and OA fetches work under Cursor sandboxes.
- **Factory declaration flags.** Mutually exclusive `--simple` / `--complete` / `--generative` / `--all` exit before a run starts.
- **Docs.** Factory operator guide, cite-support TRACE packs, comparison refresh, landing What-it-does order, OpenAlex CRediT roadmap notes.

## 1.9.10 — 2026-11-26

- **Unreadable mirror folders.** A collection directory the mount cannot list (`EINVAL`, the same case `doctor` already skips) is skipped. The rest of the scope still loads.
- **`paperful --version`.** `--version` / `-V` print the same package version as `paperful version`. `-v` stays `--verbose`.
- **Workbench attach default is automatic.** `[ui].attach_mode` defaults to `auto`: Grab writes `out/` and attaches when Zotero 10+ can write. Settings → After Grab still switches to manual. Zotero 7–9 still leave files on disk.
- **Docs positioning.** Public copy leads with the local workbench (land literature, keep current, Ask, writing help). Adapter honesty lives on adapters/why. AI caveats once on the AI page.
- **paperful.app.** Workbench offer in title/meta, four job cards, catalog tables reordered, Services nav (same fill page), Grab-attach default in the lede.

## 1.9.9.2 — 2026-11-26

- **Overlap attribution comments.** Unquoted distinctive spans that also appear in a held PDF (`state/rag/text/`) keep `text_overlap`, now with a page locator and a quote/cite/review action. Suggest edits comments the copy with the library item key; it does not insert a citation. Quoted passages are skipped. Still flags to review, not a verdict.
- **Publish dist check.** `pre_release.sh --dist-only` reads the full numeric version from wheel/sdist names (`1.9.9.2`), not only the first three dotted groups.

## 1.9.9 — 2026-11-26

- **Academic discourse + copy sanitizer.** Peer-review checks weasel/hype/chatbot leftovers (`[peer_review].discourse`, default on; `--no-discourse`). Suggest edits comments those findings (chatbot leftovers may drop), adds a freeze FACTS block, and drops edits that introduce stock phrases. After writing copies, rewrite strips invisible Unicode, C2PA parts, and token-tracker channels (`--sanitize` / layer flags). Never the source; not a commercial-detector bypass. Example Vale pack `styles/PaperfulAi`.
- **`paperful metrics`.** Citation counts for items already in the library (OpenAlex, then Crossref). Writes `state/metrics/`. Library Citations column, sort, and Refresh citations. `--apply` (Library: Write notes in Zotero) updates one tagged child note per item so the count shows in the Zotero item pane. Extra/parent tags stay off; Google Scholar is not a source. MCP `metrics_show` is cache-only.
- **Docs.** Walkthrough screenshots and capture defaults use `ocean/BBNJ` (not a coral-reef demo collection).

## 1.9.8 — 2026-11-23

- **Ask Markdown.** Workbench Ask renders a small escaped Markdown subset (headings, lists, links, code) so assistant turns stay readable without raw HTML. Threads live under `state_dir/rag/threads`.
- **Docs and landing.** README, paperful.app, and the Sphinx guide list tools in **What it does** tables (including CLI `evidence` and `summarize --receipts`). ⚙️ is Advanced; 🤖 is optional AI (off until you enable it). The grey-search guide is `docs/grey-search.md`. Workbench screenshots and GIFs are recaptured from a demo collection; `scripts/docs/seed_demo_collection.py` is the seed path in CONTRIBUTING. Comparison names [SummarizePaper](https://github.com/summarizepaper/summarizepaper) as a hosted OA complement.
- **Snowball ORCID knobs.** `[snowball]` gains `orcid_public_works`, `orcid_author_works`, `hop_min_overlap`, and `auto_apply_max` for ORCID-seeded crawls.
- **RAG LiteParse.** Optional `[rag].parser = "liteparse"` (full document) or `"hybrid"` (`light` plus LiteParse markdown on `table-likely` / `multi-column` / remaining OCR pages). Extra `paperful[rag-liteparse]`. Default parser stays `light`. OCRmyPDF still rewrites scans; LiteParse does not call LlamaParse. `doctor` ambers when the extra is missing.
- **`summarize --receipts`.** Opt-in: drop summary sentences that cannot quote the held PDF and append a Receipts list (page + quote). `[summarize].receipts` is the config default (off). Empty after binding skips the item (`no quoted span`).
- **`paperful evidence`.** Sourced comparison table over held PDFs (no LLM). Cells are a quote or `check this`. Pack: `state/evidence/<stamp>/` (`pack.json`, `pack.md`, `table.csv`). `--apply` is refused.
- **Peer-review overlap.** Distinctive n-grams vs a large `-C` use a one-pass n-min posting list on CPU. Still flags to review, not a plagiarism verdict. Repeat `-C` to union collections (workbench: extra collections field plus the header chip).
- **Breaking: manuscript pack is `peer-review`.** The CLI verb is `paperful peer-review` (and `peer-review dismiss`). Config table is `[peer_review]`. Workbench page is `/peer-review`. Packs write `state/peer-reviews/` (`paperful.peer_review.pack.v1`, id field `peer_review_id`). Notes use type/verb `peer-review` and default tag `paperful-peer-review`. Prompt files are `prompts/peer-review-*.md`. There are no aliases for `critique`, `[critique]`, `state/critiques/`, or the old pack schema — re-run packs and re-apply notes. Systematic review stays `paperful sr` and `/review`. See [peer-review](docs/peer-review.md).
- **CI.** GitHub Actions is smoke-only again (`pytest -m smoke` on Ubuntu). Lint, types, the full suite, audit, socket, fresh-install, browser, and docker jobs stay parked. Public copy now matches that gate.

## 1.9.7 — 2026-11-20

- **Snowball `--prioritize`.** Keyword and hybrid search order hop-0 hits by `recency`, `popular` (citation count, default), or `historical`. OpenAlex `sort=` and the queue score both follow it, so `max_candidates` does not undo the policy. Neighbour hops still use overlap rank. MCP `snowball_search`, profiles, and Discover Advanced share the same knob. Not topical relevance; published year is not the watch index cursor.
- **Doctor mirror count.** `doctor` walks `out/` with errors skipped, so one unreadable folder (broken bind mount) no longer aborts the check.
- **Docs.** Config, commands, and Discover Advanced name `--prioritize`. Critique guide notes how LLM reviewer lanes overweight appendices. Comparison table records OpenResearch and the shipped hop-0 sort.

## 1.9.6 — 2026-11-19

- **Cited-source locators on critique claims.** `--lane claims` with `-C` scores held `state/rag/text` pages for works the manuscript already cites. Missing text is `claim_cite_no_text`, not a false “unsupported.” No web PDF fetch.
- **`ask --claim-check`.** Per-sentence supported / mixed / unsupported pack against the local index (`state/ask-claims/`, no LLM). `--file` or `--item` for the manuscript; `-C` is search scope.
- **Docs.** Guide, landing, and workbench claims tooltip match cited-source locators and CLI `ask --claim-check` (still not on `/ask`).
- **Release gate.** The four-week `since` dogfood log is not in the public tree and does not block `make pre-release`. Open the packs on your own collections if you want the habit.

## 1.9.5 — 2026-11-18

- **Critique `context` / `context-web`.** Three-round retrieve (subdomain, method, temporal), a `context.json` investigation sidecar, and split novelty questions then answers with a second search pass. Soundness stays extract-only. Still ScholarPeer-inspired, not vendored, no venue scores.
- **Docs.** The Sphinx guide (walkthroughs, example setups) and the public landing name Advanced critique as a local pack, not a grade.

## 1.9.4 — 2026-11-16

- **`refs gap` remembers.** Each run is compared to the last one for the same collection. A cited work is marked new, still missing, cited more often, or now in the library, with the date it was first seen. The pack lists works that are no longer cited. The table ranks by how often a work is cited times how long it has been missing, and puts works cited from a draft you passed with `--pdf` first. The memory is `state/refs-gaps/memory.jsonl`.
- **First 10 minutes.** A one-page guide to the first visit to the workbench, in the words on the screen. See [first 10 minutes](docs/first-10-minutes.md).
- **`collections children` needs `--parent`.** The command no longer defaults to the maintainer's own collection names. `--exclude` is optional.
- **GitHub CI.** Lint, types, and the full offline suite run again on Ubuntu, beside the smoke job. A tag now gets a GitHub Release with that version's changelog section.
- **Docs.** Every command-line flag is now named in the guide.
- **Internal.** The command signatures are split into one module per verb family. No command or flag changed.

## 1.9.3 — 2026-11-16

- **`paperful since`.** A read-only report of what changed since the last `run` on a collection: retractions and expressions of concern, preprints with a version of record, URLs that died, snapshot PDFs that can be upgraded, `keepup` parents still without a PDF, and earlier misses that an open-access lane now names. It downloads nothing and writes nothing to the manager. Packs land in `state/since/`. See [since](docs/since.md).
- **`since` hardening.** One collection is one scope whether named by name, path, or key. The earlier run is read across every saved `run` report, so a `--retry-failed` run no longer hides older misses. A lane that already answered in the earlier run is not counted as a heal. Failed lookups and lane errors are reported instead of reading as "Nothing changed". Lookups run in parallel and statuses checked in the last 24 hours are reused. The terminal report is grouped, shows what each row was compared to, and names the next command.
- **Workbench warms up on start.** `paperful serve` fills the collection tree and the System checks in the background, so the first visit to Library or System does not wait for them.
- **Workbench hardening.** Form fields with a help tip are now named for screen readers, and clicking the label focuses the field. A collection that was renamed or deleted is said on every page instead of reading as "no items". A form the workbench refuses (a missing field, a bad name, a feature that is off) shows the reason on a "not valid" page rather than "Something went wrong". Run ids from the address bar or a form can no longer name a file outside their folder, and list and watch names are capped at 100 characters.
- **Error messages keep square brackets.** Errors that quote a config table, a path, or a title with `[` in it print in full.
- **Retraction check reads the right Crossref field.** `screen` (and `since`) now read `updated-by`, the field Crossref puts on the affected article. Before, only the notice's own `update-to` was read, so withdrawals and expressions of concern on held papers were missed, and retractions were caught only when OpenAlex also had them. A status lookup that fails is no longer cached as "clean".
- **Config names show in help and doctor.** `--help`, `doctor`, and config errors printed `[rag].ask_mode` as `.ask_mode` because the terminal renderer took the bracket for a style tag. They print in full now.
- **Leaner source package.** The sdist no longer carries the maintainer's `research/`, `research_notes/`, and `reports/` folders (sample PDFs and notes). The wheel is unchanged.
- **Docs.** The roadmap, command reference, and developer guide match what shipped: `since`, the systematic-review reason list, PRISMA counts and CSV/RIS exchange, `search watch due`, and `collections children`.

## 1.9.2 — 2026-11-12

- **Rewrite trust.** Critique packs store an input file hash; rewrite records drift, skips loc-only binds on a drifted `--file`, and exits 3 when a finished run proposes no edits and only skips. LLM edits freeze numbers/cites/refs, require a unique quote, fail closed on mixed Word runs, pin temperature 0 and seed 0, re-check glossary/cites/Vale on the edited paragraph, and return a whole paragraph that Paperful diffs. Hedge and passive findings are comments.

## 1.9.1 — 2026-11-12

- **Critique JSON turns.** Review lanes send Ollama `format=json` and `think=false`, parse replies that wrap think-tags or trailing commas, and retry once when the first object is unusable. MARG aspect groups that never `action=final` get one forced final turn before `empty_reply`.
- **Example Vale styles.** The repo ships `styles/JMLC`, `styles/JCP`, and `styles/MarinePolicy` for `critique --vale`. Other packs under `styles/` stay local and gitignored.

## 1.9.0 — 2026-11-03

- **CI.** GitHub Actions runs one Ubuntu smoke job (`pytest -m smoke`). The OS and Python matrix, lint, audit, socket, fresh-install, browser, and docker jobs are off the gate until each is green on its own. The order is in the roadmap.

## 1.8.5 — 2026-11-02

- **Windows CI.** Test paths are formatted with forward slashes without replacing `Path.__str__`, which broke `relative_to`. Python 3.10 tests do not import `tomllib`.

## 1.8.4 — 2026-11-02

- **Windows CI, again.** The path helper no longer recurses through `as_posix`, and Python 3.10 tests do not import `tomllib`.

## 1.8.3 — 2026-11-02

- **Windows CI.** Test configs write paths with forward slashes so TOML does not treat `\U` as an escape. Atomic replace retries when Windows still has the destination open. Obfuscated loopback hosts are blocked without DNS. A case-only folder rename keeps the PDF.

## 1.8.2 — 2026-11-02

- **Types.** A client built with `retries=0` stays an `httpx.Client` for the type checker. Grey probe status no longer reuses the candidate status name.

## 1.8.1 — 2026-11-02

- **CLI config lookup.** `sr` and the other commands that call `_cfg` now resolve it when the command runs, so a patched config in tests is the one that is used. No operator-facing change.

## 1.8.0 — 2026-11-02

Decision log: `docs/plans/1.8-wave.md`.

- **Crash-safe append.** Manifest, screening, RAG ingest, the mirror index, and search-watch inbox lines go through `fsio.append_jsonl` (fsync). A torn last line is skipped. Checkpoints still use atomic replace.
- **HTTP client.** `paperful.http` checks fetchable URLs before send and does not retry 401 or 403. `run` uses it with the existing PDF retry loop. SearXNG stays unguarded so a local engine still works.
- **Logging.** `paperful.log` redacts bearer tokens. `-v` / `--verbose` turns on debug logs. Job and pipeline failures that used to be swallowed are logged.
- **CLI split.** Typer signatures live in `paperful/cli_bind.py`. `paperful/cli.py` keeps the app tree.
- **Systematic review.** `sr init --reason` sets the exclude list. An exclude reason off that list exits 1. `sr status` prints a reason histogram and writes `prisma.json` / `prisma.svg` from exact counts. `sr export` / `sr import` speak CSV and RIS (Covidence, Rayyan, and ASReview column names on the CSV). Import is a dry-run until `--apply`. `--collection` with `--apply` can create included parents. Advanced `/review` is not on the nav.
- **Grey misses.** A fetch that dies on HTTP 401/403 is `host_blocked`. An HTML body after a found URL is `html_not_pdf` and stays retryable. A SearXNG run that comes back suspended is `engine_suspended`, not an empty literature. `search watch due` prints watches whose interval has elapsed. `doctor` names hosts that were blocked and match no playbook.
- **Not in this cut.** Coverage stays at 82. Export writers may still use `write_text` (the allowlist test freezes that set). Performance numbers are measured by `scripts/bench_synthetic.py`; the 10k budget is not a PR gate.

### Workbench hardening wave (GUI)

Assessment and plan: `assessments/2026-11-02-gui-ux-assessment-and-hardening-wave.md`.

- **Security.** Content Security Policy (`script-src 'self'`) plus `nosniff`,
  `Referrer-Policy`, `X-Frame-Options`, and `Cache-Control` on every response
  (`paperful.ui.security_headers`). All inline `on*=` handlers and inline
  `<script>` blocks are gone from the templates (`data-*` attributes +
  `workbench.js`); a test keeps them out. Fixes a reflected script injection
  through the authorwatch `list_name` query parameter (now validated, `400`).
  `Referer`/`next=` redirects are same-host only. Preference cookies are
  `SameSite=Strict` and port-suffixed off 8765.
- **Orphaned jobs.** Records left `queued`/`running` by a previous process
  are marked `failed` at startup; Activity no longer opens an SSE stream for
  them forever. Records gain `started`/`finished`; SSE reconnects are capped.
- **Speed.** Collection counts and Wanted scope rows are cached per process
  (ten / five minutes; any finished job or **Refresh counts** drops them).
  System renders from cache with **Re-check** as a background `doctor` job.
  Second visits: Library 36 s → <1 s, System 47 s → instant, Wanted 8 s → 1.5 s
  on a 50k-item mirror.
- **Layout.** Reflows at 1000 px and 720 px; tables scroll inside their
  panel; hidden help-tip bubbles no longer widen the page (every page is
  overflow-free at 390 px and 1440 px). Fonts self-hosted; no third-party
  requests.
- **Wanted.** Fetch actions sit above the item table with a selected-row
  count; Filters, Advanced, and **Waiting from Discover** are collapsible
  (the waiting panel now says it spans every topic run); empty states for
  "no collection" and "nothing here"; one shared detail drawer instead of
  one `<dialog>` per row; row checkboxes are labelled.
- **Discover.** Topic Advanced knobs are grouped (Seeds / Graph / Stopping
  rule / Keywords & filters / After create / Profile) with selects and
  checkbox chips for fixed vocabularies instead of free text; the Queue
  heading shows the run's query and target collection (`summary.json` now
  records `query`); Keep/Skip is a segmented control (no raw `None`).
- **Apply buttons** (Add selected, Apply inbox, Attach held PDFs, Recover,
  Apply ingest-dois, Apply add) are disabled until their Preview has
  finished, matching Repair/Mirror.
- **Activity / System.** Started, duration, result, and a link back to the
  page per job; status dots; green doctor rows show detail, amber/red the
  next step.
- **Settings.** Writes go through `paperful.ui.config_patch`: values
  validated, TOML-escaped, written into the right table only, parsed, and
  replaced atomically — or nothing is written and the page says so. The
  preset is labelled as a browser setting.
- **Errors.** HTML error pages for browser navigations (404, 403, 409, 422,
  500) with the cause and links back; JSON stays for `/v1/*` and API clients.
- **Accessibility.** Skip link, `<main id="main">`, table captions and
  `scope="col"`, labelled row checkboxes, `aria-current` on the active nav
  item, help tips as real buttons with `aria-describedby` tooltips,
  `prefers-reduced-motion`.
- **Nav.** Briefs is reached from Index (nav drops to 13 items when
  Advanced); `/briefs` still works.
- **Tests.** New opt-in `browser` lane (`uv run pytest -m browser`,
  Playwright Chromium, `tests/browser/`): 22 pages × 2 widths checked for
  status, console errors, third-party requests, inline handlers, unnamed
  controls, missing captions, overflow; plus flow tests for ticks/labels,
  the shared drawer, Preview-gated Apply, Keep/Skip, orphan reconciliation,
  Re-check, mobile stacking, and help-tip focus. CI job `browser`.

## 1.7.0 — 2026-11-02

Hardening + platform wave: required security/supply-chain CI gates, an
optional workbench token, a leaner core install, atomic ledger writes, and
the backend conformance kit. Migration notes: Playwright moved from core
dependencies to the `paperful[browser]` extra (the Compose image still
installs it, so Docker operators are unaffected; `pip`/`pipx` users who run
`session login` or htmlpdf need `pip install "paperful[browser]"` — `doctor`
names the extra when it is missing).

### Added

- **Workbench token auth (opt-in).** `PAPERFUL_UI_TOKEN` or
  `paperful serve --ui-token` requires `Authorization: Bearer …` (or
  `X-Paperful-Token`) on everything except `/health`. Loopback remains the
  default posture; this hardens a deliberately exposed
  `--allow-remote-bind`. See `SECURITY.md`.
- **Weekly SBOM + required audits.** CI now requires `pip-audit` (with a
  CycloneDX SBOM artifact), a `--disable-socket` network-isolation job,
  and a fresh-install smoke job (`paperful[serve]` from an isolated venv:
  `doctor` exits 2 without Zotero, then the workbench answers `/health`).
  Suite matrix spans Python 3.10–3.14.
- **Opt-in update notice.** `[updates] check = true` asks `doctor` to
  compare the installed version against PyPI at most once a day (cached,
  never a background call, no telemetry).
- **Backend conformance kit.** A protocol/behaviour contract suite
  (`tests/test_wave17_conformance.py`) every `LibraryBackend` must pass;
  promotion to "supported" still requires a real-library field report
  (criteria in `docs/plans/1.7-wave.md`). Mendeley/EndNote wording is
  unchanged — still seeking testers.
- **Hostile-input parser tests + defusedxml.** EndNote/XML, arXiv, RIS,
  and BibTeX parsers reject billion-laughs/XXE payloads; the five XML
  parse sites now go through `defusedxml`.
- **Synthetic-mirror benchmark** (`scripts/bench_synthetic.py`) for
  offline scan-timing checks at 200–20k items.
- **Atomic ledger writes.** Snowball/search watch, author-watch, keepup,
  and search-store JSON now write via `paperful.fsio` (same `.part` +
  `os.replace` contract as run reports); crash-resume tests pin that a
  torn or half-written file never replaces the last good one.

### Changed

- **Playwright is an extra, not core** (`paperful[browser]`, also kept as
  the `htmlpdf` alias). Core + `[serve]` installs are leaner; `doctor`
  points at the extra on `session login`/htmlpdf paths.
- **Quality gates ratcheted.** Coverage gate 80 → 82 (measured 82.3%;
  the planned 85 is deferred, not claimed — see
  `docs/plans/1.7-wave.md`); `mypy` scope 6 → 204 files; ruff gains the
  full `F` family plus staged `S105/S110/S112/S311/S314/S324/S603/S606/
  S607/S608` with justified `# noqa` comments at shell-out/SQL/secret
  shape-check sites.
- **Socket gate is required.** Four tests that dialled Crossref/OpenAlex/
  Semantic Scholar for real now stub the module that actually calls out;
  the whole suite passes under `--disable-socket`.
- **Lockfile hardened.** Vulnerable transitive pins refreshed
  (certifi/filelock/opentelemetry/docling stack); `pip-audit` reports no
  known vulnerabilities on Python ≥3.11.
- **Socket-offender fixes are stub-target fixes only** — no production
  network behaviour changed to satisfy the gate.

### Added (earlier in the cycle)

- **`paperful config check`.** Reports unknown `config.toml` keys and
  sections (did-you-mean hints) and secrets that belong in the environment.
  Exit 1 when anything is flagged. Complements `doctor`.
- **`paperful sr`.** Systematic-review scaffold: `init --slug` writes
  `state/sr/<slug>/protocol.json` (`paperful.sr.protocol.v1`); `screen`
  appends `screening.jsonl` (`paperful.sr.screen.v1`); `status` counts
  include / exclude / maybe. Local only; no scheduler, no workbench page yet.
- **Workbench origin guard.** Non-`GET` requests whose `Sec-Fetch-Site`,
  `Origin`, or `Referer` point at another site return **403**. Same-origin
  forms, `curl`, and the Firefox add-on are unaffected. That change did
  not add a login; the same 1.7.0 release adds an opt-in UI token (above).
- **Activity error column** and a cap of 20 queued GUI jobs
  (`too many queued jobs` past that). Worker failures are logged instead of
  swallowed.
- **Docs: workflow GIFs** (`docs/_static/workflows/*.gif`, built by
  `scripts/docs/record_workflows.py`) for Preview on Wanted, the Advanced
  toggle, the Discover Queue map, and Library scope; new screenshots for the
  Queue map, Following, Critique, Suggest edits, and Stuff. All workbench
  screenshots refreshed.

### Changed

- **Atomic state writes.** Run reports, `last-run.json`, and mirror JSON go
  through `paperful.fsio` (unique `.part` temp file + `os.replace`;
  `file_lock` under `state/.locks/` via `filelock`, now a dependency).
- **CI.** `lint` adds `ruff format --check` and `mypy` (typed-module list in
  `[tool.mypy]`; the tree is now `ruff format` clean); `suite` is a required
  matrix over Ubuntu / macOS / Windows × Python 3.10–3.13 (3.14 added in
  1.7.0 — see above). Dependabot watches pip and GitHub Actions weekly.
  `make lint` matches the lint job.
- **Dependency floors.** `pypdf>=6.21.4` and `urllib3>=2.8` for published
  CVEs.
- **Compose** `stop_grace_period: 30s` so a running Grab can finish writing
  its report on `docker compose down`.

## 1.6.5 — 2026-11-02

### Added

- **Stuff workbench.** Advanced `/stuff` (item or upload, background job,
  `pack.md` download). Same XOR as the CLI; never writes the library.
- **Synthesize layouts.** `--layout default|conflict|review` (and `--prompt`
  as `custom`) shape the brief. Distinct from Ask `--focus`. Sidecar
  `paperful.synthesis.v1` records `layout` / `prompt_label`.
- **PRISMA counts** on snowball `summary.json` and `snowball apply` /
  `snowball watch run` reports: `identified` / `screened` / `kept` /
  `added`. Additive; not a frozen run-report key. No recall percentage.
- **Watch drift cache.** `state/snowball/watches/<name>/responses.json`
  (`paperful.snowball.watch.responses.v1`) classifies `new` /
  `unchanged` / `metadata_changed` / `reassigned_id`. `watch run --refresh`
  skips the last-run date cursor and rewrites the cache. Paperful still
  does not schedule watches.
- **`paperful search watch`.** Pull-only grey poll (`save` / `run` / `apply` /
  `show` / `list`). Remembers seen **URLs**, not DOIs. `--interval-days`
  (default 7) is a due-date hint; cron `search watch run`. Discover → Web
  can save and run a watch. Apply creates metadata parents only.
- **Share card `og-v2.png`.** Homepage Open Graph / Twitter image is a
  1200×630 crop of Wanted (heading + Have/Held/Missing counts), not the
  logo-only `og.png`.

## 1.6.4 — 2026-11-02

### Added

- **OpenAlex trusted journal lists:** snowball `--listed-in` /
  `[snowball].listed_in` (`doaj`, `medline`, `jufo-3`, …) pushes
  `filter=primary_location.source.listed_in:…` into OpenAlex search, citing,
  keyword, and author queries, and keeps a client-side guard on candidates.
  Family aliases (`cwts`, `jufo`, `norway`, `ki-jl`, `jpps`, `abdc`) expand
  to every level. Default off; membership is the maintainer’s list, not a
  quality score. See
  [OpenAlex blog](https://blog.openalex.org/trusted-journal-lists-come-to-openalex/)
  and [snowball stop rules](docs/snowball.md#stop-rules).
- **`paperful stuff`.** Extra citations from the local RAG index per
  manuscript sentence (`--lane manuscript`) or outline section
  (`--lane outline`). `--item` / `--file`, `--k` capped by `[rag].top_k`.
  Writes `state/stuff/<id>/<stamp>/` (`paperful.stuff.pack.v1`). No LLM,
  no invented BibTeX, no library write. Read-only MCP tool `stuff`. See
  [stuff](docs/stuff.md).
- **Critique `outline` lane.** `--lane outline` reviews an extract as a plan
  (section skeleton, claim/warrant/scope/evidence pressure) instead of a
  finished manuscript. `missing_section` / `missing_mention` move to Hygiene
  in `pack.md` for that run. See [critique](docs/peer-review.md).
- **`paperful network`.** ORCID ego co-authorship graph with BBNJ (or custom)
  phase slices, degree always, and optional NetworkX betweenness / Burt
  constraint / Gould–Fernandez brokerage (`paperful[network]`). Writes
  `state/network/<run-id>/` (`paperful.network.v1`). Discover → People →
  Network (D3). [Co-author network](docs/network.md).
- **`paperful search`.** SearXNG-backed grey query (PDFs and playbook-host
  landings). Writes `state/search/<run-id>/` (`paperful.search.v1`). Discover →
  Web. Apply creates metadata parents only; PDFs stay Wanted / `run`. Not a
  Google HTML scrape. [Web grey search](docs/grey-search.md).

### Changed

- **Module split (no fetch-model change).** Skip-host lists and
  `delay_serial_s` (alias of `delay_scihub_s`) are shared; `run` uses
  catalogue PDF helpers; doctor checks split by domain; Discover HTTP
  handlers live in graph/search/people modules; snowball `_execute` /
  continue / resume / apply live in `execute.py` and `apply.py` (public
  `run_*` stay on `command.py`); critique `suggested_from_llm` dispatches
  named lanes; `try_download` sits next to `commit_download`. Sci-Hub stays
  serial after OA. See [developer](docs/developer.md).

### Fixed

- **Critique reviewers no longer run for hours.** Each `[[critique.reviewers]]`
  call sends `max_tokens` (default 2048), treats `[llm].timeout_s` as a
  **wall clock** (not only stream idle), and prints progress every ~30s.
  Shipped OpenReview prompt (`prompts/critique-openreview.md`) drops
  “comprehensive as possible” and caps at 700 words. Relative prompt paths
  also fall back to shipped `prompts/` when config lives outside the repo.

## 1.6.3 — 2026-10-29

### Changed

- **OpenAlex snapshot store is API-first.** Live OpenAlex is the default path.
  The parquet snapshot is a fallback when the daily API budget is spent (or
  a lookup already latched). `[openalex_store].timeout_s` stays 120s; after
  `fail_limit` (default 3) store errors in one run, Paperful skips further
  snapshot calls. Citing SQL only reads the `cited_prefix=…` hive partition.
  Boolean `--cites-query` / `search=` (OR/AND/NOT) stay on the live API.

### Fixed

- **Snowball refs resume after an OpenAlex budget stop.** Without a snapshot
  store, `works_by_ids` re-raises so `deferred.json` keeps the remaining ids.
- **Rewrite PDF comments.** `--output pdf` prints numbered in-text markers, a
  Comments page, and PDF sticky notes.

## 1.6.2 — 2026-10-28

### Added

- **`paperful precedent`.** Dry-run pack: a methods/hypothesis phrase retrieves
  held RAG passages plus OpenAlex keyword/similar works. Each row is stamped
  `held` or `public-metadata-only`. Never claims the idea is new. Writes
  `state/precedent/<stamp>/` (`paperful.precedent.pack.v1`, `pack.md`,
  `dois.txt`). `--format json` and read-only MCP tool `precedent`. Then
  `ingest-dois --from-pack`. See [commands](docs/commands.md) and
  [research pack](docs/research-pack.md).
- **Optional `paperful[openxml]` extra.** [openxml-audit](https://pypi.org/project/openxml-audit/)
  (Microsoft Open XML SDK port plus ODF adapter) can validate rewrite
  `tracked.docx` / `.pptx` / `.odt`. Off by default.
  `[rewrite].openxml_audit = true` diffs output vs the source so
  Word-authored `stylesWithEffects` noise is ignored; `openxml_audit_policy`
  is `warn` or `fail`. `uv sync --extra openxml`.
- **Rewrite tracked PowerPoint and ODT.** `--output tracked` on a `.pptx` or
  `.odt` source writes `tracked.pptx` / `tracked.odt` (unique-span
  replacements; comments stay in the edit plan). Other sources still get a
  Word spine. Stdlib structure checks always run; the extra audits vs source.
- **Rewrite `--output odt` and `--output pdf`.** Request OpenDocument and/or
  PDF for any source (`tracked.odt` / `tracked.pdf`). ODT is a native copy
  when the draft is `.odt`, otherwise a paragraph spine. PDF is a Chromium
  print of the applied text (Playwright), with numbered comment markers, a
  Comments page, and PDF sticky notes.
- **Binoculars overlay for critique `--ai-model`.** [Hans et al., ICML 2024](https://github.com/ahans30/Binoculars)
  is still a git install (not a locked extra; it cannot resolve with
  `rag-docling` / `browser-agent`). `paperful doctor` ambers when
  `[critique].ai_model` is on and the package is missing.
  `uv pip install "binoculars @ git+https://github.com/ahans30/Binoculars.git"`.

### Fixed

- **Acronym hygiene no longer deletes preceding prose.** Glossary
  `Full Name (TOKEN)` matching is bounded to the entry’s expansion/alias
  widths (so `Part IV on … (EIA)` / `of areas … (BBNJ)` are not swallowed).
  Expansion replacements keep `(TOKEN)`. Rewrite skips over-wide quotes from
  older packs instead of applying them.

### Changed

- **Critique workbench lanes.** Checkboxes are labeled by what they return
  (for example Argue against my conclusions; Compare with published work
  (goes online)). Lane ids (`marg` / MARG-S, `verify`, `claims`, …) stay in
  tooltips. `verify` is not a truth check.
- **Suggest edits.** Advanced nav label for `/rewrite` (CLI remains
  `paperful rewrite`). Empty state: Run Critique first.

## 1.6.1 — 2026-10-27

### Added

- **Critique `claims` and `verify` lanes.** `--lane claims` extracts core
  claims and binds them to methods/results/limitations spans in this extract
  (`pack["claims"]` ledger; `claim_thin` / `claim_unsupported_in_text`).
  `--lane verify` is a local section swarm with density budgets and local
  citation grounding (not Deep Review; no manuscript upload). MARG aspects
  are config-selected (`[critique].advanced_aspects`; optional `theory`,
  `policy`, `evidence-base`). See [critique](docs/peer-review.md).

## 1.6.0 — 2026-10-27

### Added

- **`paperful rewrite`.** Apply an existing critique pack to a draft (edit
  plan, optional sidecar, tracked-changes Word). Pack required; never re-runs
  critique; never overwrites the source. Default area is style (hygiene).
  Advanced workbench sibling of Critique. See [rewrite](docs/rewrite.md).

## 1.5.1 — 2026-10-27

### Added

- **Critique `--forensics`.** Optional PaperGuard subprocess (`paperguard` on
  PATH; not a dependency). Findings are suggested, attributed, and listed in a
  **Forensics (PaperGuard)** pack section. Fail-closed if the binary is missing.
  Does not copy PaperGuard’s integrity score. `--file` accepts `csv` / `xlsx` /
  `xls` so a table can be scanned without a manuscript wrapper. See
  [critique](docs/peer-review.md).
- **Critique review lanes.** Suggested peer-review extras are composable
  (`--lane` / `[critique].lanes`: `reviewers`, `marg`, `adversary`, `context`,
  `context-web`) instead of an exclusive standard/advanced pair. `--llm` /
  `--advanced` remain aliases. `pack.json` records `llm.lanes` (deprecated
  `llm.mode` still derived). Library-grounded `context` and opt-in
  `context-web` (OpenAlex, optional SearXNG) follow ScholarPeer *ideas*
  without vendoring that stack or MARG. Offline skips web search. `adversary`
  is a structured validity red-team (no score). See
  [critique](docs/peer-review.md).
- **Critique pack.md critical path.** `pack.md` leads with incomplete review
  lanes (when a requested lane skipped), then **Critical path** (checked
  findings that are not hygiene, majors first), **Suggested**, and **Hygiene**
  (Vale, acronyms, prose metrics, AI-tell codes). JSON findings stay unsplit.

### Changed

- **OpenReviewer prompt** (`prompts/critique-reviewer-5.md`) no longer asks for
  Accept/Reject or 1–4 scores. Theatrical `prompts/critique-reviewer-4.md` is
  removed; drop a copied `[[critique.reviewers]]` row that pointed at it and
  use `--lane adversary` instead.

## 1.5.0 — 2026-10-26

### Changed

- **Workbench routes match Discover.** Index, Wanted, Shell, Repair, and
  Critique HTTP bodies are module-level `handle_*` functions; each
  `register_*` only binds FastAPI routes.
- **Snowball internals (behavior-only).** `continue_deferred` dispatches
  per-kind resume helpers. `_execute` splits preflight, dry-run/approve
  exit, and create-and-fill.
- **Critique checkers are a package.** `paperful.critique_checks` splits
  structure, bibliography, floats/acronyms, style, and overlap. Imports of
  `run_checks` stay the same. `paperful acronyms` lives in `acronyms_cmd.py`.
- **Wanted excellence bolster.** Attach enables only for attachable ticks
  (DOI mismatches stay off the main button even when the reason field is
  empty). Never-run misses use `not_fetched` (“No PDF yet — not fetched”).
  **Waiting from Discover** gains Preview add → Apply add (metadata parents
  into the scoped collection, then Missing). Waiting-list ledger errors
  surface instead of an empty panel.

## 1.4.0 — 2026-10-26

### Changed

- **CLI and workbench modules.** Command bodies live in `*_cmd.py`; `cli.py` is Typer flags. Workbench row builders split by desk (`wanted_rows`, `discover_rows`, `ask_rows`) with `pages.py` re-exports. Discover HTTP handlers are module-level `handle_*` functions.
- **`paperful critique` prints phase progress.** Extract, checkers,
  cited-work DOI counts, overlap, each reviewer, and extras log elapsed
  seconds so a long `--llm` run is not silent. `--format json` keeps stdout
  clean; a spinner still goes to stderr on a TTY. The workbench job line
  shows the same current phase.
- **`paperful attachments` is mirror-first.** The report reads children from
  the mirror and proves stored files by MD5 against the item folder; it runs
  with the manager closed (and notes unchecked attachments). `--apply` still
  needs the manager and exits 2 when it is down.

### Added

- **House glossary for `paperful critique`.** Canonical expansions in
  `state/glossary/*.json` (`paperful.glossary.v1`) fuzzy-match parenthetical
  expansions and bare phrases (`acronym_expansion_mismatch` /
  `acronym_phrase_mismatch`). `paperful glossary validate` and
  `paperful glossary export-vale` (exact Vale `swap` rules from aliases).
  Default `[critique].glossary = true`; no findings when the directory is
  empty. See [critique](docs/peer-review.md).
- Optional **Vale** house-style pass on `paperful critique` (`--vale` /
  `[critique].vale`). Needs `vale` on PATH and a `.vale.ini`; missing extra
  records `vale_unavailable` / `vale_no_config` / `vale_failed`. Alerts are
  `lane=checked`. `doctor` ambers when Vale is missing. Paperful does not
  install Vale, ship it in Compose, or run `vale sync`. See
  [critique](docs/peer-review.md).
- **`critique --advanced`.** Optional MARG-S-style multi-agent suggested lane
  (leader / chunk workers / aspect experts, then refine). Additive with
  `--llm` / `[[critique.reviewers]]`; set `[critique].llm` and
  `[critique].advanced` both true to run both on every critique. Advanced PDF
  chunks reuse the optional GROBID TEI cache (`--grobid` / `--no-grobid`).
  See [critique](docs/peer-review.md).
- **Ask modes.** `simple` (default: raw excerpts, one completion) and
  `advanced` (summarize and score each passage, then answer). Global
  `[rag].ask_mode`; a run can override from `--ask-mode`, the Ask / batch
  form, or MCP `ask_mode` without writing config. See [rag](docs/rag.md#ask-modes).
- Opt-in **GROBID** sidecar for structured section extract: `[grobid]`,
  `extract-sections --grobid` / `--no-grobid`, TEI cache under `state/grobid/`,
  optional `[rag].parser = "grobid"`, `doctor` health check, Advanced Index
  form, and `critique --advanced` chunking. Paperful does not start the Java
  service. See [docs/grobid.md](docs/grobid.md).
- **`paperful critique`.** Local-first manuscript pack (`--item` or `--file`):
  deterministic checkers (refs, floats, acronyms, stats/GRIM, checklists,
  library n-gram overlap, Flesch/Fog/ARI + MTLD metrics) as `lane=checked`;
  optional `--llm` comments (multi-reviewer via `[[critique.reviewers]]`) and
  heuristic AI-prose tells as `lane=suggested`; optional `--ai-model`
  Binoculars extra. No scores. Dismiss findings. Advanced workbench page with
  item picker and upload (`state/critiques/`). See [critique](docs/peer-review.md).
- **Discover rows say why.** The Discover Queue and the Wanted "Waiting from"
  Discover" panel show a "Why suggested" line from each candidate's `why`.
- **OSF demand check.** `paperful doctor` reports how many recent misses point
  at OSF hosts and when that is enough to justify a thin source (10+ and 5%+);
  no OSF fetch source ships. See [sources](docs/sources.md).
- **OpenAlex topic-change housekeeping (Oct 2026).** Every snowball run's
  `summary.json` records `openalex_run_date` and `openalex_topic_epoch`.
  `paperful snowball watch rebaseline [NAME | --all] [--apply]` resets keyword
  watches baselined before 14 Oct 2026 once, so reassigned works do not arrive
  as new. `paperful doctor` warns when `[openalex_store].snapshot_date` predates
  the change (full reload needed; see [config](docs/config.md)). The stale
  "about 12% of works have no topic" figure is gone from the docs. A frozen
  before/after fixture pins keyword scoring.
- **Wanted stamps and report cards:** Rows with a PDF on disk carry a visible
  **Found** stamp (only when the PDF's DOI matches the library item) or a
  **Check** stamp (mismatch, unverified, snapshot). Missing rows print their
  one-line reason under the title. New read-only `GET /wanted/report`
  (`md`, `json`, `csv`) and `paperful.wanted_cards` build the same cards the
  cleaning service reports, so "N found" equals the number of Found stamps.
  The "summary" chip no longer reuses the Found style.
- **Wanted: Waiting from Discover.** Kept snowball candidates, topic watch,
  keepup, and authorwatch inboxes (minus anything already in the collection or
  muted) appear in one read-only panel on Wanted (`paperful.pending_fill`),
  so Discover feeds the one fill desk. See [first fill](docs/first-fill.md).
- **Collection exclude / protect (`[[exclude]]`):** Mark hand-curated folders
  so paperful will not write to them. Presets `full` and `add_only`, plus
  fine-grained `allow_*` flags, `protect_items`, and optional
  `skip_library_scope`. Enforced on library backend writes (Zotero, Mendeley,
  and EndNote create/path/attach/notes/tags/update). See
  [config](docs/config.md#exclude--protect-collections).

### Changed

- **`paperful all` dispatches through `*_cmd` modules** (no Typer/`cli.py`
  import cycle). Snapshot, restore, urls, and htmlpdf proposals extracted from
  `cli.py` into dedicated command modules.
- **DOI set membership** uses `doi_key()` (normalize when possible) in snowball
  pause/fill and Discover keep toggles; handoff/bibliography share
  `playbooks.looks_like_pdf_url`.
- **OpenAlex cites build is resumable:** `build-cites` checkpoints per works
  parquet file (`.done/<date>` + `.done/<date>.parts/<stem>`), with a DuckDB
  memory limit and spill dir so huge `updated_date` folders (100G+) do not OOM.
- **OpenAlex snapshot citing (2B):** `paperful openalex-store build-cites`
  builds an inverted cites parquet from works `referenced_works`. Set
  `cites_index_glob` so `works_citing` (citation-map expand, cites hops) uses
  the snapshot. Store cites-query / id `search=` is title-only. When the API
  budget is spent, DOI/id and citing keep using the store. See
  [config Advanced](docs/config.md#openalex-api-limits-and-snapshot-store).
- **Own-machine OpenAlex snapshot (`local_duckdb`):** Point
  `[openalex_store]` at a local parquet dump (`backend = "local_duckdb"`,
  `parquet_glob = …`). DOI/id lookups try the store first; when the live API
  daily budget is spent, those lookups keep using the snapshot. Needs `duckdb`
  on `PATH` (or `duckdb_bin`). See
  [config Advanced](docs/config.md#openalex-api-limits-and-snapshot-store).
- **Discover Explore map:** Paste a DOI or paper name to seed a citation map
  immediately (one auto-expand hop). Map **Seed search** fills the Topic
  snowball form from the selected node. See [Citation map](docs/snowball.md#citation-map).
- **Keepup (alert loop / what cites):** `paperful keepup` polls topic watches,
  authorwatch lists, and OpenAlex citers of `-C` on a configurable
  `interval_days` (default 7). Baseline proposes nothing; later runs write
  `digest.md`, and `--apply` creates parents plus `ingested.md`. Also
  `snowball watch apply` (inbox → parents) and `authorwatch digest`. No
  built-in scheduler or email — cron `keepup run`. Discover Following can
  Preview/Apply a topic watch inbox. See [Keepup](docs/keepup.md).
- **Citation map literature categories:** OpenAlex `study_designs` and work
  `type` surface as badges and filter chips beside foundational /
  influential / emerging roles (evidence synthesis, trials, clinical trials,
  observational, case reports, protocols, narrative reviews, preprints,
  books & chapters, commentary / letters). Config `[snowball].map_categories`
  / `map_category_defs`; Discover advanced form also takes study-design crawl
  filters and map category ids. See [Citation map](docs/snowball.md#citation-map).

### Changed

- **Discover tabs + queue pagination:** Explore, Topic, Grow (Advanced), People,
  Queue, and Following are separate tabs so the page is shorter. The Queue table
  paginates like Library / Wanted (`page` / `per_page`). Map lives on Queue.
  Map **Seed search** opens the Topic tab with the form prefilled.
- **`paperful all` run-step parity:** `--handoff`, `--include-doi-tabs`, `--downloads-dir`, `--promote`, `--htmlpdf`, `--upgrade-snapshot`, `--keep-snapshot`, `--ezproxy-relogin`, `--twenty-writeback`, `--request-rg`, and `--re-request` reach the internal `run`. Optional `gaps_handoff` step (or `--after-handoff-gaps`) runs leftover `gaps --list-missing` with `--gaps-handoff` or the same `--handoff`. Profiles may store the same keys. See [Workflows](docs/workflows.md).
- **Firefox add-on 0.2:** richer page detection (Highwire / Dublin Core / JSON-LD), type-to-filter collection picker, capture tags with library and OpenAlex keyword suggestions, optional capture note, Review-then-Save for selected tabs, context menu and Alt+Shift+P, walk badge, open folder / Wanted after save. Native messages are correlated by id. Downloads are staged from the user Downloads folder into the drop directory. `install-host` writes a Windows launcher. Popup and options use the workbench paper, copper, and box-mark chrome. See [Firefox](docs/firefox.md).

## 1.3.1 — 2026-10-24

### Added

- **Local-trust hardening:** SSRF checks on PDF fetch URLs and redirects
  (block loopback / private / link-local / metadata), review-token path
  sanitization, `serve --allow-remote-bind` gate for non-loopback binds,
  secret-redacted witness `config_sha256`, tighter Chrome CDP
  `remote-allow-origins`, and [SECURITY.md](SECURITY.md). CI runs a curated
  `ruff` lint job; `make test` / `make lint` match contributor parity.
- **Mendeley and EndNote adapter contracts:** Mocked API and synthetic library
  tests encode Elsevier and Clarivate import expectations; committed
  [adapter field assessment](docs/templates/adapter-field-assessment.md)
  template linked from [Mendeley](docs/mendeley.md) and
  [EndNote](docs/endnote.md) (adapters still seeking testers).

## 1.3.0 — 2026-10-19

### Added

- **Firefox add-on** (optional, unsigned, temporary load): save the current page or selected tabs into the quiet mirror. Reads Zotero so a stale snapshot does not create a second item. Writes `out/` only. A page with no PDF keeps `snapshot.html`, and can search the configured lanes. See [Firefox](docs/firefox.md).

## 1.2.0 — 2026-10-16

### Added

- **Snowball stopping rules** (off by default): `marginal_yield`, `asymptotic_coverage`, `budget`, or `any`. One hop, then Keep/Skip, then `snowball continue` / Discover **Next hop**. Depth and candidate caps still apply. No recall estimate.

## 1.1.1 — 2026-10-16

Stop-ship hygiene before launch gates.

### Fixed

- **Wanted Attach:** button disabled when there are no attachable PDFs; server
  rejects empty attach with a clear message; attach count matches pending writes.
- **Wanted:** Held row selection for attach (unverified pending OK; DOI mismatch
  still requires Advanced). Preview token keys locked to ticked rows (tests).
- **Packaging:** `paperful.__version__` reads from package metadata (single
  source with `pyproject.toml`).

### Changed

- **Wanted / Settings copy:** `out/` folder naming, Zotero 10+ under Attach, GUI
  vs CLI `--strict-pdf-doi`; Settings “Automatic after Grab” hidden until the
  library has at least one attached PDF.

## 1.1.0 — 2026-10-16

**1.1.0** ships on [PyPI](https://pypi.org/project/paperful/) (`pip install paperful`).
The operator path tested in CI remains **clone + Docker Compose**; pip is for a
host CLI with Zotero’s local API on the same machine.

### Changed

- **CLI / workbench structure:** command bodies and UI routes split into focused
  modules (`*_cmd.py`, `ui/*_routes.py`, `cli_runtime.py`) without changing the
  default operator workflows.
- **Docs:** [AI feasibility](docs/ai.md) (local Ollama vs hosted LiteLLM), pip
  install in the README, and PyPI release notes in [developer.md](docs/developer.md).
- **Packaging:** Hatchling metadata, trusted publishing workflow, and
  `make pre-release` / `scripts/release/pre_release.sh` to block stale `dist/`
  artifacts before `uv publish`.
- **Compose mounts:** `PAPERFUL_OUT` is a separate volume at `/data/out`
  (default `../paperful-out`). `PAPERFUL_DATA` holds config/`state`/packs only.
  Repo-local setups set `PAPERFUL_OUT=./out` with `PAPERFUL_DATA=.`.

### Fixed

- **Wanted Grab:** with nothing ticked, Preview and Grab use the Missing list
  (Have and Held stay put unless ticked). Grab only consumes a Preview token
  for those same rows. An Attach or Recover token is not reused. A Grab with
  no matching preview returns to Wanted with a message instead of a JSON error.
- **Discover Keep:** queue rows that store the DOI at the top level (older
  files) still match Keep / Skip, and the DOI is kept for apply.
- **Job order:** the newest workbench command is the one with the latest
  `created` time, so two jobs written in the same second no longer swap.
- **Index search:** a bad top-k shows the limit message; a bad year shows the
  year message.
- **Contributor setup:** `uv sync --group dev` installs Jinja2 and
  `python-multipart`, so `uv run pytest` can render the workbench.

### Added

- **`paperful extract-sections`:** deterministic IMRaD-style fields
  (`abstract`, `conclusion`, `methodology`, `research_questions`) to
  `state/sections/<key>.json`, with optional grounded LLM fill
  (`[extract_sections].llm`). Shared heading synonyms with the RAG chunker;
  optional `state/section-headings.toml` overlay.

- **Smart inbox routing:** `[inbox].route` (`off` / `gated` / `auto`) picks an
  existing collection for create-on-unmatched when `-C` is omitted. Deterministic
  signals first (recent snowball/watch `target_collection`, last-run scope, DOI
  already in the library, filename/title vs collection paths), then optional
  `[inbox].llm_route`. Fail closed — never invents a collection. DOI attach is
  unchanged.

- **`[summarize].style = ste`**: ASD-STE100 Simplified Technical English
  constraints in the summarize prompt (sentence/paragraph limits, active voice,
  optional approved-word list). Post-generation heuristic check with
  `ste_violation_policy` (`warn` or `fail`). Toggles the prompt SHA so plain
  summaries are not reused. See [LLM](docs/llm.md#d-summarize-grounded-summary-note)
  and [Configuration](docs/config.md#llm-optional-local-first).

- Opt-in **`camofox`** recover lane: scripted DOI→PDF via an external
  [camofox-browser](https://github.com/jo-inc/camofox-browser) server, after
  vault Playwright lanes and before `browser_agent`. Config `[camofox]`,
  CLI `--camofox` / `--no-camofox`, `doctor` health check. See
  [docs/camofox.md](docs/camofox.md).

## 1.0.0 — 2026-10-13

Tagged release of the 1.0 contract: CLI honesty, the operator workbench
(`docker compose up` → Wanted / Discover / Ask), locked item records and
create-missing restore, proven on Zotero. Install remains clone plus
`docker compose build` (no PyPI, no `docker pull`).

### Known limits

- Restore is create-missing (DOI → key → title+year), not a lossless identity
  round-trip.
- Mendeley and EndNote adapters are in the tree and seeking testers. Zotero
  is the well-tested path.
- Open-access fill is DOI-scoped. Unpaywall often returns a landing page with
  no PDF. Grey literature is the configured playbooks only, not a universal
  harvester. Sci-Hub is opt-in and thin after ~2021. A full Zotero file quota
  can leave the PDF only in `out/`.
- A mismatched PDF DOI still attaches unless `--strict-pdf-doi` is set. The
  note then includes `warn:pdf_doi_mismatch`.
- Collection resolve failures print the spec; they do not suggest closest
  paths.
- Provenance notes are Zotero-only.
- `attachments` still reads live children from the manager.
- The RAG index under `state/rag/` is a rebuildable cache, not a layout
  promise.
- `recover` needs Python 3.11+ and a 14B-class local model to be useful.
  Light images omit LLM extras.

### Honest defaults

- Sci-Hub is opt-in and off by default.
- Zotero 7–9: download to disk only; attach needs Zotero 10+.
- `--preset eoi`: open access + campus EZProxy (no Scholar, no Sci-Hub).

### Added

- **OCR ignore list:** `state/ocr-ignore.jsonl` skips failed or missing items on
  later `paperful ocr --library` runs. After `--apply`, failures are appended
  automatically unless `--no-auto-ignore-failures` or `[ocr] auto_ignore_failures
  = false`. `--force-retry` overrides the list. Manage with
  `paperful ocr-ignore list|add|remove|import-failures`. Repair → OCR checkboxes:
  **Auto-ignore failures** and **Force retry ignored**.
- **Docs / site:** GUI-first landing and README (local workbench, not
  “CLI sidecar”). Playwright screenshots of Wanted, Discover, Repair,
  Index, and Index Ask (a live `ocean/BBNJ` thread with a cited answer) on
  [paperful.app](https://paperful.app/) and in the guide.
  Walkthroughs: [first fill](docs/first-fill.md),
  [grow the library](docs/grow-library.md),
  [tidy a collection](docs/tidy-library.md). Recapture:
  `scripts/docs/capture_workbench.py`.
- **`paperful coverage`:** briefing / note / file DOI lists vs `-C` membership
  (`in_collection` / `missing` / `ambiguous`). Always dry-run; pack under
  `state/coverage/` (`paperful.coverage.pack.v1`). `ingest-dois --from-pack`
  accepts coverage packs. Sibling of `refs gap`.
- **Run witness:** optional `witness` (`paperful.witness.v1`) on every
  `paperful.run_report.v1` — config SHA-256, Paperful version, profile, scope,
  fetch sources, LLM/RAG tip. Pack steps record `witness_id`. Not part of the
  required `RUN_REPORT_KEYS` freeze. `refs gap`, `coverage`, and `snowball apply`
  write command reports so they join the pack trail.
- **CORE doctor check:** green either way — reports whether `core_api_key` is
  set (optional OA lane already in `DEFAULT_SOURCES`).
- **GUI run SSE:** `GET /v1/runs/{id}/events` pushes command status until
  `done`/`failed`; workbench Activity uses `EventSource` with JSON poll fallback.
  See [gui.md](docs/gui.md#run-status-sse).
- **Literature-discovery Wave 1 (roadmap row 22):** `paperful mcp` adds read-only
  `gaps`, `snowball_search`, `export`, and `proposal_export` (same
  `paperful.agent.json.v1` builders as CLI). `paperful export-proposals` writes
  BibTeX/RIS from `state/snowball/<run>/candidates.jsonl`, watch/authorwatch
  `inbox.jsonl`, or a pack directory. Snowball `--format json` on dry-run loads
  `summary.json` when the in-memory summary is empty.
- **OpenAlex study design filters:** snowball `--study-design` / `[snowball].study_designs`
  (`rct`, `meta-analysis`, `systematic-review`, …) pushes
  `filter=study_designs.id:…` into OpenAlex search, citing, keyword, and author
  queries, and keeps a client-side guard on candidates. See
  [OpenAlex blog](https://blog.openalex.org/filter-openalex-for-rcts-meta-analyses-and-systematic-reviews/)
  and [snowball stop rules](docs/snowball.md#stop-rules).
- **`paperful authorwatch suggest` / `accept` / `delete`:** corpus-grounded people
  suggestions (`--method corpus|most_cited|coauthor|mix`, `-C`, `--limit`);
  `accept --id` (+ optional `--seed-from` backfill run). Social
  `import --source rg|linkedin|academia --file` parses saved HTML/CSV (no live
  scrape). Discover: suggestion checkboxes, member edit, delete list. Ledger:
  `suggestions.jsonl`. Roadmap row 21 shipped. See [authorwatch.md](docs/authorwatch.md).
- **Docker light/heavy packs:** `PAPERFUL_IMAGE_MODE=light` (default; `[serve]`
  only, CI) or `heavy` (`[serve]` `[llm]` `[rag]` `[browser-agent]`). Set in
  `.env` for a full local image; `make docker-build-heavy`. See [docker](docs/docker.md).
- **GUI CLI parity (Wanted / Repair / Mirror / Discover):** Repair and Mirror
  Preview run dry-run then Apply invokes the same domain entrypoints as the CLI
  (`lint`, `fix-metadata`, `dedupe`, `versions`, `attachments`, `ocr`, `sync`,
  `snapshot`, `restore`, `cache clean`). Wanted Advanced: attach, recover,
  handoff, inbox drain, reachout, Grab year/type/retry/browser-agent flags.
  Discover Advanced: crawl knobs (including Twenty writeback), profile save,
  refs gap, ingest-dois, authors, packs promote; queue/watch briefing and
  digest can file a collection note (`paperful:frontier-briefing`). Route
  table: [gui.md](docs/gui.md).
- **GUI thickening:** **Ask** (default nav) runs cited Ask and, when Advanced is
  on, batch Ask. **Index** runs `rag ingest`, `rag search`, `rag questions`,
  `rag answered`, and collection `synthesize`. Advanced **Briefs** runs
  collection `summarize` / `synthesize`.
  Per-item summarize in Wanted/Library drawers (`/item/{key}/summary`, `/wanted/summarize`).
  Discover: snowball kinds (search/hybrid/doi/orcid/collection), keep/skip, profile run,
  resume, queue briefing/digest, watch via `save_watch` (profile required);
  authorwatch list create/add/remove/resolve/run/import/suggest/accept/delete +
  people briefing; Preview apply before snowball/inbox apply. Route table:
  [gui.md](docs/gui.md).
- **Repair / Mirror (Advanced):** Preview runs real library cores and writes review
  tokens under `state/gui/previews/`; Apply consumes the token (409 when the preview
  file changed). Covers `lint` (read-only), `fix-metadata`, `dedupe`, `versions`,
  `attachments`, `ocr`, plus `sync`, `snapshot`, `restore`, and `cache clean`.
- **Index RAG/ask CLI parity:** Ask and batch Ask take item keys, types, years, top-k,
  and custom system prompts (inline → upload → path → `state/prompts/` → `[rag].prompt`
  / focus). Batch adds force and questions file upload. Index also runs
  `rag questions` and `rag answered` (`state/rq-answered/`, `pack.md`). See
  [rag.md](docs/rag.md#workbench-advanced-index) and [gui.md](docs/gui.md).

### Changed

- **Docs / 1.0:** ROADMAP trust checklist, releases contract, and workbench
  status treat 1.0 as complete. Ask lives on `/ask`; Index stays Advanced
  ingest/search.
- **Ask on the default nav:** `/ask` is a first-class page (Wanted, Discover,
  Ask, Library, …). Index stays Advanced ingest/search. `POST /index/ask` and
  `POST /index/ask-batch` remain aliases.
- **Docs screenshots:** workbench stills show forms in use (selected Wanted
  rows, Discover query, Index search + Ask), not empty landing pages.
  Recapture: `scripts/docs/capture_workbench.py`.
- **Wanted row ticks:** Preview / Grab / Attach labels switch to “selected”
  when table checkboxes are ticked (they sit outside `#wanted-form` and
  point at it with the `form` attribute).
- **Workbench chrome:** product box mark + Nunito wordmark top-left; cream paper,
  Fraunces / Nunito / Source Sans 3, and accent buttons match the public site.
- **Library collections:** nested `<details>` groups by path (AO → Mini meta
  studies → Coffee); item counts no longer render as a dict `.items` method.
  Parent rows no longer treat the disclosure marker as a grid cell, so names,
  item counts, and missing-PDF counts line up with the column headers.
- **Compose `up` → GUI:** `docker compose up` serves the workbench at
  http://127.0.0.1:8765 (assumes setup done). CLI one-shots stay
  `docker compose run --rm paperful <cmd>`. `compose.gui.yaml` is a no-op shim.
- **Docker doctor guide:** default `doctor` inside Compose no longer waits for
  Enter. It prints fix steps once; opt in with
  `docker compose run --rm paperful doctor --guide`.
- **Schema freeze for 1.0:** `RUN_REPORT_SUMMARY_KEYS` now includes always-emitted
  rollups (`retryable`, `browser_misses`, `not_downloaded`, `paywall_prices`,
  `agent_after_playwright`). Frozen top-level keys for `refs_gap.pack.v1`,
  `inbox.proposal.v1`, and `note.v1`. Golden fixtures under `tests/fixtures/` and
  `tests/test_schema_freeze.py`. Registry + tiers in [developer.md](docs/developer.md).
- **Docs:** command reference covers `urls`, `htmlpdf`, `cache`, and `jobs`.
  Workbench pages, the public install snippet, and `paperful serve --help`
  match Grab (disk only) → Attach (library write), `docker compose up` (no
  `gui` profile), and loopback-only `PAPERFUL_OLLAMA_HOST` rewrites.
  See [gui.md](docs/gui.md) and [commands.md](docs/commands.md).
- **Roadmap / 1.0 scope:** 1.0 now includes the workbench GUI (illuminate and
  run CLI workflows) and interactive Ask (chat-over-collection RAG in the GUI).
  Post-1.0: local OpenAlex snapshot phases 2B/2C, Firefox extension,
  alert loop (watch / authorwatch poll → ingest → briefing). See [ROADMAP](docs/ROADMAP.md#product-split-10-vs-post-10).
- **Roadmap / adapters:** Mendeley and EndNote no longer gate 1.0; docs stay
  honest (seeking testers; Zotero well-tested).
- BBNJ author-site / authorwatch dogfood plan: [bbnj-author-lanes](docs/bbnj-author-lanes.md)
  (`-C ocean/BBNJ`, test sibling `ocean/BBNJ-test`). Workflows pack slug is
  `ocean-bbnj`, not `bbnj`.
- `authorwatch run` maps a spent OpenAlex daily budget to exit 2 with a retry
  line (no traceback).
- **Workbench health chip:** ordinary HTML pages no longer run full `doctor`
  (was 15–30s and felt like an endless load). The chip stays amber until
  **System** refreshes it; `/system` still runs doctor. See [gui.md](docs/gui.md).

### Added

- **Ask:** cited, threaded `ask` when `[rag]` and `[llm]` are on and the index
  has rows. The page is `/ask` on the default nav (see Changed). Collection
  chip is the scope; turns persist under `state/rag/threads/`
  (`paperful.rag.thread.v1`). Batch Ask (`state/ask-batch/`) is on that page
  when Advanced is on. Index runs `rag ingest`, `rag search`, and synthesize;
  per-item summarize stays in drawers. Advanced **Briefs** runs collection
  `summarize` / `synthesize`. See [gui.md](docs/gui.md).
- **GUI P0:** required `paperful.item.v1` keys frozen (additive extras survive
  snapshot); restore is create-missing (DOI → key → title+year; skip gone /
  foreign schema; one folder per key). `paperful serve` is a localhost HTTP
  skeleton (`uv sync --extra serve`) over the same builders as `--format json`
  / MCP. No SPA, no `--apply` over HTTP. See [gui.md](docs/gui.md).
- Opt-in all-in E2E for keyword `NBA` (2025–2026) on throwaway `-C e2e/NBA`:
  `make e2e-nba` / `scripts/e2e_nba.py`, profiles `e2e-nba-search` /
  `e2e-nba-run`, hermetic `tests/test_e2e_nba.py`, marker `e2e_live`
  (`PAPERFUL_E2E=1`). Playbook: [e2e-nba](docs/e2e-nba.md).
- Browser agent: `[browser_agent].fallback_model` (one retry before final
  `not_found`, not on captcha), documented `use_vision` with preflight/doctor
  checks, `recover --from-last-run` / `--from-last-run-mode` / `--limit`, and
  promotable fetch-wins from agent step traces (`steps` in `fetch-wins.jsonl`).
- Mirror-first gaps: Mendeley and EndNote `changes(since)` (Mendeley
  `modified_since` / `deleted_since`; EndNote `sdb.eni` mtime) so both take
  the mirror path; offline freshness lines include last-refresh written/gone
  counts; non-PDF stored attachments copy when `pdfs=all`; standalone notes /
  attachments under `out/_notes/` and `out/_attachments/`; `paperful cache
  clean` (dry-run unless `--apply`) for absorbed or stale `state/pdf-cache/`
  files. `attachments` still reads live children (still open on the roadmap).
- CLI question-centric RAG: `ask --from-file` batch packs
  (`state/ask-batch/`, `paperful.ask_batch.v1`, resume-safe); `--focus`
  presets (`default|questions|gaps|methods|answered`) and `--prompt FILE`;
  `rag questions` (rules + optional `--llm`) → `state/rag/questions/`;
  `rag answered` (`--from-file` / `--from-extract`, `--after-item`) →
  `state/rq-answered/` (`paperful.rq_answered.v1`). Config:
  `[rag].focus` / `prompt` / `dest` / `extract_questions_llm`; profile `focus`.
- `paperful snowball digest --run-id` and `snowball watch digest` write a
  frontier rollup (`digest.md`): new / exists / version / deferred, overlap
  detail on the top new rows, a suggested `-C`, and queue / apply / resume
  paths. `snowball watch run --digest` writes the watch file after a
  successful run. Still no scheduler and no silent creates; `--apply -C`
  files the same `paperful:frontier-briefing` note as thin briefing.
  launchd / systemd / cron examples are in [snowball.md](docs/snowball.md#watch).
- `paperful authors -C …`: authors/orgs frequency from scope (`--min-count`,
  `--max-authors`, `--format json`). Dry-run prints tables. `--apply` writes
  `state/reports/<scope>-authors.json` (`paperful.authors_report.v1`) and seeds
  `state/author-packs/<slug>.proposed.toml` (top people; preserves listing URLs).
  Corporate `name`-only creators are orgs (report-only). Then `twenty lookup` /
  `snowball packs promote`.
- `paperful collections add --keys-file` — file existing library item keys into
  `-C` (membership only; dry-run unless `--apply`; added / already-in /
  not-found). `--format json`. Summary under `state/collections-add/`. Bare
  `collections` / `collections list` still print the tree. Not an MCP tool.
- `paperful reachout -C …`: contact-only list of missing PDFs. Never fetches.
  CSV (`--to`) with emails from item metadata, then Twenty contacts when
  `[twenty].enabled` (`--lookup` for a live People search). `--non-oa-only`
  keeps paywalled / no_oa / license_blocked. `--handoff tabs` opens existing
  ResearchGate publication URLs so **you** click Request. Does not send mail.
- `paperful authorwatch`: ORCID/OpenAlex people lists, cursor `run` (optional
  `--backfill-from`), `apply -C` (no `[snowball] enabled`). First `run` without
  `--backfill-from` does not open the library. `--apply` needs write API.
  CSV/JSON/ORCID import; social `--source` without `--file` prints the export
  recipe (no scrape). Ledger: `state/authorwatch/<name>/`. See
  [authorwatch.md](docs/authorwatch.md).
- `paperful ask --format json` (`paperful.agent.json.v1`; implies `--no-stream`).
  Snowball `search` / `hybrid` / `doi` / `orcid` / `collection` / `run` /
  `resume` share the envelope with `snowball apply`. `--format json` writes one
  object on stdout (progress on stderr). `paperful mcp` stays optional stdio
  sugar for `refs_gap` and `ask` over the same builders.
- Opt-in ResearchGate request **handoff**: `[request].channels = "rg"` opens an
  existing `researchgate.net/publication` URL in the system browser so **you**
  click Request full-text. Paperful never automates the click (RG ToS) and does
  not search ResearchGate. Ledger: `state/author-requests.jsonl`. `--request-rg`
  / `--re-request` on `gaps` / `run --handoff`.
- `paperful twenty sync -C …` creates or enriches Twenty People from library
  authors (`--apply`; dry-run default). Fills blank homepage/email and appends
  extras. Keywords include `paperful` plus the collection slug, and a note
  titled Paperful records the action. `lookup` stays CRM-read-only.
  `author_site` runs after open-access and campus lanes and before Scholar,
  using a promoted pack, `state/author-contacts/`, then a capped People
  website lookup. `--twenty-writeback` on `run` or snowball preflight appends
  a SearXNG personal page onto a unique Person and does not create one.
  No mail. Guide: [Twenty and SearXNG](docs/snowball.md#twenty-and-searxng).
- `paperful playbooks probe --corpus FILE` fetches each grey-playbook target
  and passes only when the first candidate is a real PDF (at least
  `--min-bytes`, default 10KB). `--save` writes a replay snapshot. The public
  corpus is `tests/fixtures/grey/corpus.toml`. PDF-shaped links rank ahead of
  section paths such as `/meetings/` or `/iris/`.
- Scholar late tail: `[fetch].order = "policy"` (default) runs opted-in Google
  Scholar after campus/grey, interleaved with `browser_agent` when that lane is
  on (`[scholar].when = auto|phase|interleave`). `[handoff].scholar` adds a
  Scholar results URL for misses. Opt-in `[serpapi].enabled` plus env
  `SERPAPI_API_KEY` is a paid Scholar **link-discovery** lane after local
  routes (`[serpapi].max_calls`, default 20, `0` unlimited; `--serpapi-max`
  per run). See [SerpApi](docs/serpapi.md).

### Changed

- The builtin ocean grey pack adds `rfmo-docs`, `iucn-dosi`, and
  `thinktank-ocean`, and no longer includes IEA, IRENA, OECD, or WHO.
  Those four, plus UNEP and UNDP, ship as optional copies in
  `paperful/data/grey_playbooks_examples/`. Point `grey_playbooks_dir` at
  that folder, or copy the files into your own packs directory. The ocean
  builtin stays on by default and is not in that folder.

### Added

- Snowball `--dedupe-scope` on crawl/run/resume/apply/watch; `--seeds-file`
  (DOI/ORCID lists); trailing `*` keyword stem expansion; `--dedupe-after
  classify|apply`; opt-in `--author-site-preflight` (co-author graph + proposed
  `state/author-packs/`) and `snowball packs promote`. `author_site` grey lane
  stamps `grey:author_site` (not a default `run` source). Resume re-fingerprints
  merged OpenAlex rows before auto-create.
- `--format json` (`paperful.agent.json.v1`) on the remaining batch verbs
  (`gaps`, `lint`, `fix-metadata`, `dedupe`, `snowball apply`, `summarize`,
  `synthesize`, `restore`, `import`, `recover`, `ocr`, `all`, inbox
  proposals, `notes delete`). Mixed `--apply` batches exit **3**. Legacy
  `--json` on `lint` / `gaps` / `dedupe` is unchanged unless `--format json`
  is also passed.
- `paperful notes delete`: dry-run then `--apply` trash of Paperful-owned
  notes only (`--type`, `--model` / `--except-model`, `--all` with TTY
  confirm or `--yes`). Never parent items.
- `doctor` ambers when the RAG index is behind the mirror.

- `paperful acronyms` harvests collection-scoped all-caps tokens into
  `state/acronyms/` (`paperful.acronyms.v1`). `fix-metadata` and parent create
  keep those tokens uppercase when recasing ALL CAPS titles.
- `paperful snowball briefing --run-id` and `snowball watch briefing` write
  markdown from a saved queue or watch inbox. No silent creates; `--apply -C`
  files a collection note tagged `paperful:frontier-briefing`.
- Research-pack playbook: [docs/research-pack.md](docs/research-pack.md).
- `--format json` (`paperful.agent.json.v1`) and exit **3** (partial batch) on
  `run`, `refs gap`, `ingest-dois`, and `inbox drain`. `paperful mcp` is a thin
  stdio server for dry-run `refs_gap` and read-only `ask`.
- Paperful notes lead with scannable prefixes (`Summary (model):`, `Attach:`,
  `Duplicate:`, `Linked:`) plus a `paperful.note.v1` HTML comment.
- Handoff lists rank by in-corpus cite count from the newest refs-gap pack ×
  miss-surface severity, then openable URLs.
- `paperful ask --thread` stores turns under `state/rag/threads/` and retrieves
  on a rewritten follow-up query. Prompted `ask` always threads.

- Frozen miss-surface enum (`no_doi`, `paywalled`, `no_oa`, `fetch_failed`,
  `license_blocked`, `import_ok`) on `run --dry-run`, `gaps --list-missing`,
  handoff exports, and `paperful.run_report.v1` items. Unpaywall / OpenAlex
  stamp `license`, `oa_status`, and `version` on candidates, manifest rows, and
  `record.json` (`fetch.oa`). Config: `[oa_honesty].stamp_fields` and
  `license_block`.

`paperful refs gap` scans collection PDFs for cited works that are not in the library and writes `state/refs-gaps/` (`paperful.refs_gap.pack.v1`). `paperful ingest-dois --from-file` (or `--from-pack`) creates metadata parents in `-C` only with `--apply`; dry-run reports exists / unresolved / held. Inbox can use a match ladder (`[inbox].match`) and gated or high-bar auto create-on-unmatched (`inbox proposals list|apply|reject`). Default inbox behaviour stays DOI attach only. Created parents take `--tag`, `[snowball]` / `[ingest].default_tags`, `from-<seed-slug>` (snowball seed or ingest file stem), `inbox-created`, and `inbox:<dirname>`.

Pipeline tests that stub EZProxy now set a campus prefix, so the preflight that drops an unconfigured `ezproxy` source no longer skips those runs.

Docs: Wave D honesty. Compose-first stranger path names CI job `docker`
(doctor without Zotero = exit 2). README leads with trust-the-disk
(`gaps` → `attachments` → `run`/`out/` before summarize/Ask). CLI-first today;
operator console parked post-1.0. Paperful **attach** vs TranscriptX **admit**
in [docs/TERMS.md](docs/TERMS.md). `--link` documented as advanced surgery only.
LLM labelling (LiteLLM experimental banners / paid-provider CI) was skipped
this wave.

New: ask your library. `paperful rag ingest` builds a search index from the
PDFs and abstracts in the mirror, and `paperful ask "question"` answers from it,
streaming the answer and listing the papers and pages it cited. `ask` with no
question prompts for several; each is answered on its own. `paperful rag search`
shows the matching passages without a chat model, and `paperful rag status`
compares the index with the mirror. All of it is off until `[rag].enabled =
true`, needs `paperful[rag]` (LanceDB), and reads `out/` only: it never calls
the reference manager. Embeddings default to `nomic-embed-text` on Ollama
(`bge-m3` for multilingual libraries, or LiteLLM); each embedding model keeps
its own index under `state/rag/`. Ingest is incremental and resumable. Scans
are OCR'd before indexing and PDFs with a text layer are not; note that
`[rag].ocr = "auto"` rewrites scanned PDFs under `out/` without an `--apply`
flag (`ocr = "off"` or `--no-ocr` turns that off). `[rag].auto_ingest = true`
indexes new PDFs after `run`, `attach`, `inbox`, `snapshot`, `ocr --apply` and
`snowball`; it is off by default. `[rag].parser = "docling"` is available with
`paperful[rag-docling]`. `doctor` gains RAG rows. See `docs/rag.md`.

**Mirror first.** Commands now work from the copy under `out/` and use the
reference manager only to refresh that copy and to write back when asked.

- Each command first asks Zotero what changed since the last refresh and
  rewrites only those item folders. With nothing changed that is six
  requests. Before, every command listed the library through the API, and
  scoping one collection read every attachment in the library first.
- `paperful sync` does that refresh on its own. `--full` reads the whole
  library, `--dry-run` counts and writes nothing. The first refresh reads
  the library once (about a minute for 22,000 items).
- With Zotero closed, `collections`, `gaps`, `lint`, `export`, `ocr`,
  dry-runs, and `run` (without attach) carry on from the mirror and say how
  old it is. `--offline` (or `PAPERFUL_OFFLINE=1`) never contacts Zotero.
  `sync`, `snapshot`, `restore`, `attachments`, `attach`, and any `--apply`
  still need it and exit 2.
- A write to Zotero (`attach`, `fix-metadata --apply`, `dedupe --apply`,
  `versions --apply`, summary and remark notes, snowball and `import`
  creates) now updates that item's folder in the same step. Before, the
  mirror was stale until the next `snapshot`.
- **Behaviour change:** `[mirror].pdfs` defaults to `all`. `paperful sync`
  copies every PDF Zotero holds into its item folder, once; expect the
  mirror to grow by about the size of your Zotero storage. `lazy` copies a
  PDF the first time a command needs it (`additional` is the old name and
  still loads). `none` keeps them out. Files already in `state/pdf-cache/`
  are moved in rather than copied again.
- An item trashed, merged, or deleted in Zotero keeps its folder and is
  marked in its record; commands leave it out. `[mirror].gone = "trash"`
  moves the folder under `out/_trash/` instead. Nothing under `out/` is
  deleted. `sync` refuses to mark more than half the mirror as gone (a
  different library) without `--accept-gone`.
- A retitled item's folder is renamed instead of a second one appearing. An
  item that changes collection takes its folder with it.
- Annotations are copied to `annotations.json` beside the record.
- A Zotero read that fails is now an error, not an empty answer. `snapshot`
  and `sync` skip the item, keep what is on disk, and say how many could not
  be read. Before, a stalled API could replace a full record with an empty
  one, and a failed note lookup could post a duplicate note.
- `attachments` no longer downloads each file to see whether it is there.
- New config: `[mirror].refresh` (`auto` / `manual`), `[mirror].gone`
  (`mark` / `trash`). `doctor` shows when the mirror was last refreshed.

Every command that walks the library now says what it is doing. `lint`,
`fix-metadata`, `attachments`, `versions`, `snapshot`, `restore`, `import`,
`export`, `ocr`, `summarize` and `synthesize` show the same live progress bar as
`run` and `snowball`: items done, the item in hand, elapsed time and ETA. `lint`
also shows the running finding count. Loading the library scope shows a spinner
in those commands and in `run`, `gaps`, `collections` and `inbox`. With `--json`
the bar goes to stderr and only on a terminal, so stdout stays JSON. Ctrl-C
during `lint` keeps the findings so far: it prints them, writes the run report
with `flags.interrupted`, and exits 130.

`snowball resume` after an OpenAlex budget stop during a keyword search now
keeps the original `max_candidates` (including `all`) instead of capping the
search at `per_hop_limit`.

Snowball reference recovery from publisher landing pages keeps references with
no DOI when the page lists references as `<li>` items, so they reach the title
match instead of being merged into one entry and dropped.

`run` stops asking Google Scholar after the first clear block. An HTTP 429,
503, or CAPTCHA / `/sorry/` page skips Scholar for the rest of the run instead
of one request per queued item; those items are left `retryable` for the next
run.

Removed the legacy flat-PDF migration. A flat `Author - Year - Title.pdf` and
its `*.paperful.json` card are no longer moved into an item folder by `snapshot`
or `run`, and `doctor` no longer ambers on mixed flat + folder trees. The
`snapshot` summary drops its `migrations` count.

`snowball orcid` accepts several ORCID iDs in one crawl (shared caps / gate /
`-C`), matching multi-DOI positionals. Profile save takes repeatable `--orcid`
and writes `orcids = [...]`; legacy singular `orcid` still loads.

Creating library parents (snowball ingest, restore, import) Title-Cases ALL
CAPS scholarly titles before write, using the same rules as `fix-metadata`.
DOI work titles adopted by `fix-metadata` get the same pass so Crossref/
OpenAlex ALL CAPS does not land in Zotero.

Mid-run EZProxy re-login pauses the Rich fetch progress bar so the Y/n prompt
(and headed-login Enter confirm) stay visible instead of being overwritten.

`doctor --probe` no longer prints Playwright `TargetClosedError` / "Task was
destroyed" noise: Chromium readiness is checked via `playwright install
--dry-run` instead of starting a throwaway sync driver before the live probes.

`session login` CDP attach uses Playwright `no_defaults` so cookie export
works against system Chrome that rejects `Browser.setDownloadBehavior`
("Browser context management is not supported"). Requires Playwright ≥1.60.

`run` releases the vault Chromium before headed EZProxy re-login so system
Chrome can open the shared profile (preflight `session_ok` otherwise held the
SingletonLock and the login window never appeared).

`doctor --probe` hits Scholar / EZProxy `session_ok` (vault Chromium when
available) and ambers when cookie files exist but campus CAS or a captcha
still blocks. Default `doctor` stays file-presence only. The same vault-faithful
probe runs before batch 1 of `run` when `ezproxy` is in sources.

One-page PDFs are gated by text density (`gate_short_pdfs`, default on). Sparse
stubs (few words — ethics/consent forms) soft-reject so later sources can still
run. Denser one-pagers (letters, short comments) save to `out/` with reason
`short_pdf` and wait for `paperful attach --allow-short-pdf`. Tune with
`short_pdf_min_words` (default 200).

Vault PDF fetch follows SSO interstitials, playbook rewrites, citation PDF
links, View PDF controls, and viewer iframes before giving up. Successes append
`state/fetch-wins.jsonl` (no query string). `paperful playbooks propose` /
`promote` write user-owned `learned.toml` under `grey_playbooks_dir`.
`[playbooks].promote` defaults to `gated`; `auto` waits for `auto_min_hits`
(default 2) and can still promote a fluke. `run --promote` overrides one run.
Learned files stay in `state/` and `packs/` (gitignored, including Docker
`PAPERFUL_DATA`).

Configurable PDF drop folder (`[inbox].dir`) for manual downloads after soft
blocks. `--handoff watch` opens tabs then polls the folder; `paperful inbox
watch` / `drain` are a long-running sidecar and one-shot drain. Files match by
PDF DOI (FIFO of openable misses during a handoff session). `inbox watch` /
`drain` default to the whole library so one drop folder serves every topic;
`-C` is an optional narrow. Unmatched PDFs move to `unmatched/`. Reports:
`state/runs/<stamp>-inbox.json`.

`run` and `all` accept `--browser-agent` / `--no-browser-agent` to override
`[browser_agent].during_run` for one invocation (default stays on when
`llm.enabled`).

A `javascript:void(0)` (or other non-http) PDF link is a failed download for that item. It no longer aborts `run` when the HTTP client has cookies.

The run summary counts items that did not yield a PDF by reason — captcha, cloudflare, paywall, and a plain not-found — one reason per item. When the browser agent reads a publisher price on an unsaved article, that price is logged on the item and the summary totals it (`€79.90 for 2 articles`).

Long PDF runs pause a blocked source instead of dropping it for the rest of the process, and a 429 does not open that circuit. When EZProxy is configured, `run` probes the vault before batch 1. An expired campus session skips further proxy wraps; on a TTY, `run` offers re-login at the next batch boundary and again after the fetch (`ezproxy_relogin`) for items left `retryable` / `session expired`. A miss from every source stays `not_found` with reason `closed`. Europe PMC tries the PMC render URL when a PMCID is present. OpenAIRE is a DOI source for repository copies. A preprint that misses open access is tried once against its published DOI, without changing the library DOI.

`snowball --direction similar` adds one ranked hop: works that share the seed's references, then Semantic Scholar recommendations. A saved queue with no `deferred.json` resumes into create and PDF fetch without searching OpenAlex again.

A depth-0 snowball search stays on the hit list. Citation backends fill empty
fields on those hits and do not import their references. A reference title is
the structured article title, never the raw citation. A blank or citation-shaped
title is filled from the OpenAlex work before the year filter; if that still
is not a work title, the row is not created. `fix-metadata` replaces a blank,
`(untitled)`, or citation-shaped title from the DOI without `--overwrite`,
and does not replace that DOI from the bad title. A DOI with a unicode hyphen,
a doubled hyphen, a `/figures/`, `/tables/`, or `/metrics` suffix, or a Wiley
SICI missing a colon, is looked up as the bare DOI. Snowball still refuses to
store a reference list entry as the title: author-year lines such as
``Xiao B, Wu H, Wei Y (2018) Simple baselines…`` stay blank until the work
record supplies the article title.

`paperful attachments` compares PDF attachments to `out/` and writes a report.
It does not change Zotero unless you also pass `--fix-broken`, `--merge-files`,
`--rename`, or `--link` with `--apply`. Repairs use a file already in the
mirror. `--link` points a personal library at that file and is refused for
groups. Tablet send/get stays outside this command.

A readable line sits on the parent item beside the PDF provenance stamp.
`[remarks].surface` is `note` (default), `tag`, or `off`. Attach writes
"Free copy from Unpaywall." (and a DOI-mismatch sentence when that applies).
`dedupe --apply` writes "Same paper as Smith 2019, which already has the
PDF." on the spare copy before the merge. Snowball, when it creates an item,
can write "Cited by N papers in this collection." from OpenAlex reference
lists cached under `state/cites/`, plus a seed-overlap sentence when at
least two seeds from that run point at the work.

`paperful ocr` adds an OCRmyPDF text layer to scanned PDFs under `out/`
(`--apply`; dry-run lists them). `--attach` uploads that file beside the
scan. It is an optional `all` step, not in the default chain. Summarize,
lint PDF-DOI, and synthesize then read the text that was already there.

First run copies
`config.minimal.toml`. `--preset oa` drops EZProxy. Empty `email` with
Unpaywall in `sources` is a red `doctor` row (`unpaywall_email`, exit 2).
`paperful jobs` lists verbs by job. `run` fills items already in the library;
`snowball` grows it. A quota on the run summary says the PDF is in `out/`
and to run `attach` after freeing Storage.

Public pitch is the five jobs — library, find, completeness, mirror, control —
rather than a Zotero sidecar. The catalogue stays an adapter: Zotero is well
tested; Mendeley and EndNote are seeking testers. See [Why Paperful](docs/why.md).

Snowball wave 5: `hybrid` (keyword hits, then one hop), `approve-each` for short
lists, overlap ranking, Crossref and Semantic Scholar metadata fill, and
`languages`, `min_seed_citations`, `note_provenance`, and `backends`. Optional
`--refine` writes query suggestions and does not create items.

Snowball wave 3: ORCID and collection seeds, `--direction cites|both`, depth
above 1 (soft ceiling 5) under the existing caps, `approve-batch` queues with
`keep` plus `paperful snowball apply <run-id>`, and profiles for `orcid` /
`collection` modes.

`recover` / `browser_agent` stop the browser-use agent as soon as a valid PDF
is on disk (size stable across two polls), instead of burning the remaining
step budget after a successful click. The recover task tells the agent to quit
immediately on access blocks (403 / "Request blocked" / paywall) and never open
search engines or support/help pages; Paperful also force-stops if the page URL
becomes Google/Bing/DuckDuckGo or a support/contact path, so ignored
instructions cannot burn the wall budget.

Importing browser-use no longer prints pyzotero's per-request log
(`INFO [httpx2] HTTP Request: GET http://localhost:23119/...`). Those lines
were appearing while the library was listed and over the fetch progress bar.

## 0.9.0 — 2026-09-22

Google Scholar is opt-in: dropped from `DEFAULT_SOURCES` and
`config.example.toml` so a fresh `doctor` stays green without a Scholar
session. Add `"scholar"` to `sources` (and usually `session login scholar`)
when you want that lane. `doctor --guide` remediation for a red Zotero row
now matches the exit-ladder diagnosis codes (`zotero_down` /
`zotero_api_off` / `zotero_bad_host`, including the Host vs
`PAPERFUL_ZOTERO_HOST` tip). Sphinx Start here lists Docker and Zotero
setup before Commands.

`recover` / browser-use launch with system Chrome (`channel="chrome"`) so the
agent matches `session login`. Default browser-use extensions stay on (popup /
cookie helpers); empty cached ``.crx`` files are dropped so a failed download
is retried instead of breaking extraction.

Shared 1.0 leftovers that remain after the item/restore lock: workbench GUI
P1–P3b (read-only review through Ask in the browser). Snapshot/restore is
create-missing, not a lossless identity round-trip.

## 0.8.0 — 2026-09-22

Zotero PDF attachments carry a provenance note (`paperful oa:unpaywall`,
`campus:ezproxy`, `grey:<playbook>`, `pirate:scihub`, …). A PDF DOI that
differs from the library item adds `warn:pdf_doi_mismatch` and still attaches.
`run --strict-pdf-doi` saves that file and skips attach;
`attach --allow-pdf-doi-mismatch` attaches it later.

`run` prints `downloaded N · attached M · deferred K · not_found J · write-api yes|no`
before the summary table. `summary.write_api` is part of the required
`paperful.run_report.v1` key set (extra keys may still be added). This is not
a 1.0 tag.

`doctor --json` prints check codes. Next steps branch on Zotero down, API off,
a bad Host header, and Zotero 7–9. Quota and auth failures print one operator
line. The operator install card is `docker compose build` (build-local only;
no PyPI, no `docker pull`). `uv` is the contributor path.

When `[llm].enabled` and `paperful[browser-agent]` are on, `run` appends the
`browser_agent` lane after Scholar / EZProxy / htmlpdf and fires it only if
one of those vault lanes was tried and failed. Playwright releases the
session profile before browser-use starts. `paperful recover --item` still
targets named keys. `[browser_agent].during_run = false` turns the auto-lane
off. `browser_agent` stays out of `DEFAULT_SOURCES`.

`paperful all` runs the usual operator chain in one process: `gaps`, then
`run --try-all --retry-failed --upgrade-linked`, `lint`, `fix-metadata
--apply`, and `summarize --apply`. It stops on the first failure. Named run
configs (`paperful profile save`, `[profiles.*]`, `profiles/<name>.toml`
beside `config.toml`) store that SCOPE and those flags. `--profile` also
works on the individual verbs. This is not a grey-lit playbook and not a
pack. See [Workflows](docs/workflows.md).

Public pitch is a local library sidecar: disk ledger first, Zotero as the
live catalogue. **Zotero is the well-tested adapter.** Mendeley and EndNote
are in the tree and seeking testers — not the supported path. See
[Why Paperful](docs/why.md), [Mendeley](docs/mendeley.md), and
[EndNote](docs/endnote.md). `paperful import` / `export` move RIS, BibTeX,
and EndNote XML. Mendeley PDF download follows the 303 to object storage
without the API token. EndNote reads SQLite `reference_type` (not XML
numbers) and group membership from `groups.spec` / `members`. The comparison
pages now include
`snapshot` / `restore`, grey-literature playbooks, and opt-in `summarize` /
`synthesize`, and they point scan OCR and chat agents at zotero-agent and
zotero-mcp.

`paperful pack open` / `close` / `show` groups one operator sequence into
`state/packs/<id>.json` (`paperful.pack.v1`). `gaps`, `lint`, `summarize`, and
`fix-metadata` (including dry-run) now write `state/runs/<stamp>-<command>.json`
and leave `state/last-run.json` to `run` and `recover`. `PAPERFUL_PACK=off`
keeps a command out of the open pack.

`synthesize` writes a literature review from existing `summarize` notes
(`state/reports/<slug>.html` and, by default, a standalone note in the
collection). `summarize` and `synthesize` take `--to disk|zotero|both`
(default `both`); `--to disk` leaves the Zotero tree clean. `--apply` on
`summarize` still requires a note and conflicts with `--to disk`. Ollama
calls from those two verbs set `num_ctx` from the prompt, capped by
`[llm].max_num_ctx`.

Browser session Playwright work runs on a dedicated thread so parallel OA
downloads no longer trip ``Cannot switch to a different thread`` (which left
Scholar/EZProxy as immediate ``browser (error)`` misses).

`--year-from` / `--year-to` and `--type` / `-T` restrict collection-scoped
commands (`run`, `lint`, `fix-metadata`, `dedupe`, `gaps`, `summarize`,
`synthesize`, `snapshot`, `restore`) by publication year and Zotero item type. `summarize --apply` creates child notes
without pyzotero's `item_template()` (the Zotero local API has no `/items/new`).
`fix-metadata` recases ALL CAPS scholarly titles to Title Case; filename
titles stay lint-only.

Sci-Hub skips items dated after 2021 (and drops from the run when
`--year-from` is past that coverage year), matching thin post-2021 ingest.

`paperful snapshot` writes a per-item restore folder under `out/`
(`record.json`, optional PDF, notes) plus an index, collection tree, and
ledger pointers. `[mirror].pdfs` is `additional` (default), `all`, or `none`.
`paperful restore` is a dry run until `--apply`, and `--apply` only creates
what is missing. A flat PDF plus legacy `*.paperful.json` card is moved into
the item folder.

## 0.5.0 — 2026-09-21

Optional local-first LLM is off by default (Ollama on loopback; LiteLLM via
`paperful[llm]`). `fix-metadata` can propose grounded titles; `lint` can flag
PDF identity mismatches; `summarize` writes `state/summaries/` and `--apply`
updates a tagged Zotero child note. `recover` is a separate browser-agent
lane (`paperful[browser-agent]`, Python 3.11+), not part of `run`. `out/` is
documented as a quiet collection-shaped PDF mirror; house sync stays outside
Paperful.

`paperful dedupe` writes a collection-scoped duplicate pack (normalised DOI,
then title+year) and trashes only on `--apply`. Same-DOI groups with divergent
titles are held. Title+year groups need `--apply-medium`. `paperful gaps`
counts missing PDFs, linked-URL-only items, and missing DOIs. Crossref
year-backfill ingest and CRM contact scans stay outside this tool.

Publisher PDF URLs that Unpaywall / OpenAlex / Semantic Scholar “find” often
403 on a cookie-only GET (Elsevier ScienceDirect especially). `run` now
retries those through the session Chromium profile, wrapping the URL in
EZProxy when `ezproxy_base` is set. A publisher host that already 403’d is
not tried again by the next OA source. EZProxy landing pages use the same
profile when it exists.

## 0.3.0 — 2026-09-10

Usual path is `uv`. Docker Compose is an optional one-shot image (Python +
Poppler + Chromium); Zotero and headed `session login` stay on the host. Bare
`docker compose run --rm paperful` is `doctor`.

`paperful doctor` walks amber/red remediations on a TTY (`--guide` /
`--no-guide`). Playwright is a core dependency; Chromium installs on first
`session login`. Login prefers system Chrome/Edge (CDP) so Google SSO works;
`--engine playwright` is the fallback.

## 0.2.0 — 2026-09-10

Docker Compose is the preferred operator deploy: one-shot CLI image talks to
host Zotero (`PAPERFUL_ZOTERO_HOST` / Host-header fix for
`host.docker.internal`), durable data outside the repo. Optional
`grey_playbooks_dir` loads extra pack TOML files (merged after builtin, before
inline). See [Docker](docs/docker.md).

## 0.1.0 — 2026-09-10

First usable local Zotero gap-filler: `doctor` → `collections` → `run --dry-run`
→ `run` → `report`.

### Known limits (not 1.0 yet)

- `paperful.item.v1` and snapshot/restore keys may still move. Mendeley and
  EndNote are seeking testers. This tree is not tagged 1.0.
- Open-access fill is DOI-scoped. Unpaywall often returns a landing page with
  no PDF. Grey literature is the configured playbooks only, not a universal
  harvester. Sci-Hub is opt-in and thin after ~2021. A full Zotero file quota
  can leave the PDF only in `out/`.
- A mismatched PDF DOI still attaches unless `--strict-pdf-doi` is set. The
  note then includes `warn:pdf_doi_mismatch`.
- Required `paperful.run_report.v1` keys are frozen; extra keys may still be
  added.
- Collection resolve failures print the spec; they do not yet suggest closest
  paths.
- Provenance notes are Zotero-only.

### Honest defaults

- Sci-Hub is opt-in and off by default.
- Zotero 7–9: download to disk only; attach needs Zotero 10+.
- `--preset eoi`: open access + campus EZProxy (no Scholar, no Sci-Hub).
