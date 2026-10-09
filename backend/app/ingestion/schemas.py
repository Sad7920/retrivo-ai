from pydantic import BaseModel, Field

from app.db.models import SourceType


class ParsedBlock(BaseModel):
    text: str
    page: int | None
    paragraph_index: int
    heading_path: list[str] = Field(default_factory=list)
    source_uri: str | None = None
    # Fenced markdown. The chunker keeps these intact instead of splitting on periods.
    # Not stored: the pipeline still has the parsed blocks in memory when it chunks.
    is_code: bool = False


class ParsedDocument(BaseModel):
    name: str
    source_type: SourceType
    blocks: list[ParsedBlock]
    page_count: int | None = None
