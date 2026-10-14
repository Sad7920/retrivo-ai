"""Retriever contract shared by vector, BM25, hybrid search, and re-ranking."""

from __future__ import annotations

import enum
import time
from dataclasses import dataclass, field
from typing import Protocol

# Stage timings on a retrieval trace, in milliseconds.
TRACE_STAGES = (
    "embed_ms",
    "vector_ms",
    "bm25_ms",
    "fusion_ms",
    "rerank_ms",
    "llm_ms",
)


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
    fused_rank: int | None = None
    rerank_score: float | None = None
    rerank_rank: int | None = None


@dataclass(frozen=True)
class RetrievalTrace:
    """Per-stage milliseconds for one question. A stage that did not run is 0."""

    embed_ms: int = 0
    vector_ms: int = 0
    bm25_ms: int = 0
    fusion_ms: int = 0
    rerank_ms: int = 0
    llm_ms: int = 0

    def as_dict(self) -> dict[str, int]:
        return {stage: int(getattr(self, stage)) for stage in TRACE_STAGES}


@dataclass(frozen=True)
class RetrievalResult:
    """`chunks` is the prompt window. `candidates` is the wider pool, best first.

    `candidates` is empty only when a caller built the result by hand. Retrieval
    fills it, including chunks that did not make the prompt window.
    `reranked` is true when the re-rank stage was attempted.
    """

    chunks: list[RetrievedChunk]
    trace: RetrievalTrace
    candidates: list[RetrievedChunk] = field(default_factory=list)
    reranked: bool = False


class Retriever(Protocol):
    def retrieve(self, query: str, k: int) -> list[RetrievedChunk]:
        """Best-first hits. `k` is the maximum number to return."""


class HasStageScores(Protocol):
    vector_score: float | None
    vector_rank: int | None
    bm25_score: float | None
    bm25_rank: int | None
    fused_score: float | None
    rerank_score: float | None
    rerank_rank: int | None


def stage_scores(chunk: HasStageScores) -> dict[str, float | int | None]:
    """The optional per-stage fields copied onto search hits and citations."""
    return {
        "vector_score": chunk.vector_score,
        "vector_rank": chunk.vector_rank,
        "bm25_score": chunk.bm25_score,
        "bm25_rank": chunk.bm25_rank,
        "fused_score": chunk.fused_score,
        "rerank_score": chunk.rerank_score,
        "rerank_rank": chunk.rerank_rank,
    }


def ranking_score(chunk: RetrievedChunk) -> float:
    """The score the active mode ranked by. Re-rank wins, then fusion, then a single stage."""
    if chunk.rerank_score is not None:
        return chunk.rerank_score
    if chunk.fused_score is not None:
        return chunk.fused_score
    if chunk.vector_score is not None:
        return chunk.vector_score
    if chunk.bm25_score is not None:
        return chunk.bm25_score
    return 0.0


def elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


def split_vector_stage_ms(retriever: object, elapsed: int) -> tuple[int, int]:
    """Prefer a retriever's embed/vector split. Otherwise the whole call is vector search."""
    embed_ms = getattr(retriever, "embed_ms", None)
    vector_ms = getattr(retriever, "vector_ms", None)
    if isinstance(embed_ms, int) and isinstance(vector_ms, int):
        return embed_ms, vector_ms
    return 0, elapsed
