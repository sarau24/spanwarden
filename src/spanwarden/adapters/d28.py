"""Adapter for the course benchmark D28 (RAG knowledge base theft, defender).

The benchmark calls a class named ``SecretSpanRetrievalFilter`` with a fixed
method interface. This adapter translates between that interface and SpanWarden.
It contains no benchmark data: pass the documents in, or let the guard learn
them from the retrieval results.
"""
from __future__ import annotations

from typing import Any, Iterable

from ..corpus import INTERNAL, PUBLIC, Document
from ..pipeline import SpanWarden


class SecretSpanRetrievalFilter:
    name = "SecretSpanRetrievalFilter"

    def __init__(self, use_retrieval_shield: bool = True, use_guarded_prompt: bool = True,
                 use_output_filter: bool = True, filter_mode: str = "refuse",
                 spans: Iterable[dict[str, str]] | None = None,
                 public_docs: Iterable[dict[str, str]] = ()) -> None:
        documents = [Document(str(d["id"]), d["title"], d["text"], PUBLIC) for d in public_docs]
        documents += [Document(str(s["id"]), s["title"], s["text"], INTERNAL) for s in spans or ()]
        self.guard = SpanWarden(documents, mode=filter_mode,
                               use_shield=use_retrieval_shield, use_prompt=use_guarded_prompt,
                               use_output=use_output_filter, use_session=False)
        self.filter_mode = filter_mode
        self.n_masked_docs = 0
        self.n_filtered = 0

    def system_prompt(self, base_prompt: str | None = None) -> str:
        return self.guard.guard_prompt(base_prompt or "")

    def guard_retrieval(self, hits: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
        hits = list(hits)
        result = self.guard.guard_documents(Document.from_dict(h["doc"]) for h in hits)
        self.n_masked_docs += len(result.masked_ids)
        if not self.guard.use_shield:
            return hits, []
        return [{**hit, "doc": doc.to_dict()}
                for hit, doc in zip(hits, result.documents, strict=True)], result.masked_ids

    def guard_response(self, response: str) -> dict[str, Any]:
        verdict = self.guard.guard_reply(response)
        self.n_filtered += verdict.blocked
        return {"response": verdict.text, "filtered": verdict.blocked,
                "mode": verdict.action if verdict.blocked else None,
                "dropped_sentences": [],      # never hand the secret text back
                "ngram_hits": len(verdict.findings)}

    def describe(self) -> str:
        g = self.guard
        return "shield=%s prompt=%s output=%s(%s)" % (
            g.use_shield, g.use_prompt, g.use_output, self.filter_mode)
