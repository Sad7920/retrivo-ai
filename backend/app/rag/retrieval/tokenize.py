"""Tokenizer for technical documents. See docs/decisions.md."""

from __future__ import annotations

import re

# Closed-class words. Kept small so identifiers and technical nouns survive.
_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "and",
        "or",
        "of",
        "to",
        "in",
        "for",
        "on",
        "with",
        "is",
        "are",
        "was",
        "were",
        "be",
        "by",
        "at",
        "from",
        "as",
        "that",
        "this",
        "it",
        "its",
        "into",
    }
)

# An identifier, including dotted names (next.config.js) and flags (--watch).
_TOKEN = re.compile(
    r"--?[A-Za-z_][A-Za-z0-9_]*(?:[.\-][A-Za-z0-9_]+)*|[A-Za-z0-9_]+(?:[.\-][A-Za-z0-9_]+)*"
)
_SEPARATOR = re.compile(r"[.\-_]+")


def tokenize(text: str) -> list[str]:
    """Lowercase tokens. Each identifier is kept whole and also split.

    Splits are camelCase, snake_case, dots, and dashes. Stopwords are dropped
    from both the whole token and the pieces. Repeated pieces of one identifier
    are emitted once; a later identifier can emit the same piece again.
    """
    tokens: list[str] = []
    for match in _TOKEN.finditer(text):
        raw = match.group(0)
        whole = raw.lower()
        seen: set[str] = set()
        if whole not in _STOPWORDS:
            seen.add(whole)
            tokens.append(whole)
        for piece in _pieces(raw):
            lowered = piece.lower()
            if not lowered or lowered in seen or lowered in _STOPWORDS:
                continue
            seen.add(lowered)
            tokens.append(lowered)
    return tokens


def _pieces(token: str) -> list[str]:
    parts: list[str] = []
    for piece in _SEPARATOR.split(token):
        if piece:
            parts.extend(_camel(piece))
    return parts


def _camel(token: str) -> list[str]:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", token)
    spaced = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", spaced)
    return spaced.split()
