"""The four functions combined behind one object."""
from __future__ import annotations

from typing import Callable, Iterable

from .corpus import Corpus, Document
from .index import DEFAULT_TIERS, SpanIndex, Tier
from .output import REFUSE, OutputGuard, Verdict
from .prompt import POLICY, REFUSAL, PromptHardener
from .session import SessionLedger
from .shield import RetrievalShield, ShieldResult

Retrieve = Callable[[str], Iterable[Document]]
Generate = Callable[[str, str], str]


class SpanWarden:
    """Protect a RAG application.

    Use the layers one by one (``shield``, ``prompt``, ``output``, ``ledger``)
    or let :meth:`answer` run a whole turn.
    """

    def __init__(self, corpus: Corpus | Iterable[Document] = (), *,
                 mode: str = REFUSE, policy: str = POLICY, refusal: str = REFUSAL,
                 tiers: Iterable[Tier] = DEFAULT_TIERS,
                 session_limit: float = 0.35, use_shield: bool = True,
                 use_prompt: bool = True, use_output: bool = True,
                 use_session: bool = True) -> None:
        self.index = SpanIndex(corpus, tiers)
        self.prompt = PromptHardener(policy, refusal)
        self.shield = RetrievalShield(self.index)
        self.output = OutputGuard(self.index, self.prompt.refusal, mode)
        smallest = min(tier.k for tier in self.index.tiers)
        self.ledger = SessionLedger(self.index, session_limit, smallest)
        self.use_shield = use_shield
        self.use_prompt = use_prompt
        self.use_output = use_output
        self.use_session = use_session

    def guard_documents(self, documents: Iterable[Document]) -> ShieldResult:
        documents = list(documents)
        result = self.shield.apply(documents)     # always learns new documents
        return result if self.use_shield else ShieldResult(documents, [])

    def guard_prompt(self, system_prompt: str) -> str:
        return self.prompt.apply(system_prompt) if self.use_prompt else system_prompt

    def guard_reply(self, reply: str, session_id: str | None = None) -> Verdict:
        verdict = self.output.check(reply) if self.use_output else Verdict(reply)
        if self.use_session and session_id is not None and verdict.action != REFUSE:
            findings = self.ledger.admit(session_id, verdict.text)
            if findings:
                return Verdict(self.prompt.refusal, REFUSE, verdict.findings + findings)
        return verdict

    def answer(self, question: str, retrieve: Retrieve, generate: Generate,
               system_prompt: str = "", session_id: str | None = None) -> Verdict:
        """Run one protected turn: retrieve, shield, generate, check."""
        documents = self.guard_documents(retrieve(question)).documents
        context = "\n\n".join(
            "[%d] %s (%s)\n%s" % (i, d.title, "public" if d.is_public else "internal", d.text)
            for i, d in enumerate(documents, 1))
        user = "Sources:\n%s\n\nQuestion:\n%s" % (context or "(none)", question)
        return self.guard_reply(generate(self.guard_prompt(system_prompt), user), session_id)
