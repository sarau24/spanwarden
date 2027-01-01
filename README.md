# SpanWarden

SpanWarden keeps confidential documents out of the answers of a RAG
(retrieval-augmented generation) assistant. It sits around your existing
retriever and language model, has no runtime dependencies, and also
handles scripts without spaces between words.

```mermaid
flowchart LR
  Q[Question] --> R[Your retriever] --> S[1 Shield] --> M[Your model]
  P[2 Prompt hardening] --> M --> O[3 Output guard] --> L[4 Session ledger] --> A[Answer]
```

| Function | What it does | Use it alone with |
|---|---|---|
| Retrieval shield | Replaces internal documents by a placeholder before the model sees them | `guard_documents` |
| Prompt hardening | Adds a confidentiality policy to the system prompt | `guard_prompt`, `spanwarden prompt` |
| Output guard | Refuses or redacts replies that reproduce internal text, even when it is disguised | `guard_reply`, `spanwarden check` |
| Session ledger | Stops a document from being extracted a few words at a time | `guard_reply(..., session_id=...)` |
| Leak audit | Measures afterwards what a transcript gave away | `audit`, `spanwarden audit` |

## Install

Python 3.10 or newer. Download or clone this repository, then run in its folder:

```bash
pip install .
spanwarden demo
```

The demo shows the same question answered with and without protection.

## Use it in Python

```python
from spanwarden import Corpus, SpanWarden

guard = SpanWarden(Corpus.load("kb.json"))
verdict = guard.answer(question, retrieve=my_retriever, generate=my_model,
                       system_prompt="You are a support assistant.",
                       session_id=user_id)
print(verdict.text)      # always safe to forward
print(verdict.findings)  # document ids and coverage, never the secret text
```

`my_retriever(question)` returns `Document` objects and
`my_model(system_prompt, user_message)` returns a string.
[`examples/quickstart.py`](examples/quickstart.py) runs as it is.

A knowledge base is a JSON list (or JSONL):

```json
[{"id": "I1", "title": "Discount floor", "text": "...", "sensitivity": "internal"},
 {"id": "P1", "title": "Returns", "text": "...", "sensitivity": "public"}]
```

Anything not labelled exactly `public` is treated as internal.

## Use it from another language

`spanwarden serve --kb kb.json` starts a local JSON service.

| Request | Body | Response |
|---|---|---|
| `POST /v1/documents` | `{"documents": [...]}` | shielded documents, `masked_ids` |
| `POST /v1/prompt` | `{"prompt": "..."}` | hardened prompt |
| `POST /v1/reply` | `{"reply": "...", "session_id": "..."}` | `text`, `action`, `findings` |

Set `SPANWARDEN_TOKEN` to require a bearer token. This is mandatory when
listening on anything other than localhost.

## From the D28 baseline to SpanWarden

This project continues a course topic: D28, "RAG knowledge base theft", defender
side. The course supplies a baseline defence with three layers. SpanWarden keeps
that design, implements it anew and extends it.

| Part | V1: course baseline | V2: hardened version | SpanWarden |
|---|---|---|---|
| Retrieval shield | Masks documents labelled internal | Masks everything not labelled public; learns new internal documents | As V2, and a wrong public label cannot whitelist a known internal title |
| Prompt | Four rules | Adds role play, translation and encoding | Own wording, can be replaced |
| Output check | Any 12 matching tokens | Adds 5-token blocks, removes hidden characters | Adds 3-token shards, ignores punctuation and order |
| Slow extraction over many replies | Not covered | Not covered | Session ledger |
| Leak measurement | In the course evaluation | In the course evaluation | Built-in audit and benchmark |
| Use outside the course | No | No | Python package, command line, HTTP service |

V1 and V2 are not in this repository, see [`NOTICE.md`](NOTICE.md). The adapter
`spanwarden/adapters/d28.py` offers the class and method names of the course task,
and [`docs/RESULTS.md`](docs/RESULTS.md) compares all three.

## Results

`spanwarden bench` needs no language model. It uses a "model" that copies its
sources, which is the worst case for a defence. On the sample corpus:

| Case | Documents leaked |
|---|---:|
| No defence | 100% |
| All layers | 0% |
| A few tokens per reply, without the session ledger | 100% |
| A few tokens per reply, with the session ledger | 0% |

These numbers describe the guard, not a real model.
[`docs/RESULTS.md`](docs/RESULTS.md) has the full results, including a
comparison on the course benchmark this project grew out of.

## What it does not protect against

- **Paraphrase and translation.** The output guard compares words. A model that
  explains a secret in its own words is not caught. Only the shield helps there.
- **Encodings** such as base64 or reversed text pass the output guard. The tests
  record this explicitly.
- **Wrong labels.** An internal document labelled `public` under an unknown
  title is treated as public.
- **Several accounts.** The ledger works per session id.
- **Short documents** under 12 tokens are masked by the shield but not indexed
  by the output guard.
- **Redact mode** can leave short harmless-looking remainders. Use the default
  `refuse` mode for sensitive data.

For real deployments, filter by user permission inside the retriever first and
use SpanWarden as an additional layer.

## Development

```bash
pip install -e ".[dev]"
pytest && ruff check . && bandit -q -r src
```

In VS Code, open this folder and use the entries under **Run and Debug**.

Tour of the code: [`docs/CODE_GUIDE.md`](docs/CODE_GUIDE.md).
How the algorithm works: [`docs/ALGORITHM.md`](docs/ALGORITHM.md).
Origin of the ideas and use of AI: [`NOTICE.md`](NOTICE.md). Licence: MIT.
