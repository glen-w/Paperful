# Configuration (`config.toml`)

Copy `config.minimal.toml` for a first run (email, paths, open-access sources)
or `config.example.toml` for the full file. Both are tracked; `config.toml` is not.

**Docker:** prefer relative `out_dir` / `state_dir` (`"out"` / `"state"`). Paths
with `~/…` expand to the container user's home (not the Compose `/data` mount),
so host `session login` and `docker compose run` will disagree about where
cookies live. `paperful doctor` ambers when that happens.

**Grey literature and no-DOI items** — Unpaywall and most DOI sources cannot
resolve PrepCom papers, many DOALOS/UN docs, or undocs without a DOI. `direct`
uses **declarative grey playbooks** (rewrite / scrape / synthesize). Grey-lit
packs: UNGA/undocs · BBNJ/DOALOS · ISA, plus FAO and ocean hosts
(RFMOs, IUCN/DOSI, IDDRI/Pew). Energy (IEA, IRENA) and other international
orgs (OECD, WHO, UNEP, UNDP) ship as optional example files under
`paperful/data/grey_playbooks_examples/`. Add your own hosts in `config.toml`.
Skip-host URLs (YouTube, Scholar, …) still
synthesize from Extra/title when a playbook matches. Then `htmlpdf` can print
DOI-less `document` / `report` pages. Otherwise the manifest records
`no_identifier`. See [Grey literature playbooks](#grey-literature-playbooks)
and [architecture](architecture.md).

| Key | Default | Meaning |
| --- | --- | --- |
| `email` | `""` | Contact address for Unpaywall, Crossref, NCBI, and polite OpenAlex use. Required when `unpaywall` is in `sources` |
| `manager` | `zotero` | Library adapter. `zotero` is the tested default. `mendeley` / `endnote`: [adapters](adapters.md). EndNote writes are an import bundle, not an edit of the `.enl` file |
| `[mendeley].client_id` / `client_secret` | `""` | Elsevier OAuth app from [dev.mendeley.com/myapps.html](https://dev.mendeley.com/myapps.html). Or `PAPERFUL_MENDELEY_CLIENT_*`. See [Mendeley](mendeley.md) |
| `[mendeley].redirect_uri` | `http://127.0.0.1:8765/callback` | Must match the app. Host-only (`session login mendeley`) |
| `[endnote].library` | (none) | Path to the `.enl` file. Matching `.Data` (with `sdb/sdb.eni`) must sit beside it. See [EndNote](endnote.md) |
| `out_dir` / `state_dir` | `out` / `state` | PDF tree; manifest, patches, PDF cache, run reports, and write key |
| `[mirror].pdfs` | `all` | PDFs the manager already holds: `all` (copy every one into its item folder; `paperful sync` does the first pass), `lazy` (copy one when a command first needs it; `additional` is the old name), `none` (keep them out of the mirror). `run` always writes PDFs it downloads |
| `[mirror].refresh` | `auto` | `auto`: each command refreshes the mirror from the manager before it reads. `manual`: only `paperful sync` does. `--offline` or `PAPERFUL_OFFLINE=1` skips the manager for one command |
| `[mirror].gone` | `mark` | An item trashed, merged, or deleted in the manager: `mark` keeps its folder in place and marks the record; `trash` also moves the folder under `out/_trash/`. Nothing is deleted either way |
| `[extension].snapshot` | `auto` | Firefox capture only. `auto` refreshes `out/` once before a plan or apply, even when `[mirror].refresh` is `manual`. `off` skips that refresh. A live Zotero read still runs when Zotero is open. See [Firefox](firefox.md) |
| `[extension].collection` | `Capture` | Collection path for a page that is in neither the mirror nor Zotero |
| `[extension].drop` | (empty) | Where the add-on stages PDFs and HTML snapshots. Empty uses `[inbox].dir`, or `state/capture/drop`. The host also copies a just-downloaded file from your user Downloads folder into this directory. See [Firefox](firefox.md) |
| `[extension].concurrency` | `2` | How many selected tabs the add-on saves at once (1–4) |
| `[oa_honesty].stamp_fields` | `license`, `oa_status`, `version` | Which Unpaywall / OpenAlex fields are written to `record.json` (`fetch.oa`) and the manifest on successful fetch |
| `[oa_honesty].license_block` | `[]` | Substrings; when a stamped `license` matches, the run records `license_blocked` and does not save the PDF |
| `[[exclude]]` | (none) | Protect collection subtrees from library writes. See [Exclude / protect collections](#exclude--protect-collections) |
| `[remarks].surface` | `note` | Where the readable lines go: where a PDF came from, which duplicate to keep, and why a snowball hit belongs. `note` (child note), `tag` (parent tag), or `off`. The PDF attachment stamp stays the machine token |
| `sources` | `unpaywall` → `openalex` → `arxiv` → `biorxiv` → `europepmc` → `semanticscholar` → `core` → `openaire` → `direct` → `ezproxy` → `htmlpdf` | Default **head** of a run. `[fetch].order = "policy"` (default) still runs these first; `scholar` and `scihub` are **not** included unless you opt in. When `scholar` is in `sources`, policy places it in the **late tail** (one try before `browser_agent` when that lane is on). `order = "list"` honors this array. `core` is skipped until `core_api_key` is set. `openaire` looks up repository copies by DOI |
| `[fetch].order` | `policy` | `policy` late-tails Scholar / Camofox / `browser_agent` / SerpApi / Sci-Hub (and academic `htmlpdf`). `list` is the configured `sources` order |
| `[scholar].when` | `auto` | `auto`: interleave with `browser_agent` when that lane is on, else one late Scholar phase. `phase`: Scholar burst then agent. `interleave`: always pair |
| `[serpapi].enabled` | `false` | Paid Google Scholar **link discovery** after local routes. Needs env `SERPAPI_API_KEY`. Never a silent default. See [SerpApi](serpapi.md) |
| `[serpapi].max_calls` | `20` | Paid Scholar searches this run. `0` = no cap. `--serpapi-max` overrides one run |
| `[camofox].enabled` | `false` | Opt-in Camoufox recover lane after vault browsers, before `browser_agent`. Needs an external camofox-browser server. Never a silent default. See [Camofox](camofox.md) |
| `[camofox].during_run` | `true` | Inject on `run` when enabled. `--camofox` / `--no-camofox` override one run |
| `[camofox].base_url` | `http://127.0.0.1:9377` | REST base for the camofox-browser server |
| `[camofox].max_wall_s` | `90` | Wall-clock budget per item for the scripted grab |
| `[grobid].enabled` | `false` | Opt-in GROBID sidecar for `extract-sections`, `[rag].parser = "grobid"`, and peer-review `--lane marg` chunking. Needs an external GROBID server. Never a silent default. See [GROBID](grobid.md) |
| `[grobid].base_url` | `http://127.0.0.1:8070` | REST base. Loopback is rewritten to `host.docker.internal` inside Compose (`PAPERFUL_GROBID_HOST`) |
| `[grobid].timeout_s` | `120` | Full-text POST budget |
| `[grobid].allow_remote` | `false` | Permit a non-local host. PDF bytes then leave this machine |
| `[grobid].consolidate_header` | `0` | GROBID Crossref header consolidate. Keep `0` to stay local |
| `[grobid].consolidate_citations` | `0` | GROBID Crossref citation consolidate. Keep `0` to stay local |
| `[updates].check` | `false` | Opt-in: `doctor` asks PyPI for the latest paperful version and notes when a newer one exists. No telemetry; the answer is cached in `state/update-check.json` for 24h. Off by default |
| `[handoff].scholar` | `true` | Put a Scholar results URL on miss rows and open it in the system browser when there is no direct PDF URL |
| `[request].channels` | `off` | Author-request policy: `off` \| `rg` \| `email` \| `both` \| `rg_then_email_after_days`. **`rg` is handoff-only:** opens an existing ResearchGate publication URL in your system browser so **you** click Request full-text (RG ToS). Paperful never clicks and does not search RG. `email` / delay are recorded for later mail-merge; Paperful does not send mail. Override one `gaps` / `run --handoff` / `reachout` with `--request-rg` / `--no-request-rg`. `--re-request` ignores the `state/author-requests.jsonl` ledger |
| `[request].email_after_days` | `14` | Used when `channels = rg_then_email_after_days` (policy only until a draft verb exists) |
| `[twenty]` / `[searxng]` | off | Optional CRM and metasearch for author pages. Not part of a normal fill. Knobs and what the products are: [Twenty and SearXNG](#twenty-and-searxng) |
| `verify_doi` | `true` | Check library DOIs against Crossref/OpenAlex before fetching; may swap DOI **in memory** for that run. `false` leaves an existing DOI as `doi_verified=unknown` and does not swap |
| `core_api_key` | `""` | CORE API bearer token ([register](https://core.ac.uk/services/api)); empty skips the `core` source. `doctor` reports whether it is set (green either way) |
| `ezproxy_base` | `""` (disabled) | Campus proxy prefix ending in `url=` — see [Campus EZProxy](ezproxy.md) |
| `ezproxy_relogin` | `true` | On a TTY, prompt to re-login before batch 1 (failed probe), at the next batch boundary mid-run, and after the fetch for session-expired items. `--no-ezproxy-relogin` skips |
| `ezproxy_cookies` | `state/ezproxy-cookies.txt` | Compat Netscape dump after `session login ezproxy` |
| `scholar_cookies` | `state/scholar-cookies.txt` | Compat Netscape dump after `session login scholar` |
| `grey_playbooks_builtin` | `true` | Load the packaged ocean/governance example pack |
| `grey_playbooks_dir` | (none) | Directory of extra pack `*.toml` files (merged after builtin, before inline). Relative paths resolve against the config file's folder. Learned recipes go in `learned.toml` inside this directory |
| `[playbooks].promote` | `gated` | `gated` only logs fetch wins. `auto` writes `learned.toml` after `auto_min_hits` matching wins. **Auto may promote flukes** (one-off article URLs, cookie-banner clicks). `run --promote` overrides one run |
| `[playbooks].auto_min_hits` | `2` | How many matching wins `auto` needs before writing a recipe. Manual `playbooks promote` can install a single cluster |
| `[[grey_playbooks]]` | (none) | User rewrite/scrape/synthesize rules; same `name` overrides the pack |
| `attach` | `true` | CLI: attach into Zotero after `run` (`--no-attach` overrides). Needs Zotero 10 or newer |
| `[ui].attach_mode` | `auto` | Workbench Grab write: `auto` (default) attaches when Zotero 10+ can write; `manual` leaves Attach as a separate button. Settings shows **After Grab** after at least one PDF has been attached via the workbench |
| `[ui].citation_map_edit` | `both` | Discover map library panel: `sidebar` / `popup` / `both` / `off` |
| `[ui].citation_map_auto_search` | `false` | After **Add to library** on the map, also run Find PDF for that item |
| `[ui].citation_map_remove` | `trash` | Map **Remove from library** behaviour (trash only for now) |
| `[ui].coauthor_network` | `on` | Discover People co-author map: `on` / `off` |
| `[ui].web_search` | `on` | Discover Web tab (SearXNG grey search): `on` / `off` |
| `PAPERFUL_UI_TOKEN` / `serve --ui-token` | (unset) | Env / flag, not a `config.toml` key. When set, every workbench request except `/health` needs `Authorization: Bearer …` or `X-Paperful-Token`. Loopback stays open if unset. See [SECURITY.md](https://github.com/glen-w/Paperful/blob/main/SECURITY.md) |
| `[ui].library_page_size` / `library_page_sizes` | `50` / `25, 50, 100, 200` | Rows per page on Library and Wanted, and the choices in the per-page select |
| `[search].max` | `20` | Default kept hits for `paperful search` / Discover Web. CLI `--max` overrides |
| `[search].probe` | `true` | HEAD/GET first bytes for PDF vs HTML. CLI `--no-probe` skips |
| `[search].auto_hosts` | `()` | Extra hosts treated as known (auto `new`) with playbook hosts. Others stay `review`. [Web grey search](grey-search.md) |
| `[search].gate` | `dry-run` | Default gate for snowball `--web` apply (`dry-run` / `auto`) |
| `app_name` | `paperful` | Name shown in Zotero's authorisation dialog |

Leave `ezproxy_base` empty (or remove `ezproxy` from `sources`) if you do not
use a library proxy. Google Scholar is off until you add `scholar` to
`sources` (and usually run `session login scholar`). Policy mode then runs it
**late**, not in the middle of campus/grey. Paid [SerpApi](serpapi.md) Scholar
search is off until `[serpapi].enabled` and `SERPAPI_API_KEY`; cap with
`[serpapi].max_calls` / `--serpapi-max`. Opt-in [Camofox](camofox.md) is off
until `[camofox].enabled` and a reachable server at `[camofox].base_url`.
Opt-in [GROBID](grobid.md) is off until `[grobid].enabled` and a reachable
server at `[grobid].base_url`.
Sci-Hub is off by default, may be opted in at the user’s own risk, and legal
compliance is the user’s responsibility. See [Sci-Hub](scihub.md).
Items dated after 2021 are not sent to Sci-Hub; a `--year-from` past that
year drops it from the run list.

Tuning knobs (thresholds, concurrency, User-Agent, OpenAlex snapshot hosting)
live under [Advanced](#advanced).

## Run configs (profiles)

A **profile** stores one SCOPE plus the fetch/write flags you would otherwise
repeat on the command line. It is not a grey-lit playbook and not a
[pack](commands.md). Full recipes: [Workflows](workflows.md).

| Term | Meaning |
| --- | --- |
| Profile / run config | Named SCOPE + policy (`collections`, years, types, `try_all`, …) |
| `paperful all` | `gaps` → `run` → `lint` → `fix-metadata` → `summarize` |
| `--preset oa` | Open-access sources only (the default list without `ezproxy`). CLI flag or `preset` on a profile. `config.minimal.toml` is this list |
| `--preset eoi` | OA + EZProxy; no Scholar, no Sci-Hub. Same names as the default `sources` list today |
| Playbook | Grey-lit URL → PDF rule |
| Pack | Witness of one executed sequence under `state/packs/` |
| Snowball profile | `kind = "snowball"`. `run` and `all` refuse it. Use `paperful snowball run --profile` or `paperful snowball profile save` |

**Where files live.** Beside `config.toml`:

- `[profiles.<name>]` tables in that file
- `profiles/<name>.toml` in the same directory (overlay: file wins per key)

Relative `profiles/` follows the config file, including Compose `/data`.
Profiles are not written under `state/` (that tree is backup-excluded).

**Precedence** for `paperful all` and `paperful profile show`:

1. Builtin `all` policy when the profile omits a key: steps `gaps`, `run`, `lint`, `fix-metadata`, `summarize`; `try_all`, `retry_failed`, `upgrade_linked`, and `apply` true
2. `[profiles.*]`
3. `profiles/<name>.toml`
4. `--profile` or `-f` / `--run-config`
5. Explicit CLI flags

A bare `paperful run --profile` does **not** inherit the builtin `all` flags.
Omitted `try_all` stays off unless the profile sets it.

| TOML key | CLI |
| --- | --- |
| `collections` | `--collection` / `-C` (repeatable; replaces the list) |
| `library` | `--library` / `--no-library` |
| `types` | `--type` / `-T` |
| `year_from` / `year_to` | `--year-from` / `--year-to` |
| `limit` | `--limit` / `-n` |
| `try_all` | `--try-all` / `--no-try-all` |
| `retry_failed` | `--retry-failed` / `--no-retry-failed` |
| `upgrade_linked` | `--upgrade-linked` / `--no-upgrade-linked` |
| `no_attach` | `--no-attach` / `--attach` |
| `scihub` | `--scihub` / `--no-scihub` |
| `preset` | `--preset` (`eoi`) |
| `sources` | `--sources` (comma-separated; TOML is an array of strings) |
| `apply` | `--apply` / `--no-apply` on `all`, `fix-metadata`, and `summarize` |
| `overwrite` | `--overwrite` / `--no-overwrite` on `fix-metadata` |
| `steps` | `--steps` (comma-separated). Optional extras: `snapshot`, `dedupe`, `synthesize`, `ocr`, `gaps_handoff` |
| `require_summarize` | `--require-summarize` — exit 1 if `summarize` cannot run because the LLM is off |
| `handoff` | `--handoff` on `all` / `run` (`list` \| `tabs` \| `walk` \| `watch`) |
| `gaps_handoff` | `--gaps-handoff` on `all` (defaults to `handoff` for the `gaps_handoff` step) |
| `include_doi_tabs` | `--include-doi-tabs` |
| `downloads_dir` | `--downloads-dir` |
| `promote` | `--promote` (`gated` \| `auto`) |
| `htmlpdf` | `--htmlpdf` (`off` \| `gated` \| `auto`) |
| `upgrade_snapshot` | `--upgrade-snapshot` / `--no-upgrade-snapshot` |
| `keep_snapshot` | `--keep-snapshot` |
| `ezproxy_relogin` | `--ezproxy-relogin` / `--no-ezproxy-relogin` |
| `twenty_writeback` | `--twenty-writeback` / `--no-twenty-writeback` |
| `request_rg` | `--request-rg` / `--no-request-rg` |
| `re_request` | `--re-request` |
| `description` | `profile save --description` |

`profile save NAME` writes `profiles/NAME.toml` from the flags on that
invocation (plus `--profile` / `-f` if you are copying one). It refuses to
overwrite unless `--force`. It does not edit `config.toml`.

```toml
[profiles.bbnj-journal]
description = "BBNJ journal articles 2021–2026"
collections = ["BBNJ"]
types = ["journalArticle"]
year_from = 2021
year_to = 2026
try_all = true
retry_failed = true
upgrade_linked = true
apply = true
```

## Grey literature playbooks

Host-specific PDF rules are **data**, not forever-hardcoded Python. Kinds:

| Kind | When | Example |
| --- | --- | --- |
| `rewrite` | Zero-fetch URL → PDF (`url_re` + `pdf_template`, or `parser = "undocs"`) | FAO `/3/{code}/` |
| `scrape` | Prefer matching hrefs on that host’s HTML landing | ISA `/documents/`, RFMO `/meetings/` |
| `synthesize` | Extra/title (or skip-host URL + Extra) → PDF URL | UN document symbol → undocs |

The packaged file
[`paperful/data/grey_playbooks_ocean.toml`](https://github.com/glen-w/Paperful/blob/main/paperful/data/grey_playbooks_ocean.toml)
is an **ocean/governance example pack** — grey-lit packs **UNGA/undocs ·
BBNJ/DOALOS · ISA**, plus FAO, RFMO, IUCN/DOSI, and IDDRI/Pew — on by default
via `grey_playbooks_builtin = true`. IEA/IRENA and OECD/WHO/UNEP/UNDP are
optional copies in
[`paperful/data/grey_playbooks_examples/`](https://github.com/glen-w/Paperful/tree/main/paperful/data/grey_playbooks_examples).
Copy those files into `grey_playbooks_dir`, or point that setting at the
examples folder. That folder does not contain the ocean builtin, so it will
not replace the shipped pack by name. Optionally set
`grey_playbooks_dir = "packs"` to load every `*.toml` in that directory (same
schema). Merge order: builtin → dir packs → inline `[[grey_playbooks]]`
(same `name` replaces earlier entries). Host ownership in the shipped files:
`un.org`, `highseasalliance.org`, and `iisd.org` belong to
`bbnj-doalos-prepcom`; `fao.org` belongs to `fao`; `iea.org` belongs to the
energy example. These rules turn a library item’s URL into a PDF. A matching
host does not mean Paperful indexes that organisation. Provenance stays
`grey:<playbook-name>`.
`paperful playbooks promote` adds `learned.toml` in that directory from local
fetch wins. Those recipes are not in the package. `[playbooks].promote = "auto"`
writes them during `run` and may promote a fluke; the default is `gated`.
PMC / arXiv / HAL stay as core OA rewrites, not playbooks. See
[architecture § Grey literature](architecture.md#grey-literature) for hosts
and symbol patterns. If you use the optional Docker image, put packs next to
config under `/data` (see [Docker](docker.md)).

```toml
grey_playbooks_builtin = true
grey_playbooks_dir = "packs"

# [playbooks]
# promote = "gated"       # gated | auto — auto may promote a fluke
# auto_min_hits = 2

[[grey_playbooks]]
name = "my_org"
kind = "rewrite"
hosts = ["example.org"]
url_re = '(?i)example\\.org/docs/(?P<code>[a-z0-9]+)/?'
pdf_template = "https://example.org/docs/{code}/{code}.pdf"
```

## LLM (optional, local-first)

Off by default. Install extras: `uv sync --extra llm` (LiteLLM for paid APIs),
`uv sync --extra browser-agent` (Python 3.11+ only, for the `browser_agent` run
lane and `recover`), or build the **heavy** Compose image
(`PAPERFUL_IMAGE_MODE=heavy`; see [Docker](docker.md#image-mode-light-vs-heavy)).
Batch recover: `recover --from-last-run` reads `state/last-run.json`
(`--from-last-run-mode`, `--limit`). Feasibility (try-it vs library scale,
OpenRouter / cost sketch): [AI](ai.md). Setup walkthrough, verbs, Docker
networking, and troubleshooting: [LLM](llm.md).

| Table / key | Default | Role |
| --- | --- | --- |
| `[llm].enabled` | `false` | Master gate |
| `[llm].provider` | `ollama` | `ollama` or `litellm` |
| `[llm].model` | `qwen2.5:7b` | Model id |
| `[llm].base_url` | `http://127.0.0.1:11434` | Ollama API. Inside Compose, a loopback URL is rewritten to `host.docker.internal` (`PAPERFUL_OLLAMA_HOST`). A remote hostname stays as configured and still needs `allow_remote` |
| `[llm].api_base` | `""` | OpenAI-compatible base when `provider = litellm` |
| `[fix_metadata].llm_title` | `false` | Grounded title proposals in `fix-metadata` |
| `[lint].llm_pdf_match` | `false` | `pdf_identity_mismatch` finding; `summarize` and peer-review review lanes refuse flagged items unless `--force` |
| `[screen].detectors` | `retracted`, `withdrawn`, `expression_of_concern`, `pubpeer`, `tortured`, `scigen`, `mathgen`, `suspect` | Which lanes run (these are the ids the config accepts). PubPeer needs `[screen].pubpeer = true` and `PUBPEER_DEVKEY` |
| `[screen].tortured_min` | `5` | Minimum tortured-phrase hits before flagging (obvious phrases always flag) |
| `[screen].pubpeer` | `false` | PubPeer batch lookup |
| `[screen].fingerprint_max_age_days` | `14` | Re-download PPS CSV dumps after this age (`doctor` ambers when stale) |
| `[screen].fingerprint_dir` | unset | Optional folder with `tortured.csv` / `.json` (and `scigen`, `mathgen`, `suspect`). Relative paths resolve from the config file. Used when cache is missing or offline |
| `[screen].tag` | `paperful-pps` | Child note tag for `--apply` |
| `[peer_review].llm` | `false` | Shim for lane `reviewers` when `[peer_review].lanes` is empty (`--llm` / `--no-llm` add or remove that lane) |
| `[peer_review].lanes` | `[]` | Suggested review lanes to run together: `reviewers`, `marg`, `adversary`, `discipline`, `outline`, `claims`, `verify`, `context`, `context-web`. Empty → use `llm` / `advanced` shims. When non-empty those bools are ignored. `--lane` selects for one run |
| `[peer_review].tag` | `paperful-peer-review` | Child note tag for `peer-review --apply` |
| `[peer_review].ai_model` | `false` | Optional Binoculars extra (`uv pip install "binoculars @ git+https://github.com/ahans30/Binoculars.git"`). `--ai-model` turns it on for one run (no `--no-ai-model`). Missing extra records `ai_model_unavailable`. `paperful doctor` ambers only when this is on and the extra is missing |
| `[peer_review].discourse` | `true` | Academic weasel / hype / chatbot leftovers (checked). `--discourse` / `--no-discourse`. Not an authorship detector. Example Vale pack: `styles/PaperfulAi` |
| `[peer_review].vale` | `false` | Optional Vale house-style pass. `--vale` turns it on for one run (no `--no-vale`). Needs `vale` on PATH and a `.vale.ini`; missing extra records `vale_unavailable` / `vale_no_config` / `vale_failed`. Not in the Compose image |
| `[peer_review].vale_config` | unset | Path to your `.vale.ini`. Relative paths resolve from the config file. If unset, `.vale.ini` next to the paperful config is used when present. Example inis: `styles/JMLC/vale.ini.example`, `styles/JCP/vale.ini.example`, `styles/MarinePolicy/vale.ini.example` (see [peer_review](peer-review.md#example-vale-styles)) |
| `[peer_review].vale_min_alert_level` | `suggestion` | Lowest Vale level to keep: `suggestion`, `warning`, or `error` |
| `[peer_review].vale_timeout_s` | `60` | Subprocess timeout for one Vale run |
| `[peer_review].forensics` | `false` | Optional PaperGuard subprocess. `--forensics` turns it on for one run (no `--no-forensics`). Needs `paperguard` on PATH; missing extra records `paperguard_unavailable`. Not a PyPI dependency |
| `[peer_review].forensics_timeout_s` | `300` | Subprocess timeout for one PaperGuard scan |
| `[peer_review].glossary` | `true` | Fuzzy house-list acronym expansions from `state/glossary/*.json`. No findings when the directory is empty. `paperful glossary validate` / `export-vale` |
| `[peer_review].glossary_dir` | `glossary` | Directory under `state_dir` (absolute paths allowed) |
| `[peer_review].glossary_similarity_min` | `0.88` | Minimum `difflib` ratio to flag a near-miss expansion or phrase |
| `[peer_review].advanced` | `false` | Shim for lane `marg` when `[peer_review].lanes` is empty (`--advanced` / `--no-advanced`). Caps below apply to lane `marg` |
| `[peer_review].advanced_max_rounds` | `4` | Leader turns per aspect group |
| `[peer_review].advanced_max_workers` | `4` | Paper chunks (worker agents) |
| `[peer_review].advanced_max_comments` | `12` | Cap after the refine pass |
| `[peer_review].advanced_refine` | `true` | Extra pass to drop or split comments |
| `[peer_review].advanced_timeout_s` | `0` | Wall clock for the MARG-S pass (`0` → `max([llm].timeout_s, 600)`). Duplicate leader broadcasts abort (`loop`); overrun records `timeout` |
| `[peer_review].advanced_aspects` | `[]` | MARG aspect ids. Empty → `experiments`, `clarity`, `impact`. Allowed: those plus `theory`, `policy`, `evidence-base`. Do not enable all six by default |
| `[peer_review].claims_max` | `8` | Cap on extracted claims for the `claims` lane |
| `[peer_review].claims_max_comments` | `16` | Cap on `claim_thin` / `claim_unsupported_in_text` / cited-source findings |
| `[peer_review].claims_timeout_s` | `0` | Wall clock for the `claims` lane (`0` → `[llm].timeout_s`) |
| `[peer_review].claims_cite_max_sources` | `3` | Max held cited works scored per claim (`state/rag/text`; no web fetch) |
| `[peer_review].verify_timeout_s` | `0` | Wall clock for the `verify` lane (`0` → `max([llm].timeout_s, 600)`) |
| `[peer_review].verify_max_comments` | `16` | Cap on suggested comments from `verify` |
| `[peer_review].verify_max_segments` | `8` | Max logical segments in the `verify` swarm |
| `[peer_review].context_timeout_s` | `0` | Wall clock for `context` / `context-web` (`0` → `max([llm].timeout_s, 600)`) |
| `[peer_review].context_max_comments` | `12` | Cap on suggested comments from the context pipeline |
| `[peer_review].context_max_hits` | `8` | Cap per retrieve round (and novelty-answer search) for local RAG hits and OpenAlex / SearXNG rows |
| `[peer_review].adversary_max_comments` | `12` | Cap on suggested comments from the `adversary` validity red-team lane |
| `[peer_review].discipline_max_comments` | `12` | Cap on suggested comments from the `discipline` claim-discipline lane |
| `[peer_review].outline_max_comments` | `12` | Cap on suggested comments from the `outline` plan-review lane |
| `[[peer_review.reviewers]]` | one implicit reviewer | `id`, optional `model` (empty → `[llm].model`), `prompt` (`default` or a path relative to the config file, then shipped `prompts/` in the install), optional `max_tokens` (default `2048`, Ollama `num_predict`; `0` omits the cap). Each reviewer call uses `[llm].timeout_s` as both wall clock and stream idle gap, with progress lines every ~30s. Builtin JSON prompts send `format=json` / `think=false` and retry once on an unusable reply. `--reviewer ID` selects a subset. Unused by `marg` / `adversary` / `discipline` / `outline` / `claims` / `verify` / `context*` |
| `[rewrite].areas` | `["style"]` | Enabled rewrite specialists: `style`, `cites`, `structure`, `comments`, or `all`. `--area` overlays |
| `[rewrite].outputs` | `["edits", "tracked"]` | `edits` (always implied), `sidecar`, `tracked` (source-matching office file), `odt`, `pdf`. `--output` overlays |
| `[rewrite].comments` | `off` | `off` / `substantive` / `all` — reviewer notes as Word comments |
| `[rewrite].max_edits` | `80` | Cap after merge |
| `[rewrite].timeout_s` | `0` | Wall clock for LLM specialists (`0` → `max([llm].timeout_s, 600)`) |
| `[rewrite].openxml_audit` | `false` | After writing `tracked.docx` / `.pptx` / `.odt`, run [openxml-audit](https://pypi.org/project/openxml-audit/) (`uv sync --extra openxml`). Diffs vs the source draft; pre-existing SDK / ODF errors are ignored. `paperful doctor` ambers only when this is on and the extra is missing |
| `[rewrite].openxml_audit_policy` | `warn` | `warn` (print, exit 0) or `fail` (exit 1 when rewrite introduced an issue) |
| `[rewrite].sanitize` | `true` | Strip hidden trackers on rewrite **copies** (`--sanitize` / `--no-sanitize`). Never the source |
| `[rewrite].sanitize_invisible` | `true` | Purge zero-width / bidi / Unicode tag characters |
| `[rewrite].sanitize_c2pa` | `true` | Strip C2PA parts from office/PDF copies |
| `[rewrite].sanitize_trackers` | `true` | Homoglyph fold + closed-class token shatter (`--tracker-scope edited\|all`) |
| `[rewrite].tracker_scope` | `edited` | `edited` (plan paragraphs) or `all` (whole copy) |
| `[rewrite].tracker_rate` | `0.08` | Fraction of eligible closed-class tokens to swap |
| `[rewrite].tracker_prose` | `true` | Extra LLM pass on already-edited paragraphs when `[llm]` is on |
| `[rewrite].facts_worklog` | `true` | Freeze list (`«PF…»`) in the rewrite prompt |
| `[rewrite].tell_regression` | `true` | Drop body edits that **introduce** stock phrases |
| `[rewrite].critic` | `false` | Optional LLM pass that may only reject edits |
| `[rewrite].stock_comments` | `true` | Discourse findings as comments (except chatbot drops). Unquoted `text_overlap` comments always (not this flag) |
| `[[rewrite.specialists]]` | builtin per enabled area | `id`, optional `model` (empty → `[llm].model`), `prompt` (`default` or a path). Separate key from `areas` (TOML) |
| `[peer_review].overlap_top_k` | `40` | Distinctive n-grams ranked for library text overlap (unquoted spans → quote/cite/review) |
| `[peer_review].overlap_n_min` / `overlap_n_max` | `6` / `12` | Word n-gram window (`cite` under 20 words; `quote` at ≥ 20) |
| `[peer_review].overlap_df_max` | `0` | Drop grams in this many other docs (`0` = auto from corpus size) |
| `[peer_review].cite_age_years` | `10` | `info` when that share of bibliography years is this old |
| `[peer_review].max_context_chars` | `24000` | LLM excerpt budget |
| `[summarize].dest` | `both` | `disk` (`state/summaries/`), `zotero` (child note), or `both`. `--to` overrides |
| `[summarize].order` | `library` | Summarize queue order before `--limit`: `library` (manager order), `newest`, or `oldest`. `--order` overrides. Undated items stay last under `newest` / `oldest`. Type stays a filter (`-T`) |
| `[summarize].style` | `plain` | Summary writing style: `plain` (default) or `ste` (ASD-STE100 Simplified Technical English constraints in the prompt + post-check) |
| `[summarize].receipts` | `false` | Drop sentences that cannot quote the held PDF and append a Receipts list. `--receipts` / `--no-receipts` override. Changes the prompt sha |
| `[summarize].ste_violation_policy` | `warn` | When `style = ste`: `warn` (keep the summary, emit a warning) or `fail` (mark the item failed) |
| `[summarize].ste_word_list_path` | unset | Optional path to an approved-word list (one word per line). Relative paths resolve from the config file. Domain words from the PDF/metadata stay allowed |
| `[synthesize].dest` | `both` | `disk` (`state/reports/`), `zotero` (standalone note in the collection), or `both` |
| `[browser_agent].during_run` | `true` | When `[llm].enabled` and the extra is installed, `run` appends `browser_agent`. Policy order tries Scholar once immediately before it. Override per run with `--browser-agent` / `--no-browser-agent` |
| `[gaps].handoff` | `list` | Default for `gaps --handoff` when the flag is omitted: `list`, `tabs`, `walk`, or `watch`. `run` only handoffs when you pass `--handoff` |
| `[gaps].downloads_dir` | `~/Downloads` | Newest `*.pdf` pickup for `--handoff walk` (empty → home Downloads) |
| `[inbox].dir` | `""` | Drop folder for `--handoff watch` / `paperful inbox` (empty = off). Not snowball’s watch `inbox.jsonl`. PDFs attach by DOI (whole library unless `-C`). `.bib` / `.ris` / `.csv` / EndNote XML rows are triaged into collections |
| `[inbox].watch_after_handoff` | `true` | After `--handoff tabs` (or `watch`), keep polling `[inbox].dir` when `dir` is set (handoff session stays collection-scoped + FIFO) |
| `[inbox].poll_seconds` | `2.0` | Poll interval while watching |
| `[inbox].settle_seconds` | `1.5` | Require stable file size before ingest |
| `[inbox].idle_seconds` | `0` | Stop after this many idle seconds (`0` = until Ctrl+C); `--idle` on `inbox watch` overrides |
| `[inbox].match` | `doi_only` | `doi_only` \| `doi+title` \| `doi+title+ocr` \| `full` (title + OCR + LLM when thin) |
| `[inbox].quarantine_after_s` | `0` | Seconds to keep an unmatched PDF in the drop folder before `unmatched/` (`0` = immediately) |
| `[inbox].ocr_for_match` | `false` | Transient OCR for matching only; does not rewrite the drop file |
| `[inbox].llm_match` | `off` | `off` \| `when_thin` \| `always`. Needs `[llm].enabled`. Below confidence → no auto-attach |
| `[inbox].llm_match_min_confidence` | `0.75` | LLM `match: true` below this does not auto-attach |
| `[inbox].llm_auto_attach_min` | `0.92` | High bar for auto-attach; otherwise a gated proposal |
| `[inbox].create` | `attach_only` | `attach_only` \| `create_gated` (proposals) \| `create_auto` (unique DOI, or a unique ISBN / report number / title+year+host) |
| `[inbox].route` | `off` | `off` \| `gated` \| `auto`. Drop folder: fingerprint + RAG + LLM lanes, then catch-all when `auto`. Handoff watch pins `-C` (FIFO); last-scope / snowball recency do not apply to a library-wide drop. Never invents a topical path |
| `[inbox].llm_route` | `off` | `off` \| `when_thin` \| `always`. Needs `[llm].enabled`. Third drop-folder lane. `route = auto` runs it whenever it is not `off` |
| `[inbox].content_route` | `off` | `off` \| `when_thin` \| `always`. Drop-folder **fingerprint** lane (IDF unigrams/bigrams over titles+abstracts per collection). `route = auto` runs this lane whenever it is not `off`. Never invents a path |
| `[inbox].file_existing` | `off` | `off` \| `gated` \| `auto`. When the PDF matches an item that already exists, add membership instead of a second parent. Independent of `create` |
| `[inbox].max_collections` | `1` | Cap on how many **existing** collections one item may join from routing (`1`–`8`). `-C` / handoff still pins a single folder |
| `[inbox].uncategorised` | `paperful_uncategorised` | Catch-all when `route = auto` and fingerprint/RAG/LLM do not agree. Created with `ensure_collection_path` if missing. Not used for handoff pins or `route = gated` |
| `[inbox].route_min_confidence` | `0.75` | Below this, routing is thin (proposal / `review/`, no auto create) |
| `[inbox].route_auto_min` | `0.92` | High bar for a **single-lane** auto pick. Two lanes agreeing still files. If nothing qualifies, `route = auto` uses `[inbox].uncategorised` instead of leaving the parent unfiled |
| `[htmlpdf].academic` | `off` | `off` \| `gated` \| `auto`. DOI journal items. `gated` proposes; `auto` attaches a page snapshot after landing checks. `--htmlpdf` overrides one `run` |
| `[htmlpdf].upgrade` | `false` | When true, `run` retries items whose only PDF is an HTML snapshot. `--upgrade-snapshot` / `--no-upgrade-snapshot` override |
| `[htmlpdf].keep_snapshot` | `false` | Leave the HTML print in place when a native PDF attaches. `--keep-snapshot` on `run` |
| `[inbox].title_resolve` | `false` | Opt-in Crossref/OpenAlex title search when local title+year is thin (not silent create) |
| `[inbox].manager_metadata_s` | `0` | Wait after attach so a manager recognizer can run (`0` when the backend has none) |
| `[ingest].default_tags` | `()` | Tags on `ingest-dois --apply` and inbox-created parents |
| `[keepup].interval_days` | `7` | Default days between `keepup run` polls (`0` = every run). Per-job `--interval-days` overrides. No built-in scheduler — cron `keepup run`. See [Keepup](keepup.md) |
| `[metrics].stale_days` | `30` | Skip `metrics refresh` rows fetched this recently (`0` = always fetch). CLI `--stale-days`. See [metrics](metrics.md) |
| `[metrics].sources` | `openalex`, `crossref` | Lookup order. `google_scholar` is refused by `config check`. `semantic_scholar` and `alphaxiv` are reserved and ignored |
| `[metrics].note_tag` | `paperful-metrics` | Child-note tag for `metrics refresh --apply` (update in place) |
| `[precedent].held_k` | `10` | Held RAG passages kept by `paperful precedent`. CLI `--held-k` / `-k` overrides |
| `[precedent].public_k` | `25` | OpenAlex / similar works kept. CLI `--public-k` overrides |
| `[precedent].search_keywords` | `true` | Also resolve OpenAlex keyword tags for the phrase (same union as snowball search) |
| `[stuff].k` | `3` | Extra library sources per claim. CLI `--k` overrides; capped by `[rag].top_k`. See [stuff](stuff.md) |
| `[stuff].min_sentence_words` | `8` | Manuscript lane: skip captions / headings / fragments |
| `[stuff].min_query_words` | `4` | Outline lane: skip empty/tiny section queries (thin headings still search) |
| `[stuff].max_units` | `200` | Cap on searched claims; overflow rows skip as `over_cap` |
| `[stuff].lane` | `manuscript` | `manuscript` (sentences) or `outline` (sections). CLI `--lane` overrides |
| `[cite_support].nli` | `false` | Optional local NLI extra (`uv sync --extra cite-nli`). Off even if installed. Not a better search of held PDF text: it scores paraphrase of a **held** abstract, same-nouns-opposite-verb, and unrelated topic words. `paperful doctor` ambers only when this is on and the extra is missing. See [rag.md](rag.md#cite-support) |
| `[snowball].default_tags` | `()` | Extra tags on snowball `--gate auto` / `apply` creates, with `--tag` and `from-<seed-slug>` |
| `[snowball].search_keywords` | `true` | On `search` / `hybrid`, union OpenAlex keyword-tag matches with full-text hits. `--no-search-keywords` keeps full-text only. Tag-only + `--prioritize popular` + `--gate auto` is the usual off-topic flood — [auto-admin](snowball.md#auto-admin-find-widely-write-narrowly) |
| `[snowball].prioritize` | `popular` | Hop-0 **search** / hybrid order: `popular` (citation count), `recency` (newest first), `historical` (oldest first). CLI `--prioritize`. OpenAlex `sort=` and the queue score; not topical relevance. Neighbour hops still use overlap rank. See [snowball](snowball.md) |
| `[snowball].study_designs` | `()` | OpenAlex study design filter (`rct`, `meta-analysis`, …). CLI `--study-design`. See [snowball stop rules](snowball.md#stop-rules) |
| `[snowball].listed_in` | `()` | OpenAlex trusted journal lists (`doaj`, `medline`, `jufo-3`, …). CLI `--listed-in`. Family aliases `cwts`, `jufo`, `norway`, `ki-jl`, `jpps`, `abdc`. Membership is not a quality score. See [snowball stop rules](snowball.md#stop-rules) |
| `[snowball].map_categories` | ten built-ins | Which literature-category ids appear on the citation map (badges/filters). Defaults include study-design ids (`evidence-synthesis`, `trials`, `clinical-trials`, …) and type ids (`preprints`, `books`, `narrative-reviews`, `commentary`). See [Citation map](snowball.md#citation-map) |
| `[snowball].map_category_defs` | `()` | Extra category tables: `{ id, label, any_study_designs?, any_types?, color? }`. Ids listed here are appended to `map_categories` when that key is unset |
| `[snowball].stop_rule` | `off` | `off`, `marginal_yield`, `asymptotic_coverage`, `budget`, or `any`. Off is one shot. A rule pauses for Keep/Skip between hops. CLI `--stop-rule`. See [snowball stopping rules](snowball.md#stopping-rules) |
| `[snowball].stop_eps` / `stop_k` | `0.01` / `2` | Marginal yield: Keep rate below `eps` for `k` hops, not before hop `k + 1`. CLI `--stop-eps` / `--stop-k` |
| `[snowball].stop_tau` / `stop_min_points` | `0.95` / `4` | Fitted Keep ceiling. Needs that many labeled hops. Config and profile only |
| `[snowball].stop_max_screened` | `0` | `budget` cap. `0` means unset. CLI `--stop-max-screened` |
| `[snowball].dedupe_after` | `off` | After create: `off`, `classify` (`state/dedupe-packs/`), or `apply` (merge high-DOI extras) |
| `[snowball].orcid_public_works` | `false` | After resolving seed DOIs, also pull that ORCID’s public-works list. Prefer `false` unless you intend a full-author crawl. |
| `[snowball].orcid_author_works` | `false` | OpenAlex `author.orcid:` full bibliography. Requires a seed paper on that ORCID; use with low `--per-hop-limit`. |
| `[snowball].hop_min_overlap` | `1` | Drop hop ≥ 1 keyword neighbours with no ref/keyword/seed overlap unless `[snowball]` or the run sets an inherited `cites_query` (keyword seeds at depth ≥ 1 default to filtering refs/cites with the seed query). |
| `[snowball].auto_apply_max` | `0` | With `--gate auto`, refuse apply when more than this many **new** rows would be created (`0` = no cap). Use for batch safety (e.g. `50`). See [auto-admin](snowball.md#auto-admin-find-widely-write-narrowly) |
| `[snowball].author_site_preflight` | `false` | Co-author graph + proposed `state/author-packs/`. Promote before `author_site` fetch. Corpus frequency without a snowball run is `paperful authors -C … --apply` |
| `[snowball].web` | `false` | After keyword search / hybrid, run SearXNG grey on the same terms (`--web` / `--no-web`). [Web grey search](grey-search.md) |
| `[authorwatch]` | — | Not parsed. Caps are `authorwatch run --max-authors` / `--per-author-limit`. `doctor` ambers lists with people and no ORCID/OpenAlex id. No social scrape |
| `[searxng].base_url` | `""` | SearXNG JSON endpoint for `paperful search` / Discover Web and author-site remainder discovery, or `SEARXNG_BASE_URL`. Never a default `run` source. Exit 2 from `search` when unset. [Web grey search](grey-search.md), [Twenty and SearXNG](#twenty-and-searxng) |
| `[ingest].dedupe_scope` | `library` | `library` or `collection` when skipping `exists` |
| `[ocr].languages` | `eng` | Tesseract languages for `paperful ocr` (`eng+fra` or `eng fra`) |
| `[ocr].auto_ignore_failures` | `true` | After `ocr --apply`, add failed or missing items to `state/ocr-ignore.jsonl` (`--no-auto-ignore-failures` skips for one run; `ocr-ignore` edits the list) |
| `[rag].enabled` | `false` | Master switch for `paperful rag` and `paperful ask`. Needs `paperful[rag]` (host `uv sync --extra rag` or **heavy** image). See [rag.md](rag.md) |
| `[rag].auto_ingest` | `false` | Index new PDFs after `run`, `attach`, `inbox`, `snapshot`, `ocr --apply` and `snowball` |
| `[wiki].auto_ingest` | `false` | After Ask / summarize / digest / factory succeed, file a page under `state/wiki/<slug>/`. Never fails the parent verb. Distinct from `[rag].auto_ingest`. Needs `[llm]` (and `[rag]` for the Ask lane). See [wiki.md](wiki.md) |
| `[wiki].from` | `ask`, `summarize`, `digest`, `factory` | Which finished artifacts may file. Unknown names are a config error |
| `[wiki].concepts` | `true` | After `wiki ingest` writes source pages, also refresh concept pages (need two sources) and `overview.md` |
| `[rag].ocr` | `auto` | `auto` runs OCRmyPDF on scans during ingest and rewrites them under `out_dir`; `off` leaves them alone. PDFs with a text layer are never OCR'd |
| `[rag].parser` | `light` | `light` (`pdftotext` / `pypdf`), `docling` (needs `paperful[rag-docling]`), `grobid` (needs `[grobid].enabled`; see [GROBID](grobid.md)), `liteparse`, or `hybrid` (both need `paperful[rag-liteparse]`; see [rag.md](rag.md#parser)) |
| `[rag].liteparse_route` | `all` | When `parser = "hybrid"`: `all`, `tables` (`table-likely` / `multi-column`), or `ocr`. Ignored otherwise |
| `[rag].embed_provider` | `ollama` | `ollama` or `litellm` |
| `[rag].embed_model` | `nomic-embed-text` | Embedding model. `bge-m3` for multilingual libraries. Each model keeps its own index under `state/rag/` |
| `[rag].embed_base_url` / `embed_api_base` | `""` | Ollama root / LiteLLM base URL for embeddings; empty uses `[llm].base_url` / `[llm].api_base` |
| `[rag].embed_batch_size` | `32` | Passages per embedding request |
| `[rag].chunk_chars` / `chunk_overlap` | `2048` / `256` | Passage size and overlap in characters. Changing them re-indexes on the next ingest |
| `[rag].top_k` | `10` | Passages sent to the chat model per question in **simple** mode, and for `rag search` (`-k` overrides) |
| `[rag].max_context_chars` | `24000` | Cap on excerpt text in the prompt |
| `[rag].hybrid` | `true` | Blend vector and full-text search; falls back to vector only |
| `[rag].abstracts` | `true` | Index the abstract when an item has no readable PDF |
| `[rag].model` | `""` | Chat model for `ask`; empty uses `[llm].model` |
| `[rag].focus` | `default` | Prompt preset for `ask` / batch: `default`, `questions`, `gaps`, `methods`, `answered`, `conflict` |
| `[rag].prompt` | `""` | Custom system prompt file; when set, overrides `focus`. Ask/batch can override per run (inline, upload, path, or a file under `state/prompts/`) — see {ref}`rag.md <workbench-advanced-index>` |
| `[rag].dest` | `disk` | Batch ask note destination: `disk`, `zotero`, or `both` (Zotero needs `--apply` + one `-C`) |
| `[rag].extract_questions_llm` | `false` | Default for `rag questions --llm` grounded extract lane |
| `[rag].ask_mode` | `simple` | Global default for Ask. `simple` is raw excerpts and one completion. `advanced` scores passages then answers. `--ask-mode` / the Ask form override one run and are not written back |
| `[rag].max_chunks_per_item` | `3` | Cap on passages from one paper in the retrieved set |
| `[rag].overfetch` | `3` | Extra index rows fetched so the per-item cap can still fill `top_k` / `evidence_k` |
| `[rag].evidence_k` | `8` | Advanced: candidate passages to summarize and score. Ignored in simple mode |
| `[rag].answer_max_sources` | `5` | Advanced: papers kept after scoring |
| `[rag].relevance_cutoff` | `1` | Advanced: drop scores below this (inclusive). Score 0 always drops |
| `[rag].summary_model` | `""` | Advanced: model for passage summaries; empty uses `[rag].model` or `[llm].model` |
| `[rag].summary_length` | `about 80 words` | Advanced: length hint in the summary prompt |
| `[rag].summary_concurrency` | `2` | Advanced: parallel summary calls |
| `[rag].evidence_fallback` | `raw` | Advanced: `raw` keeps the chunk if a summary call fails; `drop` discards it |
| `[rag].query_variants` | `1` | Advanced: extra search phrasings fused by reciprocal rank. Default stays one query |
| `[rag].insufficient_retries` | `0` | Advanced: re-gather once when the excerpts are not enough |
| `[rag].cite_hops` | `0` | Advanced: hop along on-disk citation edges inside the Ask scope. No network |
| `[rag].cite_scope` | `scope` | Advanced hop stays inside `-C` / years / types (`library` uses any indexed key) |
| `[rag].mmr_lambda` | `1.0` | Advanced: `1.0` is off; below 1 diversity-reranks candidates |
| `[rag].context_neighbors` | `0` | Advanced: append the next stored chunk onto each hit |

### Section extract (`extract-sections`)

Reads mirror PDFs and optional `state/rag/text/` cache only. No Zotero writes.
Short bodies and table-of-contents noise are left in `missing` rather than
written as garbage. Re-run with `--force` to replace an existing
`state/sections/<key>.json`.

| Key | Default | Meaning |
| --- | --- | --- |
| `[extract_sections].llm` | `false` | Default for `extract-sections --llm` (fill missing MVP fields; needs `[llm].enabled`) |
| `[extract_sections].headings` | `""` | Extra heading-synonym TOML (`canonical = ["synonym", …]` rows). Also loads `state/section-headings.toml` when present |
| `[extract_sections].fields` | `abstract`, `conclusion`, `methodology`, `research_questions` | MVP keys written under `fields` in `state/sections/<key>.json` |
| `[extract_sections].raw_map` | `true` | Include detected section headings (`sections` array) in the JSON |
| `[extract_sections].max_field_chars` | `20000` | Truncate each text field at this length |

Each populated MVP field is an object: `text`, `provenance` (`rule`, `grobid`,
or `llm`), optional `heading`, optional `pages`. Top-level `source` is `pdf`,
`abstract`, or `none`. Optional `engine` is `grobid` or `rule`. Schema:
`paperful.sections.v1` ([developer.md](developer.md)). When `[grobid].enabled`
(or `--grobid`), Paperful prefers TEI from the sidecar and falls back to
heading rules if GROBID is down or the PDF is a scan.

Timeouts, context budgets, prompt templates, tags, attachment hygiene, and
browser-agent step caps: [Advanced](#advanced).

API keys stay in the environment (never in `config.toml`).

## Exclude / protect collections

Hand-curated folders that paperful must not mutate. Top-level `[[exclude]]`
array (global safety policy — not a run profile).

```toml
[[exclude]]
path = "Hand curated"
mode = "full"

[[exclude]]
path = "Inbox/Staging"
mode = "add_only"
```

| Key | Meaning |
| --- | --- |
| `path` / `key` | Match by collection path (preferred) or stable manager key. Subtree: `Hand` covers `Hand/...` |
| `mode` | `full` — deny all writes; `add_only` — allow create / add-to-collection / ensure-path only; `custom` — set `allow_*` yourself |
| `allow_create` / `allow_add` / `allow_ensure_path` / `allow_update` / `allow_notes` / `allow_tags` / `allow_attach` / `allow_trash` / `allow_collection_notes` / `allow_merge` | Fine-grained overrides (explicit values win over the preset) |
| `protect_items` | Default `true`. Item writes (patch, notes, tags, attach, trash, merge) are blocked when the item is a member of the matched subtree |
| `skip_library_scope` | Default `false`. When `true`, items that live *only* under the rule are omitted from unscoped / `--library` item lists. Explicit `-C` still reads; writes still honour the rule |

Enforced on live library writes (Zotero / Mendeley). Denied ops raise a clear
`excluded: …` error. Reads, lint, export, and RAG are unchanged unless
`skip_library_scope` is on. `paperful doctor` lists active rules.

## Advanced

Power-user knobs. Defaults are fine for a first library; change these when a
run misbehaves or you host infrastructure yourself.

### Fetch tuning

| Key | Default | Meaning |
| --- | --- | --- |
| `doi_suspect_score` | `0.70` | Title similarity below this marks a library DOI as suspect (eligible for in-memory swap). API failure is `unknown` and **keeps** the original DOI |
| `crossref_min_score` | `0.90` | Title-similarity threshold for accepting a title→DOI match (Crossref, then OpenAlex, then Semantic Scholar) |
| `concurrency_oa` | `4` | Parallel workers for open-access sources (Scholar, EZProxy, htmlpdf, SerpApi, and Sci-Hub are serial) |
| `min_pdf_bytes` | `10000` | Smaller downloads are rejected as error pages |
| `gate_short_pdfs` | `true` | One-page density gate: soft-reject sparse stubs; hold denser one-pagers for attach |
| `short_pdf_min_words` | `200` | Below this word count, a one-page PDF is treated as sparse (not a paper) |
| `source_routing` | `true` | Skip sources that look inapplicable from item metadata; use `--try-all` (or `false` here) when Zotero fields are untrustworthy |
| `circuit_breaker_threshold` | `3` | Captcha or block-page failures before a source pauses. A 429 does not count. After the pause, one item is tried again |
| `user_agent` | Chrome-like string | HTTP `User-Agent` for source and download requests |
| `scihub_mirrors` | built-in list | Hostnames tried in order when Sci-Hub is opted in |
| `delay_serial_s` (alias `delay_scihub_s`) | `[3, 8]` | Random pause (seconds) before each serial vault / Sci-Hub / EZProxy / htmlpdf / Scholar page fetch. `delay_serial_s` wins when both keys are set |
| `mirror_failures_before_skip` | `3` | Network failures before a Sci-Hub mirror is skipped for the run |

### LLM and attachment fine print

| Table / key | Default | Role |
| --- | --- | --- |
| `[llm].allow_remote` | `false` | Allow non-loopback Ollama (LAN / explicit remote). Not required for Compose’s auto `host.docker.internal` rewrite |
| `[llm].timeout_s` | `120` | Per-completion timeout |
| `[llm].max_num_ctx` | `32768` | Cap on the Ollama context window for `summarize` and `synthesize`. The model tag must support it |
| `[lint].llm_pdf_match_min_confidence` | `0.6` | A `match: true` below this confidence is still flagged |
| `[inbox].model` / `[inbox].provider` | `""` | Per-function LLM override for inbox match; empty uses `[llm]` |
| `[summarize].prompt_template` | `default` | Or path to a custom prompt file (relative to the config file); its SHA is stamped in the note footer |
| `[summarize].max_context_chars` | `24000` | Budget for PDF text sent to the model (head + headings + tail) |
| `[summarize].tag` | `paperful-summary` | Zotero child-note tag; re-runs update the note carrying it |
| `[synthesize].prompt_template` | `default` | Report prompt, or a path relative to the config file. Wins over `layout` |
| `[synthesize].layout` | `default` | Bundled report shape: `default` (Corpus/Themes/…), `conflict` (camps and methods), `review` (question → methods → findings → limits). Distinct from Ask `--focus`. CLI `--layout` wins for one run |
| `[synthesize].max_context_chars` | `24000` | Budget for summary text in one model call (room left for the prompt) |
| `[synthesize].tag` | `paperful-report` | Base tag on the collection note. A second tag `tag:<slug>` makes re-runs update |
| `[synthesize].timeout_s` | `max([llm].timeout_s, 300)` | Per-completion timeout for the report |
| `[browser_agent].max_steps` / `max_wall_s` | `20` / `300` | Step and wall-clock caps for `recover` (agent stops early once a valid PDF lands) |
| `[browser_agent].model` | (`[llm].model`) | Larger tool-capable model for browsing only; `doctor` warns under ~10B; see [browser-agent-models.md](browser-agent-models.md) |
| `[browser_agent].fallback_model` | `""` | One retry with this tag before final `not_found` (skipped after captcha / bot wall). LiteLLM ids (`provider/model`) need `llm.allow_remote` when `llm.provider` is Ollama |
| `[browser_agent].use_vision` | `false` | Send page screenshots to the model; requires a vision-capable tag (`qwen2.5vl`, etc.) |
| `[browser_agent].use_thinking` | `true` | Pass `thinking=True` to browser-use; set `false` for non-thinking tags that reject the option |
| `[ocr].timeout_s` | `600` | Seconds allowed per PDF |
| `[attachments].fix_broken` | `false` | With `attachments --apply`, refill a ghost or broken link from `out/` when the MD5 matches |
| `[attachments].merge_files` | `false` | With `--apply`, trash extra PDF children on the same parent that share an MD5 |
| `[attachments].rename` | `false` | With `--apply`, rename files under `out/` to the mirror stem |
| `[attachments].link` | `false` | With `--apply`, stored-to-linked under `out/` (personal Zotero library only) |

### Twenty and SearXNG

Off unless you set them. [Twenty](https://twenty.com) is an open-source CRM
([docs](https://docs.twenty.com/)). [SearXNG](https://docs.searxng.org/) is a
metasearch engine, the maintained fork of SearX; public instances are listed
at [searx.space](https://searx.space/). How Paperful uses them, including
which public instances can answer, is
[snowball Advanced](snowball.md#twenty-and-searxng).

| Key | Default | Meaning |
| --- | --- | --- |
| `[twenty].enabled` | `false` | Talk to a Twenty workspace. Needs env `TWENTY_API_KEY` and `[twenty].base_url` (or `TWENTY_BASE_URL`). `twenty lookup` does not write the CRM (`--apply` caches contacts and a proposed pack). `twenty sync --apply` creates or enriches People. `twenty ocean-sync` is the nightly ocean-subcollection walk (`recentActivity` + `zotero:` keywords). `reachout` can read the cache. No mail |
| `[twenty].lookup_on_preflight` | `false` | When Twenty is ready, add CRM websites to a snowball `--author-site-preflight` proposed pack. Does not call `sync` |
| `[twenty].fetch_listing_max` | `20` | Live People website lookups per run after the contact cache, for the late `author_site` lane |
| `[twenty].writeback_listings` | `false` | With `--twenty-writeback` on `run` or snowball preflight, append a SearXNG or author-site personal page onto a unique Person. Does not create People |
| `[twenty].retry_max` | `8` | Retries after HTTP 429 or 5xx (`Retry-After`, else backoff from `retry_base_seconds`) |
| `[twenty].retry_base_seconds` | `1` | Backoff base when the response has no `Retry-After` |
| `[twenty].min_interval_seconds` | `0.15` | Minimum gap between Twenty REST calls in `twenty_request`. Match your host (self-hosted **500**/min → `0.15`; Twenty Cloud **100**/min → `0.7`) |
| `[twenty].sync_note_title` | `Paperful` | Title of the note stamped on create and enrich |
| `[twenty].provenance_keyword` | `paperful` | Keyword added beside the collection slug |
| `[searxng].base_url` | `""` | Instance root, or `SEARXNG_BASE_URL`. Paperful calls `GET /search?format=json`. A public host works only when that instance enables JSON; otherwise run your own ([install](https://docs.searxng.org/admin/installation.html)) |

### OpenAlex API limits and snapshot store

Snowball and large fills talk to the live [OpenAlex](https://openalex.org/) API
by default. A small crawl often needs no key; a free
[`OPENALEX_API_KEY`](https://openalex.org/settings/api) (environment only)
raises the daily allowance. Full limits, resume behaviour, and Semantic Scholar
keys: [snowball Advanced](snowball.md#advanced).

If you outgrow the API (heavy snowballs, shared VPN IP, institutional mirror),
you can download the [OpenAlex parquet
snapshot](https://help.openalex.org/access/snapshot/) yourself — locally or on
a shared host — and point Paperful at it. Paperful does **not** ship the dump;
most installs leave this unset.

When `[openalex_store]` is set, DOI, OpenAlex-id, and citing reads use the
**live API first**. The snapshot is the fallback when the daily budget is
spent. Citing (`works_citing` / citation-map expand) needs a prebuilt inverted
cites index — run `paperful openalex-store build-cites`, then set
`cites_index_glob`. The build is **resumable**: one works `updated_date`
partition at a time with `.done/<date>` markers (re-run after a crash skips
finished slices). Store-side cites-query / `search=` filtering is
**title-only** (`display_name`); abstract and fulltext stay on the live API.
Boolean `OR` / `AND` / `NOT` queries stay on the API. A fallback lookup that
misses `timeout_s` (default 120) counts as a failure; after `fail_limit`
(default 3) in one run, Paperful skips further snapshot calls. Keywords and
ORCID stay API-only. Citing with `study_designs` or `listed_in` also stays
API-only (older parquet may lack those fields).

When the live API daily budget is spent, DOI/id and citing (with index) keep
using the store; keyword / ORCID / full-text search still pause for
`snowball resume`.

Backends:

- `local_duckdb` — DuckDB on this machine over a local parquet glob (needs
  `duckdb` on `PATH`, or set `duckdb_bin`).
- `ssh_duckdb` — DuckDB on a remote host; Paperful SSHs in, runs SQL, and
  copies small JSON rows back.

Env overrides: `OPENALEX_STORE_SSH_HOST`, `OPENALEX_STORE_PARQUET_GLOB`,
`OPENALEX_STORE_CITES_INDEX_GLOB`.

```toml
# Optional. Most users leave this unset.
# [openalex_store]
# backend = "local_duckdb"   # or ssh_duckdb; later: http
# parquet_glob = "/data/openalex/data/works/**/*.parquet"
# cites_index_glob = "/data/openalex/cites/**/*.parquet"
# # duckdb_bin = "duckdb"
# # timeout_s = 120
# # fail_limit = 3              # skip the store after this many fallback errors in one run
# # build_timeout_s = 7200
# # snapshot_date = "2026-10-14"  # date of the full snapshot you loaded
# # ssh_host = "nuc"         # ssh_duckdb only
# # ssh_user = "you"
```

**October 2026 topic change.** OpenAlex moved works to new topic assignments
(keywords are now linked to topics). The change does not touch `updated_date`,
so an incremental sync of an older snapshot never picks it up. If you loaded
your snapshot before 14 Oct 2026, **reload it fully** from a newer release and
set `snapshot_date`; `paperful doctor` warns (amber) when `snapshot_date` is
before that day and notes when it is unset. Keyword hops against an old
snapshot return different neighbours than the live API. After the API-side
change, also run `paperful snowball watch rebaseline --all --apply` once so
reassigned works do not arrive as "new" ([Snowball](snowball.md)).