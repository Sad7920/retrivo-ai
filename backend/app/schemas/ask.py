"""Ask, citation, conversation and message payloads."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.config import RETRIEVAL_MAX_K
from app.db.models import AnswerStatus, MessageRole, RefusalReason, SourceType
from app.rag.retrieval.base import DEFAULT_RETRIEVAL_MODE, RetrievalMode

# HTTP contract, not an environment setting. k shares the retrieval cap.
ASK_MAX_QUESTION_CHARS = 4000
ASK_MAX_K = RETRIEVAL_MAX_K

# Server-sent event names. Payloads are the models below.
SSE_RETRIEVAL = "retrieval"
SSE_TOKEN = "token"
SSE_RETRACT = "retract"
SSE_CITATIONS = "citations"
SSE_DONE = "done"
SSE_ERROR = "error"


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=ASK_MAX_QUESTION_CHARS)
    conversation_id: uuid.UUID | None = None
    k: int | None = Field(default=None, ge=1, le=ASK_MAX_K)
    mode: RetrievalMode = DEFAULT_RETRIEVAL_MODE
    # None follows RERANK_ENABLED. Set false to compare fused order in evals.
    rerank: bool | None = None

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
    vector_score: float | None = None
    vector_rank: int | None = None
    bm25_score: float | None = None
    bm25_rank: int | None = None
    fused_score: float | None = None
    rerank_score: float | None = None
    rerank_rank: int | None = None


class RetrievedSourceRead(CitationRead):
    score: float


class ClosestSourceRead(RetrievedSourceRead):
    """A retrieved chunk returned with a refusal. It did not support the answer."""

    label: Literal["related but insufficient"] = "related but insufficient"


class TokenUsageRead(BaseModel):
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class RetrievalTraceRead(BaseModel):
    embed_ms: int
    vector_ms: int
    bm25_ms: int
    fusion_ms: int
    rerank_ms: int
    llm_ms: int


class DebugThresholdsRead(BaseModel):
    """The knobs that decided this answer. `k` is the depth that was requested."""

    refusal_min_score: float
    citation_uncited_max_share: float
    k: int
    rerank: bool


class DebugCandidateRead(BaseModel):
    """One chunk's path through retrieval. Ranks are 1-based and null when that stage missed it."""

    chunk_id: str
    document_id: uuid.UUID
    document_name: str
    source_type: SourceType
    page: int | None = None
    page_end: int | None = None
    heading: str | None = None
    heading_path: list[str] = Field(default_factory=list)
    paragraph_start: int
    paragraph_end: int
    snippet: str
    text: str
    source_uri: str | None = None
    vector_rank: int | None = None
    vector_score: float | None = None
    bm25_rank: int | None = None
    bm25_score: float | None = None
    fused_rank: int | None = None
    fused_score: float | None = None
    rerank_rank: int | None = None
    rerank_score: float | None = None
    used_in_context: bool


class DebugRead(BaseModel):
    mode: RetrievalMode
    timings: RetrievalTraceRead
    candidates: list[DebugCandidateRead]
    prompt_ref: str
    model: str | None
    token_usage: TokenUsageRead | None
    status: AnswerStatus
    refusal_reason: RefusalReason | None = None
    thresholds: DebugThresholdsRead


class AskResponse(BaseModel):
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    answer: str
    status: AnswerStatus
    refusal_reason: RefusalReason | None = None
    citations: list[CitationRead]
    sources: list[RetrievedSourceRead]
    closest_sources: list[ClosestSourceRead] = Field(default_factory=list)
    latency_ms: int
    usage: TokenUsageRead | None
    model: str | None
    prompt_version: str
    retrieval_trace: RetrievalTraceRead
    # Present only when the request asked for it. The owner-scoped message list
    # always returns the stored copy.
    debug: DebugRead | None = None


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
    status: AnswerStatus | None = None
    refusal_reason: RefusalReason | None = None
    citations: list[CitationRead] | None
    latency_ms: int | None
    token_usage: TokenUsageRead | None
    retrieval_trace: RetrievalTraceRead | None = None
    prompt_ref: str | None = None
    prompt_hash: str | None = None
    debug: DebugRead | None = None
    created_at: datetime


class TokenEvent(BaseModel):
    text: str


class RetractEvent(BaseModel):
    """Replace the tokens already streamed. Post-generation checks emit this."""

    text: str
    refusal_reason: RefusalReason | None = None


class CitationsEvent(BaseModel):
    citations: list[CitationRead]


class RetrievalEvent(BaseModel):
    conversation_id: uuid.UUID
    query: str
    chunks: list[RetrievedSourceRead]


class DoneEvent(BaseModel):
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    latency_ms: int
    usage: TokenUsageRead | None
    model: str | None
    retrieval_trace: RetrievalTraceRead
    status: AnswerStatus
    refusal_reason: RefusalReason | None = None
    prompt_version: str
    debug: DebugRead | None = None


class ErrorEvent(BaseModel):
    message: str
