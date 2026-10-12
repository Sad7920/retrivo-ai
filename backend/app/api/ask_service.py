"""Shared ask path for the JSON response and the SSE stream."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, object_session

from app import llm as llm_api
from app.core.config import get_settings
from app.db.models import Chunk, Conversation, Document, Message, MessageRole
from app.llm.types import ChatMessage, LLMError, LLMResult, LLMUsage, add_usage
from app.rag import answer as rag_answer
from app.rag.answer import CompletedAnswer, Turn
from app.rag.citations import CitationFilter, SourceChunk, citation_dict
from app.rag.prompts import INSUFFICIENT_EVIDENCE
from app.rag.retrieval.base import (
    DEFAULT_RETRIEVAL_MODE,
    RetrievalMode,
    RetrievedChunk,
    ranking_score,
    stage_scores,
)
from app.rag.retrieval.service import bm25_retriever, execute
from app.schemas.ask import (
    SSE_CITATIONS,
    SSE_DONE,
    SSE_ERROR,
    SSE_RETRIEVAL,
    SSE_TOKEN,
    TokenUsageRead,
)

logger = logging.getLogger(__name__)

_ANSWER_TEMPERATURE = 0.2
_ANSWER_MAX_TOKENS = 1024
# The user row is stored one millisecond earlier so it sorts before the assistant row.
_MESSAGE_ORDER_GAP = timedelta(milliseconds=1)


def load_sources(
    db: Session, workspace_id: uuid.UUID, hits: list[RetrievedChunk]
) -> list[SourceChunk]:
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
                score=ranking_score(hit),
                **stage_scores(hit),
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


async def prepare_turn(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    conversation: Conversation,
    question: str,
    k: int,
    mode: RetrievalMode = DEFAULT_RETRIEVAL_MODE,
    rerank: bool | None = None,
) -> Turn:
    started = time.perf_counter()
    history = load_history(db, conversation)
    # The rewrite is a network call and the query embedding is CPU-bound.
    # Keep both off the event loop; the session stays on this thread.
    standalone, rewrite_usage = await asyncio.to_thread(
        rag_answer.rewrite_question, history, question
    )
    # A stale BM25 index is rebuilt on this thread. Scoring runs in the worker.
    bm25 = None if mode is RetrievalMode.VECTOR else bm25_retriever(db, workspace_id)
    retrieved = await asyncio.to_thread(execute, workspace_id, standalone, k, mode, bm25, rerank)
    sources = load_sources(db, workspace_id, retrieved.chunks)
    messages = rag_answer._answer_messages(standalone, sources)
    return Turn(
        workspace_id=workspace_id,
        conversation=conversation,
        question=question,
        standalone_query=standalone,
        sources=sources,
        messages=messages,
        rewrite_usage=rewrite_usage,
        started=started,
        trace=retrieved.trace,
    )


async def complete_ask(db: Session, turn: Turn) -> CompletedAnswer:
    if not turn.sources:
        return _save_insufficient(db, turn)
    llm_started = time.perf_counter()
    result = await asyncio.to_thread(
        _generate,
        turn.messages,
    )
    _mark_llm(turn, llm_started)
    answer, citations = rag_answer._finalize(result.text, turn.sources)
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
    llm_started = time.perf_counter()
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
        citations = rag_answer._cited_sources(turn.sources, citation_filter.cited)
        usage = add_usage(turn.rewrite_usage, token_stream.usage)
        _mark_llm(turn, llm_started)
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


def _generate(messages: list[ChatMessage]) -> LLMResult:
    return llm_api.get_llm_client().generate(
        messages,
        temperature=_ANSWER_TEMPERATURE,
        max_output_tokens=_ANSWER_MAX_TOKENS,
    )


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
        retrieval_trace=turn.trace.as_dict(),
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
            **turn.trace.as_dict(),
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
        trace=turn.trace,
    )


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
        "retrieval_trace": saved.trace.as_dict(),
    }


def _mark_llm(turn: Turn, started: float) -> None:
    """The answer call only. The follow-up rewrite is not part of llm_ms."""
    turn.trace = replace(turn.trace, llm_ms=round((time.perf_counter() - started) * 1000))
