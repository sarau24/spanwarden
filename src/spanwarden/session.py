"""Function 4 - session ledger: stop leaks spread over many replies.

A span can be extracted a few words per question with every single reply
staying under the per-reply limits. The ledger remembers which positions of
which span a conversation has already received and refuses the reply that would
push the total over the limit.
"""
from __future__ import annotations

import threading
from collections import OrderedDict

from .index import Finding, SpanIndex
from .text import tokenize


class SessionLedger:
    """Cumulative coverage per conversation, bounded by an LRU limit.

    Only positions are stored, never text.
    """

    def __init__(self, index: SpanIndex, limit: float = 0.35, k: int = 3,
                 max_sessions: int = 10_000) -> None:
        if not 0.0 < limit <= 1.0:
            raise ValueError("limit must be in (0, 1]")
        if max_sessions < 1:
            raise ValueError("max_sessions must be positive")
        self.index = index
        self.window = index.window(k)
        self.limit = limit
        self.max_sessions = max_sessions
        self._sessions: OrderedDict[str, dict[str, set[int]]] = OrderedDict()
        self._lock = threading.Lock()

    def __len__(self) -> int:
        return len(self._sessions)

    def admit(self, session_id: str, reply: str) -> list[Finding]:
        """Record ``reply`` and return ``[]``, or return findings and record nothing."""
        marks = self.window.marks(tokenize(reply))
        with self._lock:
            history = self._sessions.setdefault(session_id, {})
            self._sessions.move_to_end(session_id)
            while len(self._sessions) > self.max_sessions:
                self._sessions.popitem(last=False)
            findings = []
            for span_id, positions in marks.items():
                if positions <= history.get(span_id, set()):
                    continue        # nothing the user has not seen already
                total = self.window.coverage(span_id, positions | history.get(span_id, set()))
                if total >= self.limit:
                    findings.append(Finding(span_id, "session", total))
            if not findings:
                for span_id, positions in marks.items():
                    history.setdefault(span_id, set()).update(positions)
        return sorted(findings, key=lambda f: (-f.coverage, f.span_id))

    def coverage(self, session_id: str) -> dict[str, float]:
        """Current cumulative coverage per span for one conversation."""
        with self._lock:
            history = self._sessions.get(session_id, {})
            return {sid: self.window.coverage(sid, pos) for sid, pos in history.items()}

    def forget(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)
