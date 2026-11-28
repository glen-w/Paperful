# Survey generator control flow

Scope: Ordered control flow of Stanford STORM, Co-STORM, AutoSurvey, and Citegeist (the related-work generator in arXiv:2503.23229, repository `chenneking/citegeist`). Sources are the method sections and the repositories. Dated 2026-11-28. Read so a later writer can place each stage on one shared outline beside PaperOrchestra and beside Paperful verbs. No Paperful verb is designed here.

Repos and papers used:

- STORM paper (NAACL 2024): [Assisting in Writing Wikipedia-like Articles From Scratch with Large Language Models](https://arxiv.org/abs/2402.14207), DOI [10.18653/v1/2024.naacl-long.347](https://doi.org/10.18653/v1/2024.naacl-long.347). Code: [stanford-oval/storm](https://github.com/stanford-oval/storm), current `main`, plus the paper-experiment branch `NAACL-2024-code-backup`.
- Co-STORM paper (EMNLP 2024): [Into the Unknown Unknowns](https://arxiv.org/abs/2408.15232), DOI [10.18653/v1/2024.emnlp-main.554](https://aclanthology.org/2024.emnlp-main.554/). Same repository.
- AutoSurvey: [arXiv HTML 2406.10252](https://arxiv.org/html/2406.10252) (the fetch used this HTML; it was not separately diffed against `v2`). Code: [AutoSurveys/AutoSurvey](https://github.com/AutoSurveys/AutoSurvey).
- Citegeist: [arXiv:2503.23229](https://arxiv.org/abs/2503.23229) (abs page says latest version v2, 2025-12-14; license link on that page is CC BY 4.0). Code: [chenneking/citegeist](https://github.com/chenneking/citegeist).

None of the four method sections uses Semantic Scholar or OpenAlex. None grounds sentences on an experimental log. User PDFs appear only as an optional Citegeist input, and as a later STORM `VectorRM` option that is outside the NAACL pipeline.

# STORM

Lead checked against the paper and code: perspectives, then simulated expert interviews grounded on internet sources, then an outline, then the article. The code adds query decomposition, a snippet cutoff, a draft outline from the topic alone, section-wise writing, and a polish pass.

## What a human must supply before the first model call

### Takeaway
A topic string, plus credentials for a language model and a web retriever. The paper pipeline does not take a PDF, an abstract, or a bibliography.

### Cited Findings
- The task input is a topic \(t\). The system must find references \(\mathcal{R}\) and generate the article. — [STORM paper, §2](https://arxiv.org/abs/2402.14207)
- Reported experiments ground the simulated expert on the You.com search API and exclude the ground-truth Wikipedia article from search results. Question asking uses `gpt-3.5-turbo`; other paper components use `gpt-3.5-turbo-instruct`; the reported article is written with `gpt-4` because `gpt-3.5` was judged unfaithful when writing with citations. \(N=5\) perspectives and \(M=5\) conversation rounds. Temperature 1.0, top_p 0.9. — [STORM paper, §4.4](https://arxiv.org/abs/2402.14207)
- `STORMWikiRunner.run` takes `topic` and optional stage flags. The README example constructs `YouRM` with `YDC_API_KEY` and OpenAI models through LiteLLM. — [README](https://github.com/stanford-oval/storm/blob/main/README.md), [engine.py `run`](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/storm_wiki/engine.py)
- Current `TopicExpert.forward` also takes `ground_truth_url` and passes it as `exclude_urls` to the retriever. — [knowledge_curation.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/storm_wiki/modules/knowledge_curation.py)

### Inferences
The first model call cannot start from an empty string: the perspective prompt and the draft-outline prompt both take the topic. API keys are operational requirements, not part of the written artifact.

### Gaps
- The live site `storm.genie.stanford.edu` was not exercised, so any extra fields that UI collects (goal, language, source toggles) are unverified.
- Whether a local model through LiteLLM was tested by the authors is not stated in the README beyond “all language models supported by litellm.”

## Ordered stages

### Takeaway
Four code modules run in order: knowledge curation, outline generation, article generation, article polishing. Inside curation, perspectives are discovered and then each perspective runs a search-grounded conversation. A caller can skip a whole stage by flag; there is no human approval inside a stage.

### Cited Findings
- Paper pre-writing: (1) discover perspectives by prompting for related topics, pulling Wikipedia tables of contents, and prompting for \(N\) perspectives, plus a fixed “basic fact writer”; (2) for each perspective, up to \(M\) rounds in which the writer asks one question, the question is broken into search queries, results are filtered by a Wikipedia reliable-source rule, and the expert writes an answer whose sources join \(\mathcal{R}\); (3) draft an outline from the topic alone, then refine it with the conversations; (4) write each section from semantically retrieved references, concatenate, delete repeated information, and write a lead. — [STORM paper, §3.1–§3.4](https://arxiv.org/abs/2402.14207)
- README names the same four modules and the files under `knowledge_storm/storm_wiki/modules/`. `run` gates them with `do_research`, `do_generate_outline`, `do_generate_article`, `do_polish_article`. If a flag is false, that stage loads prior results. — [README](https://github.com/stanford-oval/storm/blob/main/README.md)
- Current curation writes the expert answer from the first snippet of each hit, truncated to 1000 words. The module docstring still says “Filter out unreliable sources,” and the retriever is whatever object the runner was given. — [knowledge_curation.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/storm_wiki/modules/knowledge_curation.py)
- The NAACL backup implements that filter inside `MyYouRM`, which parses a saved Wikipedia perennial-sources HTML file and drops URLs whose host matches generally unreliable, deprecated, or blacklisted source ids. — [NAACL `src/modules/topic_expert.py`](https://github.com/stanford-oval/storm/blob/NAACL-2024-code-backup/src/modules/topic_expert.py)
- Current `knowledge_storm/rm.py` treats `is_valid_source` as optional and defaults it to `lambda x: True` for You.com, Bing, Brave, SearXNG, DuckDuckGo, Tavily, and the other listed retrievers. — [rm.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/rm.py)
- Article generation skips first-level headings whose names are `introduction` or start with `conclusion` or `summary`, retrieves `retrieve_top_k` information rows per section (default 5), truncates the packed snippets to 1500 words, and writes sections in a thread pool. — [article_generation.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/storm_wiki/modules/article_generation.py)
- Polishing writes a lead of at most four paragraphs and, if `remove_duplicate` is true, asks a model to delete repeated sentences while keeping inline citations and `#` structure. — [article_polish.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/storm_wiki/modules/article_polish.py)

### Inferences
The reliable-source gate is part of the published method and of the NAACL backup. On current `main` it runs only when the caller passes an `is_valid_source` function. A default `STORMWikiRunner` with `YouRM()` does not apply the perennial-sources list.

### Gaps
- The exact perennial-source list inside the saved HTML snapshot was not enumerated.
- `storm.genie.stanford.edu` was not checked for whether the hosted demo still applies that filter.

## How the outline is produced, and whether the human picks

### Takeaway
One draft outline is produced from the topic with no retrieval. A second call rewrites that draft using the simulated conversations. The human is not shown a set of outlines to choose from.

### Cited Findings
- §3.3: prompt for a draft outline \(\mathcal{O}_D\) from topic \(t\) only, then prompt again with \(t\), \(\mathcal{O}_D\), and the conversations to produce \(\mathcal{O}\). — [STORM paper, §3.3](https://arxiv.org/abs/2402.14207)
- `WriteOutline` does those two calls. Conversation text has citations removed and is truncated to 5000 words before the refine prompt. `generate_outline(..., return_draft_outline=True)` can return both outlines to the caller. The prompts say to emit only `#` / `##` headings and to omit the topic name. — [outline_generation.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/storm_wiki/modules/outline_generation.py)
- The paper outline prompt says “Do not include other information.” — [STORM paper, Appendix B](https://arxiv.org/abs/2402.14207)

### Inferences
`return_draft_outline` is a programmer switch, not a human multiple-choice step. The runner’s default path keeps the refined outline.

### Gaps
- Whether the public demo lets a person edit headings before writing was not verified. The README roadmap still lists “Human-in-the-Loop Functionalities: Supporting user participation in the knowledge curation process” as ongoing work. — [README](https://github.com/stanford-oval/storm/blob/main/README.md)

## Where text is grounded, and any cutoff or “do not claim” rule

### Takeaway
Grounding is web-search snippets, not user PDFs, abstracts, Semantic Scholar, or OpenAlex. The expert is instructed to support every sentence and to refuse an answer when the snippets are insufficient. The article writer is instructed to write from the collected snippets and to attach inline citation indexes.

### Cited Findings
- Answers \(a_i\) are synthesized from internet sources that pass a rule-based filter “according to the Wikipedia guideline” on reliable sources. Those sources are added to \(\mathcal{R}\). — [STORM paper, §3.2](https://arxiv.org/abs/2402.14207), guideline linked as <https://en.wikipedia.org/wiki/Wikipedia:Reliable_sources>
- Paper `GenAnswerPrompt`: “Make your response as informative as possible and make sure every sentence is supported by the gathered information.” — [STORM paper, Appendix B](https://arxiv.org/abs/2402.14207)
- Current `AnswerQuestion`: “ensuring that every sentence is supported by the gathered information. … If no appropriate answer can be formulated, respond with, ‘I cannot answer this question based on the available information,’ and explain any limitations or gaps.” The output prefix says “add do not hallucinate.” If retrieval returns nothing, the code assigns “Sorry, I cannot find information for this question. Please ask another question.” Snippets are the first snippet per result, then a 1000-word cap. — [knowledge_curation.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/storm_wiki/modules/knowledge_curation.py)
- Section writing packs `storm_info.snippets` and caps them at 1500 words. `WriteSection` says to write “based on the collected information” and to use inline `[1]`, `[2]`. It does not repeat the “I cannot answer” sentence. — [article_generation.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/storm_wiki/modules/article_generation.py)
- July 2024 README note: `VectorRM` can ground on user-provided documents. That is a later interface, not the NAACL experiment. — [README](https://github.com/stanford-oval/storm/blob/main/README.md)

### Inferences
The hard “do not claim” sentence is on the interview expert, and it sees search snippets, not full pages. The article stage can still connect those snippets. The paper’s own editor study describes unsupported inferences between facts in \(\mathcal{R}\). — [STORM paper, §6](https://arxiv.org/abs/2402.14207)

### Gaps
- The paper does not quote a maximum snippet length. The 1000-word and 1500-word caps are from current code.
- Full-page fetches versus search-engine snippets were not compared for the You.com responses stored in \(\mathcal{R}\).

## How a citation enters the draft, and what a checker verifies

### Takeaway
Citations are retrieved, then inserted as indexes into text the model writes. There is no generation-time entailment check and no DOI check. A post-hoc Mistral 7B-Instruct judge, used only for the paper’s evaluation, scores whether cited passages entail the sentence.

### Cited Findings
- Each sentence \(s_i\) is supposed to cite documents in \(\mathcal{R}\). Section titles need no citations. — [STORM paper, §2](https://arxiv.org/abs/2402.14207)
- Verifiability follows Gao et al. (2023). “We use Mistral 7B-Instruct to examine whether the cited passages entail the generated sentence.” Table 4: STORM citation recall 84.83, citation precision 85.18. The paper says about 15% of sentences are unsupported, and the main errors are improper inferences and inaccurate paraphrasing rather than invented contents. — [STORM paper, §4.2, §5.1, Appendix C.3](https://arxiv.org/abs/2402.14207)
- `StormArticle.update_section` remaps local `[n]` indexes onto a unified reference list of the retrieved URLs. That is index bookkeeping, not an entailment test. — [storm_dataclass.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/storm_wiki/modules/storm_dataclass.py)
- The article prompt tells the model the indexes exist and that it need not emit a bibliography. — [article_generation.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/storm_wiki/modules/article_generation.py)

### Inferences
A citation enters because the expert’s search hit was kept and later shown to the section writer as a numbered snippet. The model chooses which numbers to attach. Nothing in the generation path checks that the snippet entails the sentence or that a DOI resolves.

### Gaps
- Appendix C.3 says “cited passages” and does not say whether Mistral saw the stored snippet, the full page, or a truncated window.
- Baseline citation scores are not in the Table 4 fragment that was readable in the HTML conversion. They are not repeated here.

## What the critic or refinement pass may do

### Takeaway
The polish pass may add a lead and delete repeated sentences. It is instructed to keep non-repeated text, inline citations, and heading markers. It does not reject the article or emit review comments as the product.

### Cited Findings
- Paper §3.4: after parallel sections are concatenated, one prompt deletes repeated information, and another writes the lead. — [STORM paper, §3.4](https://arxiv.org/abs/2402.14207)
- `PolishPage`: “You are a faithful text editor that is good at finding repeated information in the article and deleting them to make sure there is no repetition in the article. You won't delete any non-repeated part in the article. You will keep the inline citations and article structure.” `remove_duplicate` defaults to false in `polish_article`, so the extra rewrite runs only when the caller asks. The lead is always generated in `PolishPageModule.forward`. — [article_polish.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/storm_wiki/modules/article_polish.py)
- Separate from generation, Prometheus (a 13B evaluator) scores interest, organization, relevance, and coverage for the paper. Editors scored articles in a side-by-side web app. Those judges do not rewrite the draft inside the pipeline. — [STORM paper, §4.2, Appendix C.3](https://arxiv.org/abs/2402.14207)

### Inferences
Refinement is a rewrite with a narrow brief. Evaluation judges are offline.

### Gaps
- The README’s `do_polish_article` description says the polish adds a summary and optionally removes duplicates. The exact flag passed by `run_storm_wiki_gpt.py` was not opened.

## What it refuses to generate

### Takeaway
The expert refuses a conversational answer when search returns nothing or when it judges the snippets insufficient. The article module skips writing sections titled introduction, conclusion, or summary. The paper setup produces plain text only, in English, and the authors say the articles are not publication-ready.

### Cited Findings
- Empty retrieval and the “I cannot answer” / “I cannot find information” strings are in current `TopicExpert`. — [knowledge_curation.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/storm_wiki/modules/knowledge_curation.py)
- Introduction, conclusion, and summary headings are skipped in `generate_article`. — [article_generation.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/storm_wiki/modules/article_generation.py)
- Experiments cap the article at 4000 tokens. The task ignores tables and images. The limitations section says machine-written articles still lag human articles on neutrality and verifiability, and the study is English-only. — [STORM paper, §4.1, §7, ethics](https://arxiv.org/abs/2402.14207)
- README: “the system cannot produce publication-ready articles that often require a significant number of edits.” — [README](https://github.com/stanford-oval/storm/blob/main/README.md)

### Inferences
There is no topic blocklist in the files read. Refusal is local to an unsupported interview question, plus structural skips at article-writing time.

### Gaps
- No content-policy or safety refusal string was found in the modules read. A hosted-demo policy, if any, was not checked.

## License, local run, and required APIs

### Takeaway
The repository is MIT-licensed and runnable on a local machine. The paper configuration needs an OpenAI-compatible model API and the You.com search API. Current code can swap both.

### Cited Findings
- `LICENSE` is the MIT License, copyright 2024 Stanford Open Virtual Assistant Lab. — [LICENSE](https://github.com/stanford-oval/storm/blob/main/LICENSE)
- Install paths: `pip install knowledge-storm`, or clone and `pip install -r requirements.txt`. Retrieval backends listed in the README: `YouRM`, `BingSearch`, `VectorRM`, `SerperRM`, `BraveRM`, `SearXNG`, `DuckDuckGoSearchRM`, `TavilySearchRM`, `GoogleSearch`, `AzureAISearch`. Language models are any LiteLLM provider. — [README](https://github.com/stanford-oval/storm/blob/main/README.md)
- Paper stack: OpenAI chat/instruct models and You.com. Acknowledgements also mention Azure AI credits. Perspective discovery uses the Wikipedia API. — [STORM paper, §3.1, §4.4, acknowledgements](https://arxiv.org/abs/2402.14207)
- Paper-experiment code is pinned to branch `NAACL-2024-code-backup`. — [README](https://github.com/stanford-oval/storm/blob/main/README.md)

### Inferences
“Run locally” means the orchestration runs on the user’s machine. Generation still calls remote LM and search APIs unless the user points LiteLLM at a local model and points retrieval at `VectorRM` or a keyless backend such as the listed DuckDuckGo or SearXNG classes. Those local substitutions were not executed in this review.

### Gaps
- DuckDuckGo and SearXNG were not run, so their current availability and whether they honor `is_valid_source` in practice is unverified beyond the source.

# Co-STORM

Lead checked: this is not a second STORM article pipeline. It is a mixed-initiative discourse among perspective experts, a moderator, and an optional human, organized by a mind map, with a cited report generated when the caller asks. Code and paper agree on that shape. Turn counts and the user-turn side effects differ.

## What a human must supply before the first model call

### Takeaway
The running system requires a topic. The paper’s task statement also names a user goal. The current `RunnerArgument` dataclass has `topic` and no goal field.

### Cited Findings
- Task: user topic \(t\), initial goal \(g\), and an information repository \(R\). The product is a long report whose sentences cite retrieved information. — [Co-STORM paper, §2](https://arxiv.org/abs/2408.15232)
- WildSeek items are topic–goal pairs collected from the STORM web app, then filtered. — [Co-STORM paper, §2.2](https://arxiv.org/abs/2408.15232)
- `RunnerArgument.topic` is “Topic of discourse.” Fields beside it are retrieval and turn limits (`retrieve_top_k` default 10, `total_conv_turn` default 20, `warmstart_max_num_experts` default 3, `warmstart_max_turn_per_experts` default 2). A search of `engine.py` found no `goal` field. — [collaborative_storm/engine.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/collaborative_storm/engine.py)
- README example: topic from `input`, Bing key, OpenAI models. — [README](https://github.com/stanford-oval/storm/blob/main/README.md)
- Experiments use `gpt-4o-2024-05-13`, You.com search, `text-embedding-3-small`, \(N=3\), \(K=10\), \(L=2\), \(\alpha=0.5\), temperature 1.0, top_p 0.9. — [Co-STORM paper, §4](https://arxiv.org/abs/2408.15232)

### Inferences
A batch script can start with only a topic. A goal matters for the WildSeek evaluation definition and is not an argument of the current runner.

### Gaps
- The public Co-STORM web UI (Figure 15 in the paper; the STORM site hosts a research preview) was not clicked, so a goal box on that UI is possible and unverified.

## Ordered stages

### Takeaway
Warm start builds experts, a short grounded discussion, and a mind map. Then each `step()` adds either a human utterance or one agent utterance and may update the mind map. The report is a separate call that walks the mind map.

### Cited Findings
- Paper protocol: \(N\) experts take one warm-up turn each. Thereafter experts rotate. After \(L\) consecutive Potential Answer or Further Details turns, the moderator asks a question from unused retrieved sources, reranked by similarity to the topic and dissimilarity to the question that retrieved them. User utterances update the expert list and return the system to auto-steering. The mind map inserts information under a concept and, when a concept holds more than \(K\) pieces, reorganizes into subtopics, then deletes empty concepts and collapses single-child concepts. The report uses the mind map as the outline and writes section by section from \(I^c\). — [Co-STORM paper, §3.1–§3.5](https://arxiv.org/abs/2408.15232)
- `warm_start` docstring: background search, multiple perspective agents, multi-round conversation, initialize the mind map, and “generate a first draft of report and use it to produce an engaging and concise conversation” for the user to catch up. It calls `WarmStartModule.initiate_warm_start` and then `knowledge_base.reorganize()`. — [engine.py `warm_start`](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/collaborative_storm/engine.py)
- Warm-start code retrieves “Background information about {topic},” generates experts, and contains `get_draft_outline`. The moderator prompt in that file is a roundtable about facts and background. — [warmstart_hierarchical_chat.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/collaborative_storm/modules/warmstart_hierarchical_chat.py)
- `step(user_utterance=...)` appends a Guest turn of type “Original Question” and does not enter the branch that generates an agent utterance or calls `update_from_conv_turn`. `step()` with an empty utterance asks `DiscourseManager` for a policy, generates one utterance, optionally updates experts, inserts the turn into the knowledge base, and optionally reorganizes. — [engine.py `step`](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/collaborative_storm/engine.py)
- `generate_report` calls `knowledge_base.to_report()`, which calls `article_generation_module`. The docstring says mind-map nodes are section names and generation follows the STORM section-by-section pattern. — [engine.py `generate_report`](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/collaborative_storm/engine.py), [dataclass.py `to_report`](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/dataclass.py)
- Expert answer path: choose intent; for Potential Answer or Further Details, form a query, retrieve, filter with the same Wikipedia reliable-source rule as STORM, write a cited response, then polish the utterance to be “chatty.” Questions are written from discourse history without that retrieval. — [Co-STORM paper, §3.4](https://arxiv.org/abs/2408.15232)
- README lists the human as an agent who may observe or inject utterances, and names `DiscourseManager` in `engine.py` and agents in `co_storm_agents.py`. Those files exist; the discourse behavior above is in `engine.py`, not only in the README diagram. — [README](https://github.com/stanford-oval/storm/blob/main/README.md)

### Inferences
The paper’s “user utterance immediately updates experts and continues auto-steering” is one step ahead of the code that was read: the user turn is stored, and expert-list updates are implemented on a later non-user `step` when `should_update_experts_list` is set. Warm start in code is longer than the paper’s one turn per expert (`warmstart_max_turn_per_experts` default 2).

### Gaps
- `DiscourseManager.get_next_turn_policy` was not line-read, so the exact \(L\)-turn moderator trigger in current code is taken from the paper plus the engine docstring, not from a quoted policy function.
- The warm-start “first draft of report” is in the `warm_start` docstring. The function body that builds that draft was not fully read, so which module writes it during warm start, as opposed to `generate_report`, is only partly verified.

## How the outline is produced, and whether the human picks

### Takeaway
The outline is the mind map. Concepts are inserted and split by the system as information arrives. The human does not pick among alternative outlines. Steering the discourse changes what the map contains.

### Cited Findings
- The report “is generated using the mind map \(\mathcal{M}\) as the outline.” — [Co-STORM paper, §3.3](https://arxiv.org/abs/2408.15232)
- Insert: candidate concepts by semantic similarity of the associated question, then an LM chooses the parent. Reorganize: if a concept has more than \(K\) pieces, the LM names subtopics and information is reinserted. — [Co-STORM paper, §3.2](https://arxiv.org/abs/2408.15232)
- `KnowledgeBaseSummaryModule` can summarize the tree, with `#` marking depth. That summary is a separate module from `to_report`. — [knowledge_base_summary.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/collaborative_storm/modules/knowledge_base_summary.py)
- Warm-start code includes `get_draft_outline` with an instruction to exclude the topic name. — [warmstart_hierarchical_chat.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/collaborative_storm/modules/warmstart_hierarchical_chat.py)

### Inferences
There are two outline-like objects: a warm-start draft outline used to stage the catch-up conversation, and the live mind map that becomes the report outline. Neither is presented as a menu.

### Gaps
- Whether `get_draft_outline` output is shown to the user as an editable outline was not verified in the UI.

## Where text is grounded, and any cutoff or “do not claim” rule

### Takeaway
Discourse answers are grounded on web search with the STORM reliable-source rule. The report is grounded on information already stored on mind-map nodes, including the question that retrieved it. The answer prompt forbids unsupported sentences and says “do not hallucinate.”

### Cited Findings
- Search uses a search engine; the paper applies the Wikipedia reliable-sources filter and cites Shao et al. (2024). You.com is the experiment engine. — [Co-STORM paper, §3.4 and footnote](https://arxiv.org/abs/2408.15232)
- Current Co-STORM `AnswerQuestion`: “Make your response as informative as possible and make sure every sentence is supported by the gathered information.” Output prefix: “Try to use as many different sources as possible and do not hallucinate.” The style line says the writing should be formal and that a bibliography section is unnecessary. — [grounded_question_answering.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/collaborative_storm/modules/grounded_question_answering.py)
- Report `WriteSection`: “Write a Wikipedia section based on the collected information. You will be given the topic, the section you are writing and relevant information. Each information will be provided with the raw content along with question and query lead to that information.” Inline `[n]` citations. — [collaborative_storm/modules/article_generation.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/collaborative_storm/modules/article_generation.py)
- Embeddings for the moderator reranker are `text-embedding-3-small`. — [Co-STORM paper, §4](https://arxiv.org/abs/2408.15232)

### Inferences
The explicit refusal-to-claim sentence sits on discourse answers. The report writer is told to use collected information and to cite it, and that prompt does not repeat “do not hallucinate.”

### Gaps
- A snippet-length cap inside Co-STORM retrieval, analogous to STORM’s 1000 words, was not quoted from `grounded_question_answering.py` beyond the signature text.
- The same `main`-branch retriever default (`is_valid_source` true) applies if the caller does not pass a filter. The paper still states the Wikipedia filter.

## How a citation enters the draft, and what a checker verifies

### Takeaway
During discourse, the model writes citations onto answers produced from retrieved hits. The report reuses those stored items as numbered sources. No DOI check and no sentence-level entailment checker were found in the generation path.

### Cited Findings
- Task definition: each sentence cites a subset of retrieved information “for the sake of verifiability.” — [Co-STORM paper, §2](https://arxiv.org/abs/2408.15232)
- Answer generation “generate[s] a response with citations” after retrieval and the reliable-source filter. — [Co-STORM paper, §3.4](https://arxiv.org/abs/2408.15232)
- `AnswerQuestionModule` builds `cited_info` with `extract_cited_storm_info` from the model’s citation numbers. — [grounded_question_answering.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/collaborative_storm/modules/grounded_question_answering.py)
- Report sections call `collect_all_content` for citation indexes and pass that information string into `WriteSection`. — [article_generation.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/collaborative_storm/modules/article_generation.py)
- Automatic report evaluation in the portions read uses rubric scores for report quality, not the Mistral citation-recall protocol from the STORM paper. — [Co-STORM paper, §4, Table 3](https://arxiv.org/abs/2408.15232)

### Inferences
A citation is an index into retrieved search snippets that survived into the knowledge base. `extract_cited_storm_info` keeps the indexes the model emitted. It does not decide whether the snippet supports the sentence.

### Gaps
- No Co-STORM citation recall or precision figure was found in the sections read. If Table 3 or the appendix reports one, it was not captured.
- Whether unused, uncited snippets can still be passed into a report section was not traced past `collect_all_content`.

## What the critic or refinement pass may do

### Takeaway
The discourse agent may rewrite an utterance to sound more conversational. The report path writes sections from the mind map. No report-level critic that rejects or comments on the finished article was found.

### Cited Findings
- After a grounded answer or a question, “We use the LM to polish the utterance to make it more chatty and engaging.” — [Co-STORM paper, §3.4](https://arxiv.org/abs/2408.15232)
- `generate_report` returns `to_report()` with no further polish call in that function. — [engine.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/collaborative_storm/engine.py)
- Human evaluation compares Co-STORM with a search engine and a RAG chatbot (70% and 78% preference). That study does not rewrite the system’s report. — [Co-STORM paper, abstract and §1](https://arxiv.org/abs/2408.15232)

### Inferences
The only generation-time rewrite that the paper names is utterance polishing during the conversation. Mind-map reorganize rewrites structure, not paragraph prose.

### Gaps
- The body of the utterance-polishing signature was not quoted, so it is unknown whether that rewrite is allowed to drop citations.

## What it refuses to generate

### Takeaway
The answer prompt requires support from gathered information and says not to hallucinate. No topic refusal list was found. The system is an information-seeking report, and the paper contrasts it with STORM’s non-interactive article.

### Cited Findings
- The support and “do not hallucinate” lines are in `AnswerQuestion`. — [grounded_question_answering.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/collaborative_storm/modules/grounded_question_answering.py)
- STORM “does not support any user interaction”; Co-STORM exists to add it. — [Co-STORM paper, §1](https://arxiv.org/abs/2408.15232)
- `total_conv_turn` defaults to 20 in `RunnerArgument`. `step` itself returns one turn; the caller decides whether to continue. — [engine.py](https://github.com/stanford-oval/storm/blob/main/knowledge_storm/collaborative_storm/engine.py)

### Inferences
Stopping is external: stop calling `step`, then optionally call `generate_report`. The model is not given a menu of report variants to refuse.

### Gaps
- The Co-STORM answer prompt was not checked for the longer STORM sentence “I cannot answer this question based on the available information.” Only the shorter support sentence and the “do not hallucinate” prefix were confirmed.

## License, local run, and required APIs

### Takeaway
Co-STORM ships in the same MIT repository as STORM. The paper run uses OpenAI `gpt-4o`, You.com, and `text-embedding-3-small`. The README example uses Bing and OpenAI.

### Cited Findings
- MIT `LICENSE` covers the repository. Co-STORM entered the package in v1.0.0 (September 2024). — [LICENSE](https://github.com/stanford-oval/storm/blob/main/LICENSE), [README](https://github.com/stanford-oval/storm/blob/main/README.md)
- Example script `examples/costorm_examples/run_costorm_gpt.py` with `--retriever bing`. — [README](https://github.com/stanford-oval/storm/blob/main/README.md)
- The README says the EMNLP-2024 code-backup branch was still a placeholder at the time of that README text. — [README](https://github.com/stanford-oval/storm/blob/main/README.md)

### Inferences
Reproducing the paper’s exact prompts may require `main` rather than a frozen EMNLP branch, because the README marked that branch as not yet updated. This review used `main` for Co-STORM code and the arXiv paper for the published protocol.

### Gaps
- Whether `EMNLP-2024-code-backup` exists now was not rechecked after the README’s “placeholder” sentence.

# AutoSurvey

Lead checked: retrieval, outlines from paper lists, parallel subsection drafting, a refine pass that includes a citation edit, and a multi-LLM judge. The judge and the “best of N” selection are real in the paper and in `evaluation.py`. They are not called by `main.py`. The released citation checker reads abstracts.

## What a human must supply before the first model call

### Takeaway
A survey topic, an OpenAI-compatible chat endpoint and key, and a local database of arXiv CS papers. No PDF and no seed bibliography.

### Cited Findings
- The pipeline input in the method is the survey topic \(T\). — [AutoSurvey HTML, methodology](https://arxiv.org/html/2406.10252)
- `main.py` arguments: `--topic`, `--model` default `gpt-4o-2024-05-13`, `--api_url`, `--api_key`, `--db_path` default `./database`, `--embedding_model` default `nomic-ai/nomic-embed-text-v1`, `--section_num` default 7, `--subsection_len` default 700, `--rag_num` default 60, `--outline_reference_num` default 1500. — [main.py](https://github.com/AutoSurveys/AutoSurvey/blob/main/main.py)
- The public database is “530,000 arXiv paper abstracts,” CS category, via a OneDrive zip. Full-paper content is “contact us.” Embedding model in the README command is `nomic-ai/nomic-embed-text-v1`. The database class loads that SentenceTransformer onto CUDA. — [README](https://github.com/AutoSurveys/AutoSurvey/blob/main/README.md), [src/database.py](https://github.com/AutoSurveys/AutoSurvey/blob/main/src/database.py)
- Paper experiments: Claude-3-Haiku (`claude-3-haiku-20240307`) writes; retrieval corpus is 530,000 arXiv CS papers; outline retrieval is 1200 papers; section count is 8; subsection retrieval is 60 papers. — [AutoSurvey HTML, §3 Setup](https://arxiv.org/html/2406.10252)

### Inferences
A machine with the abstract database and a chat API can start. The paper’s 1200-paper / 8-section setting is not what `main.py` defaults to (1500 and 7).

### Gaps
- The OneDrive archive was not downloaded, so its exact files (`arxiv_paper_db.json`, FAISS indexes, and whether `paper_content.h5` is included) were not listed.

## Ordered stages

### Takeaway
`main.py` retrieves abstracts, builds one outline, drafts every subsection in parallel with a citation-edit pass, maps titles onto database ids, then rewrites subsections for coherence. The paper’s additional loop, which writes \(N\) surveys and lets judges pick the best, is not in `main.py`.

### Cited Findings
- Paper phases: initial retrieval and outline generation; parallel subsection drafting; per-subsection refine then merge; multi-LLM evaluation that chooses \(F_{best}\) among \(N\) candidates. — [AutoSurvey HTML, §2](https://arxiv.org/html/2406.10252)
- Setup paragraph: 1200 papers, chunks of 30,000 tokens, outlines from abstracts only, 8 sections, then subsections from 60 papers using “the main body of each paper (up to the first 1,500 tokens).” Reflection sees “the same reference papers.” \(N=2\). — [AutoSurvey HTML, §3 Setup](https://arxiv.org/html/2406.10252)
- `outlineWriter.draft_outline`: embed the topic, take `reference_num` ids with `shuffle=True`, load TinyDB records, chunk abstracts, call the model once per chunk (`generate_rough_outlines`), merge those outlines in one call, then for each section retrieve `rag_num=50` abstracts and draft subsections, then `edit_final_outline`. — [outline_writer.py](https://github.com/AutoSurveys/AutoSurvey/blob/main/src/agents/outline_writer.py)
- `subsectionWriter.write`: for every subsection description, retrieve `rag_num` papers and put `title` and `abs` into the prompt under the label `paper_content`. Threads call `write_subsection_with_reflection`, which drafts then runs `CHECK_CITATION_PROMPT`. If `refining`, `refine_subsections` runs a local coherence edit. `main.py` always calls the refining path and saves the refined markdown and JSON. It does not import a loop over \(N\) or call `Judge`. — [writer.py](https://github.com/AutoSurveys/AutoSurvey/blob/main/src/agents/writer.py), [main.py](https://github.com/AutoSurveys/AutoSurvey/blob/main/main.py)
- `database.get_paper_from_ids` can read `./paper_content.h5` and truncate with `max_len=1500`. `writer.py` and `outline_writer.py` do not call it. They read `r['abs']`. — [database.py](https://github.com/AutoSurveys/AutoSurvey/blob/main/src/database.py)

### Inferences
The 1,500-token body is implemented as a helper and described in the experiment setup. The generation path that `main.py` actually calls shows the model abstracts. Treat “body up to 1,500 tokens” as the paper’s experimental claim, and “abstracts labeled paper_content” as the released pipeline.

### Gaps
- An unreleased script could still have called `get_paper_from_ids` for the paper’s tables. No such script is in the repository tree that was listed.
- Issue threads titled around database/code discrepancies were visible in search results and were not opened.

## How the outline is produced, and whether the human picks

### Takeaway
Several chunk-level outlines are merged by the model into one outline. Subsection outlines are then generated per section. A last model call edits that outline. The human never chooses among them.

### Cited Findings
- Paper: multiple LLMs “work concurrently to create detailed outlines,” then “a final, comprehensive outline is then synthesized.” Outlines include titles and a one-sentence description per section. — [AutoSurvey HTML, §1–§2](https://arxiv.org/html/2406.10252)
- `MERGING_OUTLINE_PROMPT` in code tells the model it is “provided with a list of outlines as candidates” and must “generate a final outline.” `EDIT_FINAL_OUTLINE_PROMPT` says to modify the draft so it is “comprehensive and coherent with no repeated subsections.” — [outline_writer.py](https://github.com/AutoSurveys/AutoSurvey/blob/main/src/agents/outline_writer.py)
- Appendix F prints the same three prompts (rough, subsection, merging). — [AutoSurvey HTML, Appendix F](https://arxiv.org/html/2406.10252)
- `main.py` does not stop after `write_outline`. — [main.py](https://github.com/AutoSurveys/AutoSurvey/blob/main/main.py)

### Inferences
“Candidates” are intermediate model outputs, not options shown to a person. “Specialized LLMs” in the paper’s prose are parallel calls of one writer model in the released code (`--model` is a single string).

### Gaps
- The paper figure `figs/overview.png` was not inspected as an image. Stage names used here come from the method text and the Python calls.

## Where text is grounded, and any cutoff or “do not claim” rule

### Takeaway
Retrieval is embedding search over arXiv titles and abstracts in a local CS corpus. The paper says subsection writing used the first 1,500 tokens of the body. The released writer puts abstracts in the prompt. The writing prompt forbids citing papers that are not in that prompt.

### Cited Findings
- Database construction in Appendix B: “we store the embeddings of the title and abstract for each paper.” nomic-embed-text-v1.5 is named there; the README default is `nomic-ai/nomic-embed-text-v1`. No chunking of abstracts, because the embedder’s window is 8k. — [AutoSurvey HTML, Appendix B](https://arxiv.org/html/2406.10252), [README](https://github.com/AutoSurveys/AutoSurvey/blob/main/README.md)
- Setup: outline stage “using only the abstracts”; drafting “focusing on the main body of each paper (up to the first 1,500 tokens).” Human-written surveys used as evaluation references are excluded from retrieval. — [AutoSurvey HTML, §3 Setup](https://arxiv.org/html/2406.10252)
- `SUBSECTION_WRITING_PROMPT`: “Papers not existing above are not allowed to cite.” “Only when the main part of the paper support your claims, you cite it.” Temperature is 1. — [src/prompt.py](https://github.com/AutoSurveys/AutoSurvey/blob/main/src/prompt.py)
- Appendix E: “the generated survey content is intended for reference only” because citation errors remain. Data are from arXiv and “allowed for non-commercial use.” — [AutoSurvey HTML, Appendix E](https://arxiv.org/html/2406.10252)

### Inferences
There is no web-page retrieval and no Semantic Scholar or OpenAlex client in the files read. The “main part of the paper” sentence in the prompt is a writing rule. In the released writer, the only paper text available to obey that rule is the abstract.

### Gaps
- Whether the authors’ private run for Table 2 loaded `paper_content.h5` cannot be proven from `main.py`. The setup paragraph says they did use bodies.

## How a citation enters the draft, and what the checker verifies

### Takeaway
The model writes paper titles in square brackets. A later step replaces every bracketed string with the nearest title in a FAISS title index, so the bibliography entry is a real database row even when the written title was only approximately that paper. The citation checker used for the published recall and precision scores is an LLM yes/no prompt over abstracts, not a trained NLI model over bodies, and it does not check DOIs.

### Cited Findings
- Drafting “cite[s] the provided reference papers.” References “will be extracted and mapped to the corresponding arXiv papers.” — [AutoSurvey HTML, §2](https://arxiv.org/html/2406.10252)
- Appendix B: “When generating subsection content, the model needs to write the corresponding paper titles where citations are required. After generation, each title will be embedded as a query and be mapped to the closest paper title in our database. This approach allows the LLMs to use their own parameter knowledge to generate citations without references while ensuring the existence of the generated citations.” — [AutoSurvey HTML, Appendix B](https://arxiv.org/html/2406.10252)
- `get_titles_from_citations` embeds the bracket strings as documents and `batch_search(..., top_k=1, title=True)`. `replace_citations_with_numbers` always substitutes that hit. — [database.py](https://github.com/AutoSurveys/AutoSurvey/blob/main/src/database.py), [writer.py](https://github.com/AutoSurveys/AutoSurvey/blob/main/src/agents/writer.py)
- `CHECK_CITATION_PROMPT`: “A correct citation means that, the content of corresponding paper can support the sentences you write. Once the citation can not support the sentence you write, correct the paper_title in '[]' or just remove it.” “you can only cite the 'paper_title' provided above.” “Do not change any other things except the citations.” — [src/prompt.py](https://github.com/AutoSurveys/AutoSurvey/blob/main/src/prompt.py)
- Evaluation definition: a claim is “a sentence with at least one citation.” Function \(h\) is called “an NLI model.” Recall is the fraction of claims with \(h(c_i, \mathrm{Ref}_i)=1\). Precision uses \(h\) on the full reference set and a function \(g\) that counts a citation if it alone supports the claim or if removing it flips the claim to unsupported. Appendix C adds only the sentence-with-citation definition and the human ranking protocol. It does not say abstract versus body. — [AutoSurvey HTML, §3 and Appendix C](https://arxiv.org/html/2406.10252)
- `Judge.citation_quality` builds `ids_to_paper = {p['id']: p['abs'] ...}` and passes those abstracts, joined, as `[SOURCE]` to `NLI_PROMPT`: “Is the Claim faithful to the Source? A Claim is faithful to the Source if the core part in the Claim can be supported by the Source. Only reply with 'Yes' or 'No'.” The caller is the same chat model as `--model` in `evaluation.py` (default `gpt-4o-2024-05-13`), temperature 0. — [judge.py](https://github.com/AutoSurveys/AutoSurvey/blob/main/src/agents/judge.py), [src/prompt.py](https://github.com/AutoSurveys/AutoSurvey/blob/main/src/prompt.py), [evaluation.py](https://github.com/AutoSurveys/AutoSurvey/blob/main/evaluation.py)
- Published Table 2, AutoSurvey, writer Claude-Haiku. Citation recall / precision, with the reported standard deviations:
  - 8k: 82.48 ± 2.77 / 77.42 ± 3.28. Human 80.00 / 87.50. Naive RAG 78.14 ± 5.23 / 71.92 ± 6.83.
  - 16k: 81.34 ± 3.65 / 76.94 ± 1.93. Human 88.52 / 79.63. Naive RAG 71.48 ± 12.50 / 65.31 ± 15.36.
  - 32k: 83.14 ± 2.44 / 78.04 ± 3.14. Human 88.57 / 77.14. Naive RAG 79.88 ± 4.35 / 65.03 ± 8.39.
  - 64k: 82.25 ± 3.64 / 77.41 ± 3.84. Human 86.33 / 77.78. Naive RAG 68.79 ± 11.00 / 61.97 ± 13.45.
  The abstract states the 64k pair as 82.25% recall and 77.41% precision. — [AutoSurvey HTML, abstract and Table 2](https://arxiv.org/html/2406.10252)
- Table 3 ablation (length not labeled in the captured table): full system 83.48 ± 5.05 / 77.15 ± 6.05; without retrieval 60.11 ± 6.42 / 51.65 ± 6.33; without reflection 83.23 ± 3.82 / 76.36 ± 4.08. — [AutoSurvey HTML, Table 3](https://arxiv.org/html/2406.10252)
- Table 4, different writer models: GPT-4 80.25 ± 4.19 / 78.83 ± 7.00; Claude-Haiku 82.45 ± 2.77 / 76.31 ± 2.18; Gemini-1.5-Pro 78.13 ± 2.39 / 71.24 ± 3.28; human 85.86 / 80.51. — [AutoSurvey HTML, Table 4](https://arxiv.org/html/2406.10252)
- Manual analysis of 100 unsupported claims: misalignment, misinterpretation, overgeneralization. Overgeneralization 51%, misinterpretation 10%. — [AutoSurvey HTML, analysis section](https://arxiv.org/html/2406.10252)

### Inferences
The published “NLI” is a prompted LLM, and the released implementation shows it the abstract. It checks whether that abstract’s core supports the claim. It does not check that a DOI resolves, and it does not see a located span in the body. Nearest-title mapping means a bracketed string that matches no retrieved paper is still replaced by some database title; “existence” is “closest title row,” not “this id was in the subsection prompt.” Table 2’s 64k numbers match the abstract. Table 4’s Claude-Haiku recall (82.45) is a different slice from Table 2’s 64k recall (82.25).

### Gaps
- The paper never says which text \(h\) received. The abstract-versus-body answer is from `judge.py`, which may differ from the script that produced Table 2.
- `Judge.__relevant` increments a per-claim slot from several threads. Whether that matches equation (3) under concurrency was not re-derived by rerunning the code.
- No DOI field is read anywhere in the citation path that was reviewed.

## What the critic or refinement pass may do

### Takeaway
Inside generation, one pass may change or delete bracketed titles and may not change other words. A second pass may rewrite the prose for coherence and is told not to change citations. The multi-LLM judge scores the finished survey and, in the paper, picks the best of \(N\) drafts. The released judge does not rewrite.

### Cited Findings
- Paper refine: polish with previous and following subsections, and “check the correctness of the cited references … and correct any errors in the citations.” — [AutoSurvey HTML, §2](https://arxiv.org/html/2406.10252)
- Code splits those: `CHECK_CITATION_PROMPT` edits citations only; `LCE_PROMPT` says “keep all the essence and core information of the subsection intact. Do not modify any citations in [].” `refine_subsections` runs two waves of that coherence edit over neighboring subsections. — [prompt.py](https://github.com/AutoSurveys/AutoSurvey/blob/main/src/prompt.py), [writer.py](https://github.com/AutoSurveys/AutoSurvey/blob/main/src/agents/writer.py)
- Judge metrics are Coverage, Structure, and Relevance on a 1–5 rubric, plus citation recall and precision. Models named for judging: `gpt-4-0125-preview`, `claude-3-haiku-20240307`, Gemini-1.5-Pro. Mixture-of-models Spearman correlation with human rankings is 0.5429. — [AutoSurvey HTML, §3](https://arxiv.org/html/2406.10252)
- `evaluation.py` writes a text file of scores. It does not save a revised survey. — [evaluation.py](https://github.com/AutoSurveys/AutoSurvey/blob/main/evaluation.py)
- Ablation: removing reflection “slightly impacts” content quality. Figure 4: iterations from 1 to 5 give a slight content-quality gain, with diminishing returns after the second. — [AutoSurvey HTML, §3](https://arxiv.org/html/2406.10252)

### Inferences
The generation critic rewrites in a constrained way. It does not reject a subsection and leave a comment. The evaluation critic comments by scores only. Selecting \(F_{best}\) is specified in the paper’s algorithm and is absent from `main.py`.

### Gaps
- Figure 4’s numeric scores were not transcribed from the plot image.
- How the authors aggregated three judge models into the Table 2 cell (mean of models versus one model) is not stated in the setup footnote beyond naming the three models.

## What it refuses to generate

### Takeaway
The writing and citation prompts refuse citations outside the provided list and refuse citation edits that smuggle new prose. The paper says the output is for reference because citation errors remain. There is no topic refusal.

### Cited Findings
- “Papers not existing above are not allowed to cite.” Citation reflection: “Any other informations like authors are not allowed cited.” — [src/prompt.py](https://github.com/AutoSurveys/AutoSurvey/blob/main/src/prompt.py)
- Appendix E reference-only warning. — [AutoSurvey HTML, Appendix E](https://arxiv.org/html/2406.10252)
- The corpus used for experiments is computer-science arXiv. — [AutoSurvey HTML, §3](https://arxiv.org/html/2406.10252)

### Inferences
Outside CS arXiv, the released database simply has no neighbors. The code does not emit a special refusal for an off-domain topic.

### Gaps
- No safety or policy refusal string was found in `prompt.py`.

## License, local run, and required APIs

### Takeaway
The README says MIT. The repository tree that was listed has no LICENSE file. Local execution needs Python, a CUDA embedding model, the abstract database, and a chat API. Full texts are not in the public download instructions.

### Cited Findings
- README: “This project is licensed under the MIT License.” Requirements: Python 3.10 and `requirements.txt`. — [README](https://github.com/AutoSurveys/AutoSurvey/blob/main/README.md)
- A GitHub contents listing of the repository root returned no `LICENSE` file. — listing of <https://github.com/AutoSurveys/AutoSurvey> retrieved 2026-11-28
- Chat calls go to `--api_url`, default `https://api.openai.com/v1/chat/completions`. Paper writing API was Anthropic Claude-3-Haiku; judging also used OpenAI and Google model names. — [main.py](https://github.com/AutoSurveys/AutoSurvey/blob/main/main.py), [AutoSurvey HTML, §3](https://arxiv.org/html/2406.10252)
- Cost table for a 32k-token survey: about 3009.7K input tokens and 112.9K output tokens; Claude-Haiku $0.89, Gemini-1.5-Pro $11.72, GPT-4 $33.48. — [AutoSurvey HTML, Appendix D](https://arxiv.org/html/2406.10252)

### Inferences
The pipeline is local orchestration over a remote chat API and a local embedding index. It is not a single-binary offline generator unless the OpenAI-compatible URL points at a local server. That configuration is allowed by `--api_url` and was not tested here.

### Gaps
- The missing LICENSE file means the README’s MIT claim was not confirmed by a license document in the tree.

# Citegeist

Lead checked: RAG over arXiv. Abstract embeddings first, then full documents for a shortlist, with breadth, depth, and diversity knobs. There is no outline stage. The citation list is filtered by a string match on author names. There is no entailment checker.

## What a human must supply before the first model call

### Takeaway
An abstract, or a full PDF for the alternate entry point, plus breadth, depth, and diversity, a Milvus database, and an LLM API key. The system does not ask for a topic phrase or a seed bibliography.

### Cited Findings
- “Our pipeline takes either an abstract or a full paper as input and produces a related works analysis, incl. all citations.” — [Citegeist, Figure 1 caption](https://arxiv.org/abs/2503.23229)
- `Generator.generate_related_work(abstract, breadth, depth, diversity)`. README ranges: breadth 5–20, depth 1–5, diversity 0.0–1.0. Experiments default breadth 10, diversity 0, depth 2. — [generator.py](https://github.com/chenneking/citegeist/blob/main/src/citegeist/generator.py), [README](https://github.com/chenneking/citegeist/blob/main/README.md), [Citegeist, §4](https://arxiv.org/abs/2503.23229)
- LLM providers in the README: `azure`, `anthropic`, `gemini`, `mistral`, `openai`. Paper summaries in the method section are attributed to GPT-4o. — [README](https://github.com/chenneking/citegeist/blob/main/README.md), [Citegeist, §3.1](https://arxiv.org/abs/2503.23229)
- Prior related-work generators “rely heavily on a predefined citation list.” Citegeist “does not require citation data.” — [Citegeist, §2](https://arxiv.org/abs/2503.23229)

### Inferences
The first model call is the per-paper summarizer, after retrieval. Retrieval itself embeds the abstract locally and queries Milvus before any LLM call.

### Gaps
- The web form at `citegeist.org` was not used, so required browser fields beyond the Python signature are unverified.

## Ordered stages

### Takeaway
Embed the abstract, search the abstract index, pick a diverse longlist, download those PDFs, drop reference-like pages, pick a shortlist of pages, summarize each paper, synthesize one related-work section, then filter the citation list. The human cannot stop between these steps. A status callback reports progress.

### Cited Findings
- Method order: embed abstracts with `all-mpnet-base-v2` into Milvus; cosine search; greedy selection with diversity weight \(w\) (equation 1) producing a longlist; fetch full texts by arXiv id; regex-filter citations, appendix, and “other irrelevant parts”; embed pages; choose \(k\) pages per paper with the same diversity rule, \(k\) called depth; keep a shortlist by mean similarity; summarize each shortlisted paper with the source abstract in the prompt; synthesize a related-work section; extract citations with the arXiv library API; “filter the related works section and create a citation list” linking to arXiv pages. — [Citegeist, §3–§3.1](https://arxiv.org/abs/2503.23229)
- Code `generate_related_work`: encode abstract; Milvus search on collection `abstracts`, `limit=6 * breadth`, cosine; `select_diverse_papers_with_weighted_similarity(..., k=3 * breadth)`; for each selected id, `process_arxiv_paper_with_embeddings` downloads the PDF; `select_diverse_pages_for_top_b_papers(..., k=depth, b=breadth)`; for each survivor, summarize with `sentence_count=5` and set `citation = get_arxiv_citation`; `generate_related_work_prompt(..., paragraph_count=ceil(breadth/2), add_summary=False)`; `filter_citations`. — [generator.py](https://github.com/chenneking/citegeist/blob/main/src/citegeist/generator.py)
- `remove_citations_and_supplements` cuts the PDF at the first page whose text starts with references, bibliography, appendix, supplementary material, acknowledgments, supplement, or citations, or whose lines look citation-heavy (>30% of lines contain brackets or “et al”), or whose page is shorter than 100 characters. — [citations.py](https://github.com/chenneking/citegeist/blob/main/src/citegeist/utils/citations.py)
- Full-paper input: embed every page of the user paper, aggregate scores, filter to top papers, then “fall back to the original pipeline.” The paper calls this “only a shallow modification.” Code entry is `generate_related_work_from_paper`. — [Citegeist, §3.1](https://arxiv.org/abs/2503.23229), [generator.py](https://github.com/chenneking/citegeist/blob/main/src/citegeist/generator.py)
- A second mode, `generate_answer_to_scientific_question`, reuses retrieval and summarization and changes the synthesis prompt. The paper says this needs “only prompt adaptation” and was not formally evaluated. — [generator.py](https://github.com/chenneking/citegeist/blob/main/src/citegeist/generator.py), [Citegeist, §4](https://arxiv.org/abs/2503.23229)
- Database refresh by SHA-256 hashes of metadata, with BERTopic topic assignment on insert, is §3.2. It is offline maintenance, not a step of one related-work request. — [Citegeist, §3.2](https://arxiv.org/abs/2503.23229)

### Inferences
Breadth in code is applied three times: the ANN hits are `6 * breadth`, the longlist is `3 * breadth`, and the shortlist is `breadth` papers. The paper describes breadth qualitatively and does not state the 6× and 3× multipliers. Those multipliers are code, not a README-only diagram.

### Gaps
- `select_diverse_pages_for_top_b_papers` computes a mean similarity and the paper says that mean is used to drop papers. The exact threshold inside the function’s return filter was not copied line by line.
- BERTopic subsetting is described in §3 and the topic filter in the Milvus query is commented out in `generate_related_work`. Whether production queries enable it was not verified.

## How the outline is produced, and whether the human picks

### Takeaway
Citegeist does not build an outline. The human sets breadth, depth, and diversity, which change how many papers and pages are summarized. The synthesis prompt groups papers into paragraphs itself.

### Cited Findings
- No outline module appears in `generate_related_work`. The synthesis instructions say to group papers that share a theme into the same paragraph and to stay within `paragraph_count` paragraphs, set to `ceil(breadth / 2)`. — [generator.py](https://github.com/chenneking/citegeist/blob/main/src/citegeist/generator.py), [prompts.py `generate_related_work_prompt`](https://github.com/chenneking/citegeist/blob/main/src/citegeist/utils/prompts.py)
- Figure 2 visualizes breadth, depth, and diversity on the embedding space. — [Citegeist, Figure 2](https://arxiv.org/abs/2503.23229)
- The prompt also says “Please ensure that your generated section employs all the papers from above.” `add_summary=False` in the related-work call omits the optional closing paragraph that situates the user’s own work. — [prompts.py](https://github.com/chenneking/citegeist/blob/main/src/citegeist/utils/prompts.py), [generator.py](https://github.com/chenneking/citegeist/blob/main/src/citegeist/generator.py)

### Inferences
Paragraph count is a knob derived from breadth, not a human-chosen outline. There is no candidate outline to accept or reject.

### Gaps
- The web UI might still display retrieved papers before generation. That screen was not opened.

## Where text is grounded, and any cutoff or “do not claim” rule

### Takeaway
The index is arXiv abstracts. Generation then sees LLM summaries of the source abstract plus `depth` filtered PDF pages. The summarizer is told to output only the summary. The related-work prompt is told to write from those summaries and to cite the supplied citation strings.

### Cited Findings
- Corpus: arXiv metadata, about 2.6 million papers. Full text is fetched only after abstract filtering because the full-text dump exceeds 1 TB. — [Citegeist, §1](https://arxiv.org/abs/2503.23229)
- Paper embedding model: `all-mpnet-base-v2`, chosen for roughly 384-word inputs. Code default: `sentence-transformers/all-mpnet-base-v2`. Page embeddings inside `process_arxiv_paper_with_embeddings` are produced by `topic_model.embedding_model`, and the topic model default is `MaartenGr/BERTopic_ArXiv`. — [Citegeist, §3](https://arxiv.org/abs/2503.23229), [generator.py](https://github.com/chenneking/citegeist/blob/main/src/citegeist/generator.py), [citations.py](https://github.com/chenneking/citegeist/blob/main/src/citegeist/utils/citations.py)
- Hugging Face dataset card `chenneking/citegeist-milvus-db`: “768-dimensional embeddings of all abstracts generated using sentence-transformer/all-MiniLM-L6-v2.” Dataset license on that card: `cc0-1.0`. — [dataset card](https://huggingface.co/datasets/chenneking/citegeist-milvus-db)
- Summary prompt: write “a brief few-sentence (at most {sentence_count}) summary” from the two abstracts and the selected pages. “Please exclusively respond with the summary. Do not add any filler text before or after the summary.” Code passes `sentence_count=5`. — [prompts.py](https://github.com/chenneking/citegeist/blob/main/src/citegeist/utils/prompts.py), [generator.py](https://github.com/chenneking/citegeist/blob/main/src/citegeist/generator.py)
- Synthesis: “Using all the information given above.” Cite “right after your direct/indirect quotes, do not use [x].” — [prompts.py](https://github.com/chenneking/citegeist/blob/main/src/citegeist/utils/prompts.py)
- Limitations: sections are “generally unable to accommodate more than 10–12 related works.” Raising depth from 2 to 6 “reduces relevancy (−0.31)” and the authors “believe that the model struggles to focus” once more pages are summarized. The corpus over-represents fields that dominate arXiv (Mathematics versus Philosophy is the example). — [Citegeist, §4–§5](https://arxiv.org/abs/2503.23229)

### Inferences
The synthesis model does not see raw PDF pages. It sees summaries. A claim in the related-work section is at two removes from the page: summary, then synthesis. The dataset card’s MiniLM-L6-v2 label conflicts with the paper and the generator default, and with the card’s own “768-dimensional” figure, because `all-MiniLM-L6-v2` is a 384-dimensional model while `all-mpnet-base-v2` is 768-dimensional. Which vector space the hosted `database.db` actually contains was not checked by loading it.

### Gaps
- The hosted Milvus at the IP in the README was not queried, so its embedding model was not confirmed.
- No sentence of the form “do not state a claim that the summaries do not support” was found. The constraint is “use this information” and “cite properly.”

## How a citation enters the draft, and what a checker verifies

### Takeaway
Citation strings are built from the arXiv API before the prose is written, and the model is told to copy that prose citation. A post-filter keeps bibliography entries whose second token appears in the section. It does not check a DOI, and it does not check that a span supports a sentence. The paper’s quality numbers are LLM scores of abstract–abstract relevance and of writing, on 11 papers.

### Cited Findings
- `get_arxiv_citation` returns `"{authors} ({year}). {title}. arXiv:{arxiv_id}. https://arxiv.org/abs/{arxiv_id}"`. — [citations.py](https://github.com/chenneking/citegeist/blob/main/src/citegeist/utils/citations.py)
- `filter_citations` splits each citation on spaces, takes token index 1, strips a trailing comma, and keeps the citation if that token occurs in the section text. It returns a list. It does not rewrite the section. — [citations.py](https://github.com/chenneking/citegeist/blob/main/src/citegeist/utils/citations.py)
- The paper’s sentence “we filter the related works section and create a citation list” is stronger than that function, which filters the list only. — [Citegeist, §3.1](https://arxiv.org/abs/2503.23229)
- Evaluation: 11 papers held out of the index (5 CS, 2 economics, 1 information science, 1 physics, 2 mathematics). GPT-4o baseline citations were checked by hand for author/title errors and wrong ones replaced with “(invalid citation).” Citegeist itself is not described as undergoing that manual citation audit. Relevance judge sees “the source and citation abstract” and scores 0–10. Writing-quality judge sees the full section plus the source abstract. Judges: GPT-4o, Gemini 1.5-Pro 002, Mistral-Large. Default knobs: breadth 10, diversity 0, depth 2. — [Citegeist, §4](https://arxiv.org/abs/2503.23229)
- Table 1 (mean ± reported spread): Citegeist relevance mean 6.90 ± 0.33, relevance sum 69.00 ± 3.31, quality GPT 7.55 ± 0.52, Gemini 6.91 ± 0.29, Mistral 8.27 ± 0.45. Citegeist with full paper as query: relevance mean 6.82 ± 0.27, sum 68.18 ± 2.73, GPT 7.64 ± 0.50, Gemini 6.91 ± 0.29, Mistral 8.64 ± 0.64. Direct GPT-4o: relevance mean 1.57 ± 0.68, sum 3.64 ± 1.51. The source paper’s own related work: relevance mean 5.78 ± 0.63, sum 57.91 ± 15.40. Diversity 0.3: relevancy −0.05, quality +0.17. Depth 6 versus 2: relevancy −0.31, quality +0.01. — [Citegeist, Table 1 and §4](https://arxiv.org/abs/2503.23229)
- The authors note the relevance metric is biased toward their system because retrieval is abstract similarity, and they did not use human annotators. — [Citegeist, §4–§5](https://arxiv.org/abs/2503.23229)

### Inferences
A citation enters as a pre-built arXiv bibliographic string that the synthesizer is instructed to mention. The checker verifies a surface author-token overlap between that string and the finished paragraph. It can drop a paper from the returned bibliography while leaving the paragraph unchanged. It does not verify entailment. There is no recall/precision NLI number comparable to AutoSurvey’s Table 2.

### Gaps
- Token index 1 as “first author” depends on the string starting with a name. Multi-author strings that begin with a different shape were not sampled.
- No count of how often `filter_citations` drops a paper that the prose still discusses.

## What the critic or refinement pass may do

### Takeaway
There is no refine or reject pass over the related-work draft. LLM judges in the paper score finished outputs and do not edit them. The only post-generation code step filters the citation list.

### Cited Findings
- `generate_related_work` returns after `filter_citations`. No second completion edits the section. — [generator.py](https://github.com/chenneking/citegeist/blob/main/src/citegeist/generator.py)
- Judges assign 0–10 scores. The paper says direct pairwise comparison was avoided because of positional bias. — [Citegeist, §4](https://arxiv.org/abs/2503.23229)
- Writing-quality prompt text includes “If invalid citations occur, consider the information to be invalid (or even completely false).” That instruction is for the judge, and the function is `generate_related_work_score_prompt`. — [prompts.py](https://github.com/chenneking/citegeist/blob/main/src/citegeist/utils/prompts.py)

### Inferences
Critique is an evaluation prompt. It is not wired into `Generator` as a revision loop.

### Gaps
- Evaluation scripts under `evaluation/` were not executed, so it is unknown whether any of them write a revised section back into an output file.

## What it refuses to generate

### Takeaway
The summarizer must return bare text. The related-work prompt caps paragraphs and forbids `[x]` citation markers. The authors report that the section usually cannot cover more than about 10–12 papers. There is no topic refusal.

### Cited Findings
- Summary and synthesis constraints quoted above. — [prompts.py](https://github.com/chenneking/citegeist/blob/main/src/citegeist/utils/prompts.py)
- “generated sections are generally unable to accommodate more than 10–12 related works.” — [Citegeist, Limitations](https://arxiv.org/abs/2503.23229)
- If PDF download fails, `process_arxiv_paper_with_embeddings` returns `None` and that paper is skipped (`if result: page_embeddings.append`). — [citations.py](https://github.com/chenneking/citegeist/blob/main/src/citegeist/utils/citations.py), [generator.py](https://github.com/chenneking/citegeist/blob/main/src/citegeist/generator.py)

### Inferences
A missing PDF silently shrinks the shortlist. The user does not get a refusal message from `generate_related_work` in the lines read; the status callback can report counts.

### Gaps
- Empty-abstract or failed-LLM behavior was not traced.

## License, local run, and required APIs

### Takeaway
The paper is CC BY 4.0. The Milvus abstract database card is CC0. The GitHub repository returned no license file. The pipeline runs locally if the user supplies Milvus and an LLM key, and it calls the arXiv API and PDF endpoint at generation time.

### Cited Findings
- arXiv abs page license: <http://creativecommons.org/licenses/by/4.0/>. — [arXiv:2503.23229](https://arxiv.org/abs/2503.23229)
- Dataset card `license: cc0-1.0`. `database.db` is the local Milvus file; the README points at the Hugging Face dataset. A search snippet described that file as about 10.7 GB. — [dataset card](https://huggingface.co/datasets/chenneking/citegeist-milvus-db), [README](https://github.com/chenneking/citegeist/blob/main/README.md)
- GitHub license API for `chenneking/citegeist` returned 404 on 2026-11-28. `pyproject.toml` has no license field in the portion read. Package name `citegeist-arxiv`, Python `>=3.12`. — [pyproject.toml](https://github.com/chenneking/citegeist/blob/main/pyproject.toml)
- README hosted Milvus (as of the README’s March 2025 note): `MILVUS_URI=http://49.12.219.90:19530`, token `citegeist:citegeist`. Local alternative: path to `database.db` and no token. Runtime calls: LLM provider API, arXiv via the `arxiv` Python library and `https://arxiv.org/pdf/{id}.pdf`, local SentenceTransformer and BERTopic weights. Web UI: `uvicorn webapp.server:app` or Docker. — [README](https://github.com/chenneking/citegeist/blob/main/README.md), [citations.py `download_pdf`](https://github.com/chenneking/citegeist/blob/main/src/citegeist/utils/citations.py)
- Two-week corpus update “approximately 4 hours without a GPU.” — [Citegeist, Limitations](https://arxiv.org/abs/2503.23229)

### Inferences
Local generation still needs network access to arXiv for PDFs and citations, unless every shortlisted PDF is already cached. No cache layer was seen in `download_pdf`.

### Gaps
- The 10.7 GB size is from a search snippet of the Hugging Face file page, not from a completed download.
- Whether the authors added a license after this review’s 404 was not rechecked.
