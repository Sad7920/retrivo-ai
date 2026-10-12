"""Workspace retrieval. The database is used only to refill a stale BM25 index."""

from __future__ import annotations

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Chunk
from app.rag.retrieval.base import IndexChunk, RetrievalMode, RetrievedChunk, Retriever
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
    retriever = BM25Retriever(chunks)
    if cache.put(workspace_id, version, retriever):
        logger.info(
            "bm25 index built",
            extra={"workspace_id": str(workspace_id), "chunks": len(chunks)},
        )
    return retriever


def execute(
    workspace_id: uuid.UUID,
    query: str,
    k: int,
    mode: RetrievalMode,
    bm25: Retriever | None,
) -> list[RetrievedChunk]:
    """Run one mode. No database. `bm25` is required unless `mode` is vector."""
    if k < 1 or not query.strip():
        return []
    vector = VectorRetriever(workspace_id)
    if mode is RetrievalMode.VECTOR:
        return vector.retrieve(query, k)
    if bm25 is None:
        raise ValueError("bm25 retriever is required")
    if mode is RetrievalMode.BM25:
        return bm25.retrieve(query, k)
    settings = get_settings()
    hybrid = HybridRetriever(
        vector,
        bm25,
        n1=settings.retrieval_n1,
        n2=settings.retrieval_n2,
        rrf_k=settings.retrieval_rrf_k,
        final_k=settings.retrieval_final_k,
    )
    return hybrid.retrieve(query, k)


def retrieve_workspace(
    db: Session,
    workspace_id: uuid.UUID,
    query: str,
    k: int,
    mode: RetrievalMode,
) -> list[RetrievedChunk]:
    bm25 = None if mode is RetrievalMode.VECTOR else bm25_retriever(db, workspace_id)
    return execute(workspace_id, query, k, mode, bm25)
