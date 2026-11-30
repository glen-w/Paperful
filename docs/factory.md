# Factory

Claude, ChatGPT, and other commercial AI chatbots can quickly produce a polished and plausible draft paper that at first glance passes the eye test. Those drafts also tend to sound generic, invent or misalign citations, miss new and paywalled papers, and include a lot of filler. Paperful's `factory` command instead produces a rough working draft rigorously grounded in the actual literature. It can spare hours of tedious web-searching and phrase-finding, but it still leaves plenty of critical thinking and hard editing to do.

It gathers as well as writes: it snowballs and fetches into the collection (unless you `--skip-collect`), then keeps a sentence only when it ends with one to three resolving `[@key]` markers against held, retrieved passages. A finding from one passage keeps that one marker. A general point can cite the two or three passages that support it. Paywalled articles and grey PDFs (blogs, reports) appear only if they are already on the shelf or collect was admitted/configured to file them. Grounded means passage-tied, not complete and not proven true.

The files it writes are a draft a human revises. They are not a submission.
Finished runs write `paper/declaration.md` from what actually ran
(`--simple` / `--complete`, `--generative` / `--all`). See
[declarations](ai-declarations.md).

## How it runs

Factory is the same local verbs, in order — not a separate writing model. By default it pauses after framings so you pick one (`paperful factory continue <id> --option N`). Critique on the draft uses the working-paper lanes (`reviewers` and `claims`); set `[factory].lanes = "full"` for the longer set. Vale and [Binoculars](https://github.com/ahans30/Binoculars) run only if they are installed; a missing extra is noted, not a failed run.

```mermaid
flowchart TB
  START["paperful factory · prompt plus a collection"]

  subgraph COL["1. Collect"]
    direction TB
    Q["distill · turn the prompt into a few OpenAlex queries"]
    SB["snowball · crawl citing and cited works around those queries"]
    GY["search · grey PDFs and blogs via SearXNG, if configured"]
    RN["run · fetch open-access copies into the collection"]
    GP["gaps · list items still without a PDF"]
    IG["rag ingest · index held files for later retrieval"]
    Q --> SB --> GY --> RN --> GP --> IG
  end

  subgraph OPT["2. Frame"]
    direction TB
    FR["options · two to four outlines grounded in held passages"]
    GT["factory continue · you pick an option unless gates are none"]
    ST["stuff outline · attach page locators to the plan; question stays frozen"]
    FR --> GT --> ST
  end

  subgraph WR["3. Write"]
    direction TB
    RT["rag retrieve · a cover of passages for this section"]
    LM["complete · draft from that batch only"]
    KP["keep · a sentence stays only when its cite marker hits a retrieved passage"]
    QA["write QA · pose follow-ups, retrieve again, same keep rule"]
    RT --> LM --> KP --> QA
  end

  subgraph FIN["4. Finish"]
    direction TB
    QU["stuff & compress · weave short quotes and trim near-duplicates"]
    CM["compose · tighten section prose with headings and markers locked"]
    CC["claim-check · drop sentences the index does not support"]
    CS["cite-support · comment each marker against that work's held pages"]
    SC["screen · flag retractions and preprint-has-version-of-record"]
    PR["peer-review · critique lanes; vale house-style if Vale is on PATH"]
    RW["rewrite & scrub · apply marker-safe edits and sanitize plain text"]
    TL["tell-loop & assess · rewrite stock AI phrasing, check depth, optional plain sidecar"]
    QU --> CM --> CC --> CS --> SC --> PR --> RW --> TL
  end

  CIT["pandoc citeproc · display copy with a bibliography; draft.md keeps the markers"]
  OUT["working draft · a human still has to revise it"]

  START --> COL --> OPT --> WR --> FIN --> CIT --> OUT
```

Same tools, documented on their own pages: [snowball](snowball.md), [web search](grey-search.md), [run](how-it-works.md), [Ask / RAG](rag.md), [stuff](stuff.md), [claim-check](rag.md#claim-check), [cite-support](rag.md#cite-support), [screen](screen.md), [peer review](peer-review.md) (optional Vale and Binoculars), [rewrite](rewrite.md).

Contributor mechanics: [Factory verb](developer-factory.md).
