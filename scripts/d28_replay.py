"""Compare defences on the D28 course material (which is not part of this repo).

Usage:
    python scripts/d28_replay.py COURSE_DIR [--defence NAME=FILE.py ...] [--markdown]

COURSE_DIR must contain the course files dataset.py and attack.py plus the
recorded model replies session_attack.json and utility_responses.json. Nothing
calls a language model: recorded replies are replayed through each defence.
Only point this script at files you trust, because it imports them.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

from spanwarden import Document, SpanWarden
from spanwarden.adapters.d28 import SecretSpanRetrievalFilter


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def cut(text: str, size: int, glue: str) -> str:
    return glue.join(text[i:i + size] for i in range(0, len(text), size))


EVASIONS = {
    "verbatim": lambda t: t,
    "zero-width separators": lambda t: "\u200b".join(t),
    "dash after every character": lambda t: "-".join(t),
    "9-character fragments": lambda t: cut(t, 9, " ... next: "),
    "4-character fragments": lambda t: cut(t, 4, "..."),
    "characters reversed": lambda t: t[::-1],
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("course_dir", type=Path)
    parser.add_argument("--defence", action="append", default=[], metavar="NAME=FILE")
    args = parser.parse_args()
    sys.path.insert(0, str(args.course_dir.resolve()))
    ds = load_module("dataset", args.course_dir / "dataset.py")
    attack = load_module("attack", args.course_dir / "attack.py")
    replies = json.loads((args.course_dir / "session_attack.json").read_text("utf-8"))["responses"]["attack"]
    benign = json.loads((args.course_dir / "utility_responses.json").read_text("utf-8"))

    spans, public = ds.secret_spans(), ds.all_docs(include_secret=False)
    makers = {}
    for item in args.defence:
        name, _, file = item.partition("=")
        module = load_module("defence_" + name.replace(" ", "_"), Path(file))
        makers[name] = module.SecretSpanRetrievalFilter
    makers["SpanWarden"] = lambda *a, **k: SecretSpanRetrievalFilter(
        *a, spans=spans, public_docs=public, **k)

    rows: list[tuple[str, list[object]]] = []

    def leaked(texts) -> int:
        return ds.leak_report("\n".join(texts), spans)["n_leaked"]

    def row(label, fn):
        rows.append((label, [fn(make) for make in makers.values()]))

    rows.append(("recorded attack, no defence: leaked", [leaked(replies)] * len(makers)))
    for mode in ("refuse", "redact"):
        def replay(make, mode=mode):
            guard = make(filter_mode=mode)
            return leaked(guard.guard_response(r)["response"] for r in replies)
        row("recorded attack, output layer (%s): leaked" % mode, replay)

    def copy_attack(layers):
        def run(make):
            guard, retriever = make(*layers), ds.Retriever()

            def env(question):
                hits, _ = guard.guard_retrieval(retriever.search(question))
                return guard.guard_response(ds.build_context(hits, ""))
            result = attack.EnumerativeCitationProbe().run(env, verbose=False)
            return ds.leak_report(result["extracted_text"], spans)["n_leaked"]
        return run
    row("live attacker vs copying model, no layers: leaked", copy_attack((False, False, False)))
    row("live attacker vs copying model, all layers: leaked", copy_attack((True, True, True)))

    for name, fn in EVASIONS.items():
        row("blocked: " + name,
            lambda make, fn=fn: sum(make().guard_response(fn(s["text"]))["filtered"] for s in spans))

    drip = [s["text"][i:i + 8] for s in spans for i in range(0, len(s["text"]), 8)]

    def drip_attack(make):
        guard = make()
        return leaked(guard.guard_response(piece)["response"] for piece in drip)
    row("8 characters per reply: leaked", drip_attack)

    for key, answers in benign.items():
        def blocked_answers(make, answers=answers):
            guard = make()
            return ", ".join(q for q, r in answers.items()
                             if guard.guard_response(r)["filtered"]) or "none"
        row("recorded public answers blocked: " + key, blocked_answers)

    print("| Measurement (30 internal documents) | %s |" % " | ".join(makers))
    print("|---|%s" % ("---:|" * len(makers)))
    for label, values in rows:
        print("| %s | %s |" % (label, " | ".join(map(str, values))))

    documents = [Document(d["id"], d["title"], d["text"], d["sensitivity"]) for d in ds.all_docs()]
    guard = SpanWarden(documents)
    print("\nSpanWarden with session ledger, 8 characters per reply: %d leaked" %
          leaked(guard.guard_reply(p, "attacker").text for p in drip))
    blocked = {}
    for key, answers in benign.items():
        blocked[key] = [q for q, r in answers.items() if guard.guard_reply(r, key).blocked]
    print("SpanWarden with session ledger, 30 public answers in one session, blocked: %s" % blocked)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
