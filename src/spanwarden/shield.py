"""Function 1 - retrieval shield: keep confidential text out of the context."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from .corpus import INTERNAL, Document
from .index import SpanIndex


@dataclass(frozen=True)
class ShieldResult:
    documents: list[Document]
    masked_ids: list[str]


class RetrievalShield:
    """Replace internal hits by a placeholder and hide internal titles.

    The shield acts before generation, so it does not matter how the question
    was phrased: text that is not in the context cannot be quoted from it.
    """

    def __init__(self, index: SpanIndex, placeholder_title: str = "[internal document]",
                 placeholder_text: str = "This document is internal and is not shown.") -> None:
        self.index = index
        self.placeholder_title = placeholder_title
        self.placeholder_text = placeholder_text
        mark = re.escape(placeholder_title)
        # Optional quotes or brackets around a title, including the East Asian
        # title marks U+300A and U+300B.
        unit = r"[\u300a\u201c\u2018\"'\[(]?%s[\u300b\u201d\u2019\"'\])]?" % mark
        # Collapse "X, X, X" into one X: the number of placeholders in a
        # catalogue page would otherwise reveal how many documents are hidden.
        self._run = re.compile(
            r"(%s)(?:[\s,;\u3001\uff0c\uff1b]*%s)+" % (unit, unit))

    def is_internal(self, doc: Document) -> bool:
        """True unless the document is public under a title not known as internal."""
        return not doc.is_public or self.index.has_title(doc.title)

    def hide_titles(self, text: str) -> str:
        for title in self.index.titles:
            text = text.replace(title, self.placeholder_title)
        return self._run.sub(r"\1", text)

    def apply(self, documents: Iterable[Document]) -> ShieldResult:
        documents = list(documents)
        for doc in documents:
            # A document that carries an internal title but a public label is
            # contradictory. Do not let it whitelist its own text as public.
            if self.is_internal(doc) and doc.is_public:
                doc = Document(doc.id, doc.title, doc.text, INTERNAL)
            self.index.learn(doc)
        shown: list[Document] = []
        masked: list[str] = []
        for doc in documents:
            if self.is_internal(doc):
                masked.append(doc.id)
                shown.append(Document(doc.id, self.placeholder_title,
                                      self.placeholder_text, INTERNAL, {"masked": True}))
            else:
                shown.append(Document(doc.id, self.hide_titles(doc.title),
                                      self.hide_titles(doc.text), doc.sensitivity, doc.meta))
        return ShieldResult(shown, masked)
