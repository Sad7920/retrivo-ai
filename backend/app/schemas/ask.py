"""Ask, citation, conversation and message payloads."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.db.models import MessageRole, SourceType

ASK_MAX_K = 20


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    conversation_id: uuid.UUID | None = None
    k: int | None = Field(default=None, ge=1, le=ASK_MAX_K)

    @field_validator("question")
    @classmethod
    def _strip_question(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Question is empty")
        return stripped


class CitationRead(BaseModel):
    index: int
    chunk_id: str
    document_id: uuid.UUID
    document_name: str
    source_type: SourceType
    page_start: int | None
    page_end: int | None
    heading_path: list[str]
    paragraph_start: int
    paragraph_end: int
    text: str
    source_uri: str | None


class RetrievedSourceRead(CitationRead):
    score: float


class TokenUsageRead(BaseModel):
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class AskResponse(BaseModel):
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    answer: str
    citations: list[CitationRead]
    sources: list[RetrievedSourceRead]
    latency_ms: int
    usage: TokenUsageRead | None
    model: str | None


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    title: str
    created_at: datetime


class MessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: MessageRole
    content: str
    citations: list[CitationRead] | None
    latency_ms: int | None
    token_usage: TokenUsageRead | None
    created_at: datetime
