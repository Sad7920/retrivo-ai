import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, HttpUrl

from app.db.models import DocumentStatus, SourceType


class UrlIngest(BaseModel):
    url: HttpUrl


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    source_type: SourceType
    source_uri: str | None
    status: DocumentStatus
    error: str | None
    page_count: int | None
    block_count: int
    chunk_count: int
    created_at: datetime


class DuplicateDocument(BaseModel):
    message: str = "A document with this content already exists in this workspace"
    document: DocumentRead


class BlockRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ordinal: int
    text: str
    page: int | None
    paragraph_index: int
    heading_path: list[str]
    source_uri: str | None


class BlockList(BaseModel):
    items: list[BlockRead]
    total: int
    limit: int
    offset: int
