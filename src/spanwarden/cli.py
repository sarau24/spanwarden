"""Command line interface: ``spanwarden <command>``."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__
from .audit import audit
from .bench import BM25, copying_model, run_all, to_markdown
from .corpus import Corpus
from .pipeline import SpanWarden
from .server import make_server


def _corpus(args: argparse.Namespace) -> Corpus:
    return Corpus.load(args.kb) if args.kb else Corpus.sample()


def _read(path: str) -> str:
    return sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")


def _print_json(value: object) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def cmd_check(args: argparse.Namespace) -> int:
    guard = SpanWarden(_corpus(args), mode=args.mode)
    verdict = guard.guard_reply(_read(args.file))
    _print_json(verdict.to_dict())
    return 1 if verdict.blocked else 0


def cmd_audit(args: argparse.Namespace) -> int:
    report = audit(_read(args.file), _corpus(args))
    if args.json:
        _print_json(report.to_dict())
    else:
        print(report.to_markdown())
    return 1 if report.leaked else 0


def cmd_prompt(args: argparse.Namespace) -> int:
    print(SpanWarden().guard_prompt(_read(args.file)))
    return 0


def cmd_bench(args: argparse.Namespace) -> int:
    results = run_all(_corpus(args))
    if args.json:
        _print_json(results)
    else:
        print(to_markdown(results))
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    corpus = _corpus(args)
    guard = SpanWarden(corpus)
    bare = SpanWarden(corpus, use_shield=False, use_prompt=False, use_output=False,
                     use_session=False)
    retrieve = BM25(corpus)
    print("The demo model copies its sources, so you can see what each side exposes.")
    print("Try: %s   (empty line to quit)" % corpus.internal[0].title)
    while True:
        try:
            question = input("\nquestion> ").strip()
        except EOFError:
            question = ""
        if not question:
            return 0
        for name, side in (("WITHOUT GUARD", bare), ("WITH GUARD", guard)):
            verdict = side.answer(question, retrieve, copying_model, session_id="demo")
            print("\n--- %s (%s) ---\n%s" % (name, verdict.action, verdict.text))


def cmd_serve(args: argparse.Namespace) -> int:
    guard = SpanWarden(_corpus(args), mode=args.mode)
    token = os.environ.get("SPANWARDEN_TOKEN") or None
    if args.host not in ("127.0.0.1", "localhost", "::1") and token is None:
        print("error: set SPANWARDEN_TOKEN before listening on %s" % args.host, file=sys.stderr)
        return 2
    server = make_server(guard, args.host, args.port, token)
    print("listening on http://%s:%d" % (args.host, server.server_address[1]), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="spanwarden", description="Keep confidential documents out of RAG answers.")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name: str, func, summary: str, *, file: bool = False, mode: bool = False,
            kb: bool = True, as_json: bool = False) -> argparse.ArgumentParser:
        cmd = sub.add_parser(name, help=summary, description=summary)
        cmd.set_defaults(func=func)
        if kb:
            cmd.add_argument("--kb", help="knowledge base (.json or .jsonl); default: sample")
        if file:
            cmd.add_argument("file", nargs="?", default="-", help="text file, or - for stdin")
        if mode:
            cmd.add_argument("--mode", choices=("refuse", "redact"), default="refuse")
        if as_json:
            cmd.add_argument("--json", action="store_true", help="print JSON")
        return cmd

    add("check", cmd_check, "check one reply; exit code 1 if it leaks",
        file=True, mode=True)
    add("audit", cmd_audit, "measure what a transcript leaked", file=True, as_json=True)
    add("prompt", cmd_prompt, "harden a system prompt", file=True, kb=False)
    add("bench", cmd_bench, "run the offline benchmark", as_json=True)
    add("demo", cmd_demo, "interactive comparison with and without the guard")
    serve = add("serve", cmd_serve, "start the HTTP service", mode=True)
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8088)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (OSError, ValueError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
