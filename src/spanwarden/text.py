"""Text canonicalisation shared by every detector.

Attackers can make a model emit the same confidential words with different
bytes: full-width digits, zero-width separators, a dash between every
character. Everything is therefore reduced to one canonical token stream before
it is compared with anything.
"""
from __future__ import annotations

import re
import unicodedata

# East Asian ideographs have no word boundaries, so each one is a token. Latin
# words and numbers stay whole. Punctuation is dropped on purpose: it is the
# cheapest thing for an attacker to insert between characters.
_TOKEN_RE = re.compile(
    r"[\u3400-\u4dbf\u4e00-\u9fff]"
    r"|[^\W_\u3400-\u4dbf\u4e00-\u9fff]+"
)
# Sentence ends: ! ? ; and the full-width full stop, !, ? and ; (U+3002, U+FF01,
# U+FF1F, U+FF1B).
_END = r"!?;\u3002\uff01\uff1f\uff1b"
_SENTENCE_RE = re.compile(
    r"[^%s\n]+?(?:[%s]+|\.(?=\s|$)|\n+|$)|[%s\n]+" % (_END, _END, _END)
)


def normalize(text: str) -> str:
    """Fold compatibility forms (NFKC), drop invisible characters, lower-case."""
    folded = unicodedata.normalize("NFKC", text or "")
    visible = "".join(ch for ch in folded if unicodedata.category(ch) != "Cf")
    return visible.casefold()


def tokenize(text: str) -> list[str]:
    """Return the canonical token stream of ``text``."""
    return _TOKEN_RE.findall(normalize(text))


def split_sentences(text: str) -> list[str]:
    """Split into sentences, keeping terminators so that joining is lossless.

    A full stop only ends a sentence when followed by whitespace, so that
    decimals such as ``0.4`` stay in one piece.
    """
    return [m.group(0) for m in _SENTENCE_RE.finditer(text) if m.group(0)]


def kgrams(tokens: list[str], k: int) -> list[tuple[str, ...]]:
    """All contiguous ``k``-token windows, in order."""
    if k < 1:
        raise ValueError("k must be at least 1")
    return [tuple(tokens[i:i + k]) for i in range(len(tokens) - k + 1)]
