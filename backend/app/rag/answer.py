"""Retrieve, ask the model, and keep the cited answer.

History is used for one thing: rewriting a follow-up into a standalone query.
Retrieval and the answer prompt both use that query, not the raw transcript.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, object_session

from app import llm as llm_api
from app.core.config import get_settings
from app.db.models import Chunk, Conversation, Document, Message, MessageRole
from app.llm.types import ChatMessage, LLMError, LLMResult, LLMUsage, add_usage
from app.rag import embeddings
from app.rag.citations import (
    CitationFilter,
    SourceChunk,
    citation_dict,
    clean_answer,
    format_source,
    strip_markers,
)
from app.rag.prompts import ANSWER_SYSTEM, INSUFFICIENT_EVIDENCE, REWRITE_SYSTEM
from app.rag.vector_store import VectorHit, get_vector_store
from app.schemas.ask import (
    SSE_CITATIONS,
    SSE_DONE,
    SSE_ERROR,
    SSE_RETRIEVAL,
    SSE_TOKEN,
    TokenUsageRead,
)

logger = logging.getLogger(__name__)

_REWRITE_MAX_CHARS = 500
_HISTORY_SNIPPET_CHARS = 400
_ANSWER_TEMPERATURE = 0.2
_ANSWER_MAX_TOKENS = 1024
_REWRITE_MAX_TOKENS = 128
_TITLE_MAX_CHARS = 80
# The user row is stored one millisecond earlier so it sorts before the assistant row.
_MESSAGE_ORDER_GAP = timedelta(milliseconds=1)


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


def load_sources(db: Session, workspace_id: uuid.UUID, hits: list[VectorHit]) -> list[SourceChunk]:
    """Attach Postgres metadata. Hits with no chunk row are dropped."""
    if not hits:
        return []
    ids = [hit.chunk_id for hit in hits]
    rows = db.execute(
        select(Chunk, Document)
        .join(Document, Document.id == Chunk.document_id)
        .where(Chunk.workspace_id == workspace_id, Chunk.id.in_(ids))
    ).all()
    by_id = {chunk.id: (chunk, document) for chunk, document in rows}
    sources: list[SourceChunk] = []
    for hit in hits:
        pair = by_id.get(hit.chunk_id)
        if pair is None:
            continue
        chunk, document = pair
        sources.append(
            SourceChunk(
                index=len(sources) + 1,
                chunk_id=chunk.id,
                document_id=document.id,
                document_name=document.name,
                source_type=document.source_type,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                heading_path=list(chunk.heading_path or []),
                paragraph_start=chunk.paragraph_start,
                paragraph_end=chunk.paragraph_end,
                text=chunk.text,
                source_uri=document.source_uri,
                score=hit.score,
            )
        )
    return sources


def load_history(db: Session, conversation: Conversation) -> list[Message]:
    if object_session(conversation) is None:
        return []
    limit = get_settings().conversation_history_messages
    if limit <= 0:
        return []
    rows = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(limit)
        )
    )
    rows.reverse()
    return rows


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


async def prepare_turn(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    conversation: Conversation,
    question: str,
    k: int,
) -> Turn:
    started = time.perf_counter()
    history = load_history(db, conversation)
    # The rewrite is a network call and the query embedding is CPU-bound.
    # Keep both off the event loop; the session stays on this thread.
    standalone, rewrite_usage = await asyncio.to_thread(rewrite_question, history, question)
    hits = await asyncio.to_thread(retrieve, workspace_id, standalone, k)
    sources = load_sources(db, workspace_id, hits)
    messages = _answer_messages(standalone, sources)
    return Turn(
        workspace_id=workspace_id,
        conversation=conversation,
        question=question,
        standalone_query=standalone,
        sources=sources,
        messages=messages,
        rewrite_usage=rewrite_usage,
        started=started,
    )


async def complete_ask(db: Session, turn: Turn) -> CompletedAnswer:
    if not turn.sources:
        return _save_insufficient(db, turn)
    result = await asyncio.to_thread(
        _generate,
        turn.messages,
    )
    answer, citations = _finalize(result.text, turn.sources)
    usage = add_usage(turn.rewrite_usage, result.usage)
    return _save(
        db,
        turn,
        answer=answer,
        citations=citations,
        usage=usage,
        model=result.model,
    )


async def iter_events(db: Session, turn: Turn) -> AsyncIterator[tuple[str, dict[str, object]]]:
    """SSE payloads: retrieval, token, citations, done. Errors are an `error` event."""
    yield (SSE_RETRIEVAL, _retrieval_payload(turn))
    if not turn.sources:
        saved = _save_insufficient(db, turn)
        yield (SSE_TOKEN, {"text": saved.answer})
        yield (SSE_CITATIONS, {"citations": []})
        yield (SSE_DONE, _done_payload(saved))
        return

    citation_filter = CitationFilter({source.index for source in turn.sources})
    parts: list[str] = []
    try:
        token_stream = llm_api.get_llm_client().stream(
            turn.messages,
            temperature=_ANSWER_TEMPERATURE,
            max_output_tokens=_ANSWER_MAX_TOKENS,
        )
        async for delta in token_stream:
            emitted = citation_filter.push(delta)
            if emitted:
                parts.append(emitted)
                yield (SSE_TOKEN, {"text": emitted})
        tail = citation_filter.finish()
        if tail:
            parts.append(tail)
            yield (SSE_TOKEN, {"text": tail})
        answer = "".join(parts)
        if not answer.strip():
            answer = INSUFFICIENT_EVIDENCE
            yield (SSE_TOKEN, {"text": answer})
        citations = _cited_sources(turn.sources, citation_filter.cited)
        usage = add_usage(turn.rewrite_usage, token_stream.usage)
        saved = _save(
            db,
            turn,
            answer=answer,
            citations=citations,
            usage=usage,
            model=token_stream.model,
        )
    except LLMError as exc:
        logger.info(
            "ask stream failed",
            extra={
                "workspace_id": str(turn.workspace_id),
                "conversation_id": str(turn.conversation.id),
                "error": type(exc).__name__,
            },
        )
        yield (SSE_ERROR, {"message": str(exc)})
        return
    except Exception:
        logger.exception(
            "ask stream failed",
            extra={
                "workspace_id": str(turn.workspace_id),
                "conversation_id": str(turn.conversation.id),
            },
        )
        yield (SSE_ERROR, {"message": "The model could not complete the answer. Try again."})
        return

    yield (SSE_CITATIONS, {"citations": [citation_dict(source) for source in saved.citations]})
    yield (SSE_DONE, _done_payload(saved))


def new_conversation(workspace_id: uuid.UUID, question: str) -> Conversation:
    title = " ".join(question.split())[:_TITLE_MAX_CHARS] or "New conversation"
    return Conversation(id=uuid.uuid4(), workspace_id=workspace_id, title=title)


def _generate(messages: list[ChatMessage]) -> LLMResult:
    return llm_api.get_llm_client().generate(
        messages,
        temperature=_ANSWER_TEMPERATURE,
        max_output_tokens=_ANSWER_MAX_TOKENS,
    )


def _answer_messages(question: str, sources: list[SourceChunk]) -> list[ChatMessage]:
    context = "\n\n".join(format_source(source) for source in sources)
    return [
        ChatMessage(role="system", content=ANSWER_SYSTEM),
        ChatMessage(role="user", content=f"Sources:\n{context}\n\nQuestion: {question}\n"),
    ]


def _finalize(text: str, sources: list[SourceChunk]) -> tuple[str, list[SourceChunk]]:
    cleaned, indexes = _clean(text, {source.index for source in sources})
    return cleaned, _cited_sources(sources, indexes)


def _clean(text: str, valid: set[int]) -> tuple[str, list[int]]:
    cleaned, cited = clean_answer(text, valid)
    cleaned = cleaned.strip()
    if not cleaned:
        return INSUFFICIENT_EVIDENCE, []
    return cleaned, cited


def _cited_sources(sources: list[SourceChunk], indexes: list[int]) -> list[SourceChunk]:
    by_index = {source.index: source for source in sources}
    return [by_index[number] for number in indexes]


def _save_insufficient(db: Session, turn: Turn) -> CompletedAnswer:
    return _save(
        db,
        turn,
        answer=INSUFFICIENT_EVIDENCE,
        citations=[],
        usage=turn.rewrite_usage,
        model=None,
    )


def _save(
    db: Session,
    turn: Turn,
    *,
    answer: str,
    citations: list[SourceChunk],
    usage: LLMUsage | None,
    model: str | None,
) -> CompletedAnswer:
    latency_ms = int((time.perf_counter() - turn.started) * 1000)
    conversation = turn.conversation
    now = datetime.now(UTC)
    if object_session(conversation) is None:
        conversation.created_at = now
        db.add(conversation)
        db.flush()
    user = Message(
        id=uuid.uuid4(),
        conversation_id=conversation.id,
        role=MessageRole.USER,
        content=turn.question,
        created_at=now,
    )
    assistant = Message(
        id=uuid.uuid4(),
        conversation_id=conversation.id,
        role=MessageRole.ASSISTANT,
        content=answer,
        citations=[citation_dict(source) for source in citations],
        latency_ms=latency_ms,
        token_usage=_usage_dict(usage),
        created_at=now + _MESSAGE_ORDER_GAP,
    )
    db.add_all([user, assistant])
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    logger.info(
        "question answered",
        extra={
            "workspace_id": str(turn.workspace_id),
            "conversation_id": str(conversation.id),
            "model": model,
            "latency_ms": latency_ms,
            "prompt_tokens": None if usage is None else usage.prompt_tokens,
            "completion_tokens": None if usage is None else usage.completion_tokens,
            "citations": len(citations),
        },
    )
    return CompletedAnswer(
        conversation_id=conversation.id,
        message_id=assistant.id,
        answer=answer,
        citations=citations,
        sources=list(turn.sources),
        standalone_query=turn.standalone_query,
        latency_ms=latency_ms,
        usage=usage,
        model=model,
    )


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


def _usage_dict(usage: LLMUsage | None) -> dict[str, int | None] | None:
    if usage is None:
        return None
    return TokenUsageRead(
        prompt_tokens=usage.prompt_tokens,
        completion_tokens=usage.completion_tokens,
    ).model_dump()


def _retrieval_payload(turn: Turn) -> dict[str, object]:
    chunks: list[dict[str, object]] = []
    for source in turn.sources:
        payload = citation_dict(source)
        payload["score"] = source.score
        chunks.append(payload)
    return {
        "conversation_id": str(turn.conversation.id),
        "query": turn.standalone_query,
        "chunks": chunks,
    }


def _done_payload(saved: CompletedAnswer) -> dict[str, object]:
    return {
        "conversation_id": str(saved.conversation_id),
        "message_id": str(saved.message_id),
        "latency_ms": saved.latency_ms,
        "usage": _usage_dict(saved.usage),
        "model": saved.model,
    }
