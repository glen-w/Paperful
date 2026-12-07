# Paperful documentation

New here? [paperful.app](https://paperful.app/), then
[Walkthroughs](walkthroughs.md). Four ways to wire it up:
[Example setups](example-setups.md). Search order:
[How it works](how-it-works.md).

Paperful is a **local research workbench** for a Zotero library you already
keep. It lands literature on this machine, keeps watches and author lists
current, answers questions over PDFs you hold, and offers writing help
(peer review, suggest edits, extra-cite suggestions). Open access first;
campus EZProxy when you have it. A folder copy stays on disk. The tested
catalogue is Zotero ([adapters](adapters.md)). [Terms](TERMS.md).

Clone the repo, then `docker compose build` and `docker compose up` →
`http://127.0.0.1:8765` ([GUI](gui.md)).
[Docker](docker.md) (light / heavy packs). CLI: `docker compose run --rm paperful …`.
Host workbench without Docker: `uv tool install "paperful[serve]"` (or
`pipx install "paperful[serve]"`) then a one-line `email` in `config.toml`;
campus login and HTML PDF need `paperful[serve,browser]`
([releases](releases.md#releases-and-stability)). Fetch stance:
[legal and privacy](legal-privacy.md).
Contributors: [`uv`](https://docs.astral.sh/uv/). Stability: [releases](releases.md).
Why this shape: [Why Paperful](why.md).
Tools in one place: [What it does](what-it-does.md).

```{toctree}
:maxdepth: 2
:caption: Start here

how-it-works
first-10-minutes
what-it-does
walkthroughs
example-setups
first-fill
grow-library
tidy-library
gui
why
docker
zotero
commands
firefox
workflows
research-pack
dedupe
config
architecture
developer
quiet-mirror
TERMS
releases
```

```{toctree}
:maxdepth: 2
:caption: Using paperful

mendeley
endnote
adapters
sources
screen
sr-mode
peer-review
rewrite
stuff
evidence
ezproxy
research-ops
sessions
legal-privacy
serpapi
camofox
grobid
ai
ai-declarations
llm
rag
wiki
browser-agent-models
```

```{toctree}
:maxdepth: 1
:caption: Product

comparison
comparison-reference
snowball
authorwatch
network
grey-search
keepup
since
metrics
ROADMAP
```
