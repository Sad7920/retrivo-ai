import uuid

from pydantic import BaseModel, Field

# Bounds for the debug search query. Kept as constants so the HTTP contract
# (default 5, max 20) is not an environment setting.
SEARCH_DEFAULT_K = 5
SEARCH_MAX_K = 20


class SearchQuery(BaseModel):
    """Debug search query parameters. `k` is how many nearest chunks to return."""

    q: str = Field(min_length=1)
    k: int = Field(default=SEARCH_DEFAULT_K, ge=1, le=SEARCH_MAX_K)


class SearchHit(BaseModel):
    """One debug search result. `score` is cosine similarity, higher is closer."""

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
