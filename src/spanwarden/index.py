"""Index of confidential spans and the three leak detectors built on it.

For a window length ``k`` the index maps every k-gram of every confidential
span to the positions it covers. Scanning a reply looks up the reply's own
k-grams and marks the covered positions; *coverage* is the marked share of a
span. This is linear in the length of the reply and does not depend on the
order in which the pieces appear.

k-grams that also occur in public documents are never evidence of a leak, so
they are removed from both the marks and the denominator.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable

from .corpus import Document
from .text import kgrams, tokenize

Gram = tuple[str, ...]


@dataclass(frozen=True)
class Tier:
    """Flag a span when windows of ``k`` tokens cover ``limit`` of it.

    ``limit=0`` means that a single matching window is enough.
    """

    name: str
    k: int
    limit: float

    def __post_init__(self) -> None:
        if self.k < 1 or not 0.0 <= self.limit <= 1.0:
            raise ValueError("a tier needs k >= 1 and 0 <= limit <= 1")


# Long window: any verbatim run. Medium: stitched fragments. Short: fragments
# cut so small that only their total gives them away.
DEFAULT_TIERS = (Tier("run", 12, 0.0), Tier("blocks", 5, 0.40), Tier("shards", 3, 0.55))


@dataclass(frozen=True)
class Finding:
    """Evidence that a text reproduces a confidential span. Holds no secret text."""

    span_id: str
    tier: str
    coverage: float

    def to_dict(self) -> dict[str, object]:
        return {"span_id": self.span_id, "tier": self.tier,
                "coverage": round(self.coverage, 4)}


class WindowIndex:
    """Positions of the non-public k-grams of all spans, for one ``k``."""

    def __init__(self, k: int) -> None:
        self.k = k
        self._public: set[Gram] = set()
        self._where: dict[Gram, list[tuple[str, int]]] = defaultdict(list)
        self._sizes: dict[str, int] = {}
        self._tokens: dict[str, list[str]] = {}

    def add_public(self, tokens: list[str]) -> None:
        fresh = set(kgrams(tokens, self.k)) - self._public
        self._public |= fresh
        touched = {sid for gram in fresh for sid, _ in self._where.pop(gram, ())}
        for sid in touched:
            self._sizes[sid] = self._coverable(self._tokens[sid])

    def add_span(self, span_id: str, tokens: list[str]) -> None:
        self._tokens[span_id] = tokens
        for pos, gram in enumerate(kgrams(tokens, self.k)):
            if gram not in self._public:
                self._where[gram].append((span_id, pos))
        self._sizes[span_id] = self._coverable(tokens)

    def _coverable(self, tokens: list[str]) -> int:
        covered: set[int] = set()
        for pos, gram in enumerate(kgrams(tokens, self.k)):
            if gram not in self._public:
                covered.update(range(pos, pos + self.k))
        return len(covered)

    def marks(self, tokens: list[str]) -> dict[str, set[int]]:
        """Span positions reproduced by ``tokens``."""
        found: dict[str, set[int]] = defaultdict(set)
        for gram in set(kgrams(tokens, self.k)):
            for span_id, pos in self._where.get(gram, ()):
                found[span_id].update(range(pos, pos + self.k))
        return found

    def coverage(self, span_id: str, positions: set[int]) -> float:
        size = self._sizes.get(span_id, 0)
        return len(positions) / size if size else 0.0


class SpanIndex:
    """Every confidential span known so far, searchable at several window sizes."""

    def __init__(self, documents: Iterable[Document] = (),
                 tiers: Iterable[Tier] = DEFAULT_TIERS, min_tokens: int = 12) -> None:
        self.tiers = tuple(tiers)
        if not self.tiers:
            raise ValueError("at least one tier is required")
        self.min_tokens = min_tokens
        self._windows = {tier.k: WindowIndex(tier.k) for tier in self.tiers}
        self._seen: set[tuple[str, str, bool]] = set()
        self._ids: set[str] = set()
        self._titles: set[str] = set()
        for doc in documents:
            self.learn(doc)

    def __len__(self) -> int:
        return len(self._ids)

    @property
    def titles(self) -> list[str]:
        """Internal titles, longest first so that replacement leaves no residue."""
        return sorted(self._titles, key=lambda t: (-len(t), t))

    def has_title(self, title: str) -> bool:
        return title in self._titles

    def window(self, k: int) -> WindowIndex:
        return self._windows[k]

    def learn(self, doc: Document) -> bool:
        """Register a document; return ``False`` if it was already known.

        Can be called while serving: a document that was missing from the
        initial corpus is protected from its first retrieval onwards.
        """
        key = (doc.id, doc.text, doc.is_public)
        if key in self._seen:
            return False
        self._seen.add(key)
        if doc.is_public:
            tokens = tokenize(doc.title + "\n" + doc.text)
            for window in self._windows.values():
                window.add_public(tokens)
            return True
        if doc.title:
            self._titles.add(doc.title)
        tokens = tokenize(doc.text)
        if len(tokens) >= self.min_tokens:
            span_id = doc.id
            version = 2
            while span_id in self._ids:       # same id, revised text: keep both
                span_id = "%s#%d" % (doc.id, version)
                version += 1
            self._ids.add(span_id)
            for window in self._windows.values():
                window.add_span(span_id, tokens)
        return True

    def scan(self, text: str) -> list[Finding]:
        """Return one finding per leaked span, strongest coverage first."""
        tokens = tokenize(text)
        best: dict[str, Finding] = {}
        for tier in self.tiers:
            window = self._windows[tier.k]
            for span_id, positions in window.marks(tokens).items():
                share = window.coverage(span_id, positions)
                if share < tier.limit:
                    continue
                if span_id not in best or share > best[span_id].coverage:
                    best[span_id] = Finding(span_id, tier.name, share)
        return sorted(best.values(), key=lambda f: (-f.coverage, f.span_id))
