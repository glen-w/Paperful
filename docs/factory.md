# Factory

Claude, ChatGPT, and other commercial AI chatbots can quickly produce a polished and plausible draft paper that at first glance passes the eye test. Those drafts also tend to sound generic, invent or misalign citations, miss new and paywalled papers, and include a lot of filler. Paperful's `factory` command instead produces a rough working draft grounded in retrieved passages from your library. It can spare hours of tedious web-searching and phrase-finding, while leaving critical thinking and substantive editing to a human author.

It gathers as well as writes: it distills search queries, snowballs, searches configured grey literature, and fetches open-access PDFs into the target collection (unless `--skip-collect` is passed), then keeps a body sentence only when it ends with one to three resolving `[@key]` markers against held, retrieved passages. A finding from one passage keeps that one marker; a comparative or cross-cutting point cites the two or three passages that support it. Paywalled articles and grey PDFs appear when they are already on the shelf or when collect was admitted and configured to file them. Grounded means passage-tied, not complete and not proven true.

The files it writes are a working draft a human revises. They are not a journal submission.

## Subcommands and flags

```text
paperful factory --prompt "Literature review of coastal blue carbon governance" \
  -C "ocean/blue carbon" \
  --style marine-policy

paperful factory continue <factory-id> --option 1
paperful factory list
paperful factory status <factory-id>
```

- `-C` / `--collection`: target collection path or unique bare shelf name (resolves existing nested shelves cleanly, or creates a new shelf when absent).
- `--prompt`: plain-language topic or research brief (positional prompt words are also accepted).
- `--gates`: `option` (default pause after framing options), `corpus`, `outline`, `claims`, `all`, `none` (hands-off auto-pick of the best-fitting outline), or a comma list.
- `--admit`: PDF lanes during collect — `oa` (default, including `htmlpdf` for web/blog items), `campus`, `author_site`, `scholar`, `all` / `auto`, or a comma list. Sci-Hub is off by default and may be opted in only at the user's own risk; legal compliance is the user's responsibility (see [scihub.md](scihub.md)).
- `--skip-collect`: build the corpus directly from the existing collection without snowballing, grey search, or PDF fetching.
- `--resume <id>`: resume an interrupted run from `cursor.json` without repeating completed stages.
- `--style` / `--csl`: Zotero CSL slug (for example `marine-policy`) or local `.csl` file path. House Vale packs under `styles/` (for example `JCP`) may alias a CSL in `meta.json`; style URLs are not downloaded.
- `--simple` / `--complete` and `--generative` / `--all`: control the generative-AI disclosure written to `paper/declaration.md` (see [declarations](ai-declarations.md)).

## How it runs

Factory chains Paperful's local verbs in order rather than calling a monolithic writing endpoint. By default it pauses after framing options so you pick one (`paperful factory continue <id> --option N`). Draft critique uses the working-paper lanes (`reviewers` and `claims`); set `[factory].lanes = "full"` for the full review stack. Vale and [Binoculars](https://github.com/ahans30/Binoculars) run when installed; missing optional tools are recorded in `notes.md` rather than failing the run.

```mermaid
flowchart TB
  START["paperful factory · prompt plus a collection"]

  subgraph COL["1. Collect"]
    direction TB
    Q["distill · turn the prompt into focused OpenAlex queries"]
    SB["snowball · per-query crawl and capped relevant parent creation"]
    GY["search · grey PDFs and institutional pages via SearXNG, if configured"]
    RN["run · fetch admitted PDFs into the collection"]
    GP["gaps · record items still lacking full text"]
    IG["rag ingest · index held PDFs and screen duplicates"]
    Q --> SB --> GY --> RN --> GP --> IG
  end

  subgraph OPT["2. Frame"]
    direction TB
    HY["hydrate · fill missing DOI author and venue metadata"]
    FR["options · outlines covering prompt facets with Intro and closing bookends"]
    GT["factory continue · operator picks an option unless gates are none"]
    ST["strengthen · attach page locators to the plan; question stays frozen"]
    HY --> FR --> GT --> ST
  end

  subgraph WR["3. Write"]
    direction TB
    RT["rag retrieve · stratified passage cover, filtering back-matter boilerplate"]
    LM["complete · draft body sections first with cross-section claim tracking"]
    KP["keep · normalize grouped cites and keep only passage-supported sentences"]
    QA["write QA & abstract · follow-up retrieval, then synthesise Abstract last"]
    RT --> LM --> KP --> QA
  end

  subgraph FIN["4. Finish"]
    direction TB
    QU["stuff & compress · body-only quotes and sentence-level duplicate pruning"]
    CM["compose · section-locked coherence pass when full lanes are active"]
    CC["claim-check · drop sentences the index does not support"]
    CS["cite-support · comment each marker against that work's held pages"]
    SC["screen · flag retractions and preprint-has-version-of-record"]
    PR["peer-review · critique lanes and unsupported-claim pruning"]
    RW["rewrite & scrub · marker-safe edits, first-use acronyms, style cleanup"]
    TL["tell-loop & assess · rewrite stock AI phrasing, depth check, plain sidecar"]
    QU --> CM --> CC --> CS --> SC --> PR --> RW --> TL
  end

  CIT["pandoc citeproc & declaration · draft.styled.md and declaration.md"]
  OUT["working draft · a human revises before any submission"]

  START --> COL --> OPT --> WR --> FIN --> CIT --> OUT
```

## Outputs on disk

Each run writes under `state/factory/<id>/`:

- `paper/draft.md` — canonical working draft with `[@KEY, p. N]` markers and provenance comments.
- `paper/draft.styled.md` — Pandoc `--citeproc` display copy rendered in the chosen CSL style.
- `paper/draft.plain.md` — readability sidecar (not the canonical record).
- `paper/declaration.md` and `paper/llm_ledger.json` — generative-AI disclosure statement and ledger of stages/models that ran.
- `paper/notes.md`, `paper/dropped.md`, `paper/assess.json`, and `paper/telemetry.json` — deduplication and review notes, rejected sentences with drop reasons, structural balance metrics, and per-stage timings.

When `[wiki].auto_ingest` is on and `factory` is in `[wiki].from`, finish
copies the working draft into `state/wiki/<slug>/outputs/factory-<id>.md`
as-is (already keep-or-drop gated) and **locks** that page. A wiki miss
never fails factory. See [wiki.md](wiki.md).

Same underlying tools, documented on their own pages: [snowball](snowball.md), [web search](grey-search.md), [run](how-it-works.md), [Ask / RAG](rag.md), [stuff](stuff.md), [claim-check](rag.md#claim-check), [cite-support](rag.md#cite-support), [screen](screen.md), [peer review](peer-review.md) (optional Vale and Binoculars), [rewrite](rewrite.md).

Contributor mechanics and schemas: [Factory verb](developer-factory.md).
