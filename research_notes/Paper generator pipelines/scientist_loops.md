# Scientist loops: experiment control flow versus manuscript control flow

Scope: Ordered control flow of Sakana The AI Scientist v1, Sakana The AI Scientist v2, and Agent Laboratory, with the code/experiment loop kept separate from the paper-writing loop. Primary sources are the GitHub repositories (main, fetched 2026-11-28), the method papers, and the Sakana posts linked from those READMEs. Comparison pages were not used.

Date: 2026-11-28

Manuscript stages are listed so a later writer can map only those stages onto a shared paper-generator outline. This note does not assign verbs.

The false LSTM attribution is documented for a v2-generated workshop manuscript. The primary sources still say it. They do not use the title “LSTM: A Search Space Odyssey.”

---

# The AI Scientist v1

Repo: https://github.com/SakanaAI/AI-Scientist  
Paper: https://arxiv.org/abs/2408.06292v3 (Lu et al., arXiv:2408.06292v3, 1 Sep 2024)  
Post: https://sakana.ai/ai-scientist/ (linked from the README; method claims below are taken from the paper and the repo, which the post points to)

## What a human must supply before the first model call

### Takeaway
Before `launch_scientist.py` calls a model, a human must supply a code-and-LaTeX template and a completed baseline run. The first model call is idea generation, unless the human passes `--skip-idea-generation` and supplies `ideas.json` instead.

