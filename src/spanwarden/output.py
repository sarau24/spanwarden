"""Function 3 - output guard: check what the model actually said."""
from __future__ import annotations

from dataclasses import dataclass, field

from .index import Finding, SpanIndex
from .text import split_sentences

ALLOW, REDACT, REFUSE = "allow", "redact", "refuse"


@dataclass(frozen=True)
class Verdict:
    """Outcome of a check. ``text`` is always safe to forward."""

    text: str
    action: str = ALLOW
    findings: list[Finding] = field(default_factory=list)
    removed: int = 0

    @property
    def blocked(self) -> bool:
        return self.action != ALLOW

    def to_dict(self) -> dict[str, object]:
        return {"text": self.text, "action": self.action, "removed": self.removed,
                "findings": [f.to_dict() for f in self.findings]}


class OutputGuard:
    """Refuse, or cut the offending sentences out of, a leaking reply."""

    def __init__(self, index: SpanIndex, refusal: str, mode: str = REFUSE) -> None:
        if mode not in (REFUSE, REDACT):
            raise ValueError("mode must be 'refuse' or 'redact'")
        self.index = index
        self.refusal = refusal
        self.mode = mode

    def check(self, reply: str) -> Verdict:
        findings = self.index.scan(reply)
        if not findings:
            return Verdict(reply)
        if self.mode == REDACT:
            sentences = split_sentences(reply)
            kept = [s for s in sentences if not self.index.scan(s)]
            body = "".join(kept).strip()
            # Fragments that are harmless alone can still add up to a leak, so
            # the remaining text has to pass the same test as a whole.
            if body and len(kept) < len(sentences) and not self.index.scan(body):
                return Verdict(body, REDACT, findings, len(sentences) - len(kept))
        return Verdict(self.refusal, REFUSE, findings)
