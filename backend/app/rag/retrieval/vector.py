"""Vector retrieval over one workspace's Chroma collection."""

from __future__ import annotations

import uuid
from typing import Protocol

from app.rag import embeddings
from app.rag.retrieval.base import RetrievedChunk
from app.rag.vector_store import VectorHit, VectorStore, get_vector_store


class _QueryEmbedder(Protocol):
    def embed_query(self, text: str) -> list[float]: ...


class _VectorQuery(Protocol):
    def query(self, workspace_id: uuid.UUID, embedding: list[float], k: int) -> list[VectorHit]: ...


class VectorRetriever:
    def __init__(
        self,
        workspace_id: uuid.UUID,
        *,
        embedder: _QueryEmbedder | None = None,
        store: _VectorQuery | VectorStore | None = None,
    ) -> None:
        self._workspace_id = workspace_id
        self._embedder = embedder
        self._store = store

    def retrieve(self, query: str, k: int) -> list[RetrievedChunk]:
        if k < 1 or not query.strip():
            return []
        embedder = self._embedder if self._embedder is not None else embeddings.get_embedder()
        store = self._store if self._store is not None else get_vector_store()
        vector = embedder.embed_query(query)
        hits = store.query(self._workspace_id, vector, k)
        return [
            RetrievedChunk(
                chunk_id=hit.chunk_id,
                text=hit.text,
                document_id=hit.document_id,
                vector_score=hit.score,
                vector_rank=index + 1,
            )
            for index, hit in enumerate(hits)
        ]
