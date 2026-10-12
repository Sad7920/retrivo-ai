import uuid

from pydantic import BaseModel, Field

from app.rag.retrieval.base import DEFAULT_RETRIEVAL_MODE, RetrievalMode

# Bounds for the debug search query. Kept as constants so the HTTP contract
# (default 5, max 20) is not an environment setting.
SEARCH_DEFAULT_K = 5
SEARCH_MAX_K = 20


class SearchQuery(BaseModel):
    """Debug search. `k` is how many chunks to return. `mode` selects the ranker.

    `rerank` applies to hybrid mode. Omit it to follow RERANK_ENABLED.
    """

    q: str = Field(min_length=1)
    k: int = Field(default=SEARCH_DEFAULT_K, ge=1, le=SEARCH_MAX_K)
    mode: RetrievalMode = DEFAULT_RETRIEVAL_MODE
    rerank: bool | None = None


class SearchHit(BaseModel):
    """One debug search result.

    `score` is the ranking score: the re-rank score when present, otherwise
    cosine similarity, BM25, or RRF. Stage fields stay null when that stage
    did not return the chunk.
    """

    id: str
    score: float
    document_id: uuid.UUID
    document_name: str
    page_start: int | None
    page_end: int | None
    heading_path: list[str]
    paragraph_start: int
    paragraph_end: int
    text: str
    vector_score: float | None = None
    vector_rank: int | None = None
    bm25_score: float | None = None
    bm25_rank: int | None = None
    fused_score: float | None = None
    rerank_score: float | None = None
    rerank_rank: int | None = None
