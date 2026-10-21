"""Load a workspace BM25 index from Postgres. Scoring stays in app.rag."""

from __future__ import annotations

import logging
import time
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Chunk
from app.rag.retrieval.base import IndexChunk, RetrievalMode, RetrievalResult
from app.rag.retrieval.bm25 import BM25Retriever
from app.rag.retrieval.cache import get_bm25_cache
from app.rag.retrieval.service import execute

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
