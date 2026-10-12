"""Fuse vector and BM25 lists with Reciprocal Rank Fusion."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable

from app.rag.retrieval.base import RetrievalMode, RetrievedChunk, Retriever
from app.rag.retrieval.rrf import reciprocal_rank_fusion

logger = logging.getLogger(__name__)


class HybridRetriever:
    """Run vector (top N1) and BM25 (top N2), then return the fused top hits.

    `k` on `retrieve` is how many the caller wants. `final_k` is the cap.
    """

    def __init__(
        self,
        vector: Retriever,
        bm25: Retriever,
        *,
        n1: int,
        n2: int,
        rrf_k: int,
        final_k: int,
        workspace_id: uuid.UUID | None = None,
    ) -> None:
        if min(n1, n2, rrf_k, final_k) < 1:
            raise ValueError("hybrid retrieval settings must be >= 1")
        self._vector = vector
        self._bm25 = bm25
        self._n1 = n1
        self._n2 = n2
        self._rrf_k = rrf_k
        self._final_k = final_k
        self._workspace_id = workspace_id

    def retrieve(self, query: str, k: int) -> list[RetrievedChunk]:
        if k < 1 or not query.strip():
            return []
        vector_hits, vector_ms = _timed(lambda: self._vector.retrieve(query, self._n1))
        bm25_hits, bm25_ms = _timed(lambda: self._bm25.retrieve(query, self._n2))
        limit = min(k, self._final_k)
        results, fuse_ms = _timed(lambda: _fuse(vector_hits, bm25_hits, self._rrf_k, limit))
        logger.info(
            "retrieved chunks",
            extra={
                "workspace_id": None if self._workspace_id is None else str(self._workspace_id),
                "mode": RetrievalMode.HYBRID.value,
                "vector_candidates": len(vector_hits),
                "bm25_candidates": len(bm25_hits),
                "hits": len(results),
                "vector_ms": vector_ms,
                "bm25_ms": bm25_ms,
                "fuse_ms": fuse_ms,
            },
        )
        return results


def _fuse(
    vector_hits: list[RetrievedChunk],
    bm25_hits: list[RetrievedChunk],
    rrf_k: int,
    limit: int,
) -> list[RetrievedChunk]:
    fused = reciprocal_rank_fusion(
        (
            [hit.chunk_id for hit in vector_hits],
            [hit.chunk_id for hit in bm25_hits],
        ),
        k=rrf_k,
    )
    vector_by_id = {hit.chunk_id: hit for hit in vector_hits}
    bm25_by_id = {hit.chunk_id: hit for hit in bm25_hits}
    results: list[RetrievedChunk] = []
    for chunk_id, score in fused[:limit]:
        vector_hit = vector_by_id.get(chunk_id)
        bm25_hit = bm25_by_id.get(chunk_id)
        base = vector_hit or bm25_hit
        if base is None:
            continue
        results.append(
            RetrievedChunk(
                chunk_id=base.chunk_id,
                text=base.text,
                document_id=base.document_id,
                vector_score=None if vector_hit is None else vector_hit.vector_score,
                vector_rank=None if vector_hit is None else vector_hit.vector_rank,
                bm25_score=None if bm25_hit is None else bm25_hit.bm25_score,
                bm25_rank=None if bm25_hit is None else bm25_hit.bm25_rank,
                fused_score=score,
            )
        )
    return results


def _timed(fn: Callable[[], list[RetrievedChunk]]) -> tuple[list[RetrievedChunk], int]:
    started = time.perf_counter()
    value = fn()
    return value, round((time.perf_counter() - started) * 1000)
