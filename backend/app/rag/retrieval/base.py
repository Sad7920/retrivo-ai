"""Retriever contract shared by vector, BM25, and hybrid search."""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Protocol


class RetrievalMode(enum.StrEnum):
    VECTOR = "vector"
    BM25 = "bm25"
    HYBRID = "hybrid"


DEFAULT_RETRIEVAL_MODE = RetrievalMode.HYBRID


@dataclass(frozen=True)
class IndexChunk:
    """One chunk a BM25 index can be built from. No database row required."""

    id: str
    text: str
    document_id: str


@dataclass(frozen=True)
class RetrievedChunk:
    """A hit plus the scores and ranks of every stage that saw it.

    Ranks are 1-based. A field stays None when that stage did not return the chunk.
    """

    chunk_id: str
    text: str
    document_id: str
    vector_score: float | None = None
    vector_rank: int | None = None
    bm25_score: float | None = None
    bm25_rank: int | None = None
    fused_score: float | None = None


class Retriever(Protocol):
    def retrieve(self, query: str, k: int) -> list[RetrievedChunk]:
        """Best-first hits. `k` is the maximum number to return."""


class HasStageScores(Protocol):
    vector_score: float | None
    vector_rank: int | None
    bm25_score: float | None
    bm25_rank: int | None
    fused_score: float | None


def stage_scores(chunk: HasStageScores) -> dict[str, float | int | None]:
    """The optional per-stage fields copied onto search hits and citations."""
    return {
        "vector_score": chunk.vector_score,
        "vector_rank": chunk.vector_rank,
        "bm25_score": chunk.bm25_score,
        "bm25_rank": chunk.bm25_rank,
        "fused_score": chunk.fused_score,
    }


def ranking_score(chunk: RetrievedChunk) -> float:
    """The score the active mode ranked by. Fused wins when more than one stage ran."""
    if chunk.fused_score is not None:
        return chunk.fused_score
    if chunk.vector_score is not None:
        return chunk.vector_score
    if chunk.bm25_score is not None:
        return chunk.bm25_score
    return 0.0
