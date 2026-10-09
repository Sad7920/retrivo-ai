import uuid

from pydantic import BaseModel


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
