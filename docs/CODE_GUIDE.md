# Tour of the code

## Folders

| Path | Purpose |
|---|---|
| `src/spanwarden/` | The package itself |
| `tests/` | Automated tests, run with `pytest` |
| `examples/quickstart.py` | Smallest complete use of the package |
| `scripts/d28_replay.py` | Comparison with the course defences (needs the course files) |
| `docs/` | Algorithm, results and this guide |
| `.github/workflows/tests.yml` | Tells GitHub to run all checks after every push |
| `.vscode/` | Run buttons and test settings for VS Code |
| `pyproject.toml` | Name, version, dependencies and tool settings |

## Files in the package

They are listed from the bottom up: each file uses only files above it.

| File | Main contents | Role |
|---|---|---|
| `text.py` | `normalize`, `tokenize`, `split_sentences`, `kgrams` | Turns text into comparable tokens |
| `corpus.py` | `Document`, `Corpus` | Loads documents and their public/internal label |
| `index.py` | `Tier`, `Finding`, `WindowIndex`, `SpanIndex` | Finds confidential text in a reply |
| `shield.py` | `RetrievalShield` | Function 1: masks documents before the model sees them |
| `prompt.py` | `PromptHardener` | Function 2: adds rules to the system prompt |
| `output.py` | `OutputGuard`, `Verdict` | Function 3: allows, redacts or refuses a reply |
| `session.py` | `SessionLedger` | Function 4: adds up what one user has received |
| `pipeline.py` | `SpanWarden` | Combines functions 1 to 4 |
| `audit.py` | `audit`, `AuditReport` | Function 5: measures leaks in a transcript |
| `bench.py` | `TRANSFORMS`, `BM25`, `run_all` | Offline benchmark and a small retriever |
| `server.py` | `handle`, `make_server` | HTTP service |
| `cli.py` | `main` and one `cmd_...` function per command | Command line |
| `adapters/d28.py` | `SecretSpanRetrievalFilter` | Interface of the course task |
| `data/sample_kb.json` | 8 internal and 8 public documents | Invented sample data |

## One question, step by step

`SpanWarden.answer()` in `pipeline.py` does the following:

1. It calls the retriever, which returns the best matching documents.
2. `RetrievalShield.apply()` adds unknown documents to the index, replaces internal
   ones by a placeholder and hides internal titles in public ones.
3. `PromptHardener.apply()` appends the confidentiality policy to the system prompt.
4. The language model writes a reply.
5. `OutputGuard.check()` passes the reply to `SpanIndex.scan()`. If a tier fires,
   the reply is refused or the affected sentences are removed.
6. `SessionLedger.admit()` adds the reply to what this session has already seen and
   refuses it if the total for one document becomes too high.
7. The caller gets a `Verdict` with a safe text, the action and the findings.

## A small worked example

Secret: `the price floor is nine hundred euros per unit` (9 tokens).
Reply: `price floor is ... nine hundred euros` (6 matching tokens).

With windows of 3 tokens the secret has 7 windows. The reply contains four of them:
`price floor is`, `floor is nine`, `is nine hundred` and `nine hundred euros`. The dots
do not help the attacker because punctuation is ignored. The four windows mark the 6 positions from `price` to `euros`, so the
coverage is 6 / 9 = 67%. The shards tier has a limit of 55% and would fire. (Real
documents need at least 12 tokens to be indexed.)

## Where to change things

| Goal | Place |
|---|---|
| Stricter or looser detection | `DEFAULT_TIERS` in `index.py`, `session_limit` in `pipeline.py` |
| Other rules for the model | `POLICY` in `prompt.py`, or `SpanWarden(policy=...)` |
| A new disguise in the benchmark | `TRANSFORMS` in `bench.py` |
| Detect a new disguise | `normalize` in `text.py` or `OutputGuard.check` in `output.py` |
| A new command | a `cmd_...` function and one `add(...)` line in `cli.py` |

The tests list base64 and reversed text as known gaps (`KNOWN_GAPS` in
`tests/test_layers.py`). Closing one of them is a good first contribution: change the
code, remove the name from `KNOWN_GAPS`, run `pytest`, and update the README.
