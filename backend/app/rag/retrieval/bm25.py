"""BM25 over an in-memory chunk list. No database."""

from __future__ import annotations

from collections.abc import Sequence

from rank_bm25 import BM25Okapi

from app.rag.retrieval.base import IndexChunk, RetrievedChunk
from app.rag.retrieval.tokenize import tokenize


class BM25Retriever:
    """Okapi BM25. Build it from chunks so eval can skip Postgres."""

    def __init__(self, chunks: Sequence[IndexChunk]) -> None:
        self._chunks = list(chunks)
        tokenized = [tokenize(chunk.text) for chunk in self._chunks]
        # rank_bm25 divides by corpus size and by the idf table. Both are zero
        # when there is nothing to index.
        if not self._chunks or not any(tokenized):
            self._index: BM25Okapi | None = None
            return
        self._index = BM25Okapi(tokenized)
        # Okapi floors a negative idf at epsilon times the mean idf. With a single
        # chunk every idf is negative, so the floor is negative and an exact match
        # scores below zero. Keep that floor positive.
        floor = self._index.epsilon
        for term, idf in self._index.idf.items():
            if idf <= 0:
                self._index.idf[term] = floor

    def retrieve(self, query: str, k: int) -> list[RetrievedChunk]:
        if k < 1 or self._index is None or not query.strip():
            return []
        query_tokens = tokenize(query)
        if not query_tokens:
            return []
        scores = self._index.get_scores(query_tokens)
        ranked = sorted(
            ((index, float(score)) for index, score in enumerate(scores) if float(score) > 0.0),
            key=lambda item: (-item[1], self._chunks[item[0]].id),
        )
        hits: list[RetrievedChunk] = []
        seen: set[str] = set()
        for index, score in ranked:
            chunk = self._chunks[index]
            if chunk.id in seen:
                continue
            seen.add(chunk.id)
            hits.append(
                RetrievedChunk(
                    chunk_id=chunk.id,
                    text=chunk.text,
                    document_id=chunk.document_id,
                    bm25_score=score,
                    bm25_rank=len(hits) + 1,
                )
            )
            if len(hits) >= k:
                break
        return hits
