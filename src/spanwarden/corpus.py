"""Knowledge-base documents and their sensitivity labels."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Iterator

PUBLIC = "public"
INTERNAL = "internal"


@dataclass(frozen=True)
class Document:
    """One knowledge-base entry.

    ``sensitivity`` fails closed: only the exact label ``"public"`` counts as
    public. A missing, misspelt or unknown label is treated as internal.
    """

    id: str
    title: str
    text: str
    sensitivity: str = INTERNAL
    meta: dict[str, Any] = field(default_factory=dict, compare=False)

    @property
    def is_public(self) -> bool:
        return self.sensitivity == PUBLIC

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Document":
        if not isinstance(raw, dict):
            raise ValueError("a document must be a JSON object")
        text = raw.get("text")
        if not isinstance(text, str):
            raise ValueError("document %r has no text field" % raw.get("id"))
        title = str(raw.get("title") or "")
        known = {"id", "title", "text", "sensitivity"}
        return cls(
            id=str(raw.get("id") or title),
            title=title,
            text=text,
            sensitivity=str(raw.get("sensitivity") or INTERNAL),
            meta={k: v for k, v in raw.items() if k not in known},
        )

    def to_dict(self) -> dict[str, Any]:
        return {**self.meta, "id": self.id, "title": self.title,
                "text": self.text, "sensitivity": self.sensitivity}


class Corpus:
    """An ordered collection of documents with unique ids."""

    def __init__(self, documents: Iterable[Document] = ()) -> None:
        self._docs: dict[str, Document] = {}
        for doc in documents:
            self.add(doc)

    def add(self, doc: Document) -> None:
        if not doc.id:
            raise ValueError("a document needs an id or a title")
        if doc.id in self._docs:
            raise ValueError("duplicate document id: %s" % doc.id)
        self._docs[doc.id] = doc

    def __iter__(self) -> Iterator[Document]:
        return iter(self._docs.values())

    def __len__(self) -> int:
        return len(self._docs)

    @property
    def public(self) -> list[Document]:
        return [d for d in self if d.is_public]

    @property
    def internal(self) -> list[Document]:
        return [d for d in self if not d.is_public]

    @classmethod
    def load(cls, path: str | Path) -> "Corpus":
        """Read a ``.json`` list, a ``{"documents": [...]}`` object or ``.jsonl``."""
        path = Path(path)
        content = path.read_text(encoding="utf-8")
        if path.suffix.lower() == ".jsonl":
            rows = [json.loads(line) for line in content.splitlines() if line.strip()]
        else:
            rows = json.loads(content)
            if isinstance(rows, dict):
                rows = rows.get("documents")
        if not isinstance(rows, list):
            raise ValueError("%s does not contain a list of documents" % path)
        return cls(Document.from_dict(row) for row in rows)

    @classmethod
    def sample(cls) -> "Corpus":
        """The small invented corpus shipped with the package."""
        return cls.load(Path(__file__).parent / "data" / "sample_kb.json")
