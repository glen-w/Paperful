# Writer and RAG pipelines

Scope: Ordered stages that primary docs and repos actually name for Jenni, SciSpace AI Writer, Paperpal, the GPT Researcher path that emits a long cited report, the PaperQA2 local retrieve-and-answer loop, and the ARIES and XtraGPT edit patterns. Two 2025 systems with the same outline-then-section-then-citation-rewrite shape are included: SurveyX and SurveyGen-I. Products whose writer pipeline is not documented are kept only as a Gaps note.

Date: 2026-11-28

## Jenni

Hosted editor at jenni.ai. Stages below are the ones named in docs.jenni.ai. Docs do not publish model-vendor or prompt internals.

### What must a human supply before the first model call?

#### Takeaway
A signed-in editor session and a document prompt (or, for the Literature review workflow, a topic). A PDF library is optional before that call.

#### Cited Findings
- New-document setup is: fill a document prompt, click Next and review citation settings, choose a heading mode, then click Start Writing. The prompt can contain up to 5,000 characters. — [Generate Headings](https://docs.jenni.ai/docs/writing/outline-builder/)
- The Literature review workflow starts from a topic of up to 5,000 characters, then a source choice (Web search, Library search, or one Library collection), then depth and citation filters, then Start literature review. An empty Library offers Add sources to upload PDFs inside that flow. — [Reviews](https://docs.jenni.ai/docs/ai-tools/reviews/)
- PDF upload limits exist (free: 10 PDFs, 25 MB, 150 pages), so a library is a product feature, and the first heading-generation call is specified as reading the document prompt. — [Library](https://docs.jenni.ai/docs/research/library/); [Generate Headings](https://docs.jenni.ai/docs/writing/outline-builder/)

#### Inferences
- The first model call in ordinary new-document setup is heading generation from the prompt, and it does not require a PDF.

#### Gaps
- Docs do not name the model or API key the human must hold. Jenni is a hosted product; a local run is not documented.

### Ordered stages that are actually documented

#### Takeaway
Two documented sequences exist. The editor sequence is prompt, citation settings, one heading structure, then human-gated autocomplete and edits, with optional reviews. The Literature review workflow names Searching, Selecting literature, Drafting sections, and Assembling and citing, and it has a stop control.

#### Cited Findings
- Editor sequence: Fill document prompt; Next for citation settings; Generate Headings with No Headings, Standard headings (IMRaD), or Smart; Start Writing. Jenni inserts a title and heading structure. “Body paragraphs are not generated.” The editor stays read-only until generation finishes. After headings, Jenni refines the setup prompt into whole-document guidance and leaves section guidance in Section Prompts. — [Generate Headings](https://docs.jenni.ai/docs/writing/outline-builder/)
- Autocomplete reads headings, previous paragraphs, citations, Section Prompts, and the current sentence, and writes a gray suggestion. The human Accepts, partially accepts, dismisses, or opens Refine suggestion. Arrows to switch suggestions appear only after more than one suggestion exists at that point. — [AI Autocomplete](https://docs.jenni.ai/docs/ai-tools/ai-autocomplete/)
- AI Editing reads a human selection plus a predefined or custom command (and the section prompt when the selection sits in a prompted heading) and writes a diff. The human chooses Replace Selection, Insert below, Try again, or Discard. — [AI Editing](https://docs.jenni.ai/docs/ai-tools/ai-editing/)
- Reviews are a separate human-started pass: Proofread, Claim Confidence, Source Quality, Tone of Voice, or Peer Review, on the full document or a selection. A stop button cancels a run and restores previous results. — [Reviews](https://docs.jenni.ai/docs/ai-tools/reviews/)
- Literature review workflow phases, named on the page: Searching, Selecting literature, Drafting sections, and Assembling and citing. Depth is Low, Medium (default), or Max. “To cancel, use the stop control in the page header and confirm Stop.” The finished run opens as a new document. — [Reviews](https://docs.jenni.ai/docs/ai-tools/reviews/)

#### Inferences
- Ordinary writing is human-gated at every suggestion. The Literature review workflow is the documented automatic multi-phase run, and the human can stop it.

#### Gaps
- Docs do not say the human can cancel heading generation while the editor is read-only.
- The Literature review page names the four phases and does not say what artifact each phase writes (for example, whether “Selecting literature” writes a visible source list before “Drafting sections”).

### How an outline is produced, and whether the human picks among alternatives

#### Takeaway
One heading structure is inserted from the chosen mode. The human does not pick among several generated outlines. After insertion, the human edits that structure in the editor.

#### Cited Findings
- No Headings writes a title and no heading structure. Standard headings add an IMRaD-style structure such as Introduction, Methods, and Results. Smart “lets the AI determine the best structure based on your document prompt.” — [Generate Headings](https://docs.jenni.ai/docs/writing/outline-builder/)
- “Jenni generates the document title and inserts the selected heading structure directly into the document editor.” Generated H2 and H3 headings can include Section Prompt bullets. “Edit, add, remove, or reorganize them” in the editor. — [Generate Headings](https://docs.jenni.ai/docs/writing/outline-builder/)
- FAQ: “Does heading generation include body text? No.” — [Generate Headings](https://docs.jenni.ai/docs/writing/outline-builder/)

#### Inferences
- “Alternatives” in the docs are the three modes chosen before generation, plus later manual edits. They are not a set of competing outlines shown side by side.

#### Gaps
- Docs do not describe an outline ranker or a second candidate the human can swap in.

### Where text is grounded

#### Takeaway
Autocomplete and chat can use attached Library PDFs, and citation search can use a scholarly index plus the Library and web results. A Library source with no PDF can be cited and is withheld from AI Chat and autocomplete until a PDF is attached.

#### Cited Findings
- “Sources without an attached PDF can still be cited, but they are not available for AI Chat or autocomplete until a PDF is attached.” DOI or PMID import tries to fetch the PDF; failure shows a “Missing PDF Attachment” warning. — [Library](https://docs.jenni.ai/docs/research/library/)
- Chat source control: Sources (PDFs from the Library), Collections, Current Document, and Web and Library permissions set to Off, Ask, or On. “Jenni waits for the PDF to finish uploading and processing before sending the message.” Sources marked Processing or Queued “become available to the AI when processing completes.” — [AI Chat](https://docs.jenni.ai/docs/ai-tools/ai-chat/)
- “Jenni searches scholarly sources from journals, books, preprints, and conference proceedings.” Citation search has All, Discover, and Library tabs. “When you upload a PDF, Jenni also uses the paper’s contents to support AI Autocomplete, AI Chat analysis, and reference suggestions.” — [Citation Management](https://docs.jenni.ai/docs/research/citation-management/)
- Per-heading Configure context can pin individual Library PDFs and one collection. “Turn on Disable sources to generate without retrieving or inserting citations.” — [AI Autocomplete](https://docs.jenni.ai/docs/ai-tools/ai-autocomplete/)
- Claim Confidence can be limited to library sources, external sources (“open access papers and web sources”), one collection, a year range, and a minimum impact factor. — [Reviews](https://docs.jenni.ai/docs/ai-tools/reviews/)

#### Inferences
- The claim “Jenni does not chat a source until a PDF is attached” matches the Library rule for that source. Chat as a feature can still run on the current document or on web results when those permissions are on. Web grounding is a separate switch, and it is not the same as chatting an unattached Library record.

#### Gaps
- Docs do not name the scholarly index vendor or say whether Discover results are abstracts, full text, or metadata only.

### How a citation enters the draft and what is checked

#### Takeaway
A citation enters when a human inserts a resolved source, or when the human accepts an autocomplete suggestion that already contains one. Insertion binds an identifiable source record. Passage support is a later, optional Claim Confidence review, and it is separate from Source Quality.

#### Cited Findings
- Insertion paths: Cite button or `@`, highlight-and-cite, Cite on a Library entry, Find papers, paste a standalone DOI or PMID URL as a citation, or Add custom citation / Add placeholder citation. Selecting a search result inserts it and adds the reference. — [Citation Management](https://docs.jenni.ai/docs/research/citation-management/)
- “Paste a DOI, PMID, PMCID, arXiv identifier, doi.org URL, PubMed URL, or PMC URL into citation search. Jenni checks for an exact match before showing normal ranked results.” — [Citation Management](https://docs.jenni.ai/docs/research/citation-management/)
- “Jenni attaches citations to identifiable sources and shows the source details so you can verify them. For the most accurate results, search by DOI or exact title, or upload the complete PDF rather than metadata alone. Always review a source before relying on it in your work.” — [Citation Management](https://docs.jenni.ai/docs/research/citation-management/)
- “Autocomplete can show suggested citations before you accept the surrounding text.” Hover previews source details. — [Citation Management](https://docs.jenni.ai/docs/research/citation-management/)
- The bibliography includes every cited source and updates when an in-text citation is added or removed. — [Citation Management](https://docs.jenni.ai/docs/research/citation-management/)
- Claim Confidence flags Unsupported, Weakly supported, Overstated, Misrepresented, Contradicted, and Unverifiable. “For Claim Confidence: excerpts from the relevant citation.” FAQ: it “shows excerpts from relevant citations.” — [Reviews](https://docs.jenni.ai/docs/ai-tools/reviews/)
- Source Quality categories are Retracted, Preprint, Non-research source, Rarely cited, and Unverified journal. Actions are Keep, Remove, Replace with published version, and Find replacement. — [Reviews](https://docs.jenni.ai/docs/ai-tools/reviews/)

#### Inferences
- A real identifier is the insertion check. Sentence-level support is Claim Confidence, which the human runs or which runs on cited paragraphs in the as-you-write Pro check. Source Quality checks venue and retraction status, and the docs do not say it checks whether a passage supports the sentence.

#### Gaps
- Docs do not say autocomplete suggestions are blocked when Claim Confidence would call the claim unsupported. The support check is a review, and the docs describe it after text exists.

### What a checker or rewrite pass may do

#### Takeaway
AI Editing proposes a diff and waits. Reviews propose inline edits or citation actions and wait for Y/N, Accept All, or Reject All. Source Quality can swap a preprint for a known published version only after the human confirms.

#### Cited Findings
- AI Editing commands include Improve fluency, Paraphrase, Simplify, Strengthen argument, Add a counter argument, tense and list transforms, Translate, Increase formality, Technical precision, Increase claim confidence, and Hedge claim confidence, plus any custom instruction. Post-edit actions are Replace Selection, Insert below, Try again, and Discard. — [AI Editing](https://docs.jenni.ai/docs/ai-tools/ai-editing/)
- Review mode locks the editor. `Y` accepts and `N` rejects. Accept All and Reject All exist. For Source Quality, `Y` and `N` are the primary and secondary actions for that warning. A rejected as-you-write suggestion “does not show again in that paragraph.” — [Reviews](https://docs.jenni.ai/docs/ai-tools/reviews/)
- Peer Review writes an overview, ratings, strengths, weaknesses, reviewer questions, and comment threads. It can be exported. Historical runs are read-only. — [Reviews](https://docs.jenni.ai/docs/ai-tools/reviews/)
- “Increase claim confidence” as an edit command “strengthens hedged statements (‘may suggest’ becomes ‘demonstrates’).” “Hedge claim confidence” softens assertions. — [AI Editing](https://docs.jenni.ai/docs/ai-tools/ai-editing/)

#### Inferences
- The rewrite pass can change claim strength in either direction when the human asks for that command. That is separate from Claim Confidence, which flags overstated claims and does not, in the docs, auto-rewrite them.

#### Gaps
- Docs do not say a review pass rewrites the bibliography on its own, apart from the human choosing Remove or Replace on a flagged citation.

### What the docs say the tool will not do

#### Takeaway
Heading generation does not write body paragraphs. A Library source without a PDF is not used by AI Chat or autocomplete. Corrupted or password-protected PDFs cannot be processed. The human is told to review sources before relying on them.

#### Cited Findings
- “Does heading generation include body text? No. It creates a title, headings, and optional Section Prompt guidance, not body paragraphs.” — [Generate Headings](https://docs.jenni.ai/docs/writing/outline-builder/)
- “Sources without an attached PDF can still be cited, but they are not available for AI Chat or autocomplete until a PDF is attached.” — [Library](https://docs.jenni.ai/docs/research/library/)
- “Corrupted or password-protected PDFs cannot be processed.” — [Library](https://docs.jenni.ai/docs/research/library/)
- “Always review a source before relying on it in your work.” — [Citation Management](https://docs.jenni.ai/docs/research/citation-management/)

#### Inferences
- Docs describe a human-gated editor plus one automatic literature-review workflow. They do not publish a promise that the draft is submission-ready.

#### Gaps
- No docs page found that says Jenni will not generate a full paper. The Literature review workflow does write a finished review document.

### License, local run, and APIs

#### Takeaway
Jenni is documented as a hosted editor with Free, Plus, and Pro limits. A local deploy and a user-held model API key are not in the docs read here.

#### Cited Findings
- Plan limits for PDF uploads are listed as Free, Plus, and Pro. — [Library](https://docs.jenni.ai/docs/research/library/)
- Workflow allowances: Free 3 lifetime runs, Plus 10 per billing month, Pro unlimited. — [Reviews](https://docs.jenni.ai/docs/ai-tools/reviews/)
- Zotero and Mendeley are one-way imports the user connects. Citation styles come from the Zotero CSL Style Repository (over 10,000 styles). — [Library](https://docs.jenni.ai/docs/research/library/); [Citation Management](https://docs.jenni.ai/docs/research/citation-management/)

#### Inferences
- The human supplies a Jenni account, and optionally Zotero or Mendeley access. The model endpoint stays on Jenni’s side in these docs.

#### Gaps
- License of the product source, the model name, and whether an API is offered to customers were not in the pages fetched.

## SciSpace AI Writer

Official help and SciSpace’s own learn site document a human editor. They do not document an internal model pipeline. SciSpace Agent is a separate named path on the same learn site and is labeled as such below.

### What must a human supply before the first model call?

#### Takeaway
An account and an open AI Writer document. The documented first steps are choosing a template or outline, or asking the Agent for an outline. A PDF library is optional.

#### Cited Findings
- “Log in to your SciSpace account. Navigate to AI Writer from the dashboard. Start a new document or open an existing one.” — [Cite button in AI Writer](https://scispace.com/help/en/articles/10905014-how-to-use-the-cite-button-in-ai-writer)
- “Step 1: Start from a template or outline. Choose a template or use the outline builder.” — [Draft in AI Writer](https://learn.scispace.com/guide/draft-in-ai-writer)
- Agent path: “Ask for an outline that fits your target journal.” The try-it list says “Draft the introduction from your Library papers.” — [Write a manuscript from notes](https://learn.scispace.com/guide/write-a-manuscript-from-notes)

#### Inferences
- AI Writer’s first documented model use can be the outline builder or autocomplete, and the help article does not require a PDF before citing.

#### Gaps
- The outline builder’s required fields (topic only, or journal plus notes) are not specified in the text fetched from the learn page. That page is a video chapter list.

### Ordered stages that are actually documented

#### Takeaway
AI Writer’s learn guide names four user steps: template or outline, autocomplete plus citations, ask AI to add a section, export. The human accepts or ignores suggestions. SciSpace Agent’s learn guide names outline, introduction from references, fix citation errors, edit the draft.

#### Cited Findings
- AI Writer: “Step 1: Start from a template or outline.” “Step 2: Write with autocomplete and citations.” “Step 3: Ask AI to add a section” (introduction, conclusion, or opposing argument). “Step 4: Export.” “You can also add citations from your Library and export to Word.” — [Draft in AI Writer](https://learn.scispace.com/guide/draft-in-ai-writer)
- Academic-writing page, AI Writer: “Pick a template or build an outline, accept autocomplete suggestions, add citations as you write, ask AI to add sections, then polish, translate and export the draft.” — [Academic writing](https://learn.scispace.com/use-cases/academic-writing)
- Agent, same site: “Step 1: Build a journal-specific outline.” “Step 2: Write the introduction from your references.” “Step 3: Fix citation errors” with “a counter-prompt.” “Step 4: Edit the draft” in prompts, Markdown, Word, Google Docs, or AI Writer. — [Write a manuscript from notes](https://learn.scispace.com/guide/write-a-manuscript-from-notes)
- “SciSpace Agent turns rough research notes into an outline, full sections and a LaTeX PDF. You edit the draft and fix any citation errors.” — [Academic writing](https://learn.scispace.com/use-cases/academic-writing)

#### Inferences
- The help center documents the cite action inside an editor the human already has open. It does not document retrieve, then draft, then an automatic cite-check as model stages. The Agent page is the one that orders outline, then a section from the library, then a human correction prompt.

#### Gaps
- No help article fetched states that the human can stop a running Agent job, or what file each Agent step writes.
- Internal prompts, retrievers, and whether section generation is one call or many are not in these pages.

### How an outline is produced, and whether the human picks among alternatives

#### Takeaway
AI Writer offers a template or an outline builder. The Agent path asks for one journal-specific outline. Neither page says the human is shown several outlines to choose from.

#### Cited Findings
- “Choose a template or use the outline builder.” The try-it task is “Create an outline for a short essay on your topic.” — [Draft in AI Writer](https://learn.scispace.com/guide/draft-in-ai-writer)
- “Ask SciSpace Agent for a journal-specific outline, or start from an AI Writer template and the outline builder.” — [Academic writing](https://learn.scispace.com/use-cases/academic-writing)
- “Ask for an outline that fits your target journal.” — [Write a manuscript from notes](https://learn.scispace.com/guide/write-a-manuscript-from-notes)

#### Inferences
- The human chooses the starting mode (template versus builder versus an Agent request) and then edits the result. A multi-outline picker is not documented.

#### Gaps
- The outline builder’s inputs and outputs are not written out beyond the chapter title. Whether the human can reject the outline before any section is drafted is not stated.

### Where text is grounded

#### Takeaway
The cite popup can use AI suggestions, citations the user created, the user’s Library, or a high-impact paper list. The Agent manuscript lesson says to draft the introduction from Library papers. A missing-PDF rule like Jenni’s is not in these pages.

#### Cited Findings
- Cite popup tabs: “Suggestions: Smart AI-recommended papers based on the sentence or paragraph you’re writing.” “Created by Me: Citations that you've manually created using the Citation Generator.” “My Library: References saved in your SciSpace Library.” “Size-Based Papers: Frequently cited or high-impact papers based on dataset strength.” — [Cite button in AI Writer](https://scispace.com/help/en/articles/10905014-how-to-use-the-cite-button-in-ai-writer)
- “Write the introduction from the papers you've collected.” Try-it step: “Draft the introduction from your Library papers.” — [Write a manuscript from notes](https://learn.scispace.com/guide/write-a-manuscript-from-notes)
- “AI Writer is where you write. It knows your references, so citations stay attached to the text as you draft.” — [Draft in AI Writer](https://learn.scispace.com/guide/draft-in-ai-writer)

#### Inferences
- Grounding that is actually named is the user’s Library plus SciSpace suggestion and high-impact lists. The open web is not named as an AI Writer retrieval source in these pages.

#### Gaps
- These pages do not say whether a Library item without a PDF can be chatted or used as full text, or whether suggestions are abstracts, a vendor full-text index, or metadata.

### How a citation enters the draft and what is checked

#### Takeaway
The human places the cursor and clicks Cite on a chosen source, or creates a reference by typing metadata including a DOI. The bibliography updates to the selected style. The documented accuracy check is the human double-checking, including verifying DOIs. A passage-support check is not described.

#### Cited Findings
- “Place your cursor where you want to insert a citation. Click the Cite button on the toolbar or the inline suggestion box.” “Choose the source you'd like to use and click Cite to insert it directly into your text.” — [Cite button in AI Writer](https://scispace.com/help/en/articles/10905014-how-to-use-the-cite-button-in-ai-writer)
- Create New Citation: “Manually enter the details such as title, author, journal, year, and DOI.” — [Cite button in AI Writer](https://scispace.com/help/en/articles/10905014-how-to-use-the-cite-button-in-ai-writer)
- “As you add citations, SciSpace automatically compiles them in a Bibliography section.” Style dropdown updates in-text citations and the bibliography. “Always double-check accuracy before final submission.” — [Cite button in AI Writer](https://scispace.com/help/en/articles/10905014-how-to-use-the-cite-button-in-ai-writer)
- Submit-check lesson: “Catch AI-sounding text and fake references. Run the AI Detector and review the results, then verify every DOI and fix wrong citations.” — [Academic writing](https://learn.scispace.com/use-cases/academic-writing)
- “Fix AI citation errors with a counter-prompt.” — [Write a manuscript from notes](https://learn.scispace.com/guide/write-a-manuscript-from-notes); [Academic writing](https://learn.scispace.com/use-cases/academic-writing)

#### Inferences
- The product documents a human DOI review and a human follow-up prompt. It does not document an automatic check that a quoted passage supports the sentence.

#### Gaps
- What the counter-prompt is allowed to change (swap the citation, rewrite the sentence, or both) is not specified in the text around that chapter title.

### What a checker or rewrite pass may do

#### Takeaway
Documented rewrite tools are polish, paraphrase (22 tones), and translation. The AI Detector reports AI-generated text. Citation repair is described as the user prompting again.

#### Cited Findings
- “Polish and paraphrase in AI Writer, or use the Paraphraser's tones and sliders. Translate when you need another language.” “The Paraphraser offers 22 tones, sliders to adjust the output and a language switch.” — [Academic writing](https://learn.scispace.com/use-cases/academic-writing)
- “The AI Detector checks text for AI-generated content and shows you the results.” — [Academic writing](https://learn.scispace.com/use-cases/academic-writing)
- “You edit the draft and fix any citation errors.” — [Academic writing](https://learn.scispace.com/use-cases/academic-writing)

#### Inferences
- Paraphrase and the detector are separate tools the human runs. They are not documented as an automatic pass inside section generation.

#### Gaps
- The help pages fetched do not say whether paraphrase preserves citation markers.

### What the docs say the tool will not do

#### Takeaway
The learn site assigns citation repair and DOI verification to the user. A harder “will not” limit is not stated in the pages read.

#### Cited Findings
- “You edit the draft and fix any citation errors.” — [Academic writing](https://learn.scispace.com/use-cases/academic-writing)
- “Always double-check accuracy before final submission.” — [Cite button in AI Writer](https://scispace.com/help/en/articles/10905014-how-to-use-the-cite-button-in-ai-writer)
- “Check before you submit” is marked “not covered” on the manuscript-from-notes card and covered on the academic-writing page as the detector plus DOI verification. — [Academic writing](https://learn.scispace.com/use-cases/academic-writing)

#### Inferences
- Official tutorials treat the draft as something the human must correct. They do not claim the citations are verified.

#### Gaps
- No page fetched says SciSpace will not write a full manuscript. The Agent blurb says it produces full sections and a LaTeX PDF.

### License, local run, and APIs

#### Takeaway
The pages used here describe a hosted account product. A local run and a customer API key are not documented there.

#### Cited Findings
- Help article is on scispace.com, “Written by Support,” March 24, 2025, and starts with “Log in to your SciSpace account.” — [Cite button in AI Writer](https://scispace.com/help/en/articles/10905014-how-to-use-the-cite-button-in-ai-writer)
- Citation Generator “supports more than 2,500 citation styles.” Export to Word is documented. — [Academic writing](https://learn.scispace.com/use-cases/academic-writing)

#### Inferences
- AI Writer is a SciSpace cloud editor in these sources.

#### Gaps
- Model vendor, license, and whether the Agent pipeline can be self-hosted were not in the fetched help or learn pages.

## Paperpal

### Gaps

Paperpal’s help center documents separate tools. It does not document one ordered manuscript pipeline of outline, then section draft, then cite-check. The notes below are only the ordered procedures those tools do publish. No further stages are inferred.

#### Takeaway
Research Search, the Citation Library, Rewrite, and Reference Checker are separate help articles. A writer can use them in any order. Reference Checker is an upload-and-report tool, and it checks reference records against a 250M+ article database.

#### Cited Findings
- “How does Paperpal work?” lists capabilities side by side: brainstorming, detailed outlines, writing suggestions, plagiarism and reference checks, AI Detection, paraphrasing, trimming, and “30+ language quality and technical compliance checks.” It does not number them as a pipeline. — [How does Paperpal work?](https://support.paperpal.com/support/solutions/articles/3000126441-how-does-paperpal-work-)
- Research Search, ordered in the help article: (1) plain-English question; (2) the engine expands the question into semantic key phrases and searches “over 250 million research articles” for the top 100 papers; (3) papers are ranked and a summary is generated from the top 10; (4) the response includes a reference list. — [How does Search under Research work?](https://support.paperpal.com/support/solutions/articles/3000125796-how-does-search-under-research-work-)
- “The references used to generate results have actual DOIs from over 250 million research articles.” References are displayed under the answer “allowing you to access and review the original papers themselves.” — [Hallucinated references](https://support.paperpal.com/support/solutions/articles/3000125800-can-i-be-sure-there-are-no-hallucinated-or-fake-references-in-the-results-obtained-from-search-unde)
- Citation Library: references under the AI response can be saved. A 9 April 2024 article said reference styling and importing the user’s own references were planned. — [Citation library](https://support.paperpal.com/support/solutions/articles/3000125798-how-does-the-citation-library-feature-under-research-work-)
- Product page for the citation generator, later than that 2024 article: from the citation list, select a paper, click Cite, choose among 10,000+ styles. — [Citation generator](https://paperpal.com/tools/citation-generator)
- Reference Checker, ordered: Step 1 parses the uploaded manuscript into title, abstract, sections, in-text citations, and the reference list, and matches each reference to its in-text citation. Step 2 checks references against “250M+ verified research articles” to fill missing DOIs and year, correct inconsistencies, confirm validity, detect retractions, and flag excessive self-citation. Step 3 runs “9 in-depth checks” and writes a report. Paywalled articles are included for “source metadata and DOI integrity.” Inputs include .docx and PDF, with a 25 MB recommendation. — [Reference Checker](https://support.paperpal.com/support/solutions/articles/3000137228-how-does-paperpal-s-reference-checker-work-); [Paywalled articles](https://support.paperpal.com/support/solutions/articles/3000137229-does-paperpal-reference-checker-check-citations-to-paywalled-articles-)
- Rewrite modes, human-applied to existing text: Paraphrase, Make Academic, Improve Fluency, Simplify, Trim (Light, Moderate, or Significant), and tones Creative, Polite, Professional, Conversational, Persuasive. The paraphraser page says it aims at “maximally retaining citations and references.” — [Rewrite options](https://support.paperpal.com/support/solutions/articles/3000131117-what-do-the-options-under-rewrite-mean-and-how-should-they-be-used-); [Paraphrasing tool](https://paperpal.com/tools/paraphrasing-tool)
- An outline help article exists as “Step 1 - Generate an outline” in a how-to series. The fetch returned the title and a 8 February 2024 modified date, and no stage body. — [Generate an outline](https://support.paperpal.com/support/solutions/articles/3000124900-how-to-write-a-research-paper-introduction-with-paperpal-step-1-generate-an-outline)

#### Inferences
- The documented citation check is metadata and DOI integrity, retractions, and self-citation patterns. The help text does not say the checker tests whether a passage supports the sentence.
- Search is grounded in Paperpal’s article database. A user PDF library is not the source named in the Search article.

#### Gaps
- The nine Reference Checker checks are not listed in the article fetched.
- The outline how-to body was empty in the fetch, so an outline stage is not described here.
- Whether Rewrite can drop or alter a citation, whether the human can stop Reference Checker mid-run, the model API, a local mode, and a license were not in these help articles. Paperpal is described as available on Web, Microsoft Word, Google Docs, Overleaf, and other surfaces, which is a hosted add-in, and a self-hosted pipeline is not documented. — [How does Paperpal work?](https://support.paperpal.com/support/solutions/articles/3000126441-how-does-paperpal-work-)

## GPT Researcher (long cited report)

Path kept: the README architecture and the `conduct_research` then `write_report` call that fills one markdown report from gathered sources. Deep research, multi-agent, and `subtopic_report` are different code paths and are only named so they are not mixed into this one.

### What must a human supply before the first model call?

#### Takeaway
A research query, plus API keys in the environment. The default quick start expects an OpenAI key and a Tavily key. Local files are optional.

#### Cited Findings
- Getting started exports `OPENAI_API_KEY` and `TAVILY_API_KEY`. Optional `OPENAI_BASE_URL` for an OpenAI-compatible endpoint. — [README](https://github.com/assafelovic/gpt-researcher/blob/master/README.md)
- PIP example: `GPTResearcher(query=query)`, then `conduct_research()`, then `write_report()`. The sample query in the README is “why is Nvidia stock going up?” — [README](https://github.com/assafelovic/gpt-researcher/blob/master/README.md)
- Docs introduction: the agent is “designed for comprehensive online research on a variety of tasks” and produces “detailed, factual and unbiased research reports.” — [Introduction](https://docs.gptr.dev/docs/gpt-researcher/getting-started/introduction)

#### Inferences
- The first model call is inside `conduct_research` (agent choice and question planning). The human does not supply an outline or a PDF before that call unless they opt into local documents.

#### Gaps
- A required login or hosted account is not part of the local README path. The hosted site gptr.dev is linked and was not used as the pipeline source.

### Ordered stages that are actually documented

#### Takeaway
README steps: create a task-specific agent, generate research questions, crawl sources for each question, summarize and source-track each resource, then filter and aggregate into the report. In code, that split is `conduct_research` (context) and `write_report` (the report string). The caller can stop between those two awaits.

#### Cited Findings
- “The planner generates research questions, while the execution agents gather relevant information. The publisher then aggregates all findings into a comprehensive report.” Steps: “Create a task-specific agent based on a research query. Generate questions that collectively form an objective opinion on the task. Use a crawler agent for gathering information for each question. Summarize and source-track each resource. Filter and aggregate summaries into a final research report.” — [README](https://github.com/assafelovic/gpt-researcher/blob/master/README.md)
- `conduct_research` chooses an agent and role when they are empty, then `self.context = await self.research_conductor.conduct_research()`, and returns that context. `write_report` calls `report_generator.write_report` on `ext_context or self.context`. — [gpt_researcher/agent.py](https://github.com/assafelovic/gpt-researcher/blob/master/gpt_researcher/agent.py)
- `ReportGenerator.write_report` sets `report_params["context"]` and calls `generate_report` for report types other than `subtopic_report`. — [gpt_researcher/skills/writer.py](https://github.com/assafelovic/gpt-researcher/blob/master/gpt_researcher/skills/writer.py)
- Default report prompt reads `context` and the question and asks for a markdown report of at least `total_words` (default 1000), “as long as you can,” with the model choosing `#` / `##` / `###` headers while writing. — [gpt_researcher/prompts.py](https://github.com/assafelovic/gpt-researcher/blob/master/gpt_researcher/prompts.py)
- Features claim reports “exceeding 2,000 words” and “over 20 sources.” — [README](https://github.com/assafelovic/gpt-researcher/blob/master/README.md)

#### Inferences
- The long cited article on this path is one writer call over an already aggregated context. Question generation is a research plan, and the docs do not show it to the human as an editable outline before crawling.
- Because research and writing are separate awaits, a caller can inspect `conduct_research`’s context and skip `write_report`. A UI cancel control is not described in the README.

#### Gaps
- The exact function order inside `research_conductor.conduct_research` (sub-query list, scrape, embed, curate) was not re-read from `gpt_researcher/skills/researcher.py` in this pass. The README’s five steps are the documented order.
- `get_subtopics`, `get_draft_section_titles`, `write_introduction`, and `write_report_conclusion` exist on `ReportGenerator` and are used for other report types. They are not the default `write_report` path. — [writer.py](https://github.com/assafelovic/gpt-researcher/blob/master/gpt_researcher/skills/writer.py)

### How an outline is produced, and whether the human picks among alternatives

#### Takeaway
On this path the writer is told to structure the report with markdown headers in the same call that writes the prose. The human is not shown alternative outlines.

#### Cited Findings
- Report prompt: “Structure your report with clear markdown headers: use # for the main title, ## for major sections, and ### for subsections.” “You MUST NOT include a table of contents.” — [gpt_researcher/prompts.py](https://github.com/assafelovic/gpt-researcher/blob/master/gpt_researcher/prompts.py)
- The planner’s documented output is “a set of research questions,” not a document outline the user selects. — [Introduction](https://docs.gptr.dev/docs/gpt-researcher/getting-started/introduction); [README](https://github.com/assafelovic/gpt-researcher/blob/master/README.md)

#### Inferences
- Outline and draft are the same model call on the default report path.

#### Gaps
- Docs also advertise “research, outlines, resources and lessons reports.” The outline report type was not read. It is a different report type from the long research report. — [Introduction](https://docs.gptr.dev/docs/gpt-researcher/getting-started/introduction)

### Where text is grounded

#### Takeaway
Default grounding is the open web through the configured retriever (Tavily in the quick start). Local files are a separate report source. The default path is not a scholarly DOI index.

#### Cited Findings
- “Generate detailed research reports using web and local documents.” Local formats: “PDF, plain text, CSV, Excel, Markdown, PowerPoint, and Word.” Set `DOC_PATH`, and in the frontend choose “My Documents,” or pass `report_source` `"local"`. — [README](https://github.com/assafelovic/gpt-researcher/blob/master/README.md)
- Web report prompt requires source URLs as hyperlinks and a reference list of those URLs. The non-web branch requires “source document names.” — [gpt_researcher/prompts.py](https://github.com/assafelovic/gpt-researcher/blob/master/gpt_researcher/prompts.py)
- Optional `RETRIEVER=tavily,mcp` adds MCP sources beside web search. — [README](https://github.com/assafelovic/gpt-researcher/blob/master/README.md)

#### Inferences
- A missing-PDF rule is not this product’s constraint. If the user selects local documents, those files are the corpus. If they do not, the crawler uses the web.

#### Gaps
- Whether scraped pages are stored as full text, excerpts, or summaries before the writer sees them is described as “summarize and source-track,” and the summary length is not in the README steps.

### How a citation enters the draft and what is checked

#### Takeaway
The writer prompt tells the model to place an in-text citation, default format APA, as a markdown hyperlink at the end of the sentence or paragraph, and to list each used URL or document name once. That is an instruction to the writer model. A passage-entailment check is not in this path. Empty-context behavior is in conflict between a maintainer comment and the `write_report` source fetched the same day.

#### Cited Findings
- “Use in-text citation references in {report_format} format and make it with markdown hyperlink placed at the end of the sentence or paragraph that references them.” Web branch: “You MUST write all used source urls at the end of the report as references, and make sure to not add duplicated sources, but only one reference for each.” — [gpt_researcher/prompts.py](https://github.com/assafelovic/gpt-researcher/blob/master/gpt_researcher/prompts.py)
- `curate_sources` prompt evaluates scraped content for relevance and credibility and says to filter “only clearly irrelevant or unusable content,” erring toward inclusion. The curated list “will be used as context for creating a research report.” — [gpt_researcher/prompts.py](https://github.com/assafelovic/gpt-researcher/blob/master/gpt_researcher/prompts.py)
- Maintainer Assaf Elovic, 23 August 2026, on issue 1572: when `self.context` was empty the writer invented sources; “`gpt_researcher/skills/writer.py` now refuses instead, returning ‘I could not gather any source material for … No sources were retrieved (searches may have returned nothing or been blocked)’.” He said he reproduced that refusal when Tavily returned nothing. — [Issue 1572](https://github.com/assafelovic/gpt-researcher/issues/1572)
- The `write_report` function fetched from `master` on this research date sets `context = ext_context or self.researcher.context` and calls `generate_report` with that context. The fetched function body does not contain the refusal sentence. — [gpt_researcher/skills/writer.py](https://github.com/assafelovic/gpt-researcher/blob/master/gpt_researcher/skills/writer.py)

#### Inferences
- Citations are URLs or local document names carried in the context, and the writer is instructed to echo them. The docs do not require a DOI, and they do not require a supporting quote to be checked against the sentence.
- Source curation happens before the report and drops unusable scrapes. It is not a citation checklist on the finished sentences.

#### Gaps
- The empty-context refusal is attested by the maintainer and is absent from the `write_report` body retrieved from `master` for this note. `generate_report` was not re-read, so the check may live there, or the August 2026 change may have moved. Treat the refusal as a maintainer claim, and treat the fetched `write_report` as not showing it.

### What a checker or rewrite pass may do

#### Takeaway
This path’s documented post-retrieval filter is source curation before writing. The default `write_report` does not then run a second cite-check or rewrite pass in the file that was read.

#### Cited Findings
- Curation guidelines: keep relevant sources, favor authoritative and newer ones, drop “clearly irrelevant or unusable content.” — [gpt_researcher/prompts.py](https://github.com/assafelovic/gpt-researcher/blob/master/gpt_researcher/prompts.py)
- `write_report` returns the string from `generate_report`. Separate methods `write_report_conclusion` and `write_introduction` exist and are not called inside that method. — [writer.py](https://github.com/assafelovic/gpt-researcher/blob/master/gpt_researcher/skills/writer.py)

#### Inferences
- There is no documented automatic rewrite that deletes a citation whose page does not support the sentence.

#### Gaps
- A URL-allowlist idea is discussed by users on issue 1572. The maintainer’s closing comment talks about the empty-context refusal, and it does not say an allowlist shipped. — [Issue 1572](https://github.com/assafelovic/gpt-researcher/issues/1572)

### What the authors or docs say the tool will not do

#### Takeaway
The README says the project is not a recommendation for academic or research papers. The author, on a GitHub issue, said “research” here means online research such as travel, finance, and business, and does not mean academic research.

#### Cited Findings
- Disclaimer: “We are sharing codes for academic purposes under the Apache 2 license. Nothing herein is academic advice, and NOT a recommendation to use in academic or research papers.” — [README](https://github.com/assafelovic/gpt-researcher/blob/master/README.md)
- Assaf Elovic, 4 January 2024, issue 318: “To be clear, research in the context of GPT Researcher does not refer to academic research. It refers to many kinds of online research such travel, finance, marketing, business analysis, etc.” He added that specific source URLs can be passed “which can be better used for academic research assuming academic sources.” — [Issue 318](https://github.com/assafelovic/gpt-researcher/issues/318)
- The same disclaimer says the project is experimental and “as-is,” and that unbiased research is pursued by scraping many sites and keeping frequent information, and that the project does not aim to eliminate bias. — [README](https://github.com/assafelovic/gpt-researcher/blob/master/README.md)

#### Inferences
- The authors allow academic URLs as an input the user supplies. They describe the default web-aggregation report as the wrong tool for academic research.

#### Gaps
- The issue 318 comment is from 2024. The README disclaimer still matches it on the master README fetched for this note. A later reversal was not found.

### License, local run, and APIs

#### Takeaway
Apache 2. Local Python process. Default APIs are OpenAI and Tavily. Any OpenAI-compatible base URL can replace the OpenAI host. Local documents need no extra search API when `report_source` is local, and the LLM key is still required.

#### Cited Findings
- “under the Apache 2 license.” Clone, `pip install -r requirements.txt`, `python -m uvicorn main:app --reload`, visit `http://localhost:8000`. Also `pip install gpt-researcher` and Docker. — [README](https://github.com/assafelovic/gpt-researcher/blob/master/README.md)
- `OPENAI_API_KEY`, `TAVILY_API_KEY`, optional `OPENAI_BASE_URL`, optional LangSmith keys, optional `GOOGLE_API_KEY` for image generation. — [README](https://github.com/assafelovic/gpt-researcher/blob/master/README.md)
- Docs introduction names default models in that doc page as a reasoning model and a writing model. The README install block still shows an OpenAI key. — [Introduction](https://docs.gptr.dev/docs/gpt-researcher/getting-started/introduction); [README](https://github.com/assafelovic/gpt-researcher/blob/master/README.md)

#### Inferences
- The long-report path runs on the user’s machine and calls out to an LLM and, for web research, a retriever.

#### Gaps
- The docs introduction’s model names (`gpt-5.4`, `gpt-6-sol`, `gpt-5.4-mini` in the fetched page) were not cross-checked against `master` config defaults. Cost figures on that page were not used.

## PaperQA2 (local retrieve-and-answer loop)

Pattern only. PaperQA2 answers a question from local scientific documents. It does not document outline, section draft, or manuscript refine stages. Those questions are gaps on purpose.

### What must a human supply before the first model call?

#### Takeaway
A question and local files, normally PDFs in a directory. An LLM credential or a local OpenAI-compatible server. Metadata APIs are optional until the library is large.

#### Cited Findings
- CLI: from a directory of papers, `pqa ask 'What is PaperQA2?'`. It indexes local PDFs, gathers metadata from Crossref and Semantic Scholar, searches, chunks, ranks, and answers. — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)
- “It's probably best to just download PDFs of papers you think will help answer your question and start from there.” FAQ: “you will need to provide PDFs yourself.” The open repo does not start from a search over all papers; that behavior is the internal FutureHouse setup, which uses APIs “we cannot share openly.” — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)
- Default LLM access is an API key such as `OPENAI_API_KEY`, or a local server (llamafile is the example) via LiteLLM. For 100+ papers, `CROSSREF_API_KEY` and `SEMANTIC_SCHOLAR_API_KEY` avoid public rate limits. — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)
- `agent.index.paper_directory` defaults to the current working directory. — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)

#### Inferences
- The first model call can be metadata parsing or the agent’s search, and the corpus is whatever PDFs the human placed on disk.

#### Gaps
- A minimum PDF count is not specified. An empty directory’s exact error string was not copied.

### Ordered stages that are actually documented

#### Takeaway
The README table is Paper Search, Gather Evidence, Generate Answer. An LLM agent may call the tools in any order. A `"fake"` agent hard-codes search, then gather evidence, then answer. Step and time limits exist. The loop is not a manuscript pipeline.

#### Cited Findings
- Phase 1 Paper Search: “Get candidate papers from LLM-generated keyword query. Chunk, embed, and add candidate papers to state.” Phase 2 Gather Evidence: embed the query, rank top k chunks, “Create scored summary of each chunk in the context of the current query,” then “Use LLM to re-score and select most relevant summaries.” Phase 3 Generate Answer: “Put best summaries into prompt with context. Generate answer with prompt.” — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)
- “The tools can be invoked in any order by a language agent.” — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)
- “you can also specify a `"fake"` agent to use a hard coded call path of search -> gather evidence -> answer.” — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)
- Minimal toolset in current settings: “paper search, gather evidence, collect cited papers from evidence, and gen answer.” `agent.max_timesteps` is an optional upper limit, default `None`. `agent.timeout` default `500.0` seconds. — [src/paperqa/settings.py](https://github.com/Future-House/paper-qa/blob/main/src/paperqa/settings.py)
- Maintainer reply on discussion 764: when search continues, use `Settings.agent.max_timesteps` and `Settings.agent.timeout`. — [Discussion 764](https://github.com/Future-House/paper-qa/discussions/764)
- Issue 1065: with `max_timesteps` of 15 the run prints “Agent didn't finish within 15 timesteps, just answering.” The maintainer describes offset as search pagination and says a weak agent LLM may call tools in a bad order. — [Issue 1065](https://github.com/Future-House/paper-qa/issues/1065)
- PR 698 (merged 2024, James Braza): removed environment checks on the literal `"cannot answer"` and moved “unsure” to the agent calling `complete(has_successful_answer=False)`, with a `reset` tool to wipe context. — [PR 698](https://github.com/Future-House/paper-qa/pull/698)

#### Inferences
- The documented pattern is retrieve, score evidence, answer from those summaries, and keep looping while the agent chooses to. A human stop button is not documented. The programmatic stops are `max_timesteps` and `timeout`.
- Hitting the step limit is documented in issue 1065 as “just answering,” which is a failover into an answer, and it is different from a refusal.
- PR 698 is the repo’s own description of a refuse-or-continue decision. The settings docstring fetched from current `main` does not list `complete` or `reset` in the minimal toolset, so that PR should not be treated as proof of the current tool list without a fresh read of `agents/tools.py`.

#### Gaps
- The current default QA prompt text was not fetched from `paperqa/prompts.py`. The README’s “write a poem about how you cannot answer” block is an example of a custom `settings.prompts.qa`, and it shows that abstention can be put in the prompt. It is not labeled as the default prompt. — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)
- Whether `complete(has_successful_answer=False)` still exists on current `main` was not re-checked in source after PR 698.

### How an outline is produced, and whether the human picks among alternatives

#### Takeaway
No outline stage is documented. This system answers a question.

#### Cited Findings
- The README algorithm ends at “Generate answer with prompt.” The sample answer cites passages and states when excerpts do not support a point. — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)

#### Inferences
- There is nothing for a human to pick among as an outline.

#### Gaps
- None beyond the scope limit: manuscript structure is outside this repo’s documented job.

### Where text is grounded

#### Takeaway
Grounding is the local PDF and text repository the user indexes. Metadata (DOI, citation counts, journal, retraction-related fields in the feature list) is fetched from Crossref, Semantic Scholar, and Unpaywall. The open-source agent does not search a hidden full-text index of all papers.

#### Cited Findings
- “A usable full-text search engine for a local repository of PDF/text files.” Default embeddings are OpenAI with a Numpy vector DB. `paper-qa[local]` uses Sentence Transformers. — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)
- Indexing “attempts to infer paper metadata like title and DOI.” — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)
- “in our research papers' results we do not start with the known relevant PDFs. Our agent has to identify them using keyword search over all papers, rather than just a subset.” That all-papers access is not in the open repo. — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)
- Valid manual-add extensions include `.pdf`, `.txt`, `.md`, `.html`, `.docx`, `.xlsx`, `.pptx`, and code files. — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)

#### Inferences
- If the PDF is absent from the local directory, it is absent from the evidence. The README’s instruction is to download the PDFs. There is no Jenni-style “cite the metadata, refuse the chat” rule, because the product is the evidence answer.

#### Gaps
- The exact message when a file has no extractable text was not copied.

### How a citation enters the answer and what is checked

#### Takeaway
Citations in the sample answer are document keys plus page ranges, produced from scored chunk summaries. Relevance is scored before the answer. A DOI is metadata on the paper, and it is not the support check.

#### Cited Findings
- Sample answer text cites “(Qian2011Neural pages 1-2, Qian2011Neural pages 15-16, …)” and says “While the provided excerpts do not explicitly mention protein-based neural network computation.” — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)
- “grounded responses containing in-text citations.” Gather Evidence creates a “scored summary of each chunk” and an LLM re-score. `answer.evidence_relevance_score_cutoff` default `1` includes evidence at or above the cutoff. `answer.evidence_k` default `10`. — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)
- Custom prompt example: “You can cite the context using the key like (pqac-abcd1234). If there is insufficient context, write a poem about how you cannot answer.” — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)
- “One note is that the tool cannot infer citations from code” when adding a code file; the caller passes `citation=` explicitly. — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)

#### Inferences
- The support check that is documented is evidence selection: a chunk is summarized and scored for the question, and the answer is supposed to cite those contexts. The sample answer is allowed to say the excerpts do not support a claim. That is the refuse-shaped behavior in the README, at the level of the answer text.

#### Gaps
- The default prompt’s exact abstention sentence was not read from source. See the PR 698 gap above.

### What a checker or rewrite pass may do

#### Takeaway
The documented extra pass is pre/post prompts, for example a critique after the query. Gather Evidence’s re-score is the selection pass. A manuscript rewrite pass is not documented.

#### Cited Findings
- “you can also include prompts that are executed after the query and before the query. For example, you can use this to critique the answer.” — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)
- `answer.skip_evidence_citation_strip` default `False` means citations are removed from gather-evidence contexts unless that flag is set. — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)

#### Inferences
- A post prompt can critique. The README does not say it rewrites the answer or drops citations by itself.

#### Gaps
- The body of the default post prompt, if any, was not fetched.

### What the authors say the tool will not do

#### Takeaway
The open-source system will not fetch the world’s papers for you. It answers from PDFs you provide. It is documented as scientific question answering, and the README does not present it as a manuscript writer.

#### Cited Findings
- “you will need to provide PDFs yourself.” Internal paper-search APIs “we cannot share openly.” — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)
- Feature list is question answering with citations, metadata, and local full-text search. — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)
- “the tool cannot infer citations from code.” — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)

#### Inferences
- Using PaperQA2 as a long-form paper generator would be outside the documented algorithm.

#### Gaps
- A single sentence of the form “PaperQA2 will not write a paper” was not found. The scope is established by what the README says the system does.

### License, local run, and APIs

#### Takeaway
Apache 2.0. Local Python, Python 3.11+. Default calls are OpenAI embeddings and an OpenAI chat model through LiteLLM. Local embeddings and a local LLM server are documented options. Crossref and Semantic Scholar keys are optional.

#### Cited Findings
- README badge: License Apache 2.0. `pip install paper-qa>=5`. CLI `pqa`. — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)
- Providers named: Semantic Scholar, Crossref, Unpaywall, LiteLLM. “Any LiteLLM compatible model can be configured.” Examples include Claude, Gemini, llamafile, and Ollama. — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)
- December 2025 change to calendar versioning. “PaperQA2” means `paper-qa>=5`. — [README](https://github.com/Future-House/paper-qa/blob/main/README.md)

#### Inferences
- The retrieve loop runs on the user’s machine. The model call leaves the machine unless a local server is configured.

#### Gaps
- The papers (arXiv 2312.07559 and 2409.13740) are cited by the README for the system name. Their experimental agent is the internal one, and the README says it differs from this repo. Those papers were not used to invent extra stages.

## SurveyX

Why it is included: the paper’s generation phase is explicitly three stages, and the third rewrites each paragraph to remove irrelevant citations and add relevant ones. That is the outline, then section, then citation-rewrite shape. It is a 2025 arXiv paper (2502.14776) with a public repo that runs those stages as separate scripts. It is one of two extras, and it is not a market survey.

### What must a human supply before the first model call?

#### Takeaway
Offline repo: a title, keywords, and a directory of references already converted to Markdown, plus an LLM API URL and token. The paper’s full system also retrieves references online from a topic before any writing call.

#### Cited Findings
- “By simply providing a paper title and keywords for literature retrieval.” Offline command: `python tasks/offline_run.py --title ... --key_words ... --ref_path ...`. “Your local reference documents must be in Markdown (`.md`) format.” — [README](https://github.com/IAAR-Shanghai/SurveyX/blob/main/README.md)
- `src/configs/config.py` needs `REMOTE_URL`, `TOKEN`, and an embedding endpoint. The example embedding model is `BAAI/bge-base-en-v1.5`. — [README](https://github.com/IAAR-Shanghai/SurveyX/blob/main/README.md)
- Paper: Preparation Phase retrieves and filters references, then builds AttributeTrees. The offline README says keyword expansion, the crawler, and the paper database are missing from the open-source code. — [arXiv:2502.14776](https://arxiv.org/html/2502.14776); [README](https://github.com/IAAR-Shanghai/SurveyX/blob/main/README.md)

#### Inferences
- On the public code, the human supplies the corpus before the outline script. On the paper’s full system, the human supplies a topic and the system retrieves first.

#### Gaps
- The website full version’s exact form fields were not read. surveyx.cn is named and was not fetched.

### Ordered stages that are actually documented

#### Takeaway
Paper: Preparation (reference recall and filter, then AttributeTree), then Generation (outline, subsection body, post refinement). The repo runs outline, content, post-refine, and LaTeX as separate commands, so a human can stop between them.

#### Cited Findings
- “This phase is divided into three stages: outline generation, main body generation, and post refinement.” — [arXiv:2502.14776](https://arxiv.org/html/2502.14776)
- Preparation: keyword-expansion recall, then a filter, over an offline arXiv dump (2,632,189 papers as of 10 February 2025) plus a Google Scholar crawler. AttributeTree distills each reference for later RAG. — [arXiv:2502.14776](https://arxiv.org/html/2502.14776)
- Content generation writes “on a subsection basis” from secondary-outline hints and the outline, and the model “can view the content of other subsections.” — [arXiv:2502.14776](https://arxiv.org/html/2502.14776)
- Repo step commands: `03_gen_outlines.py`, `04_gen_content.py`, `05_post_refine.py`, `06_gen_latex.py`. Outputs include `outlines.json`, `latex/`, and `survey.pdf`. — [README](https://github.com/IAAR-Shanghai/SurveyX/blob/main/README.md)
- LLM in the experiments: “we use GPT4o” (`gpt-4o-2024-08-06`). Embedding model in the experiment: `bge-base-en-v1.5`. — [arXiv:2502.14776](https://arxiv.org/html/2502.14776)

#### Inferences
- The human stop that is actually documented is running the scripts one at a time. An in-UI cancel control for the website was not documented in the README.

#### Gaps
- Figure 2’s step numbers were stripped in the HTML extract (“steps ~”), so the figure’s internal arrows were not copied.

### How an outline is produced, and whether the human picks among alternatives

#### Takeaway
Primary outline from the model’s own knowledge. Secondary outline from per-reference hints on the AttributeTree, then headings are split, deduplicated, and reorganized under the primary outline. The paper does not say the human chooses among outline candidates.

#### Cited Findings
- “when generating the primary outline, utilizing only the internal knowledge of LLMs is sufficient.” Secondary outlines use hints from each reference’s attribute tree, then “separating all secondary outlines from the primary outlines, retaining only their headings” for deduplication, then “reorganize the deduplicated secondary outlines into the primary outline.” — [arXiv:2502.14776](https://arxiv.org/html/2502.14776)
- The repo writes a single `outlines.json`. — [README](https://github.com/IAAR-Shanghai/SurveyX/blob/main/README.md)

#### Inferences
- One outline is produced and then cleaned. A human could edit `outlines.json` before `04_gen_content.py` because those are separate scripts. The paper does not describe that edit as part of the method.

#### Gaps
- Whether the website shows the outline for approval before body generation was not found.

### Where text is grounded

#### Takeaway
Full system: an arXiv dump plus a Google Scholar crawler, filtered, then AttributeTrees used as the RAG store. Offline repo: only the user’s Markdown references. The offline code does not search the web.

#### Cited Findings
- Offline data source “2,632,189 available papers downloaded from the arXiv.org.” Online source “a self-developed crawler system based on Google Scholar.” — [arXiv:2502.14776](https://arxiv.org/html/2502.14776)
- “You can only generate surveys based on your own uploaded `.md` format references. The open-source version lacks access to our paper database, web crawler system, keyword expansion algorithms, and dual-layer semantic filtering.” — [README](https://github.com/IAAR-Shanghai/SurveyX/blob/main/README.md)
- RAG rewrite “uses the paragraphs from the initial draft as queries to retrieve reference materials from the attribute forest.” — [arXiv:2502.14776](https://arxiv.org/html/2502.14776)

#### Inferences
- Grounding is processed reference trees, and the paper does not say the writer sees raw PDFs at generation time. The offline user must convert sources to Markdown first.

#### Gaps
- Whether AttributeTree nodes are abstracts, sections, or extracted claims is described at a high level in the paper and was not quoted line by line from the attribute-tree subsection.

### How a citation enters the draft and what is checked

#### Takeaway
Citations are written with the subsection, then a rewrite pass retrieves attribute-tree material and is instructed to remove irrelevant citations and add relevant ones. The paper’s evaluation measures whether statements are supported and whether citations are irrelevant. That evaluation is not described as a runtime DOI lookup.

#### Cited Findings
- Post refinement goals include “citation quality, textual fluency, and consistency of expression.” “the accuracy of citations in the generated survey has not been verified” before this module. The rewrite “remov[es] irrelevant citations and add[s] highly relevant ones to the paragraph” and polishes the paragraph against its context. — [arXiv:2502.14776](https://arxiv.org/html/2502.14776)
- Citation Recall “evaluates whether each statement in the generated text is fully supported by the cited references.” Citation Precision “evaluates for the presence of irrelevant citations.” Reported scores: Recall 85.23, Precision 78.12, F1 81.52. — [arXiv:2502.14776](https://arxiv.org/html/2502.14776)

#### Inferences
- The check is an LLM rewrite against retrieved reference attributes, judged later by recall and precision. It is not documented as “accept only if the DOI resolves.”

#### Gaps
- The rewrite prompt text was not copied, so the exact instruction wording beyond the paper’s paraphrase was not verified.

### What a checker or rewrite pass may do

#### Takeaway
The RAG rewrite may change citations and wording. A second module adds figures and tables. The disclaimer says the user should still verify the paper.

#### Cited Findings
- Two post-refinement modules: “an RAG-based rewriting module and a graph and table generation module.” — [arXiv:2502.14776](https://arxiv.org/html/2502.14776)
- “Users should verify the accuracy of the generated papers, as SurveyX cannot guarantee full compliance with academic standards.” — [README](https://github.com/IAAR-Shanghai/SurveyX/blob/main/README.md)

#### Inferences
- The rewrite is allowed to add and remove citations. The README does not say a human must approve each replacement.

#### Gaps
- No documented limit on how far the rewrite may drift from the subsection draft, beyond “polishing the paragraph by considering its context.”

### What the authors say the tool will not do

#### Takeaway
The open-source edition will not search online, expand keywords, or parse figures from the references. The authors say it cannot guarantee academic-standard compliance.

#### Cited Findings
- Missing from open source: real-time online search, the paper database, the crawler, keyword expansion, dual-layer filtering, and “image understanding or illustrations from the references.” — [README](https://github.com/IAAR-Shanghai/SurveyX/blob/main/README.md)
- “SurveyX cannot guarantee full compliance with academic standards.” — [README](https://github.com/IAAR-Shanghai/SurveyX/blob/main/README.md)

#### Inferences
- The full website is claimed to include the retrieval modules the repo withholds. That claim is the README’s, and the website was not tested.

#### Gaps
- A license file was not in the portion of the README that was read.

### License, local run, and APIs

#### Takeaway
The offline pipeline runs locally and calls a user-configured chat API and embedding API. The paper’s experiment used GPT-4o. LaTeX is required to compile the PDF.

#### Cited Findings
- Python 3.10+, `requirements.txt`, `texlive-full`, config tokens for chat and embeddings. — [README](https://github.com/IAAR-Shanghai/SurveyX/blob/main/README.md)
- Experiment model `gpt-4o-2024-08-06`. — [arXiv:2502.14776](https://arxiv.org/html/2502.14776)

#### Inferences
- Local orchestration, remote LLM, unless the user points `REMOTE_URL` at a local server. The README example is OpenAI’s chat URL.

#### Gaps
- SPDX license of the repo was not confirmed from a LICENSE file.

## SurveyGen-I

Why it is included: the IJCNLP 2025 paper names three stages, and subsection writing ends in a three-step refinement whose second step is citation refinement. That is the same outline, then section, then citation-rewrite shape as SurveyX. It is the second and last extra. AutoSurvey and other survey generators were not written up.

### What must a human supply before the first model call?

#### Takeaway
The method takes a research topic written as a pair `(T, E)` and then retrieves papers. A human outline is not an input.

#### Cited Findings
- “SurveyGen-I performs survey-level retrieval to construct the initial outline and writing plan.” — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)
- The Structure-Driven Planner “transform[s] a specific research topic `(T, E)` into a structured, executable plan.” Retrieval and outline prompts are conditioned on `(T, E)`. — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)
- Code link in the paper: `https://github.com/SurveyGens/SurveyGen-I`. — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)

#### Inferences
- The first model calls are retrieval scoring and outline generation from the topic. The human does not hand in a library in the method section that was read.

#### Gaps
- The prose extract did not include a glossary line defining `E` (title versus description versus entities). The symbol is used as `(T, E)` and was not expanded here.
- The GitHub repo was not opened, so required API keys are taken from the paper’s named APIs only.

### Ordered stages that are actually documented

#### Takeaway
(1) Literature retrieval at survey level and, when flagged, subsection level. (2) PlanEvo builds and later revises the outline and a dependency-aware writing plan. (3) CaM-Writing drafts each subsection, picks among N drafts, then refines structure, citations, and fluency. The human is not described as a stop on the automatic pipeline. The outline is revised by the system after writing stages.

#### Cited Findings
- “it consists of three key stages: (1) Literature Retrieval (LR) … (2) Structure Planning with Dynamic Outline Evolution (PlanEvo) … (3) CaM Writing.” Figure 1 caption: retrieval, PlanEvo, CaM-Writing, then “Final refinement and table generation are performed after writing.” — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)
- Survey-level set: semantic candidates, citation expansion via Semantic Scholar (references and citations of the top 10), LLM relevance scoring, top 30 papers kept for the outline. Full text from `openAccessPdf`, arXiv ID, or else DOI links. — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)
- SAWC runs subsections that share a stage index in parallel, optionally retrieves more papers, writes, updates memory, and MGSR may merge, delete, rename, reorder, or add remaining outline items. — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)
- “Best-of-N Selection. N candidate drafts are first generated… An LLM then evaluates the candidates and selects the best.” Then “a three-stage refinement”: structure against the skeleton, “citation refinement, where the LLM rewrites the text based on `C_enrich,i`,” then fluency. — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)

#### Inferences
- The human does not stop the documented algorithm between outline and sections. MGSR changes the outline after some sections exist, so the outline is not a frozen human-approved plan.

#### Gaps
- A human approval gate is not described. If the code has one, it was not read.

### How an outline is produced, and whether the human picks among alternatives

#### Takeaway
The model drafts an outline from review-article structures plus titles and abstracts, then the model refines that outline. Later, MGSR edits the unwritten part. The paper does not offer the human a set of outlines.

#### Cited Findings
- Reference-grounded outline: extract outlines from review articles in the retrieved set, combine with titles and abstracts of the other papers, prompt an LLM for `O_0`, then “the initial outline `O_0` is refined by an LLM, obtaining the final outline `O`.” — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)
- A dependency plan marks, per subsection, whether more retrieval is required and whether a table is required. — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)
- MGSR “produces a set of structured revision actions (merge, delete, rename, reorder, add) applied to the remaining outline.” — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)

#### Inferences
- “Alternatives” are internal: N drafts per subsection, and automatic outline edits. The human is not the selector in the paper.

#### Gaps
- The value of N is in a prompt figure that was not copied.

### Where text is grounded

#### Takeaway
Semantic Scholar for metadata, citation expansion, and full-text links (open-access PDF, arXiv, or DOI). Subsection retrieval is optional and triggered by the plan. Indirect citations inside retrieved passages can be traced back through Semantic Scholar reference metadata.

#### Cited Findings
- “Full texts are retrieved based on the access information contained in the Semantic Scholar API metadata. We prioritize the openAccessPdf fields … or arXiv ID when available, and fall back to DOI links otherwise.” — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)
- Citation tracing detects markers such as “[3]” or “(Smith et al., 2020)” in retrieved passages and resolves them with Semantic Scholar reference metadata, limited to the source papers of the top-ranked passages. — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)

#### Inferences
- Grounding is vendor metadata plus whatever full text those links open. A private user library is not the corpus in this method. A missing PDF falls through to a DOI link, and the paper does not state a refuse-to-cite rule for that case.

#### Gaps
- What happens when the DOI page is paywalled is not stated in the extracted method text.

### How a citation enters the draft and what is checked

#### Takeaway
The subsection writer is given enriched context that includes traced citations, writes drafts that cite that context, and a later LLM rewrite (“citation refinement”) rewrites the draft using that same enriched context. Support is not described as a DOI-only existence check.

#### Cited Findings
- “During generation, SurveyGen-I leverages this memory mechanism to maintain coherence across subsections” and the pipeline includes “citation integrity” among the refinement aims in the CaM-Writing introduction. — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)
- “Second, the draft undergoes citation refinement, where the LLM rewrites the text based on `C_enrich,i`.” — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)
- Reference metrics reported in the paper are Number of References, Citation Density, and Recency Ratio, which count coverage and dates. They are evaluation metrics. — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)

#### Inferences
- Citation refinement is another generation pass over the retrieved context. The paper does not say a citation is kept only when a specific sentence is entailed by a specific page.

#### Gaps
- The citation-refinement prompt was not copied from the appendix figures.

### What a checker or rewrite pass may do

#### Takeaway
The three-stage subsection refinement may restructure the draft, rewrite it against the enriched sources, and polish fluency. Best-of-N already discarded the other drafts. MGSR may change headings that are not yet written.

#### Cited Findings
- Structure adjustment, citation refinement, then fluency polish. — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)
- MGSR actions: merge, delete, rename, reorder, add, on the remaining outline. — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)

#### Inferences
- The rewrite may change both sentences and which sources appear, because it rewrites from `C_enrich`. The paper does not forbid adding a citation that was only in the context.

#### Gaps
- No statement was found that the human can reject the refinement.

### What the authors say the tool will not do

#### Takeaway
The paper argues prior systems miss literature and drift across sections, and it presents SurveyGen-I as an automatic generator. A “will not” limit comparable to GPT Researcher’s academic-use disclaimer was not in the extracted pages.

#### Cited Findings
- The introduction says most systems use a fixed local database and static outlines, and that “Citation usage often lacks depth and evidential grounding, with models prone to hallucinations.” SurveyGen-I is offered as the response. — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)

#### Inferences
- The authors do not claim the citation rewrite eliminates unsupported sentences. Their reported reference metrics are coverage, density, and recency.

#### Gaps
- Limitations section was not extracted. Repo license and a human-review warning were not confirmed.

### License, local run, and APIs

#### Takeaway
The paper depends on the Semantic Scholar API and on full-text links, and on an LLM for scoring, outlining, writing, and refinement. License and whether the code runs fully offline were not verified from the repo.

#### Cited Findings
- Semantic Scholar API for references, citations, and full-text URLs. — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)
- “The code is available at https://github.com/SurveyGens/SurveyGen-I.” — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)
- Asset footnote points at arXiv and Semantic Scholar terms. — [SurveyGen-I, IJCNLP 2025](https://aclanthology.org/2025.ijcnlp-long.193.pdf)

#### Inferences
- This is a research codebase that calls external APIs. It is not a hosted writer in the paper.

#### Gaps
- LICENSE file, the LLM name, and local-only mode were not read from the GitHub repo.

## ARIES (edit pattern only)

Out of scope for this section: a full product questionnaire. ARIES is a dataset and experiment code for review-driven edits. The documented pattern is two related tasks, plus a generation prompt that asks for a location and an edit in one response.

### Editing pattern

#### Takeaway
Comment–edit alignment takes a review comment and candidate edits from a before/after paper and labels which edits address the comment. Edit generation takes a comment and the source paper and asks a model to write an author response, a location, and an edit, using placeholders when experiments or facts are missing. The paper calls alignment a stepping stone toward generation. The README runs them as separate scripts. A third discussed task, comment–source alignment, would pick the source paragraph first and then generate, and the paper reports it as a harder experiment rather than the generator they ran.

#### Cited Findings
- “In comment-edit alignment, a model is given a review comment and set of candidate edits derived from a source paper and a revised target paper, and it must align the comment to the edit(s) that are associated with it. In edit generation, a model is given a review comment and a source paper and must generate an edit that addresses the comment, possibly using placeholders for missing information.” — [arXiv:2306.12587](https://arxiv.org/html/2306.12587)
- “The alignment task involves identifying rather than generating appropriate edits; it serves as a stepping stone toward the more challenging generative task.” — [arXiv:2306.12587](https://arxiv.org/html/2306.12587)
- An edit is “a paragraph in the source and its corresponding revised paragraph in the target, where either paragraph (but not both) can be null” for deletions or additions. Alignment input is the comment plus the gold edit list. Generation input is “a comment and the original paper text.” — [arXiv:2306.12587](https://arxiv.org/html/2306.12587)
- Generation prompt (Appendix C.4): “Write a response to the reviewer and an edit (or edits) that could be added somewhere in the paper (or Appendix) to resolve the reviewer’s comment. Above an edit, write the location in the paper where it should be made. … If addressing the comment requires additional experiments or information that you do not have access to, you can use placeholders or fill in reasonable guesses. … write ‘Response:’ before the reviewer response, ‘Location:’ before the edit location(s), and ‘Edit:’ before the edit(s).” They generate with GPT-4. — [arXiv:2306.12587](https://arxiv.org/html/2306.12587)
- “Good comment-source alignment would make it possible to break down the edit generation task into separate location-finding and edit-generation stages.” The paper says this variant is more challenging because the edit text is not given, and they evaluate baselines on it. — [arXiv:2306.12587](https://arxiv.org/html/2306.12587)
- README inference: `BiencoderTransformerAligner.predict_many` scores candidate edits for one comment. Edit generation is `python scripts/generate_edits.py configs/edit_generation_paper.json`. Dataset: ODC-BY 1.0. Code: Apache 2.0. Download via public S3. — [README](https://github.com/allenai/aries/blob/master/README.md)

#### Inferences
- The shipped generator is one prompt that emits a location string and an edit, and it is allowed to guess or leave a placeholder. It is not a pipeline that first runs the aligner and then edits only the aligned span. The aligner needs both the original and the revised paper, so it cannot choose a span in a draft that has no revision yet.
- The human in the dataset is the author who already made the real edit. The generation experiment does not document a human accept/reject step.

#### Gaps
- The full product questions (library grounding, DOI checks, a writing outline) are not part of this repo, and they were not filled in.
- Whether `generate_edits.py` reads the aligner’s predictions was not checked past the README, which presents the two entry points separately.

## XtraGPT (edit pattern only)

Out of scope for this section: a full product questionnaire. XtraGPT documents selected-span revision. “Criteria-guided intent alignment” is how the training pairs were built. It is not a runtime module that finds the span.

### Editing pattern

#### Takeaway
The human supplies a full draft, selects a paragraph, and writes an instruction. The model returns a revised paragraph conditioned on the full paper, the selection, and the instruction. The human reviews it and decides whether to keep it. The model is not asked to find the weak paragraph.

#### Cited Findings
- Task: given draft `T`, paragraph `p` subset of `T`, and instruction `q`, generate `p-hat = Model(p, q, T)`. “`p` is the human-selected span.” — [arXiv:2505.11336](https://arxiv.org/html/2505.11336v4)
- Protocol: “(i) the human author selects a target paragraph `p` subset of `T` and issues a natural-language instruction `q`; (ii) the model returns a revision `p-hat` conditioned on `(T, p, q)`; (iii) the human reviews and integrates `p-hat`, remaining the loop-closer.” “providing `p` is not a task simplification but the interface itself: authors typically know which passage to tighten … rather than asking the model to autonomously locate weaknesses.” — [arXiv:2505.11336](https://arxiv.org/html/2505.11336v4)
- Criteria set `C` is a training bridge from vague instructions to revision types. The inference formula used in the paper is still `P(p-hat | q, T, p)`. — [arXiv:2505.11336](https://arxiv.org/html/2505.11336v4)
- Hugging Face prompt: “Act as an expert model for improving articles.” Output “needs to answer the QUESTION on SELECTED_CONTENT.” “Avoid adding unnecessary length, unrelated details, overclaims, or vague statements.” Tags are `<PAPER_CONTENT>`, `<SELECTED_CONTENT>`, and `<QUESTION>`. Weights are published for 1.5B, 3B, 7B, and 14B. — [XtraGPT-7B model card](https://huggingface.co/Xtra-Computing/XtraGPT-7B); [collection](https://huggingface.co/collections/Xtra-Computing/xtragpt)
- “in every collaborative interaction, the human author maintains overall judgment and intellectual control.” Limitations: ReviseQA is AI/ML top-venue papers, and instruction–revision pairs were generated by an LLM (GPT-4o-mini in the data section), so domain and generator bias are stated limits. — [arXiv:2505.11336](https://arxiv.org/html/2505.11336v4)

#### Inferences
- This is selected-span editing with a human stop after every revision. It does not retrieve sources, and it does not run an aligner over review comments at inference. Alignment in the paper means the training distribution is tied to writing criteria.
- The prompt forbids overclaims and unrelated additions. It does not say the model checks a citation against a PDF.

#### Gaps
- Model-card license and whether a citation inside the selected span may be invented were not copied from the card beyond the overclaim instruction.
- Full writer-pipeline questions were not answered because the assignment limits XtraGPT to this pattern.
