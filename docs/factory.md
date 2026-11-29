# Factory

Claude, ChatGPT, and other commercial AI chatbots can quickly produce a polished and plausible draft paper that at first glance passes the eye test. Those drafts also tend to sound generic, invent or misalign citations, miss new and paywalled papers, and include a lot of filler. Paperful's `factory` command instead produces a rough working draft rigorously grounded in the actual literature. It can spare hours of tedious web-searching and phrase-finding, but it still leaves plenty of critical thinking and hard editing to do.

It gathers as well as writes: it snowballs and fetches into the collection (unless you `--skip-collect`), then keeps a sentence only when it ends with a resolving `[@key]` against a held, retrieved passage. Paywalled articles and grey PDFs (blogs, reports) appear only if they are already on the shelf or collect was admitted/configured to file them. Grounded means passage-tied, not complete and not proven true.

The files it writes are a draft a human revises. They are not a submission.

Contributor mechanics: [Factory verb](developer-factory.md).
