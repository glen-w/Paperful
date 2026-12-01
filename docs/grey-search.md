# Web grey search

Discover grey literature (reports, working papers, author PDFs) from a query.
This is **not** a Google or Scholar HTML scraper. Paperful calls a
[SearXNG](https://docs.searxng.org/) JSON API you configure
(`[searxng].base_url` or `SEARXNG_BASE_URL`). It is **not** a `paperful run`
source: apply creates metadata parents; PDFs still come from Wanted /
`paperful run` so grey playbooks stay in charge of the fetch.

Distinct from [snowball search](snowball.md) (OpenAlex keywords) and from grey
**playbooks** (URL already on the item → PDF). Search finds URLs; playbooks
fetch.

## CLI

```text
paperful search "BBNJ" OR "biodiversity beyond national jurisdiction" \
  --hosts example.org \
  --max 30 --format json
paperful search "BBNJ" --apply -C ocean/BBNJ
paperful search --run-id <id>
paperful search --list
paperful search watch save bbnj-grey --query "BBNJ" --hosts example.org --interval-days 7
paperful search watch run bbnj-grey          # first time: baseline, inbox empty
paperful search watch run bbnj-grey --force  # skip the interval wait
paperful search watch apply bbnj-grey -C ocean/BBNJ          # dry-run
paperful search watch apply bbnj-grey -C ocean/BBNJ --apply  # metadata parents
paperful search watch show bbnj-grey
paperful search watch list
paperful search watch save bbnj-grey2 --from-run <run-id>   # copy query and hosts from state/search/<run-id>/
paperful search watch due           # watches whose interval has elapsed
```

`--filetype pdf` (default) appends `filetype:pdf` to the query. Pass
`--filetype none` to skip that suffix, or `--filetype both` to run one query
with `filetype:pdf` and one without. `--hosts` is an allowlist and is also
injected as `site:` ORs. Known hosts (`[search].auto_hosts` plus playbook
hosts) land as `status=new`; other HTML landings land as `review` (inbox, not
auto-create). Dry-run prints a table (`new` / `review` / `exists` / `blocked`).
`--apply -C` creates only `new` rows as `blogPost` / `webpage` / `report`
parents (URL + Extra provenance `web:searxng` or `grey:<playbook>`).
`search watch apply --apply` also creates `review` inbox rows. `--out-dir`
writes the `paperful.search.v1` pack only; it does not imply `--apply`.

Exit **2** when SearXNG is unset (`paperful doctor` shows the same amber row).

On a TTY, a live run prints a scope line, a SearXNG query counter, a probe
bar (`n/N` with host and title), a library check spinner, and an apply bar when
`--apply` is set. `--format json` keeps stdout to the final JSON envelope only
(no progress on stdout).

## Ranking

Blocked hosts (Scholar, ResearchGate, Wikipedia, doi.org, …) and large
publisher platforms are dropped. Remaining hits prefer `.pdf` / playbook
rewrites, then HTML landings (blog/post paths score higher). Optional HEAD/GET
probe (`--no-probe` to skip) distinguishes PDF from HTML. Empty SearXNG /
HTTP 429 is a **partial** run (`engine_suspended` when the engine is down),
not a crash. Cite-support NLI is not used as a relevance judge.

## Store

`state/search/<run-id>/` (`paperful.search.v1`; gitignored with `state/`):

| File | Contents |
| --- | --- |
| `meta.json` | Query, filetype, hosts, engine host (not a secret-bearing URL), caps |
| `hits.jsonl` | Ranked rows (`url`, `title`, `score`, `host`, `playbook`, `kind`) |
| `candidates.jsonl` | Post-filter / probe |
| `summary.json` | hits, kept, exists, blocked, new |

Cache JSON lives under `state/search/cache/` (not the peer-review SearXNG folder).

## Watch

`paperful search watch` is a pull-only URL poll. First `run` baselines every
hit into `seen.json` and writes nothing to the inbox. Later runs propose
unseen URLs (not DOIs — grey reports often have none). `--interval-days`
(default 7, `0` = every run) uses the same due-date helper as
[`keepup`](keepup.md); Paperful **does not** schedule watches — cron
`search watch run`. `--force` ignores the interval. `watch apply -C` is
dry-run unless `--apply` (metadata parents only; PDFs stay Wanted /
`paperful run`). Distinct from [`snowball watch`](snowball.md#watch)
(OpenAlex works) and [`authorwatch`](authorwatch.md) (people).

Ledger under `state/search/watches/<name>/` (`paperful.search.watch.v1`):

| File | Role |
| --- | --- |
| `watch.json` | Query, hosts, filetype, `interval_days`, `baseline_at`, `last_run_at` |
| `seen.json` | URL identities already recorded |
| `inbox.jsonl` | Append-only proposed hits |
| `applied.json` | URLs already created by `watch apply --apply` |

## Discover Web

Discover → **Web** (default visible; hide with `[ui].web_search = "off"` in
Settings). Same Preview → apply honesty as Topic / People. Copy on the tab:
PDFs still need Wanted. The tab can **Save watch** / **Run** a saved grey
watch (inbox on disk). Apply from the CLI.

## Example

```text
paperful search "BBNJ" OR "biodiversity beyond national jurisdiction" \
  --hosts example.org \
  --max 20
```

Then `--apply -C ocean/BBNJ` (or the collection chip on Discover → Web) and
`paperful run` / Wanted for PDFs. Blog and webpage parents print through the
`htmlpdf` lane (PDF snapshot plus a `.md` sidecar next to the file). Factory
collect runs one SearXNG search per distilled query (`[factory].grey_filetype`,
default `both`) and auto-applies only `new` rows. Snowball uses the same helper
with `--web` / `[snowball].web`.
