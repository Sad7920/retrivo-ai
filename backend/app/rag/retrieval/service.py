"""Workspace retrieval. The database is used only to refill a stale BM25 index."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import replace

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Chunk
from app.rag.rerank import rerank_chunks
from app.rag.retrieval.base import (
    IndexChunk,
    RetrievalMode,
    RetrievalResult,
    RetrievalTrace,
    RetrievedChunk,
    Retriever,
    elapsed_ms,
    split_vector_stage_ms,
)
from app.rag.retrieval.bm25 import BM25Retriever
from app.rag.retrieval.cache import get_bm25_cache
from app.rag.retrieval.hybrid import HybridRetriever
from app.rag.retrieval.vector import VectorRetriever

logger = logging.getLogger(__name__)


def load_index_chunks(db: Session, workspace_id: uuid.UUID) -> list[IndexChunk]:
    rows = db.scalars(select(Chunk).where(Chunk.workspace_id == workspace_id))
    return [IndexChunk(id=row.id, text=row.text, document_id=str(row.document_id)) for row in rows]


def bm25_retriever(db: Session, workspace_id: uuid.UUID) -> BM25Retriever:
    """Return the cached index, or build one from `db` and cache it."""
    cache = get_bm25_cache()
    version = cache.version(workspace_id)
    cached = cache.get(workspace_id, version)
    if cached is not None:
        return cached
    chunks = load_index_chunks(db, workspace_id)
    started = time.perf_counter()
    retriever = BM25Retriever(chunks)
    build_ms = round((time.perf_counter() - started) * 1000)
    if cache.put(workspace_id, version, retriever):
        logger.info(
            "bm25 index built",
            extra={
                "workspace_id": str(workspace_id),
                "chunks": len(chunks),
                "build_ms": build_ms,
            },
        )
    return retriever


def execute(
    workspace_id: uuid.UUID,
    query: str,
    k: int,
    mode: RetrievalMode,
    bm25: Retriever | None,
    rerank: bool | None = None,
) -> RetrievalResult:
    """Run one mode. No database. `bm25` is required unless `mode` is vector.

    Hybrid re-ranks when ``rerank`` is true, or when it is omitted and
    ``RERANK_ENABLED`` is set. Vector and BM25 do not re-rank. ``k`` is how
    many chunks to keep after that step.
    """
    if k < 1 or not query.strip():
        return RetrievalResult(chunks=[], trace=RetrievalTrace(), candidates=[])
    vector = VectorRetriever(workspace_id)
    if mode is RetrievalMode.VECTOR:
        return _timed_stage(workspace_id, mode, vector, lambda: vector.retrieve(query, k), "vector")
    if bm25 is None:
        raise ValueError("bm25 retriever is required")
    if mode is RetrievalMode.BM25:
        return _timed_stage(workspace_id, mode, bm25, lambda: bm25.retrieve(query, k), "bm25")
    settings = get_settings()
    use_rerank = settings.rerank_enabled if rerank is None else rerank
    pool = settings.rerank_candidates if use_rerank else k
    cap = settings.rerank_candidates if use_rerank else settings.retrieval_final_k
    hybrid = HybridRetriever(
        vector,
        bm25,
        n1=settings.retrieval_n1,
        n2=settings.retrieval_n2,
        rrf_k=settings.retrieval_rrf_k,
        final_k=cap,
        workspace_id=workspace_id,
    )
    hits = hybrid.retrieve(query, pool)
    trace = hybrid.trace
    if not use_rerank:
        return RetrievalResult(chunks=hits, trace=trace, candidates=list(hits), reranked=False)
    # Score the whole pool, then keep `k` for the prompt. The rest stay on
    # `candidates` so a debug trace can show a chunk that never entered the answer.
    pool_size = len(hits)
    ranked, rerank_ms = rerank_chunks(query, hits, pool_size, workspace_id=workspace_id)
    context = ranked[:k]
    trace = replace(trace, rerank_ms=rerank_ms)
    logger.info(
        "rerank stage finished",
        extra={
            "workspace_id": str(workspace_id),
            "model": settings.rerank_model,
            "candidates": pool_size,
            "hits": len(context),
            "rerank_ms": rerank_ms,
            "fallback": bool(context) and context[0].rerank_score is None,
        },
    )
    return RetrievalResult(chunks=context, trace=trace, candidates=ranked, reranked=True)


def _timed_stage(
    workspace_id: uuid.UUID,
    mode: RetrievalMode,
    retriever: Retriever,
    retrieve: Callable[[], list[RetrievedChunk]],
    stage: str,
) -> RetrievalResult:
    started = time.perf_counter()
    hits = retrieve()
    elapsed = elapsed_ms(started)
    if stage == "vector":
        embed_part, vector_part = split_vector_stage_ms(retriever, elapsed)
        trace = RetrievalTrace(embed_ms=embed_part, vector_ms=vector_part)
    else:
        trace = RetrievalTrace(bm25_ms=elapsed)
    logger.info(
        "retrieved chunks",
        extra={
            "workspace_id": str(workspace_id),
            "mode": mode.value,
            "hits": len(hits),
            "vector_candidates": len(hits) if stage == "vector" else None,
            "bm25_candidates": len(hits) if stage == "bm25" else None,
            "embed_ms": trace.embed_ms,
            "vector_ms": trace.vector_ms,
            "bm25_ms": trace.bm25_ms,
        },
    )
    return RetrievalResult(chunks=hits, trace=trace, candidates=list(hits), reranked=False)


def retrieve_workspace(
    db: Session,
    workspace_id: uuid.UUID,
    query: str,
    k: int,
    mode: RetrievalMode,
    rerank: bool | None = None,
) -> RetrievalResult:
    bm25 = None if mode is RetrievalMode.VECTOR else bm25_retriever(db, workspace_id)
    return execute(workspace_id, query, k, mode, bm25, rerank)
