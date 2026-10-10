"""Retrieve a query and build the cited-answer prompt. No database session."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from app import llm as llm_api
from app.db.models import Conversation, Message, MessageRole
from app.llm.types import ChatMessage, LLMUsage
from app.rag import embeddings
from app.rag.citations import SourceChunk, clean_answer, format_source, strip_markers
from app.rag.prompts import ANSWER_SYSTEM, INSUFFICIENT_EVIDENCE, REWRITE_SYSTEM
from app.rag.vector_store import VectorHit, get_vector_store

_REWRITE_MAX_CHARS = 500
_HISTORY_SNIPPET_CHARS = 400
_REWRITE_MAX_TOKENS = 128
_TITLE_MAX_CHARS = 80


@dataclass
class Turn:
    workspace_id: uuid.UUID
    conversation: Conversation
    question: str
    standalone_query: str
    sources: list[SourceChunk]
    messages: list[ChatMessage]
    rewrite_usage: LLMUsage | None
    started: float


@dataclass
class CompletedAnswer:
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    answer: str
    citations: list[SourceChunk]
    sources: list[SourceChunk]
    standalone_query: str
    latency_ms: int
    usage: LLMUsage | None
    model: str | None


def retrieve(workspace_id: uuid.UUID, query: str, k: int) -> list[VectorHit]:
    """Embed the query and return the nearest chunks. No database access."""
    if k < 1 or not query.strip():
        return []
    vector = embeddings.get_embedder().embed_query(query)
    return get_vector_store().query(workspace_id, vector, k)


def rewrite_question(history: list[Message], question: str) -> tuple[str, LLMUsage | None]:
    """One short call. Returns the original question when there is no history."""
    if not history:
        return question, None
    result = llm_api.get_llm_client().generate(
        [
            ChatMessage(role="system", content=REWRITE_SYSTEM),
            ChatMessage(role="user", content=_transcript(history, question)),
        ],
        temperature=0,
        max_output_tokens=_REWRITE_MAX_TOKENS,
    )
    first_line = result.text.strip().splitlines()[0] if result.text.strip() else ""
    rewritten = " ".join(strip_markers(first_line).split())
    if not rewritten:
        return question, result.usage
    return rewritten[:_REWRITE_MAX_CHARS], result.usage


def new_conversation(workspace_id: uuid.UUID, question: str) -> Conversation:
    title = " ".join(question.split())[:_TITLE_MAX_CHARS] or "New conversation"
    return Conversation(id=uuid.uuid4(), workspace_id=workspace_id, title=title)


def _answer_messages(question: str, sources: list[SourceChunk]) -> list[ChatMessage]:
    """The context builder. Retrieved text sits under Sources, apart from the instructions."""
    context = "\n\n".join(format_source(source) for source in sources)
    return [
        ChatMessage(role="system", content=ANSWER_SYSTEM),
        ChatMessage(role="user", content=f"Sources:\n{context}\n\nQuestion: {question}\n"),
    ]


def _finalize(text: str, sources: list[SourceChunk]) -> tuple[str, list[SourceChunk]]:
    cleaned, indexes = _clean(text, {source.index for source in sources})
    return cleaned, _cited_sources(sources, indexes)


def _cited_sources(sources: list[SourceChunk], indexes: list[int]) -> list[SourceChunk]:
    by_index = {source.index: source for source in sources}
    return [by_index[number] for number in indexes]


def _clean(text: str, valid: set[int]) -> tuple[str, list[int]]:
    cleaned, cited = clean_answer(text, valid)
    cleaned = cleaned.strip()
    if not cleaned:
        return INSUFFICIENT_EVIDENCE, []
    return cleaned, cited


def _transcript(history: list[Message], question: str) -> str:
    lines: list[str] = ["Conversation:"]
    for message in history:
        speaker = "User" if message.role == MessageRole.USER else "Assistant"
        content = " ".join(strip_markers(message.content).split())
        if len(content) > _HISTORY_SNIPPET_CHARS:
            content = content[:_HISTORY_SNIPPET_CHARS]
        lines.append(f"{speaker}: {content}")
    lines.append(f"Question: {question}")
    return "\n".join(lines)