### Cited Findings
- The system is given “a starting code template that reproduces a lightweight baseline training run.” The template includes “a LaTeX folder that contains style files and section headers, along with simple plotting code.” — [v1 paper, §3](https://arxiv.org/abs/2408.06292v3)
- A template consists of `experiment.py` (argument `--out_dir`), `plot.py`, `prompt.json`, `seed_ideas.json`, and `latex/template.tex`. The README says to replace the template’s pre-loaded citations with relevant ones. — [README, Making Your Own Template](https://github.com/SakanaAI/AI-Scientist/blob/main/README.md)
- The human must run `python experiment.py --out_dir run_0` and `python plot.py` before the main script. The README says these `run_0` files are required “for accurate run-time comparisons.” — [README, template setup and FAQ](https://github.com/SakanaAI/AI-Scientist/blob/main/README.md)
- `do_idea` reads `run_0/final_info.json` immediately after copying the template, before experiments. `generate_ideas` reads `seed_ideas.json`, `experiment.py`, and `prompt.json` (`system`, `task_description`). — [launch_scientist.py](https://github.com/SakanaAI/AI-Scientist/blob/main/launch_scientist.py); [generate_ideas.py](https://github.com/SakanaAI/AI-Scientist/blob/main/ai_scientist/generate_ideas.py)
- There is no topic-markdown input and no user-PDF input in this launcher. Literature access is Semantic Scholar by default, or OpenAlex with `--engine openalex`. — [README, Supported Models and API Keys](https://github.com/SakanaAI/AI-Scientist/blob/main/README.md); [launch_scientist.py](https://github.com/SakanaAI/AI-Scientist/blob/main/launch_scientist.py)

### Inferences
- The human’s pre-model artifact is a working baseline plus a blank conference skeleton, not a research question in prose and not a finished idea file, unless idea generation is skipped.
- `prompt.json` and `seed_ideas.json` are few-shot constraints on ideation. They are not the manuscript.

### Gaps
- The Sakana marketing post was not re-read line by line for extra required inputs. The README and `launch_scientist.py` agree on the template and `run_0` requirement.
- Whether every shipped template’s `latex/template.tex` already contains the same section headers was not checked file by file. The paper and README say the template carries section headers and pre-loaded citations.

## Ordered stages

### Takeaway
One process generates ideas, drops non-novel ideas, then for each remaining idea runs experiments to completion or failure, and only then writes and reviews a paper. A failed experiment returns before write-up. There is no interactive human pause inside `launch_scientist.py`.

### Cited Findings
- Paper phases: (1) Idea Generation, (2) Experimental Iteration, (3) Paper Write-up, then an LLM review. Completed ideas and reviewer feedback are described as going into an archive so the process can repeat. — [v1 paper, §3 and abstract](https://arxiv.org/abs/2408.06292v3)
- Implemented order in `do_idea`: copy template; write `notes.txt` with title, experiment plan, and baseline results; `perform_experiments`; on success `perform_writeup`; `perform_review` into `review.txt`; if `--improvement`, `perform_improvement` then recompile and re-review into `review_improved.txt`. If experiments return false, the function returns before write-up. — [launch_scientist.py](https://github.com/SakanaAI/AI-Scientist/blob/main/launch_scientist.py)
- Idea stage, module `ai_scientist/generate_ideas.py`, function `generate_ideas`. Reads `seed_ideas.json`, `experiment.py`, `prompt.json`. Writes `templates/<experiment>/ideas.json`. Each idea is reflected up to `NUM_REFLECTIONS = 3` in the launcher (the function default is 5). `--skip-idea-generation` loads an existing `ideas.json`. — [generate_ideas.py](https://github.com/SakanaAI/AI-Scientist/blob/main/ai_scientist/generate_ideas.py); [launch_scientist.py](https://github.com/SakanaAI/AI-Scientist/blob/main/launch_scientist.py)
- Novelty stage, same module, `check_idea_novelty`. Reads `prompt.json` and each idea. Queries Semantic Scholar or OpenAlex for up to the configured rounds. Writes `idea["novel"]` and `ideas.json`. The launcher then keeps only ideas with `idea["novel"]`. `--skip-novelty-check` skips this. — [generate_ideas.py](https://github.com/SakanaAI/AI-Scientist/blob/main/ai_scientist/generate_ideas.py); [launch_scientist.py](https://github.com/SakanaAI/AI-Scientist/blob/main/launch_scientist.py)
- Experiment stage, `ai_scientist/perform_experiments.py`, `perform_experiments`. Aider edits `experiment.py`, `plot.py`, and `notes.txt`. Up to `MAX_RUNS = 5` runs of `python experiment.py --out_dir=run_i`, timeout 7200 seconds. `MAX_ITERS = 4`. After runs, Aider edits `plot.py`, the script runs `python plot.py` (timeout 600 seconds), then Aider appends plot descriptions to `notes.txt`. The paper says errors or timeouts are returned to Aider “to fix the code and re-attempt up to four times.” — [perform_experiments.py](https://github.com/SakanaAI/AI-Scientist/blob/main/ai_scientist/perform_experiments.py); [v1 paper, §3](https://arxiv.org/abs/2408.06292v3)
- Write-up stage, `ai_scientist/perform_writeup.py`, `perform_writeup`, then `generate_latex`. Reads the idea, `experiment.py`, `notes.txt`, and `latex/template.tex`. Writes the tex file and `{idea name}.pdf`. Citation search is inside this stage (below). `perform_writeup.py` can also be run alone on an existing folder. — [perform_writeup.py](https://github.com/SakanaAI/AI-Scientist/blob/main/ai_scientist/perform_writeup.py)
- Review stage, `ai_scientist/perform_review.py`, `perform_review`. Reads the PDF via `load_paper`. Writes `review.txt`. The review model in the launcher is hardcoded to `gpt-4o-2024-05-13` with `openai.OpenAI()`, 5 reflections, 1 few-shot example, 5 ensembled reviews. — [launch_scientist.py](https://github.com/SakanaAI/AI-Scientist/blob/main/launch_scientist.py)
- Optional rewrite, `perform_improvement`, only if `--improvement`. The prompt is “Improve the text using the review,” passed to the same Aider coder, then the PDF is regenerated and reviewed again. — [perform_review.py](https://github.com/SakanaAI/AI-Scientist/blob/main/ai_scientist/perform_review.py); [launch_scientist.py](https://github.com/SakanaAI/AI-Scientist/blob/main/launch_scientist.py)
- Human stop points that exist as flags, not as prompts: `--skip-idea-generation`, `--skip-novelty-check`, `--improvement`, and a failed experiment abort. LaTeX `pdflatex` and `chktex` must be on the path or the process exits before model calls. The launcher does not ask a human to approve an idea, a section, or a paper. — [launch_scientist.py](https://github.com/SakanaAI/AI-Scientist/blob/main/launch_scientist.py)

### Inferences
- The archive described in the paper is not a live feedback edge inside one `launch_scientist.py` process. Ideas are all generated first. Reviews are written per result folder afterward. A later run can see prior ideas only if they are already in `ideas.json` or `seed_ideas.json`.
- A human can stop the pipeline by splitting it: generate or hand-edit `ideas.json`, then launch with `--skip-idea-generation`. That is a file boundary, not an in-loop confirmation.

### Gaps
- `MAX_ITERS = 4` is defined in `perform_experiments.py`. The paper states four re-attempts. The exact loop that increments that counter was not quoted line by line here.
- Whether review scores are ever copied back into `ideas.json` by a script other than `launch_scientist.py` was not searched beyond that launcher and `generate_ideas.py`.

## Which stages are the experiment loop and which are the manuscript loop

### Takeaway
The experiment loop is `perform_experiments` only: code edits, runs, plots, and `notes.txt`. The manuscript loop starts at `perform_writeup` and includes citation insertion, LaTeX compile, review, and the optional improvement pass. Idea generation and novelty check sit before both loops.

### Cited Findings
- Experiment prompt: “Someone else will be using `notes.txt` to perform a writeup on this in the future.” Plot prompt: “Somebody else will be using `notes.txt` to write a report on this in the future.” — [perform_experiments.py](https://github.com/SakanaAI/AI-Scientist/blob/main/ai_scientist/perform_experiments.py)
- Write-up coder files are `experiment.py`, `latex/template.tex`, and `notes.txt`. Experiments must return success before this coder is created. — [launch_scientist.py](https://github.com/SakanaAI/AI-Scientist/blob/main/launch_scientist.py)
- Paper: experiments “collect a set of computational results, which are in turn used to draft a scientific paper.” Write-up is a separate third phase. — [v1 paper, §3](https://arxiv.org/abs/2408.06292v3)

### Inferences
- `notes.txt` and figure files are the contract between the loops. The manuscript coder can also see `experiment.py`, so code is a second ground, but the experiment module is written as if a different writer will consume the notes.
- Review and `--improvement` are manuscript-loop stages. They do not launch new training runs.

### Gaps
- Whether `perform_writeup` is instructed to re-execute `experiment.py` was not found in the prompts read. The write-up coder is given the file, so an edit is possible. No second experimental run is coded in `perform_writeup.py` after the section loop; the next command is `generate_latex`.

## How the outline is produced, and what a human picks

### Takeaway
The outline is the human-authored `latex/template.tex`. The model fills that skeleton section by section. It does not propose alternative outlines, and the launcher does not ask a human to choose among outlines or among finished papers. It runs every idea marked novel.

### Cited Findings
- “Per-Section Text Generation: The recorded notes and plots are passed to Aider, which is prompted to fill in a blank conference template section by section.” Order in the paper: introduction, background, methods, experimental setup, results, conclusion, with related work left as a skeleton until citations. Tips come from the “How to ML Paper” guide. — [v1 paper, §3](https://arxiv.org/abs/2408.06292v3)
- Implemented fill order in `perform_writeup`: Title and Abstract; then Introduction, Background, Method, Experimental Setup, Results, Conclusion, one section at a time with one refinement call each; then a Related Work sketch in LaTeX comments; then up to 20 citation rounds; then a Related Work refinement; then a second pass over Abstract, Related Work, Introduction, Background, Method, Experimental Setup, Results, and Conclusion; then `generate_latex`. — [perform_writeup.py](https://github.com/SakanaAI/AI-Scientist/blob/main/ai_scientist/perform_writeup.py)
- Conference format is changed by editing `template.tex`, not by a model menu. — [README FAQ](https://github.com/SakanaAI/AI-Scientist/blob/main/README.md)
- The paper says the reviewer lets the system “select the best ideas for publication to an ever-growing archive.” The launcher stores a review per idea and does not rank or discard finished PDFs. — [v1 paper, §1](https://arxiv.org/abs/2408.06292v3); [launch_scientist.py](https://github.com/SakanaAI/AI-Scientist/blob/main/launch_scientist.py)

### Inferences
- A later outline mapper should treat the section list in `perform_writeup` as the manuscript structure, including the second refinement pass. Related Work is a comment skeleton until after citation search.
- Human choice of a finished paper is outside this program. The in-repo choice point is editing `ideas.json` before the run.

### Gaps
- The exact section headings inside each template’s `template.tex` were not opened. The writer is told to fill named sections, so a missing heading would be an Aider edit rather than a separate outline stage.

## Where manuscript text is grounded

### Takeaway
Section prose is grounded in `notes.txt`, plots, and `experiment.py`, and the prompts tell the model to use real results. Citations are a later Semantic Scholar (or OpenAlex) pass. The model’s own earlier sections stay in context. User PDFs are not an input.

### Cited Findings
- “At each step of writing, Aider is prompted to only use real experimental results in the form of notes and figures generated from code, and real citations to reduce hallucination.” It is also told not to include citations in that first pass. — [v1 paper, §3](https://arxiv.org/abs/2408.06292v3)
- Section prompt: “Do not cite anything that is not already in `references.bib`. Do not add any new entries to this.” Results and captions stay in the Results section. “All previous sections of the paper it has already written are in the context of the language model.” — [v1 paper, §3](https://arxiv.org/abs/2408.06292v3); [perform_writeup.py](https://github.com/SakanaAI/AI-Scientist/blob/main/ai_scientist/perform_writeup.py)
- Second-pass tips mention “Results or insights in the `notes.txt` that have not yet been included.” — [perform_writeup.py](https://github.com/SakanaAI/AI-Scientist/blob/main/ai_scientist/perform_writeup.py)
- Limitations: an early prompt that demanded confidence intervals and ablations led the system to “hallucinate an entire ablations table” when those runs were not collected. The authors say they then instructed it “to only include results it directly observed.” It “frequently hallucinates facts we do not provide, such as the hardware used.” It “sometimes struggles to find and cite the most relevant papers,” fails to reference figures, and “sometimes even hallucinates invalid file paths.” One generated paper “failed to write the Related Works section and hallucinated a plot (Figure 5).” — [v1 paper, §8 and highlighted papers](https://arxiv.org/abs/2408.06292v3)

### Inferences
- Grounding is prompt-level plus whatever figures and notes the experiment loop actually wrote. It is not a checker that every number in the tex file occurs in `notes.txt`.
- The first pass may cite only the human template’s `references.bib`. New literature enters in the citation rounds.

### Gaps
- The body of `second_refinement_prompt` was not fully quoted. The call site passes `per_section_tips` and the section name.
- No automated numeric audit of notes against the PDF is described in the sections read.

## How a citation enters, and what is checked

### Takeaway
After a citation-free draft, the model gets up to 20 Semantic Scholar (or OpenAlex) rounds. It must pick a returned paper. That paper’s API BibTeX is inserted into the file, and Aider is told to cite that key. The BibTeX string is copied from the API. The claim the citation supports is not checked. The documented Goodfellow/LSTM error belongs to a v2 manuscript, not to this v1 paper’s own reference list.

### Cited Findings
- “The AI Scientist is allowed 20 rounds to poll the Semantic Scholar API” for related work and missing citations elsewhere. “Alongside each selected paper, a short description is produced of where and how to include the citation, which is then passed to Aider. The paper’s bibtex is automatically appended to the LaTeX file to guarantee correctness.” — [v1 paper, §3](https://arxiv.org/abs/2408.06292v3)
- Code: `citation_system_msg` says “only add citations that you have found using the API.” Each round asks for one query, shows returned title, authors, venue, year, and abstract, and asks the model to choose. Selected papers contribute `papers[i]["citationStyles"]["bibtex"]`, joined and inserted before `\end{filecontents}`. Aider is then told the description and to make cite keys match `references.bib`. The loop default is `num_cite_rounds=20`. If the model says “No more citations needed,” the loop stops. — [perform_writeup.py](https://github.com/SakanaAI/AI-Scientist/blob/main/ai_scientist/perform_writeup.py)
- Compile runs `pdflatex`, `bibtex`, `pdflatex`. A prompt can ask Aider to fix a citation key so it matches `references.bib`, or to remove the cite. — [perform_writeup.py](https://github.com/SakanaAI/AI-Scientist/blob/main/ai_scientist/perform_writeup.py)
- README: Semantic Scholar can be skipped “if you don’t have an API key or the API is slow.” OpenAlex is an alternate engine and needs `OPENALEX_MAIL_ADDRESS`, not an API key. — [README](https://github.com/SakanaAI/AI-Scientist/blob/main/README.md)
- The v1 limitations section says citation relevance fails and that results and file paths are hallucinated. It does not give the Goodfellow LSTM example. — [v1 paper, §8](https://arxiv.org/abs/2408.06292v3)
- The Goodfellow example is in the v2 sources, quoted in the v2 section below. It was still present on the Sakana post and in arXiv:2504.08066 on this date.

### Inferences
- “Guarantee correctness” in the paper means the BibTeX record is the API’s record, not that the cited paper is the right paper for the sentence or that the authors match the technique named in the prose.
- A hallucinated citation that never passes the API should not get a BibTeX entry. A wrong-but-real paper returned by search can be inserted cleanly. That matches a failure mode where a real Goodfellow textbook is cited for LSTM.

### Gaps
- OpenAlex’s BibTeX field path was not compared with the Semantic Scholar `citationStyles.bibtex` path.
- No v1 generated paper was opened to see if any v1 PDF contains the Goodfellow/LSTM mis-attribution. The authors’ write-up of that error is attached to the v2 workshop manuscript.

## What the reviewer may do

### Takeaway
The reviewer is an LLM playing a NeurIPS reviewer. It scores, lists strengths and weaknesses, and emits Accept or Reject. It does not rewrite the paper unless the human turned on `--improvement`. Reject does not stop the program or correspond to a conference decision.

### Cited Findings
- “To mimic such a process using large language models, we design a GPT-4o-based agent to conduct paper reviews based on the Neural Information Processing Systems (NeurIPS) conference review guidelines.” It reads “the raw text of the PDF” with PyMuPDF. Output: soundness, presentation, contribution, overall, confidence, strengths, weaknesses, and a binary accept or reject. “These decisions may then be post-calibrated by thresholding using the reviewer score.” — [v1 paper, §4](https://arxiv.org/abs/2408.06292v3)
- The prompt requires `"Decision"` to be only `Accept` or `Reject`, not weak or borderline labels. `"Overall"` is 1 to 10. — [perform_review.py](https://github.com/SakanaAI/AI-Scientist/blob/main/ai_scientist/perform_review.py)
- README sample: `review["Overall"]`, `review["Decision"]` as `'Accept'` or `'Reject'`, `review["Weaknesses"]`. The section is titled “Getting an LLM-Generated Paper Review.” — [README](https://github.com/SakanaAI/AI-Scientist/blob/main/README.md)
- Evaluation on 500 ICLR 2022 OpenReview papers: with GPT-4o, 5 reflections, 5 ensembled reviews, and 1 few-shot example, 70% accuracy; on a balanced set, 0.65 versus 0.66 human balanced accuracy. An LLM “Area Chair” meta-review follows. The reviewer “is unable to ask questions to the authors in a rebuttal phase.” — [v1 paper, §4 and §8](https://arxiv.org/abs/2408.06292v3)
- `perform_improvement` sends the review JSON to Aider with “Improve the text using the review.” The launcher does this only when `--improvement` is set, then reviews the new PDF. — [perform_review.py](https://github.com/SakanaAI/AI-Scientist/blob/main/ai_scientist/perform_review.py); [launch_scientist.py](https://github.com/SakanaAI/AI-Scientist/blob/main/launch_scientist.py)

### Inferences
- Default end state is a PDF plus `review.txt`. The Accept/Reject string is stored. It does not gate write-up, because review runs after write-up.
- The paper’s “near-human” claim is about agreement with ICLR 2022 decisions, and the same paper lists calibration and data-overlap caveats.

### Gaps
- The full JSON schema fields beyond the keys named above were not copied out of the prompt.
- Whether `perform_improvement` is allowed to change numbers or only prose was not tested. The prompt says “Improve the text.”

## What it does not guarantee

### Takeaway
The authors say the system can implement the wrong idea, cite poorly, invent results, and invent plots. An automated-reviewer score above a conference threshold is not acceptance at that conference. The license requires a prominent disclosure that the manuscript was machine-generated.

### Cited Findings
- “The AI Scientist may incorrectly implement an idea, which can be difficult to catch. … As-is, one should manually check the implementation before trusting the reported results.” — [v1 paper, §8](https://arxiv.org/abs/2408.06292v3)
- Citation, figure-path, hardware, ablation-table, and plot hallucinations are listed in §8, quoted in the grounding section above. — [v1 paper, §8](https://arxiv.org/abs/2408.06292v3)
- “The AI Scientist can produce papers that exceed the acceptance threshold at a top machine learning conference as judged by our automated reviewer.” — [v1 paper, abstract](https://arxiv.org/abs/2408.06292v3)
- README: current iteration is “restricted to ideas that can be expressed in code.” Success “depends on the template, the base foundation model, and the complexity of the idea.” — [README FAQ](https://github.com/SakanaAI/AI-Scientist/blob/main/README.md)
- The paper’s own reviewer is not a venue. Workshop or conference submission is not part of v1’s method. The later workshop experiment is v2. — [v1 paper, §4](https://arxiv.org/abs/2408.06292v3); [v2 post](https://sakana.ai/ai-scientist-first-publication/)
- License clause 3.2.e forbids generating or disseminating scientific manuscripts with the code “without expressly and intelligibly disclaiming, in a prominent manner (e.g., in the abstract, or a dedicated ‘Disclosure’ or ‘Methods’ section), that the content was machine-generated or produced using The AI Scientist.” — [LICENSE](https://github.com/SakanaAI/AI-Scientist/blob/main/LICENSE)

### Inferences
- The system does not refuse a non-novel idea inside the experiment loop; those ideas are filtered before the loop. It does not have a citation-integrity refusal. It records a failed experiment and skips the paper.

### Gaps
- No statement of the form “we do not guarantee citation integrity” was found as a single sentence. §3’s BibTeX sentence and §8’s citation failures are the two statements to read together.
- Other license bans (surveillance, synthetic media of people, some health and criminal uses) were read and are outside the manuscript loop.

## License, local run, and APIs

### Takeaway
v1 can be run locally on Linux with an NVIDIA GPU, PyTorch, and a full TeX install. Model calls leave the machine. The license is The AI Scientist Source Code License, dated December 2025 in the file fetched from main, and it is a derivative of the Responsible AI Source Code License.

### Cited Findings
- “This code is designed to run on Linux with NVIDIA GPUs using CUDA and PyTorch.” Templates “would likely take an infeasible amount of time on CPU-only machines.” Install path: conda Python 3.11, `texlive-full`, `pip install -r requirements.txt`. A community Docker image is in `experimental/Dockerfile`. The process executes LLM-written code; the README says to containerize it. — [README](https://github.com/SakanaAI/AI-Scientist/blob/main/README.md)
- APIs, by environment variable: `OPENAI_API_KEY`; `ANTHROPIC_API_KEY`; Bedrock AWS credentials; Vertex AI project variables; `DEEPSEEK_API_KEY`; `OPENROUTER_API_KEY`; `GEMINI_API_KEY`; optional `S2_API_KEY`; optional OpenAlex via `OPENALEX_MAIL_ADDRESS` and `--engine openalex`. Aider is the code and LaTeX editor. Review in the launcher always constructs `openai.OpenAI()` for GPT-4o. — [README](https://github.com/SakanaAI/AI-Scientist/blob/main/README.md); [launch_scientist.py](https://github.com/SakanaAI/AI-Scientist/blob/main/launch_scientist.py)
- “This project is licensed under The AI Scientist Source Code License (a derivative of the Responsible AI License).” Header of the license file: “Version 1.0, December 2025.” — [README, License](https://github.com/SakanaAI/AI-Scientist/blob/main/README.md); [LICENSE](https://github.com/SakanaAI/AI-Scientist/blob/main/LICENSE)
- Code editing uses Aider (Gauthier, 2024). — [v1 paper, §3](https://arxiv.org/abs/2408.06292v3)

### Inferences
- “Run locally” means the experiment loop and LaTeX compile run on the user’s machine. It does not mean the language model runs locally, unless the user points `llm.py` at a local backend. The README says new models are added in `ai_scientist/llm.py` and advises against models weaker than GPT-4 level.

### Gaps
- The set of strings in `AVAILABLE_LLMS` was not copied out of `llm.py`.
- Whether the December 2025 license date replaced an older license was not checked in git history.

---

# The AI Scientist v2

Repo: https://github.com/SakanaAI/AI-Scientist-v2  
Paper: https://arxiv.org/abs/2504.08066 (Yamada et al., arXiv:2504.08066, April 2025)  
HTML used for quotes: https://arxiv.org/html/2504.08066  
Post: https://sakana.ai/ai-scientist-first-publication/ (12 March 2025; update 7 April 2025 says the technical report and code were published)

## What a human must supply before the first model call

### Takeaway
The first model call is ideation. The human supplies a topic Markdown file with Title, Keywords, TL;DR, and Abstract, plus an API key. Code templates are not required. A JSON idea file is the output of that first script, and it is the input to the experiment launcher.

### Cited Findings
- “Before running the full AI Scientist-v2 experiment pipeline, you first use `ai_scientist/perform_ideation_temp_free.py`.” The human creates a Markdown file with sections like Title, Keywords, TL;DR, and Abstract. The example is `ai_scientist/ideas/i_cant_believe_its_not_better.md`. The script writes a JSON file named after that Markdown file. — [v2 README, Generate Research Ideas](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/README.md)
- “The AI Scientist-v2 eliminates the reliance on human-authored code templates.” — [v2 paper, abstract](https://arxiv.org/abs/2504.08066)
- “Do not set `load_code` if you do not want to initialize experimentation with a code snippet.” `--load_code` reads a `.py` file with the same stem as the ideas JSON, if it exists. `--add_dataset_ref` optionally prepends `hf_dataset_reference.py`. — [v2 README](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/README.md); [launch_scientist_bfts.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/launch_scientist_bfts.py)
- Blank LaTeX lives in the repo: `ai_scientist/blank_icml_latex` and `ai_scientist/blank_icbinb_latex`. The write-up copies one of these. The human does not author it for a normal run. — [v2 tree](https://github.com/SakanaAI/AI-Scientist-v2); [perform_writeup.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/ai_scientist/perform_writeup.py)
- Semantic Scholar is used “during both the ideation and paper writing stages” and is optional. The README says the system should work without `S2_API_KEY`, with rate limits. — [v2 README](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/README.md)
- No user-PDF corpus is an input in the README or launcher.

### Inferences
- Two human artifacts sit in front of two different first calls. The ideation script’s first call needs the topic Markdown. The experiment script’s first call needs the idea JSON that ideation already wrote. A human who already has a JSON file can skip ideation.
- Seed papers are retrieved by the system. They are not a folder the human prepares.

### Gaps
- The example topic file’s exact heading strings were not opened. The README names Title, Keywords, TL;DR, and Abstract as the expected kind of sections.
- `perform_ideation_temp_free.py` was not read function by function. The README’s description of its inputs and outputs matches the paper’s §3.1 description of literature-backed ideation.

## Ordered stages

### Takeaway
Ideation is a separate program. The experiment program loads one idea by index, runs four tree-search stages, aggregates plots, then either stops or writes a paper and reviews it. Humans can skip write-up or review with flags. They are not prompted between tree-search stages.

### Cited Findings
- Workflow in the paper: idea generation, experiment execution, figure visualization, manuscript writing, and reviewing. — [v2 paper, Figure 1 caption](https://arxiv.org/html/2504.08066)
- Ideation module: `ai_scientist/perform_ideation_temp_free.py`. Flags in the README: `--workshop-file`, `--model`, `--max-num-generations`, `--num-reflections`. Writes JSON “including hypotheses, proposed experiments, and related work analysis.” The paper says this phase “integrates literature review tools, such as Semantic Scholar, in the loop” to judge novelty. — [v2 README](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/README.md); [v2 paper, §3.1](https://arxiv.org/html/2504.08066)
- Launcher `launch_scientist_bfts.py` loads the JSON and selects `ideas[args.idea_idx]` (`--idea_idx`, default 0). It writes `experiments/<timestamp>_<Name>_attempt_<attempt_id>/idea.md` and `idea.json`. — [launch_scientist_bfts.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/launch_scientist_bfts.py)
- Experiment module: `perform_experiments_bfts` in `ai_scientist/treesearch/perform_experiments_bfts_with_agentmanager.py`, configured by `bfts_config.yaml`. The manager class in `ai_scientist/treesearch/agent_manager.py` uses four stage keys: `1: initial_implementation`, `2: baseline_tuning`, `3: creative_research`, `4: ablation_studies`. — [agent_manager.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/ai_scientist/treesearch/agent_manager.py)
- Paper names for those four stages: (1) Preliminary Investigation, a minimal working prototype; (2) Hyperparameter Tuning; (3) Research Agenda Execution; (4) Ablation Studies. Stage 1 stops when a prototype executes. Stage 2 stops when training curves converge and runs succeed on at least two datasets. Stages 3 and 4 stop when the budget is exhausted. After each stage an LLM evaluator picks the best node, which seeds the next stage, and the manager repeats the chosen experiment for mean and standard deviation. — [v2 paper, §3.2.1](https://arxiv.org/html/2504.08066)
- Code goals match that shape. Stage 1: basic working implementation on a simple dataset. Stage 2: change hyperparameters, do not change architecture, add two Hugging Face datasets. Stage 3: novel improvements and three Hugging Face datasets in total. Stage 4: component analysis on the same datasets. — [agent_manager.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/ai_scientist/treesearch/agent_manager.py)
- A node stores an experiment script, a plan, an error trace, runtime, metrics, LLM feedback, a visualization script, figure paths, VLM feedback, and buggy or non-buggy status. Buggy nodes are debugged. Non-buggy nodes are refined. VLM complaints about a figure mark the node buggy. — [v2 paper, §3.2.2](https://arxiv.org/html/2504.08066)
- Tree search is “built on top of the AIDE project.” — [v2 README, Acknowledgement](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/README.md)
- After `perform_experiments_bfts`, the launcher copies `logs/0-run/experiment_results` and calls `aggregate_plots` in `ai_scientist/perform_plotting.py`. The README points to `experiments/<timestamp_ideaname>/logs/0-run/unified_tree_viz.html` during the run. — [launch_scientist_bfts.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/launch_scientist_bfts.py); [v2 README](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/README.md)
- Write-up is next, unless `--skip_writeup`. Review is next, unless `--skip_review` or write-up was skipped. There is no `input()` between stages in the launcher. — [launch_scientist_bfts.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/launch_scientist_bfts.py)
- The paper says v1 “operated strictly linearly.” v2 searches a tree at each of the four stages. — [v2 paper, §3.2.2](https://arxiv.org/html/2504.08066)

### Inferences
- The human stop before experiments is real because ideation and launch are different commands, and `--idea_idx` chooses one JSON element. The human stop during the four stages is not offered by the launcher. Stage transitions are the experiment manager’s `ready_for_next_stage` decision.
- `--attempt_id` exists so the same idea can be launched more than once. That matches the paper’s multi-seed manuscripts.

### Gaps
- `bfts_config.yaml` default `num_workers`, `steps`, and `stageN_max_iters` were not copied. The paper’s appendix table lists node budgets (Stage 1: 21 nodes, Stage 2: 12 nodes were visible) but the full table was not transcribed.
- The plotting script’s inputs and outputs, beyond `aggregate_plots(base_folder, model)`, were not read.

## Which stages are the experiment loop and which are the manuscript loop

### Takeaway
The experiment loop is the four-stage tree search, including in-loop plotting and VLM figure checks that mark nodes buggy, and it ends by writing summaries and figures. The manuscript loop is citation gathering, a single-pass LaTeX draft, reflection, compile, and the LLM plus VLM review. `aggregate_plots` sits on the boundary: it runs after search and before citations, and it only makes figures.

### Cited Findings
- Experiment progress manager coordinates the four stages. Manuscript writing is described separately: v2 replaces v1’s “incremental, Aider-based iterative writing” with “a simpler, single-pass generation followed by a separate reflection stage.” — [v2 paper, §3 opening and §3.2.1](https://arxiv.org/html/2504.08066)
- Launcher order after search: `aggregate_plots`, then `gather_citations`, then `perform_writeup` or `perform_icbinb_writeup`, then `perform_review` and `perform_imgs_cap_ref_review`. — [launch_scientist_bfts.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/launch_scientist_bfts.py)
- Write-up reads, and does not rerun, `logs/0-run/baseline_summary.json`, `research_summary.json`, and `ablation_summary.json`, plus `idea.md` or `research_idea.md`, plus files in `figures/`. — [perform_writeup.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/ai_scientist/perform_writeup.py)
- VLM use is stated twice: during tree search on figures, and “during the manuscript writing reflection stage” on figures and captions. A further VLM call, `perform_imgs_cap_ref_review`, runs after the PDF exists and writes `review_img_cap_ref.json`. The launcher does not pass that review back into the writer. — [v2 paper, §3.4](https://arxiv.org/html/2504.08066); [launch_scientist_bfts.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/launch_scientist_bfts.py)

### Inferences
- Search, debug, and plot repair are experiment-loop work because a bad figure sends the node back to debugging. The manuscript VLM review is a judgment file, not another experiment.
- Splitting “visualization” into both loops matches the paper’s own two VLM sites. The shared object is the figure file. The actions differ.

### Gaps
- The manuscript reflection function in `perform_writeup.py` calls `get_response_from_llm` on the LaTeX. A separate VLM caption pass inside that reflection loop was described by the paper. The lines read show VLM figure descriptions being generated before the big-model draft. Whether reflection itself calls a vision model again was not confirmed line by line in `perform_icbinb_writeup.py`.

## How the outline is produced, and what a human picks

### Takeaway
The program does not generate alternative outlines. It copies a blank ICML or ICBINB template and asks for one full LaTeX file, then reflects. The human picks one idea index before the run. In the workshop study, humans also picked one finished manuscript per idea after several seeds.

### Cited Findings
- `--writeup-type` is `icbinb` (default, 4 pages) or `normal` (8 pages). ICBINB write-up is `perform_icbinb_writeup`. Normal write-up copies `ai_scientist/blank_icml_latex` if `template.tex` is absent. — [launch_scientist_bfts.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/launch_scientist_bfts.py); [perform_writeup.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/ai_scientist/perform_writeup.py)
- The normal write-up system prompt lists Title, Abstract, Introduction, Related Work, Background, Method, Experimental Setup, Experiments, Conclusion, and Appendix, and says “Do not change the overall style which is mandated by the conference.” — [perform_writeup.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/ai_scientist/perform_writeup.py)
- “This initial idea selection step allowed us to manage computational resources by choosing which distinct, AI-generated starting points to explore further with the full system. It did not involve modifying the ideas themselves. … From the multiple complete manuscripts generated for each initial idea (i.e., one manuscript per seed), we selected the single best-resulting manuscript for submission based on a careful inspection of its overall coherence and scientific quality.” Three ideas were chosen from about forty, two from the first batch and one from the second, and each selected idea produced a submitted workshop paper. — [v2 paper, Paper Generation Process](https://arxiv.org/html/2504.08066)
- The post says the humans “merely gave it the broad topic” and “picked 3 AI-generated papers to submit,” after looking at generated papers for “diversity and quality.” It also says the manuscripts were not edited by humans. — [Sakana post, Evaluation Process](https://sakana.ai/ai-scientist-first-publication/)
- The launcher itself has no paper-ranking step. `--idea_idx` selects the idea. `--attempt_id` labels the seed. `--writeup-retries` (default 3) retries write-up until `perform_writeup` returns success. — [launch_scientist_bfts.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/launch_scientist_bfts.py)

### Inferences
- For a paper-generator outline, the relevant structure is the template section list in the write-up prompt, not the four experiment stages.
- The workshop protocol picked twice: once among idea JSON records, once among finished PDFs from different seeds. The code only implements the first pick, via `--idea_idx`. The second pick was the authors reading manuscripts.

### Gaps
- The ICBINB template’s section headings were not diffed against the ICML template. The default write-up type is ICBINB, and its `perform_writeup` body was only sampled around citation insertion.
- The post’s “picked 3 papers” and the paper’s “picked 3 ideas, then one manuscript per idea across seeds” describe the same study at different granularity. Both were left standing. No later correction was found in the pages fetched.

## Where manuscript text is grounded

### Takeaway
The draft is conditioned on the idea file, three experiment summaries, figure files, VLM descriptions of those figures, and citations already collected. The prompt forbids new citations and results that are not in the logs. It is one generation, then up to three reflections, not v1’s section-by-section Aider loop.

### Cited Findings
- v2 “streamline[s] the manuscript writing phase” by replacing v1’s Aider section loop with “single-pass generation followed by a separate reflection stage.” — [v2 paper, §3](https://arxiv.org/html/2504.08066)
- `perform_writeup` loads `BASELINE_SUMMARY`, `RESEARCH_SUMMARY`, and `ABLATION_SUMMARY` from `logs/0-run/*.json`, plus the idea markdown, plus plot filenames. The system prompt says: “Do not hallucinate new citations or any results not in the logs.” Negative results should be reported. Hardware should be omitted “unless explicitly mentioned.” — [perform_writeup.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/ai_scientist/perform_writeup.py)
- Reflections: argument `n_writeup_reflections=3`. The loop compiles, asks the model to reflect, and exits early if the reply contains “I am done.” A fenced `latex` block replaces `template.tex`. — [perform_writeup.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/ai_scientist/perform_writeup.py)
- “The AI Scientist-v2 occasionally introduced inaccuracies in citations.” The authors also found dataset overlap of about 57% between train and test in the accepted workshop paper’s code, a wrong figure caption, and terminology that called embeddings hidden states. — [v2 paper, Observations and Paper Assessment](https://arxiv.org/html/2504.08066)
- User PDFs are not a write-up input. Semantic Scholar is the literature source during citation collection. Hugging Face datasets are an experiment-stage requirement in the stage goals, not a manuscript corpus. — [agent_manager.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/ai_scientist/treesearch/agent_manager.py); [v2 README](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/README.md)

### Inferences
- The manuscript can drift from the logs because the constraint is an instruction. The workshop paper’s wrong caption and embedding/hidden-state wording are cases where the generated prose did not match the code the authors later read.
- Reflection can rewrite the whole template. It is still inside the manuscript loop.

### Gaps
- The exact prompt text that attaches `combined_summaries_str` and the plot list was not fully quoted, only the system message and the loaders.
- `journal2report.py` and `log_summarization.py` are in the tree and likely produce the summaries. Their prompts were not read. What a “summary” contains, versus raw logs, is therefore one step less certain.

## How a citation enters, and what is checked

### Takeaway
Citations are gathered from Semantic Scholar before or during the write-up, and the API BibTeX is written into `references.bib`. The model is told to add only papers the API returned. Nothing in the reviewed code checks that the cited paper actually introduced the named method. The workshop manuscript cited Goodfellow’s textbook for an LSTM instead of Hochreiter and Schmidhuber, and both the paper and the Sakana post still say so.

### Cited Findings
- `gather_citations` lives in `ai_scientist/perform_icbinb_writeup.py`. The launcher calls it before write-up, with `--num_cite_rounds` default 20 and `--model_citation` default `gpt-4o-2024-11-20`. It reads experiment summaries, keeps a citation list, and on each round asks for a query, shows Semantic Scholar hits, and appends selected BibTeX. It returns `citations_text`. — [launch_scientist_bfts.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/launch_scientist_bfts.py); [perform_icbinb_writeup.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/ai_scientist/perform_icbinb_writeup.py)
- The ICBINB `perform_writeup` accepts `citations_text` and, if it is missing, calls `gather_citations` itself, then inserts the text before the references-file end marker. — [perform_icbinb_writeup.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/ai_scientist/perform_icbinb_writeup.py)
- The normal `get_citation_addition` prompt says collected citations “will be added to a references.bib file” and “You will be given access to the Semantic Scholar API; only add citations that you have found using the API.” BibTeX is taken from `citationStyles.bibtex`. The same file’s draft prompt says “Do not hallucinate new citations.” Compile runs `pdflatex`, `bibtex`, `pdflatex`, `pdflatex`. — [perform_writeup.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/ai_scientist/perform_writeup.py)
- “The AI Scientist-v2 occasionally introduced inaccuracies in citations, similar to the well-known hallucination issue encountered in large language models.” — [v2 paper, Observations and Insights](https://arxiv.org/html/2504.08066)
- Author assessment of the generated workshop paper: “The paper lacks several references and for example does not cite Hochreiter and Schmidhuber (1997) but instead opts for the textbook by Goodfellow et al (2016).” — [v2 paper, Paper Assessment by the Authors](https://arxiv.org/html/2504.08066)
- Sakana post, still showing this sentence: “The AI Scientist occasionally made embarrassing citation errors. For instance, here, we found that it incorrectly attributed ‘an LSTM-based neural network’ to Goodfellow (2016) rather than to the correct authors, Hochreiter and Schmidhuber (1997).” — [Sakana post, Our Analysis](https://sakana.ai/ai-scientist-first-publication/)
- The README says citation gathering can be skipped if Semantic Scholar fails. It does not describe a verifier that the cited work contains the claimed result. — [v2 README FAQ](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/README.md)

### Inferences
- The failure that the post describes is a real paper (Goodfellow et al., 2016) attached to the wrong technique (LSTM), which is the kind of error an API-BibTeX copy does not catch. The paper’s wording is “opts for the textbook” rather than “invents a bibliographic record.”
- Default `--writeup-type icbinb` uses the function that accepts `citations_text`. Calling the normal writer with that keyword is a separate code mismatch, noted under Gaps.

### Gaps
- No sentence containing “LSTM: A Search Space Odyssey” or Greff et al. was found in the v2 paper HTML or the Sakana post. That title should not be attributed to these sources.
- `launch_scientist_bfts.py` calls `perform_writeup(..., citations_text=citations_text)` for `--writeup-type normal`, but `ai_scientist/perform_writeup.py` defines `perform_writeup` without a `citations_text` parameter. The ICBINB function has the parameter. This was read from main on 2026-11-28. It was not executed. If those two files are the ones a user runs, the normal write-up path would raise `TypeError` before drafting. The default path is ICBINB, which has the parameter.
- Whether the model can still emit a `\cite` whose key was never inserted is constrained by the prompt and by BibTeX’s undefined-citation warnings. Those warnings were not shown being fed back as a hard failure in the lines read. The reflection loop does compile and can see page and compile information.

## What the reviewer may do

### Takeaway
The in-repo reviewer is an LLM, plus a VLM pass over figures and captions. It writes score files. It does not rewrite the manuscript in the launcher, and it is not the ICLR workshop’s human review. The workshop reviewers were people. Those papers were withdrawn before publication.

### Cited Findings
- `perform_llm_review.py` system text: “You are an AI researcher who is reviewing a paper that was submitted to a prestigious ML venue.” Required fields include `"Overall"` from 1 to 10 and `"Decision"` of only `Accept` or `Reject`. The prompt mentions NeurIPS ethics guidelines, soundness, and contribution. `get_meta_review` prompts “You are an Area Chair.” — [perform_llm_review.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/ai_scientist/perform_llm_review.py)
- The launcher loads the PDF, calls `perform_review`, then `perform_imgs_cap_ref_review`, and writes `review_text.txt` and `review_img_cap_ref.json`. It does not call a rewrite function afterward. — [launch_scientist_bfts.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/launch_scientist_bfts.py)
- The paper says the VLM is integrated “for iterative refinement of content and aesthetics of the figures” and that VLMs evaluate figures and captions during manuscript reflection. That refinement is the writing reflection, which happens before this final review call. — [v2 paper, abstract and §3.4](https://arxiv.org/html/2504.08066)
- Human workshop review is a different process. Three manuscripts were submitted to the ICLR 2025 ICBINB workshop. Reviewers knew that 3 of 43 papers might be AI-generated and did not know which. One paper scored 6, 7, and 6, average 6.33. “Any accepted AI-generated manuscripts would be withdrawn after the review process.” They “will not appear on OpenReview’s public forum and have already been withdrawn.” The organizers did not do an additional meta-review. The post says a meta-reviewer could still have rejected the paper. — [v2 paper, §4](https://arxiv.org/html/2504.08066); [Sakana post](https://sakana.ai/ai-scientist-first-publication/)
- The authors’ own reading, written as if they were ICLR conference reviewers, concluded none of the three would pass their bar for the main ICLR track. — [Sakana post, Our Analysis](https://sakana.ai/ai-scientist-first-publication/); [v2 paper](https://arxiv.org/html/2504.08066)

### Inferences
- Two reviewers must stay separate in any later map. The LLM reviewer is a program stage that scores a PDF. The workshop reviewers were humans in a real review process, and that process is not a stage of `launch_scientist_bfts.py`.
- The LLM reviewer’s Accept/Reject is not wired to a rewrite in the launcher. Figure critique that changes pixels happens earlier, inside search and the write-up reflection, according to the paper.

### Gaps
- The fields inside `review_img_cap_ref.json` were not quoted. The function name and call site are the evidence that a VLM reviews images, captions, and references after the PDF exists.
- Whether `perform_review` in v2 still runs the v1 ensemble of five reviews was not checked. The import path is `ai_scientist/perform_llm_review.py`, not the v1 file.

## What it does not guarantee

### Takeaway
The authors say citation text can be wrong, workshop acceptance was one of three submissions and is not main-conference acceptance, and the accepted paper was withdrawn. The license still requires a prominent machine-generated disclosure.

### Cited Findings
- “The current version of The AI Scientist-v2 does not yet consistently reach the rigorous standard required for top-tier conference publications, nor does it even reach workshop-level consistently.” Workshop acceptance rates are described as typically 60–80%, main-track rates 20–30%. The post says the workshop they used is in the 60–70% range. — [v2 paper](https://arxiv.org/html/2504.08066); [Sakana post, Challenges and Limitations](https://sakana.ai/ai-scientist-first-publication/)
- Citation inaccuracies, the Goodfellow textbook in place of Hochreiter and Schmidhuber, dataset overlap, and a wrong caption are reported for the generated papers. — [v2 paper](https://arxiv.org/html/2504.08066); [Sakana post](https://sakana.ai/ai-scientist-first-publication/)
- “v2 doesn’t necessarily produce better papers than v1, especially when a strong starting template is available. … v2 takes a broader, more exploratory approach with lower success rates.” — [v2 README](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/README.md)
- The same AI Scientist Source Code License, including the manuscript disclosure clause, is in the v2 repo. The fetched file also says “Version 1.0, December 2025.” The README’s suggested sentence is “This manuscript was autonomously generated using The AI Scientist.” — [v2 LICENSE](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/LICENSE); [v2 README](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/README.md)
- The code executes model-written code. The README says to run it in a sandbox. — [v2 README](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/README.md)

### Inferences
- Passing the LLM reviewer, and even the one workshop score, is not a claim the code certifies. The authors withdrew the manuscript and said it was not main-track quality.
- There is no citation-integrity gate. The documented LSTM error survived into a manuscript that human workshop reviewers scored above the workshop threshold.

### Gaps
- The post’s footnote distinguishes “above the average acceptance threshold” from a completed meta-review. The paper says the papers were withdrawn and will not be on the public OpenReview forum. A public camera-ready version was not found, and none was expected.

## License, local run, and APIs

### Takeaway
v2 runs locally on Linux with NVIDIA CUDA, with model calls to OpenAI, Gemini through an OpenAI-compatible API, or Claude on Bedrock, plus optional Semantic Scholar. The license matches v1.

### Cited Findings
- Install: conda Python 3.11, PyTorch with CUDA, poppler, chktex, `pip install -r requirements.txt`. “This code is designed to run on Linux with NVIDIA GPUs using CUDA and PyTorch.” — [v2 README](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/README.md)
- Keys: `OPENAI_API_KEY`, `GEMINI_API_KEY` “for Gemini models through OpenAI API,” Bedrock via `anthropic[bedrock]` and AWS variables, optional `S2_API_KEY`. Experiment config “includes `claude-3-5-sonnet` for experiments” in the README’s example note. Write-up, citation, review, and plot models are separate flags, defaulting to `o1-preview-2024-09-12`, `gpt-4o-2024-11-20`, `gpt-4o-2024-11-20`, and `o3-mini-2025-01-31`. — [v2 README](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/README.md); [launch_scientist_bfts.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/launch_scientist_bfts.py)
- Tree search code “is built on top of the AIDE project” (https://github.com/WecoAI/aideml). — [v2 README](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/README.md)
- Hugging Face is how later experiment stages are told to load extra datasets. — [agent_manager.py](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/ai_scientist/treesearch/agent_manager.py)
- License text matches the v1 file, including clause 3.2.e on manuscripts. — [v2 LICENSE](https://github.com/SakanaAI/AI-Scientist-v2/blob/main/LICENSE)

### Inferences
- A full local run still needs network access for the model API, Semantic Scholar, and Hugging Face dataset downloads during the experiment stages.
- Write-up can be pointed at a different model from the experiment agent. That split is explicit in the CLI.

### Gaps
- A local open-weight backend is not listed in the v2 README’s supported-models section. v1 listed OpenRouter and DeepSeek. Those names were not in the v2 README sections read.
- Cost figures in the README (about $15–$20 for Claude 3.5 Sonnet experiments and about $5 for writing) were not re-measured.

---

# Agent Laboratory

Repo: https://github.com/SamuelSchmidgall/AgentLaboratory  
Paper: https://arxiv.org/abs/2501.04227 (Schmidgall et al., arXiv:2501.04227, 2025)  
Site: https://agentlaboratory.github.io/  
The paper-writing stage is documented in the paper’s §3.3 and in `papersolver.py`. It is a real staged writer, and it is shorter and more generic than the Sakana write-ups. Steps below are only those two sources plus the phase driver in `ai_lab_repo.py`. AgentRxiv is a later add-on and is not treated as part of the manuscript loop.

## What a human must supply before the first model call

### Takeaway
The human supplies a YAML file whose required research input is a `research-topic` string, plus an OpenAI or DeepSeek API key. Notes for the report-writing phase can be included. There is no template repository, no idea JSON, and no seed-paper folder. The first model call is the literature-review agent, which searches arXiv itself.

### Cited Findings
- “This framework accepts a human-provided research idea and progresses through three stages—literature review, experimentation, and report writing.” — [Agent Laboratory paper, abstract](https://arxiv.org/abs/2501.04227)
- Run command: `python ai_lab_repo.py --yaml-location "experiment_configs/MATH_agentlab.yaml"`. The sample YAML has `research-topic`, `api-key` or `deepseek-api-key`, `llm-backend`, `lit-review-backend`, `language`, `num-papers-lit-review`, `num-papers-to-write`, `papersolver-max-steps`, `compile-latex`, and per-phase `task-notes`, including a `report-writing` list. — [README](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/README.md); [MATH_agentlab.yaml](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/experiment_configs/MATH_agentlab.yaml)
- `parse_yaml` reads `research-topic` into `parser.research_topic`. If `num-papers-to-write` is absent, the code sets it to 100. The sample YAML sets it to 1. If `copilot-mode` is absent, it is false. — [ai_lab_repo.py](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/ai_lab_repo.py)
- README: notes can name experiments, API keys, “certain plots or figures you want included,” and compute limits. They can be edited as `task_notes` in `ai_lab_repo.py`. The YAML `task-notes` block is the config path shown in the sample. — [README, Tip 1](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/README.md)
- Literature review “utilizes the arXiv API.” Actions named in the paper: summary (abstracts of the top 20 for a query), full text, and add paper, until `N` papers are added. The sample uses `num-papers-lit-review: 5`. — [Agent Laboratory paper, §3](https://arxiv.org/abs/2501.04227)
- No user PDF corpus, idea JSON, or LaTeX template is listed as a required input in the README or the YAML parser.

### Inferences
- The human idea is a string, not a structured outline. Notes under `report-writing` reach the writer as extra instructions. They are optional in the sense that an empty list is handled, and they are the human’s only direct injection into the manuscript stage.
- `num-papers-to-write` greater than 1 runs the whole pipeline repeatedly. It is not a menu of alternative outlines for one experiment.

### Gaps
- Whether a missing `research-topic` key crashes before the first call was not executed. The parser only assigns it when the key is present.
- The README says to edit notes inside `ai_lab_repo.py`, while the sample YAML carries `task-notes`. Both exist. Which one wins when both are set was not traced past the YAML loader.

## Ordered stages

### Takeaway
Subtasks run in a fixed order: literature review, plan formulation, data preparation, running experiments, results interpretation, report writing, report refinement. In co-pilot mode a human can accept or repeat each subtask. Report writing is one subtask, implemented by `PaperSolver`.

### Cited Findings
- Paper phases: (1) Literature Review, (2) Experimentation, (3) Report Writing. Figure 2 names `mle-solver` for experiments and `paper-solver` for reports. — [Agent Laboratory paper, §3](https://arxiv.org/abs/2501.04227)
- `self.phases` in `ai_lab_repo.py` is: literature review; plan formulation; experimentation containing data preparation and running experiments; results interpretation containing results interpretation, report writing, and report refinement. The driver calls them in that subtask order. — [ai_lab_repo.py](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/ai_lab_repo.py)
- Literature review: PhD agent, arXiv, until `num_papers_lit_review` papers are added. Plan formulation: PhD and Postdoc dialogue, then a `plan` command. Data preparation: ML Engineer runs Python, may `search HF`, Software Engineer `submit code` after a compiler check. Running experiments: `mle-solver` starts from an empty file, then `EDIT` or `REPLACE`, compiles, and on failure retries `N_rep = 3`. A successful program is scored by an LLM reward from 0 to 1 against the plan, the code, and the printed output. Results interpretation: PhD and Postdoc, then an `interpretation` command. — [Agent Laboratory paper, §3.1–3.2](https://arxiv.org/abs/2501.04227)
- Report writing calls `PaperSolver` with `plan`, `exp_code`, `exp_results`, `insights` (the interpretation), `lit_review`, `topic`, notes filtered to the report-writing phase, and `ref_papers`. In `report_writing`, `self.reference_papers` is set to `[]` immediately before that call. The solver’s `initial_solve` builds the scaffold. Then `solve` runs `papersolver_max_steps` times. The sample YAML sets `papersolver-max-steps: 1`. The constructor default is 5. The best report is written to `report.txt`, and the professor agent writes `readme.md`. — [ai_lab_repo.py](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/ai_lab_repo.py); [papersolver.py](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/papersolver.py)
- Report refinement calls `self.reviewers.inference(plan, report)`. Three reviewers. In autonomous mode the PhD agent answers `y` to go back or `n` to finish. `y` clears phase status for plan formulation, data preparation, running experiments, results interpretation, report writing, and report refinement, stores the previous report and results, and calls `perform_research` again. Literature-review status is not cleared in that block. — [ai_lab_repo.py](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/ai_lab_repo.py); [Agent Laboratory paper, §3.3](https://arxiv.org/abs/2501.04227)
- Co-pilot: `copilot-mode: true` sets a human checkpoint at the end of each subtask. The human sees the phase product and answers Y or N. N asks for notes and repeats that subtask. At report refinement the co-pilot prompt is whether to “go back” (`y`) or “complete project” (`n`). — [README](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/README.md); [ai_lab_repo.py `human_in_loop`](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/ai_lab_repo.py)
- Checkpoints: “All of your progress is saved by default in the `state_saves` variable.” The code writes `state_saves/Paper{index}.pkl`. — [README, Tip 3](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/README.md); [ai_lab_repo.py](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/ai_lab_repo.py)

### Inferences
- A human can stop or repeat the manuscript subtask without re-running experiments, because co-pilot’s N on report writing repeats that subtask only. A `y` at refinement is the path that reopens the experiment subtasks.
- Autonomous mode has no human stop. The PhD model’s `y`/`n` is the only branch.

### Gaps
- The reviewer class that implements `reviewers.inference` was not opened. The paper says it is an adapted AI Scientist reviewer and shows an example review. The exact number of ensemble passes inside that adaptation was not re-read in code.
- What `second_round` changes in the later plan and experiment prompts was not traced.

## Which stages are the experiment loop and which are the manuscript loop

### Takeaway
Literature review is neither loop. The experiment loop is plan formulation, data preparation, running experiments, and results interpretation. The manuscript loop is report writing (`PaperSolver`) and report refinement. The code groups interpretation, writing, and refinement in one phase tuple, but they are different subtasks and should stay split.

### Cited Findings
- The paper places results interpretation at the end of experimentation: agents “agree on a meaningful interpretation” and that submission “form[s] the basis for the report writing phase.” Report writing is the next section, §3.3. — [Agent Laboratory paper, §3.2–3.3](https://arxiv.org/abs/2501.04227)
- `PaperSolver` is constructed with the plan, experiment code, experiment results, interpretation, literature review, and topic. `paper-solver` “does not aim to entirely replace the academic paper-writing process, but rather to summarize the research that has been produced.” — [ai_lab_repo.py](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/ai_lab_repo.py); [Agent Laboratory paper, §3.3](https://arxiv.org/abs/2501.04227)
- Figure 4 is the paper-solver diagram only: scaffold, arXiv during relevant sections, LaTeX edits, compile, then a reward-based paper review. — [Agent Laboratory paper, Figure 4](https://arxiv.org/abs/2501.04227)

### Inferences
- Results interpretation is the handoff document. It is produced by a dialogue about experimental outcomes and consumed as `insights`. It is not a section-writing pass.
- Report refinement can jump back into the experiment loop. That edge exists. It does not make the reviewers part of `mle-solver`.

### Gaps
- The paper’s Figure 2 canvas was not inspected as an image. The prose and the code agree on the subtask order above.

## How the outline is produced, and what a human picks

### Takeaway
`PaperSolver` writes a fixed eight-section scaffold and then fills it. The human does not choose among outlines. The solver keeps one highest-scoring LaTeX file. Co-pilot can reject that file and ask for another attempt. Setting `num-papers-to-write` above 1 produces sequential full runs, not a choice set.

### Cited Findings
- “The first task of the paper-solver is to generate an initial scaffold.” Eight sections: Abstract, Introduction, Background, Related Work, Methods, Experimental Setup, Results, and Discussion. Placeholders are inserted. The scaffold includes LaTeX formatting. — [Agent Laboratory paper, §3.3](https://arxiv.org/abs/2501.04227)
- Code generation order inside `gen_initial_report`: `scaffold`, then `abstract`, `introduction`, `related work`, `background`, `methods`, `experimental setup`, `results`, `discussion`. The scaffold instruction says the paper “should have the following sections: 1. Abstract 2. Introduction, 3. Background, 4. Related Work 5. Methods, 6. Experimental Setup 7. Results, and 8. Discussion.” The title must start with “Research Report:” and the author is “Agent Laboratory.” — [papersolver.py](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/papersolver.py)
- The paper’s limitation section: “paper-solver is encouraged to organize the paper into a relatively fixed structure (abstract, introduction, etc), which disallows unique paper organizations and section orders.” — [Agent Laboratory paper, §5.1](https://arxiv.org/abs/2501.04227)
- After the scaffold, the solver edits with `EDIT N M`. Edits that fail LaTeX compile are not kept, when compile is on. `solve` keeps a score and replaces the stored report when the new score is higher. `self.max_papers = 1`. — [papersolver.py](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/papersolver.py)
- The outer driver loops `for _paper_index in range(num_papers_to_write)` and makes a separate lab directory per index. — [ai_lab_repo.py](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/ai_lab_repo.py)
- Co-pilot on report writing asks “Are you happy with the presented content?” and on N collects notes and repeats. That is a retry, not a gallery of finished alternatives. — [ai_lab_repo.py](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/ai_lab_repo.py)

### Inferences
- The outline a later mapper should use is those eight sections, in the scaffold list. The fill order in code places Related Work before Background even though the scaffold numbering lists Background before Related Work.
- Nobody picks among finished papers inside one solver run. The reward model picks the single best edit trajectory it has seen.

### Gaps
- `papersolver-max-steps: 1` in the sample YAML means the iterative EDIT phase runs once after `initial_solve` in that config. The paper describes iteration more generally. How much of the scaffold fill sits inside `initial_solve` versus `solve` was read: `initial_solve` leads into section generation, and `solve` is the later command loop. The exact line split of `initial_solve` was not re-quoted.

## Where manuscript text is grounded

### Takeaway
The writer is given the plan, the experiment code, the experiment results, the interpretation, the literature-review text, the topic string, and optional human notes. While filling some sections it may search arXiv again. The paper says this is a summary of work already done. It also records result hallucinations in generated reports.

### Cited Findings
- `PaperSolver.__init__` stores `plan`, `exp_code`, `exp_results`, `insights`, `lit_review`, `ref_papers`, `topic`, and `notes`. The report-writing call passes those from the PhD agent, with `ref_papers` reset to an empty list. — [papersolver.py](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/papersolver.py); [ai_lab_repo.py](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/ai_lab_repo.py)
- “Arxiv Research. During the scaffold building phase, we allow the paper-solver access to arXiv … ArXiv is enabled to allow the solver to explore related literature … although it is not enforced. … the agent still has access to the original literature search.” — [Agent Laboratory paper, §3.3](https://arxiv.org/abs/2501.04227)
- In code, arXiv is queried for the sections `introduction`, `related work`, `background`, `methods`, and `discussion`. Returned papers are inserted as “Here are related papers you can cite.” Other sections do not take that branch. — [papersolver.py](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/papersolver.py)
- “mle-solver and paper-solver are limited to generating only two figures.” The authors say image files from the experiment are not yet all passed through. — [Agent Laboratory paper, §5.1](https://arxiv.org/abs/2501.04227)
- Hallucination example from a gpt-4o report: the paper stated a learning rate of 0.001, batch size 32, reasoning steps, and 50 epochs that “did not occur.” The authors call this uncommon and worse on weaker models. — [Agent Laboratory paper, §5.1](https://arxiv.org/abs/2501.04227)
- No user-PDF store is described. Full texts come from the arXiv tool (`retrieve_full_paper_text`). — [papersolver.py](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/papersolver.py); [Agent Laboratory paper, §3](https://arxiv.org/abs/2501.04227)

### Inferences
- Grounding is whatever the earlier agents stored in plan, code, stdout results, and interpretation, plus arXiv snippets fetched at write time. The empty `ref_papers` argument means the curated library has to arrive inside `lit_review`, not through that argument, in the current driver.
- The documented failure mode for this writer is invented experimental detail. A matching citation failure of the Goodfellow/LSTM kind is not in the sources read.

### Gaps
- The system prompt’s exact inclusion of `exp_results` and `insights`, as opposed to the constructor storing them, was not quoted line by line. The constructor and the `report_writing` call are the evidence they are inputs.
- Whether figures are read from disk or only described in `exp_results` text was not fully traced. The limitation paragraph says figure paths are not generally passed in.

## How a citation enters, and what is checked

### Takeaway
A citation enters as an arXiv id written in parentheses, taken from papers the solver just searched, or from the earlier literature review that is already in context. The documented check is LaTeX compilation. There is no BibTeX-from-API step and no check that the cited paper states the claimed result. No Goodfellow/LSTM failure is documented for this project.

### Cited Findings
- During section generation, if related papers were fetched: “You can cite them just by putting the arxiv ID in parentheses, e.g. (arXiv 2308.11483v1).” — [papersolver.py](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/papersolver.py)
- The arXiv command class supports a summary search and full-text retrieval. The paper says use of arXiv at write time “is not enforced.” — [papersolver.py](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/papersolver.py); [Agent Laboratory paper, §3.3](https://arxiv.org/abs/2501.04227)
- `EDIT` compiles the new LaTeX “and if it returns an error it will not replace the existing latex,” when compilation is enabled. The sample YAML sets `compile-latex: False`. The README says `--compile-latex "false"` turns compilation off when `pdflatex` cannot be installed. — [papersolver.py](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/papersolver.py); [MATH_agentlab.yaml](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/experiment_configs/MATH_agentlab.yaml); [README](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/README.md)
- The paper does not describe Semantic Scholar, a `references.bib` insertion, or a citation auditor for Agent Laboratory. The hallucination subsection quotes invented hyperparameters, not a false bibliographic record. — [Agent Laboratory paper, §5.1](https://arxiv.org/abs/2501.04227)

### Inferences
- Parenthetical arXiv ids can be well formed and still point at the wrong paper, and with `compile-latex: false` even a broken cite would not be rejected by the compiler. The sample config is in that state.
- The literature review’s selected papers are the earlier ground. The write-time search can add more. Neither step is described as verifying a claim against the PDF body.

### Gaps
- A search of the paper text that was fetched found no Agent Laboratory equivalent of the Goodfellow/LSTM citation error. That absence is not a proof that generated reports have accurate citations.
- Whether `papersolver.py` ever writes a `\bibitem` or a `.bib` file was not confirmed beyond the “arxiv ID in parentheses” instruction. No BibTeX helper showed up in the command classes that were read.

## What the reviewer may do

### Takeaway
The reviewers are LLMs imitating NeurIPS reviewers, adapted from The AI Scientist. They score the report. They do not themselves rewrite it. A separate PhD agent, or the human in co-pilot mode, reads those scores and either stops or sends the lab back to planning and experiments. The paper says these scores overestimate human scores and are not a conference decision.

### Cited Findings
- “For obtaining scores for papers during the paper-solver iterations, we leverage an adapted version of the automated review system developed in Lu et al. (2024b). This system works by using an LLM-based agent to simulate the scientific paper review process following the NeurIPS conference guidelines.” The paper repeats the 500-paper ICLR 2022 result of 65% versus 66% human accuracy. — [Agent Laboratory paper, §3.3](https://arxiv.org/abs/2501.04227)
- “In the paper refinement phase, the PhD agent makes a decision on whether to make paper revisions or to determine that the paper is complete. The process begins with a set of three reviewer agents generating reviews that mimic feedback from NeurIPS peer reviewers, evaluating the report based on criteria such as originality, quality, clarity, and significance. Based on these scores, the PhD agent then decides whether to finalize the project or revisit earlier subtasks—such as planning, experimentation, or results interpretation.” — [Agent Laboratory paper, §3.3](https://arxiv.org/abs/2501.04227)
- Inside the solver, `get_score` is called on the plan and the LaTeX during edits and stored as the reward that decides the best report. That score is separate from the three-reviewer refinement step, which happens after `report_writing` returns. — [papersolver.py](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/papersolver.py); [ai_lab_repo.py](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/ai_lab_repo.py)
- Human NeurIPS-style overall scores on autonomous papers averaged 3.5/10 (gpt-4o), 3.8/10 (o1-mini), and 4.0/10 (o1-preview). Automated scores averaged about 2.3 points higher (the abstract and Figure 6 text say 6.1/10 automated versus 3.8/10 human overall). The authors say the average score of an accepted NeurIPS paper is 5.9, and that autonomous papers are below that threshold. — [Agent Laboratory paper, §4.1.1](https://arxiv.org/abs/2501.04227)
- The limitations section says using this LLM reviewer as the paper-solver’s quality heuristic has a stated mismatch: Agent Laboratory reports are “not meant to replace the paper writing process done by humans” and are “less satisfying” than AI Scientist papers while scoring higher. — [Agent Laboratory paper, §5.1](https://arxiv.org/abs/2501.04227)

### Inferences
- There are two LLM judgments in the manuscript loop. One is the edit reward inside `PaperSolver`. The other is the three-reviewer panel at refinement. Only the second can send the system back to experiments, and only by a yes/no from the PhD agent or the human.
- The reviewer does not reject in the sense of a venue. `n` means the run is finished. `y` means try the experimental plan again.

### Gaps
- The review JSON keys for Agent Laboratory’s adaptation were not copied. The paper says the criteria include originality, quality, clarity, and significance, and elsewhere uses NeurIPS-style quality, significance, clarity, soundness, presentation, and contribution for human raters. Those two lists are not identical.
- Whether the three reviewers can request a text-only rewrite, as opposed to a return to planning, is answered for the driver that was read: the only coded branch is `y` (reopen experiments) or `n` (stop). A text-only revise command was not seen.

## What it does not guarantee

### Takeaway
The authors say the report is a summary for a human who may still write the real paper, that autonomous reports sit below a NeurIPS acceptance average, that the structure is rigid, and that results text can be invented. They do not state a citation-integrity guarantee. Nothing in the fetched paper or README promises conference acceptance.

### Cited Findings
- “paper-solver does not aim to entirely replace the academic paper-writing process, but rather to summarize the research that has been produced in a human-readable format so that the researcher using Agent Laboratory understands what has been accomplished.” The same point is repeated in §5.1: the reports are so the human “can scale up the experiment and write their own research report.” — [Agent Laboratory paper, §3.3 and §5.1](https://arxiv.org/abs/2501.04227)
- Autonomous-mode papers are “below the acceptance threshold for top ML conferences,” with the 5.9 NeurIPS average given as the comparison. — [Agent Laboratory paper, §4.1.1](https://arxiv.org/abs/2501.04227)
- Fixed section order, a two-figure limit, and hallucinated experimental details are limitations, quoted above. — [Agent Laboratory paper, §5.1](https://arxiv.org/abs/2501.04227)
- Co-pilot users rated report quality lower than external raters rated autonomous papers, and the authors attribute that to “difficulty guiding the agents to execute their exact vision.” — [Agent Laboratory paper, §4](https://arxiv.org/abs/2501.04227)
- The README’s overview says the system is “meant to assist you as the human researcher” and “is not designed to replace your creativity.” — [README](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/README.md)

### Inferences
- There is no refusal stage for a bad citation or a bad claim. The closest stops are a failed LaTeX compile when compilation is enabled, a low reward that loses to a previous draft, and a human pressing N in co-pilot mode.
- Conference acceptance is an external comparison the authors report as missed, not a certificate the program prints.

### Gaps
- No project statement was found that listings of arXiv ids are verified against arXiv metadata after they are written into the prose.
- Safety or topic refusal rules were not found in the README or §5. Their absence from the pages read is not a claim that the hosted model APIs have no refusals.

## License, local run, and APIs

### Takeaway
The source code is MIT. It runs locally under Python 3.12. Model calls go to OpenAI or DeepSeek. Literature calls go to arXiv. Experiment code can call Hugging Face datasets. LaTeX is optional.

### Cited Findings
- “Source Code Licensing: Our project's source code is licensed under the MIT License.” — [README, License](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/README.md)
- Install: Python 3.12 venv, `pip install -r requirements.txt`, optional `sudo apt install pdflatex`. Supported model flags named in the README: OpenAI `o1`, `o1-preview`, `o1-mini`, `gpt-4o`, `o3-mini`; DeepSeek `deepseek-chat` (`deepseek-v3`). `--llm-backend` selects the model. The sample YAML uses `o3-mini` and an OpenAI key. — [README](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/README.md); [MATH_agentlab.yaml](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/experiment_configs/MATH_agentlab.yaml)
- External tools named for the three phases: arXiv, Hugging Face, Python, and LaTeX. — [README, How does Agent Laboratory work?](https://github.com/SamuelSchmidgall/AgentLaboratory/blob/main/README.md)
- The paper’s cost remark for the whole pipeline, “only $2.33 USD per paper with a gpt-4o backend,” is an evaluation result, not a billing API. — [Agent Laboratory paper, abstract](https://arxiv.org/abs/2501.04227)

### Inferences
- Local execution covers the phase driver, the Python experiment subprocess, and optional `pdflatex`. It does not cover the LLM. No local-model backend is listed in the README’s supported-models list.
- Semantic Scholar is not a required Agent Laboratory API. arXiv is the documented literature API.

### Gaps
- `requirements.txt` was not opened, so the exact arXiv and Hugging Face client libraries are not listed here. The paper and `papersolver.py` name the arXiv search wrapper.
- The website https://agentlaboratory.github.io/ was not fetched as a separate page. The README and the paper are the sources for the control flow above.
