# Peer review (local manuscript pack)

`paperful peer-review` writes an evidence-backed Markdown pack for a manuscript
you already have: a mirrored library `--item`, or a `--file` / workbench
upload. Deterministic checkers always run. Optional review lanes are a
separate **suggested** extra and can run together. Honesty for optional
lanes: [AI](ai.md#honesty).

This is a **pre-submission / reading-aid pack**, not a referee and not Google
Deep Review. It does not upload the manuscript and does not call a similarity
API. Overlap is against **your library text already on disk**. Suggested
review lanes default to that extract (and optional local RAG). The
`context-web` lane is the only peer-review path that may query OpenAlex /
SearXNG, and only when you opt in.

## What it checks

Deterministic checkers always run (no model). **Checked** findings carry a
quote and a page / paragraph / slide loc when one exists. Heuristic AI-prose
tells always run too, as **suggested** `info` — they are not an LLM and not
proof of authorship. Optional review lanes (`--lane reviewers` / `marg` /
`adversary` / `discipline` / `outline` / `claims` / `verify` / `context` / `context-web`; `--llm` and `--advanced` are aliases) and
`--ai-model` are separate suggested extras. Optional `--vale` house-style
alerts are **checked**. Optional `--forensics` runs sibling CLI `paperguard`
and records **suggested** findings. Paperful does not vendor MARG, ScholarPeer,
PaperGuard detectors, or the [AI-research-feedback](https://github.com/claesbackman/AI-research-feedback)
Claude Code skills; docs credit the patterns.

| Area | Lane | Codes (examples) |
| --- | --- | --- |
| File health | checked | `needs_ocr`, `empty_extract`, `short_pdf`, `skipped_not_pdf` |
| Structure | checked | `missing_section` (methods, results, limitations, related work) |
| LaTeX include-graph (`--file` `.tex`) | checked | `dangling_ref`, `duplicate_label`, `text_table_mismatch` (prose vs included table `.tex`), `sample_drift`, `spec_text_mismatch`, `unverified_priority` (flag only; does not invent a prior). Follows `\input` / `\include` / `\subfile`; skips `%` comments, `\todo{}`, `old/` / `archive/` / `reviews/`. Fail closed on PDF/docx |
| Identity / integrity | checked | lint codes; PPS / retraction flags as `pps_*` (same honesty as [screen](screen.md)) |
| Bibliography | checked | `cite_not_in_bibliography`, `bibliography_not_cited`, `cited_not_in_library`; `cite_author_form` (acronym or short corporate name vs the bibliography string); `bibliography_incomplete` (DOI row with no volume, issue, or pages) |
| Cited-work status (online) | checked | `unresolved_doi`; `cited_retracted` (major); `cited_withdrawn` / `cited_expression_of_concern` (warn); `cited_preprint_has_vor` (warn; published DOI named, cite unchanged); `citation_age`; `self_citation`; `bibliography_year_dual` (Crossref online and print years differ). Same Crossref/OpenAlex cache as [screen](screen.md); VoR edges from Crossref / arXiv / bioRxiv only |
| Floats | checked | `caption_not_referenced`, `mention_without_caption` (both directions) |
| Acronyms | checked | `acronym_undefined` (first use before an expansion; tokens inside `[...]` are skipped); house glossary `acronym_expansion_mismatch` / `acronym_phrase_mismatch` when `state/glossary/` has entries |
| Submission readiness | checked | `submission_placeholder` (`[CHECK]`, `[PLACEHOLDER]`, figure/author brackets, author's checklist); `replacement_glyph` (U+FFFD); `doubled_token` (`PressOxford`); `truncated_url`; `check_no_held_text` when a `[CHECK]` cites a scoped item with no indexed text. A competing-interest mention that exists only inside brackets still counts as `missing_mention` |
| Abstract numbers | checked | `abstract_number_missing` (`info`; rounding can false-positive) |
| Reproducibility / ethics | checked | `missing_mention` (limitations, data, funding, ethics, COI, code/data URL) |
| Checklists | checked | `checklist_prisma` / `checklist_consort` — mention only, when the text looks like a review or trial |
| Stats | checked | `statcheck_p_mismatch`, `grim_impossible_mean`, `p_without_n` (stdlib; no scipy/R). Full statcheck, GRIMMER/SPRITE, TIVA, and table digit tests: optional `--forensics` subprocess to [PaperGuard](https://github.com/exergyleizhou-ux/PaperGuard) |
| Prose | checked | `long_sentence` (≥40 words), `hedge_words`, `passive_voice` (`info` only). Skips direct quotations (quoted spans and `>` block lines) |
| Metrics | checked | `readability_summary` (Flesch / Fog / ARI), `lexical_diversity_summary` (TTR / MTLD / hapax). Academic FRE is often 0–30; that is expected, not a defect |
| Heuristic AI-prose tells | suggested | `ai_tell`, `ai_tell_summary`, `ai_tells_abstain` (abstain below 150 words). Formal academic English often looks “smooth” on the same signals |
| Direct quotations | checked | `quote_not_in_source` (warn: attributed quoted span does not occur in held text of the cited item); `quote_cite_unresolved` / `quote_no_held_text` (info). Needs `-C` / `--library` and `state/rag/text/`. Ellipsis (`…` / `...` / `[…]`) splits the quote; each remaining chunk of ≥6 words must appear (whitespace/case normalized). Scare quotes with no nearby cite are skipped. Flags to review, not a misconduct verdict |
| Library text overlap | checked | `text_overlap` (unquoted distinctive n-grams vs `state/rag/text/`, with page locator and quote/cite/review action); `overlap_skipped_no_text`. Spans already in quotation marks are skipped. Flags to review, not a plagiarism verdict |
| House style (optional Vale) | checked | `vale_*` from your `.vale.ini` rules; alerts inside direct quotations are dropped; `vale_unavailable` / `vale_no_config` / `vale_failed` / `vale_truncated` when the extra is on |
| Forensics (optional PaperGuard) | suggested | `paperguard_*` from `paperguard scan` (`--forensics`); skip codes `paperguard_unavailable` / `paperguard_no_input` / `paperguard_failed` / `paperguard_truncated`; not a misconduct verdict |

Offline (`PAPERFUL_OFFLINE=1` or no HTTP client): skip Crossref/OpenAlex rows and
emit `doi_status_skipped_offline` / `identity_skipped_offline`. PPS fingerprints
still run when `state/pps/fingerprints/` or `[screen].fingerprint_dir` has CSV/JSON
(see [screen](screen.md)); warm the cache once with `paperful screen --refresh`.
When online, tortured-phrase and other PPS fingerprints run on the **peer-review
extract** for both `--item` and `--file` (same `[screen].detectors` and
`tortured_min` as screen).

Overlap is **flags to review**, not a plagiarism verdict. Unquoted spans get a
held-item page locator and a quote/cite/review action; quoted passages are
skipped. Suggest edits comments the copy with that item key and does not insert
a citation. Boilerplate that appears in many library texts is dropped. A large
`-C` (or `--library`) scores those n-grams with a one-pass inverted n-min index
on CPU. Do not narrate misconduct.

| Action | When |
| --- | --- |
| `cite` | Distinctive span also in a held PDF page (default n-gram window, under 20 words) |
| `quote` | Long overlap (`n_words` ≥ 20) with an exact page quote |
| `review` | Hybrid near-match without an exact quote in stored page text |

Needs `state/rag/text/` (`rag ingest`). `overlap_skipped_no_text` when that cache is empty. Pack `overlap` rows carry `other_key`, `other_loc`, `source_quote`, and `action`. Extra cites that are only similar, not overlapping, stay on [`stuff`](stuff.md).

Attributed **direct quotations** are a separate always-on check when `-C` / `--library` is set: the interior of `"…"` / smart quotes (and `>` block lines) with a nearby `(Author, YYYY)`, narrative `Author (YYYY)`, `[@key]`, or numeric `[n]` cite is matched against that item’s held pages. Overlap deliberately skips quoted spans; this checker is the attribution accuracy path for them. Suggest edits comments mismatches and does not rewrite the quoted wording.

## CLI

`--item KEY` and `--file PATH` are mutually exclusive. `-C` is repeatable
(union of those collections) for the overlap and context corpus; `--library`
is the whole library. `--file` also accepts
`csv` / `xlsx` / `xls` so PaperGuard can scan a table without a manuscript
wrapper (`xlsx`/`xls` have no text extract; checkers see an empty document).

```bash
uv run paperful peer-review --item KEY -C "My Collection"
uv run paperful peer-review --file ./draft.docx -C "Lab papers" -C "Prior art"
uv run paperful peer-review --file ./draft.pdf --lane reviewers
uv run paperful peer-review --file ./draft.pdf --llm
uv run paperful peer-review --file ./draft.pdf --llm --reviewer line-editor
uv run paperful peer-review --file ./draft.pdf --lane marg
uv run paperful peer-review --file ./draft.pdf --lane adversary
uv run paperful peer-review --file ./main.tex --lane discipline
uv run paperful peer-review --file ./draft.pdf --lane outline
uv run paperful peer-review --file ./draft.pdf --lane claims
uv run paperful peer-review --file ./draft.pdf --lane verify
uv run paperful peer-review --file ./draft.pdf --lane reviewers --lane marg --grobid
uv run paperful peer-review --file ./draft.pdf --lane context
uv run paperful peer-review --file ./draft.pdf --lane context-web
uv run paperful peer-review --file ./draft.pdf --no-llm --no-advanced
uv run paperful peer-review --file ./draft.pdf --no-llm   # drop reviewers (alias)
uv run paperful peer-review --file ./draft.pdf --ai-model
uv run paperful peer-review --file ./draft.pdf --vale
uv run paperful peer-review --file ./draft.pdf --forensics
uv run paperful peer-review --item KEY --llm --force      # LLM despite identity lint
uv run paperful peer-review --item KEY --apply            # child note; needs --item
uv run paperful peer-review --item KEY --show-dismissed
uv run paperful peer-review dismiss FINDING_ID
uv run paperful peer-review dismiss FINDING_ID --peer-review-id KEY
```

| Flag | Effect |
| --- | --- |
| `--dry-run` | Print findings; do not write `state/peer-reviews/`. |
| `--apply` | Post a tagged child note for a library `--item` only. Uploads stay disk-only. |
| `--lane NAME` | Select suggested review lanes for this run (repeatable: `reviewers`, `marg`, `adversary`, `discipline`, `outline`, `claims`, `verify`, `context`, `context-web`). `[peer_review].lanes` is the config list; when empty, `[peer_review].llm` / `[peer_review].advanced` still map to `reviewers` / `marg`. |
| `--llm` / `--no-llm` | Alias: add or remove the `reviewers` lane. |
| `--advanced` / `--no-advanced` | Alias: add or remove the `marg` lane. |
| `--grobid` / `--no-grobid` | Override `[grobid].enabled` for MARG-S / claims / verify PDF chunks. `--grobid` still attempts the sidecar when `[grobid].enabled` is false (same as `extract-sections`). |
| `--ai-model` | Turn the Binoculars extra on for this run (git overlay). No `--no-ai-model`; set `[peer_review].ai_model = false` in config. |
| `--vale` | Turn the Vale house-style pass on for this run. No `--no-vale`; set `[peer_review].vale = false`. |
| `--forensics` | Turn the PaperGuard subprocess on for this run. No `--no-forensics`; set `[peer_review].forensics = false`. |
| `-C` | Overlap / “cited but not in library” corpus (repeatable; collections are unioned). |

`paperful jobs` lists `peer-review` under completeness. Not in `paperful all`.

Packs land in `state/peer-reviews/<id>/<stamp>/` as `pack.json`
(`paperful.peer_review.pack.v1`) and `pack.md`. `<id>` is the library item key
or `file-<filename-stem>` for `--file` / uploads, so re-running the same draft
keeps dismissals. Dismissals are `state/peer-reviews/<id>/dismissed.jsonl`.
Dismissed rows stay in JSON and are omitted from `pack.md` unless
`--show-dismissed`.

Human CLI prints elapsed phase lines (extract, checkers, cited-work DOI
counts, overlap, each reviewer, extras) so a long run is not silent until
the pack. `--format json` keeps stdout as the envelope only; a spinner still
goes to stderr on a TTY. Run report: `state/runs/<stamp>-peer-review.json`.

`pack.json` always has `findings`, `overlap`, `metrics`, and `llm`. `metrics`
holds readability, lexical diversity, and the AI-tell summary (also rendered
as a Metrics section in `pack.md`). `pack.md` leads with an **Incomplete lanes**
banner when a requested review lane skipped, then reviewer notes, counts,
metrics, **Critical path** (checked findings that are not hygiene, majors
first), **Outline** (when `--lane outline` ran), **Claims** (when `--lane claims` ran), **Context investigation** (when `--lane context` / `context-web` ran), **Suggested**, and **Hygiene**
(Vale, acronyms, prose metrics, AI-tell codes). JSON `findings` is unsplit.
`llm` is `null` until a review lane runs;
then it records `lanes` (ordered ids), a deprecated `mode` string
(`default` / `marg` / `both` / `adversary` / `outline` / `claims` / `verify` / `context` /
`context-web`) derived from that
set, `model`, `prompt_sha`, `provider`, optional `narrative`, a `reviewers`
list (per-id model, skip reason, Markdown note, including `marg-experiments`
/ `marg-clarity` / `marg-impact`, `adversary`, `outline`, `claims`, `verify-*`, and
`context` / `context-web` when those
lanes ran), optional `marg` stats (`parser` is `grobid` or `extract`;
`rounds`, `calls`, `skipped`; optional `grobid_skipped`; optional `aspects`),
optional `adversary` stats (`calls`, `skipped`), optional `outline` stats
(`calls`, `skipped`), optional `claims` stats
(`parser`, `calls`, `skipped`), optional `verify` stats (`parser`, `segments`,
`calls`, `skipped`), and optional
`context` stats (`search_enabled`, `backends`, `rag_skipped`,
`search_skipped`, optional `investigation` plus `log` / `log_path` for
`context.json`). Top-level `outline` is the section skeleton when that lane
ran. Top-level `claims` is the intra-doc ledger when that lane
ran. `ai_model` and `vale` appear only when those extras ran
(skip reason or alert counts).

## Input formats

| Kind | How | Loc |
| --- | --- | --- |
| `.pdf` | existing PDF text layer | page |
| `.txt` `.md` | UTF-8 | paragraph |
| `.html` `.htm` | BeautifulSoup | paragraph |
| `.docx` `.odt` | zip + XML | paragraph |
| `.rtf` | control-word strip | paragraph |
| `.pptx` | slide XML | slide |
| `.tex` | UTF-8 include-graph (`\input` / `\include` / `\subfile`); comments and `\todo{}` stripped | paragraph |
| `.doc` (OLE) | optional `antiword` / `catdoc` / `soffice`; else exit 1 | paragraph |

Unknown binaries are refused. Nothing is sent to Google Docs or Word. If
extract yields too little text, `needs_ocr` / `empty_extract` and checkers that
need body text stop.

Workbench uploads are copied under `state/peer-reviews/uploads/<stamp>-<safe>/`
(same basename hardening as other GUI uploads; 40 MB cap). They never write
`out/` or Zotero unless you later attach the file yourself.

## Review lanes (`--lane` / `[peer_review].lanes`)

Suggested extras. Checkers always run. Lanes are **additive** and may be
combined. Identity mismatch refuses **all** review lanes unless `--force`.
Each lane needs `[llm].enabled`; otherwise the pack records
`skipped: llm_disabled` and still writes. Paperful does not vendor
[allenai/marg-reviewer](https://github.com/allenai/marg-reviewer), ScholarPeer
/ [open-scholar-peer](https://github.com/amirkiarafiei/open-scholar-peer), or
[AI-research-feedback](https://github.com/claesbackman/AI-research-feedback)
(Claude Code `/review-paper` and cousins).

| Id | Alias | What it does |
| --- | --- | --- |
| `reviewers` | `--llm` | Independent `[[peer_review.reviewers]]` JSON/Markdown calls |
| `marg` | `--advanced` | MARG-S-style multi-agent (experiments / clarity / impact) |
| `adversary` | — | Validity red-team (alternative explanations, validity, degrees of freedom, falsifiers, missing negatives) |
| `discipline` | — | Claim discipline: take the design as given; flag unlicensed causal language, mechanisms-as-fact, over-scope, unverified priority, hedging failures. No journal persona or score |
| `outline` | — | Plan review: section skeleton, claim/warrant/scope/evidence pressure. Not a finished-manuscript verdict |
| `claims` | — | Intra-doc claim ledger: extract core claims, bind to methods/results/limitations spans |
| `verify` | — | Section swarm: density budget, sequential verify, local synthesis (not Deep Review) |
| `context` | — | ScholarPeer-inspired: summary, 3-round library retrieve, historian, baseline scout, novelty Q then A, soundness |
| `context-web` | — | Same pipeline; retrieve rounds and novelty answers may query OpenAlex / optional SearXNG |

```toml
[peer_review]
lanes = ["reviewers", "marg", "claims"]
```

When `lanes` is non-empty, `[peer_review].llm` and `[peer_review].advanced` are
ignored. When it is empty, those bools still map to `reviewers` / `marg`.
`--no-llm --no-advanced` with no `--lane` is checkers only.
`--reviewer ID` still subsets only `[[peer_review.reviewers]]`. Orthogonal extras
(`--vale`, `--ai-model`, `--grobid`, `--forensics`) are not lanes.

## Reading LLM lanes (main text vs appendix)

Venue-style LLM reviewers often treat a PDF as **one flat document**: on long
appendices, a large share of “weakness” bullets can quote **supplementary**
material (extra tables, hyperparameters, ablations) rather than the
contribution-bearing main text. Human reviewers usually weight the opposite
way—the main body is the paper; the appendix supports it. See Ghosh, Saim, and
Jiang, [*AI Reviews Are Biased Towards the Appendix*](https://arxiv.org/abs/2611.17811)
(arXiv:2611.17811) for empirical numbers on conference drafts and a discussion
of presentation vs technical appendix nitpicking. That study is **not** a
Paperful dependency; it is operator literacy for anyone running suggested
lanes before submission.

**How to read a pack**

- **Critical path** and other **checked** rows are deterministic; they do not
  share this bias pattern.
- **`claims`** extracts core claims from abstract / introduction / results /
  conclusion and binds support in methods / results / limitations—**not** an
  appendix-wide audit. Prefer this lane when the question is “does the draft
  support its stated contribution?”
- **`outline`** and **`adversary`** pressure plan structure and validity of the
  core claim; they are closer to “what matters” than open-ended weakness lists.
- **`reviewers`**, **`marg`**, and especially the **`openreview`** persona can
  resemble generic LLM conference reviews: thorough on every page, including deep
  appendix. Treat many **Suggested** rows there as **detail checks**, not a
  ranked verdict on contribution.
- Long PDFs: `reviewers`, `adversary`, `discipline`, `context`, and `verify` synthesis see a
  **head + headings + tail** excerpt when the extract exceeds
  `[peer_review].max_context_chars` (default 24 000). The **tail** is often
  appendix-heavy—another reason not to overweight Suggested comments without
  reading locators.

Paperful does **not** shorten appendices or tell you to drop supporting
evidence; detailed supplements remain good for reproducibility. When a model
fills Suggested with appendix nits, use **`claims`** and Critical path to see
whether the **main narrative** is thin, then fix or dismiss noise. Optional
prompt guardrails and appendix-share metrics in the pack are **not** shipped
yet; see {ref}`ROADMAP <peer-review-llm-literacy>` if you track follow-ups.

## Optional reviewers (`--lane reviewers` / `--llm`)

Follows [llm.md](llm.md): local Ollama by default, egress notice, grounded in
the extracted text already on disk plus the checked finding list. No web
search. Comments are `lane=suggested` only. A comment quote must occur in the excerpt
(whitespace collapsed); paraphrased quotes are dropped, and the same span is
kept once. Direct quotations are not rewritten; comments on quoted spans are
dropped.
Never emits scores. JSON peer-review turns send Ollama `format=json` and
`think=false` so a thinking model does not spend the wall clock on a
`<think>` block and then return prose. Builtin JSON reviewers get one
repair turn when the first reply is not a usable object (`empty_reply` in
**Incomplete lanes** is after that retry).

Default is **one** reviewer (`[llm].model` + builtin JSON prompt). Add more
with `[[peer_review.reviewers]]` — each row has `id`, optional `model` (empty
inherits `[llm].model`), and `prompt` (`default` or a path relative to the
config file; if that file is missing, shipped prompts under the Paperful
install/repo `prompts/` directory are used). `--reviewer ID` (repeatable) runs
a subset. A Markdown prompt file yields a **Reviewer note** at the head of
`pack.md`; the builtin prompt still returns JSON comments as suggested findings.
One LLM call per reviewer. Shipped Markdown personas (ids are suggestions):

| id | prompt file | role |
| --- | --- | --- |
| `general` | `default` | JSON comments + questions (builtin) |
| `line-editor` | `prompts/peer-review-line-editor.md` | Prose, voice, and line craft |
| `foundations` | `prompts/peer-review-foundations.md` | Argument and foundational pressure |
| `openreview` | `prompts/peer-review-openreview.md` | OpenReviewer-style general review (local `llama-openreviewer-8b` works well) with scores and Accept/Reject stripped — under 700 words; pre-submission stress-test, not a grade |

Legacy paths `prompts/peer-review-reviewer-{2,3,5}.md` still resolve to the same
files. The theatrical `peer-review-reviewer-4.md` persona was removed; if you
copied it into paperful-data, drop that `[[peer_review.reviewers]]` row (use
`--lane adversary` instead).

No-LLM users still get the pack (checkers, metrics, heuristic tells).

## Optional adversary (`--lane adversary`)

Additive suggested lane. One JSON turn over the extract and checked findings:
alternative explanations, selection / construct / external validity, researcher
degrees of freedom, what would falsify the core claim, and missing negative or
comparison cases. Same grounding and no-score rules as reviewers. Cap:
`adversary_max_comments` (default 12). Timeout is `[llm].timeout_s`.

## Optional discipline (`--lane discipline`)

Additive suggested lane. Takes the paper's **own design as given** and asks
whether each sentence is licensed by it: causal language, mechanisms stated as
facts, generalization past the sample, unverified “we are the first”, and
hedging failures. Optional questions may ask what is new and what would change
the conclusion — not a grade and not a journal persona. Same quote-in-excerpt
and no-score rules as reviewers. Inspired by AI-research-feedback
`review-paper-checks` Agent C; Paperful does not vendor that skill pack. Cap:
`discipline_max_comments` (default 12). Timeout is `[llm].timeout_s`.

Mechanical cousins on `--file` `.tex` always run without this lane
(`unverified_priority`, `text_table_mismatch`, `sample_drift`).

## Optional outline (`--lane outline`)

Additive suggested lane. Treats the extract as a **plan**, not a finished
paper. Deterministic heading detection builds a section skeleton (word counts;
`outline_thin` when a named section has almost no body). Excerpt packing keeps
every section in budget instead of head-plus-tail. One JSON turn pressures
claim, warrant, missing sections the argument needs, scope vs length,
allocation, planned evidence, audience, and sequence. Codes: `outline_claim`,
`outline_warrant`, `outline_gap`, `outline_scope`, `outline_balance`,
`outline_evidence`, `outline_audience`, `outline_sequence`. Same grounding and
no-score rules as reviewers. Cap: `outline_max_comments` (default 12). Timeout
is `[llm].timeout_s`.

`pack.md` has an **Outline** section. When this lane ran, `missing_section` and
`missing_mention` move to **Hygiene** (JSON findings stay the same). Combining
with `line-editor`, `openreview`, or `marg` still reviews the extract as if it
were a paper.

```bash
uv run paperful peer-review --file ./outline.docx --lane outline -C "My Collection"
```

(optional-claims)=
## Optional claims (`--lane claims`)

Additive suggested lane. One JSON turn extracts core claims from abstract /
results / conclusion (plus a short methods sketch), then **deterministic**
content-word overlap binds each claim to methods / results / limitations
spans in this extract. Status is `supported`, `thin`, or `unsupported`.
An optional second turn may **only downgrade** a label (never invent a
supporting span). Codes: `claim_thin`, `claim_unsupported_in_text`. Supported
rows stay in the `pack["claims"]` ledger and a **Claims** section in
`pack.md`; they are omitted from Suggested. Honesty: “not supported **in this
extract**,” never “the claim is false.” Caps: `claims_max` (default 8),
`claims_max_comments` (default 16), `claims_timeout_s` (`0` → `[llm].timeout_s`).
Optional GROBID heading units when `--grobid` / `[grobid].enabled`.

When `-C` / `--library` is set, a second **cited-source** pass maps in-text
cites to held items and scores `state/rag/text` pages already on disk. Each
source row is `supported`, `thin`, `unsupported`, `not_in_library`, or
`no_text`, with a quote that must occur on that page when the status is
supported or thin. TRACE may overlay `numeric_mismatch` or `contradicted`
(`cite_numeric_mismatch` / `cite_source_contradicted`). Missing index text is `claim_cite_no_text`, not
`claim_source_unsupported`. Thin / unsupported held text: `claim_source_thin`
/ `claim_source_unsupported` (“not supported by **held cited PDF text**”).
Cap: `claims_cite_max_sources` (default 3). This pass does **not** fetch
cited PDFs from the web; `context-web` stays metadata-only. It is not a
truth verdict, not accept/reject, and not a paper generator.

Per-sentence labels against the **whole** index (not only works you cited)
are `paperful ask --claim-check` — [Ask your library](rag.md#claim-check).
Per-`[@key]` TRACE (and optional NLI extra) is `ask --cite-support` —
[Cite-support](rag.md#cite-support).

## Optional verify (`--lane verify`)

Additive suggested lane inspired by Google Deep Review / PAT’s segment-and-verify
pipeline. Paperful does **not** upload the manuscript and does not call Gemini
or Google Search. Local models will not match Deep Think proof recall.

Python segments heading units (overlapping logical groups), assigns a
`light` / `medium` / `heavy` density budget (proof/equation-dense sections get
a second attack turn), verifies each segment sequentially against the full
excerpt, then synthesizes. Comments that invent a title or DOI not in the
extract, bibliography, or Crossref/OpenAlex status cache are dropped; a DOI
with no cache hit may record `verify_cite_unchecked` (no live HTTP). Codes:
`verify_logic`, `verify_math`,
`verify_inconsistency`, `verify_gap`. The prompts also ask for a channel or
proposition count that disagrees with a list in the excerpt, a recommendation
that ignores a dependency already stated, and a cited theory applied the
wrong way; they must not name a document absent from the excerpt or treat a
bracketed placeholder as finished. When `verify` or `reviewers` runs, a
capped pass compares `[CHECK]` sentences to held text of the nearest cite
(`check_mismatch`; TRACE numeric mismatch does not need the model). Caps: `verify_timeout_s` (`0` →
`max([llm].timeout_s, 600)`), `verify_max_comments` (default 16),
`verify_max_segments` (default 8). Wall-clock overrun records `skipped:
timeout` plus incomplete-lane rows for unfinished segments. Optional GROBID
heading units when `--grobid` / `[grobid].enabled`. Literature search stays
`--lane context-web`.

## Optional MARG-S (`--lane marg` / `--advanced`)

Additive suggested lane inspired by MARG-S
([D’Arcy et al., arXiv:2401.04259](https://arxiv.org/abs/2401.04259);
[allenai/marg-reviewer](https://github.com/allenai/marg-reviewer), Apache-2.0).
Paperful does not vendor that repo. Python orchestrates JSON turns with a
leader, chunk workers, and one expert per aspect group, then a refine pass.
Default aspects are experiments, clarity, and impact. Set
`[peer_review].advanced_aspects` to a subset or to add `theory` (proof/lemma
gaps), `policy` (legal warrant / instrument fit), or `evidence-base`
(survey/doctrinal coverage). Do not enable all six by default — they share
`advanced_timeout_s`. Same grounding and no-score rules as reviewers.
Local models will not match hosted proof-checking recall.

MARG PDF chunks prefer the optional GROBID TEI cache (`process_pdf` /
`tei_to_markdown_pages`, same as [extract-sections](grobid.md)). Scans,
non-PDFs, and sidecar errors fall back to `ExtractedDoc` and record
`marg.parser = "extract"` plus `grobid_skipped`. Checkers never require GROBID.
Remote GROBID prints the same yellow egress notice as extract-sections
(PDF bytes leave this machine). Caps: `advanced_max_rounds`,
`advanced_max_workers`, `advanced_max_comments`, `advanced_refine`,
`advanced_timeout_s` (`0` → `max([llm].timeout_s, 600)`). A duplicated
leader broadcast is a hard stop (`skipped: loop`). A wall-clock overrun
records `skipped: timeout` rather than hanging a workbench job. If an
aspect group never reaches `action=final` and collected no comments, one
forced final JSON turn runs before the slice is marked `empty_reply`.

## Optional context (`--lane context` / `--lane context-web`)

Additive suggested lane inspired by ScholarPeer
([Goyal et al., arXiv:2601.22638](https://arxiv.org/abs/2601.22638)).
Paperful does not vendor that framework or community skill packs. The
pipeline is summary → three-round retrieve (subdomain, method, temporal) →
historian → baseline scout → novelty questions → novelty retrieve → novelty
answers → extract-only soundness Q&A → synthesis. Same grounding and
no-score rules as reviewers. This is not ScholarPeer parity and does not
emit venue scores.

`context` retrieves only from the local RAG index (collection / library
scope when `-C` / `--library` loaded items). Missing index records
`rag_skipped` and continues on the extract. Novelty answers get a second
RAG pass from the questions; soundness does not.

`context-web` uses the same pipeline and may query OpenAlex, then optional
SearXNG when `[searxng].base_url` is set, for each retrieve round and for
novelty answers. A yellow egress notice prints.
`PAPERFUL_OFFLINE=1` skips those calls and records `search_skipped: offline`.
Venue filters are not hard-coded to ML conferences. Caps:
`context_timeout_s`, `context_max_comments`, `context_max_hits` (per retrieve).

A compact investigation log (`paperful.peer_review.context.v1`) is
`context.json` next to `pack.json`. `pack.md` has a **Context investigation**
section (queries, hit titles, Q&A). Passages are not copied into `pack.json`.

## Optional AI-text extra (`--ai-model` / `[peer_review].ai_model`)

Requests a Binoculars-style score
([Hans et al., ICML 2024](https://github.com/ahans30/Binoculars)). Install
with `uv pip install "binoculars @ git+https://github.com/ahans30/Binoculars.git"`
(git overlay, not a locked extra; pulls torch). Off by default. A later
`uv sync` without `--inexact` uninstalls it. If the extra
is missing, the pack records `ai_model_unavailable` (suggested / `info`) and
still keeps the heuristic tells. Factory `critique_revise` treats a missing extra
as a note, not a skip of the LLM critique. Scoring stays Hugging Face-offline;
Falcon-7B and Falcon-7B-Instruct must already be in the cache (`prefetch_models`).
Never treated as proof of authorship.

## House glossary (`state/glossary/`)

Canonical acronym expansions live in `state/glossary/<slug>.json`
(`paperful.glossary.v1`), not in the Title Case allowlist from
`paperful acronyms`. Peer review reads every JSON file in that directory when
`[peer_review].glossary` is true (the default). Empty or missing files add no
findings.

```json
{
  "schema": "paperful.glossary.v1",
  "scope": "ocean/BBNJ",
  "entries": [
    {
      "token": "BBNJ",
      "expansion": "Areas Beyond National Jurisdiction",
      "aliases": [
        "Maritime Area beyond national jurisdictions",
        "marine areas beyond national jurisdiction"
      ]
    }
  ]
}
```

`acronym_expansion_mismatch` (`warn`) fires when a parenthetical expansion for
a listed token is close to the canonical form or an alias but not the
canonical text. `acronym_phrase_mismatch` (`info`) slides a window over the
body (stdlib `difflib`, default `[peer_review].glossary_similarity_min = 0.88`)
and flags near-misses of the long form even without the acronym. Exact
canonical wording is silent. Direct quotations are skipped. Findings suggest
the canonical string; they do not rewrite the manuscript.

`paperful glossary validate` checks the files. `paperful glossary export-vale`
prints (or `--out` writes) a Vale Substitution fragment from **exact**
aliases. Vale cannot fuzzy-match; keep the glossary for similarity, and merge
the export into your `.vale.ini` styles if you also run `--vale`.

Set `[peer_review].glossary = false` to skip the checker. `[peer_review].glossary_dir`
is a directory under `state_dir` (default `glossary`).

## Optional Vale (`--vale` / `[peer_review].vale`)

House-style lint via [Vale](https://vale.sh) on the **already extracted**
manuscript text (not the original `.docx` / PDF markup). Paperful does not
install Vale, does not put it in the Compose image, and does not run
`vale sync`. You install the binary, keep your own `.vale.ini` and styles, and
opt in. `paperful doctor` reports whether `vale` is on PATH (amber if missing;
not fatal).

Set `[peer_review].vale_config` to that ini (path relative to the paperful
config). If unset, Paperful looks for `.vale.ini` next to the paperful config
file only — not `$HOME` and not Vale’s global config (`--no-global`).
`[peer_review].vale_min_alert_level` (`suggestion` / `warning` / `error`) and
`vale_timeout_s` (default 60) apply to that subprocess. Missing binary, missing
config, or a Vale crash records `vale_unavailable` / `vale_no_config` /
`vale_failed` (`checked` / `info`) and the rest of the pack still runs. Alerts
map to `vale_<check>` findings (`lane=checked`, `source=vale`). Vale `suggestion`
is paperful `info`; Vale `warning` and `error` are `warn`, never `major`. More
than 100 alerts yields `vale_truncated`. Built-in prose checkers
(`long_sentence`, `hedge_words`, `passive_voice`) still run; overlap with Vale
rules is expected.

### Example Vale styles

The repo ships four example packs under [`styles/`](https://github.com/glen-w/Paperful/blob/main/styles/README.md).
They are not official journal packages. Copy one ini; do not mix `JCP` with
`MarinePolicy` (author–year vs numbered cites).

| Pack | Venue | Copy |
| --- | --- | --- |
| [`styles/JMLC`](https://github.com/glen-w/Paperful/tree/main/styles/JMLC) | Journal of Money Laundering Control (Emerald, Harvard) | `cp styles/JMLC/vale.ini.example .vale.ini` |
| [`styles/JCP`](https://github.com/glen-w/Paperful/tree/main/styles/JCP) | Journal of Cleaner Production (Elsevier, author–year) | `cp styles/JCP/vale.ini.example .vale.ini` |
| [`styles/MarinePolicy`](https://github.com/glen-w/Paperful/tree/main/styles/MarinePolicy) | Marine Policy (Elsevier, numbered `[1]`) | `cp styles/MarinePolicy/vale.ini.example .vale.ini` |
| [`styles/PaperfulAi`](https://github.com/glen-w/Paperful/tree/main/styles/PaperfulAi) | Promotional / chatbot leftovers (not an AI detector) | `cp styles/PaperfulAi/vale.ini.example .vale.ini` |

Other directories under `styles/` are local house tints and are gitignored.
Keep them beside the examples so `StylesPath = styles` still finds them, and
point `vale_config` at a sibling ini that enables only that pack.

## Optional forensics (`--forensics` / `[peer_review].forensics`)

Subprocess wrapper around sibling [PaperGuard](https://github.com/exergyleizhou-ux/PaperGuard)
(`paperguard scan`). Paperful does not install PaperGuard and does not vendor
its detectors. You put `paperguard` on `PATH` and opt in. `paperful doctor`
reports whether it is on PATH (amber if missing; not fatal). Missing binary,
no scannable file, or a crash records `paperguard_unavailable` /
`paperguard_no_input` / `paperguard_failed` (`suggested` / `info`) and the
rest of the pack still runs.

`--file PATH` scans that file. `--item KEY` scans the resolved PDF plus
`*.csv` / `*.xlsx` / `*.xls` in the same directory. When the item has a DOI
and the run is online, Paperful passes `--doi` for PaperGuard metadata
cross-checks. Default detectors only — no `--ml-check`, `--llm-review`, or
paper-mill graph flags. Hits map to `paperguard_<detector_id>` findings
(`lane=suggested`, `source=paperguard`). PaperGuard NOTE is paperful `info`;
CONCERN is `warn`; SUSPICIOUS and CRITICAL are `major`. PASS rows are dropped.
More than 100 hits yields `paperguard_truncated`. PaperGuard’s `integrity_score`
is **not** copied into the pack. `pack.md` has a **Forensics (PaperGuard)**
section (anomalies to investigate, not a verdict); the same rows also appear
under Suggested. A copy of the raw report is `paperguard.json` next to
`pack.json`. Timeout: `[peer_review].forensics_timeout_s` (default 300).
The wrapper passes `--lang en` (and `PAPERGUARD_LANG=en`); some detector
summaries may still arrive in PaperGuard’s bundled language.

## Workbench

![Peer review in the workbench: Library item form, Upload a draft form, Recent packs](_static/workflows/peer-review.png)

Advanced **Peer review** (not on the default Wanted/Discover/Ask nav): pick an
item from the collection chip **or** drop a file. Same checkers as the CLI.
When `[llm]` is on, review-lane checkboxes are labeled by what they return
and can be combined (pre-checked from `[peer_review].lanes`, or the llm/advanced
shims when `lanes` is empty). Visible labels: **Get independent reviewer
notes**, **Review experiments, clarity, and impact**, **Argue against my
conclusions**, **Review this as an outline**, **Show which claims this text supports** (held cited-PDF locators when the collection chip is set and `rag ingest` has filled `state/rag/text`), **Find gaps section
by section**, **Compare with this library** (three retrieve rounds), **Compare with published work
(goes online)**. Tooltips hold the lane ids (`reviewers`, `marg` / MARG-S,
`adversary`, `outline`, `claims`, `verify` — not a truth check, `context`,
`context-web`). Per-sentence support vs the whole index is CLI
[`ask --claim-check`](rag.md#claim-check), not this page. **GROBID sidecar** is for MARG-S / claims / verify chunks
(pre-checked from `[grobid].enabled`).
Library item form also has force-LLM past identity lint. **Write child note** is `--apply` (item
only). **Show dismissed** is `--show-dismissed`. **AI model** is `--ai-model`.
**Vale** is `--vale`. The Vale checkbox is not pre-checked; `[peer_review].vale =
true` still runs the pass even if the box is empty. **Forensics (PaperGuard)**
is `--forensics` (same on-switch pattern). Extra collections (and the header
chip) are the unquoted-overlap corpus when `state/rag/text/` exists.
Uploads have no apply /
force / dismissed controls. To turn a pack into tracked changes in a copy of
the Word file, use workbench **Suggest edits** ([`rewrite`](rewrite.md);
CLI `paperful rewrite`).

## Config

See `[peer_review]` in [config.md](config.md) and `config.example.toml`.

To turn findings into locatable edits (tracked-changes Word, OpenDocument, PDF, a pptx/odt copy,
sidecar, or an edit list), use [`rewrite`](rewrite.md) (workbench **Suggest
edits**).
`rewrite` never re-runs peer-review.
