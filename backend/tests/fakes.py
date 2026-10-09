"""Deterministic stand-in for the BGE embedder.

Vectors are a hash of the text, so tests can index documents without
downloading model weights. They are not semantically meaningful.
"""

from __future__ import annotations

import hashlib
import math


class FakeEmbedder:
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [_vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return _vector(f"query:{text}")


def _vector(text: str) -> list[float]:
    digest = hashlib.sha256(text.encode()).digest()
    raw = [(byte / 127.5) - 1.0 for byte in digest[:8]]
    norm = math.sqrt(sum(value * value for value in raw)) or 1.0
    return [value / norm for value in raw]
