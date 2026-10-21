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
from app.api.debug_payload import build_debug, included_debug
from app.api.retrieval import bm25_retriever
from app.core.config import get_settings
from app.db.models import Chunk, Conversation, Document, Message, MessageRole
from app.llm.types import ChatMessage, LLMError, LLMResult, LLMUsage, add_usage
from app.rag import answer as rag_answer
from app.rag.answer import CompletedAnswer, Turn
from app.rag.citations import CitationFilter, SourceChunk, citation_dict
from app.rag.refusal import (
    CLOSEST_LIMIT,
    AnswerStatus,
    GroundingVerdict,
    RefusalReason,
    ReviewedAnswer,
    parse_grounding,
    refused_answer,
    retrieval_gate_reason,
    review_generation,
)
from app.rag.retrieval.base import (
    DEFAULT_RETRIEVAL_MODE,
    RetrievalMode,
    RetrievedChunk,
    elapsed_ms,
    ranking_score,
    stage_scores,
)
from app.rag.retrieval.service import execute
from app.schemas.ask import (
    SSE_CITATIONS,
    SSE_DONE,
    SSE_ERROR,
    SSE_RETRACT,
    SSE_RETRIEVAL,
    SSE_TOKEN,
    DoneEvent,
    RetractEvent,
    RetrievalTraceRead,
    TokenUsageRead,
)

logger = logging.getLogger(__name__)

# The user row is stored one millisecond earlier so it sorts before the assistant row.
_MESSAGE_ORDER_GAP = timedelta(milliseconds=1)


def _rows_by_id(
    db: Session, workspace_id: uuid.UUID, ids: list[str]
) -> dict[str, tuple[Chunk, Document]]:
    if not ids:
        return {}
    rows = db.execute(
        select(Chunk, Document)
        .join(Document, Document.id == Chunk.document_id)
        .where(Chunk.workspace_id == workspace_id, Chunk.id.in_(ids))
    ).all()
    return {chunk.id: (chunk, document) for chunk, document in rows}


def load_sources(
    db: Session, workspace_id: uuid.UUID, hits: list[RetrievedChunk]
) -> list[SourceChunk]:
    """Attach Postgres metadata. Hits with no chunk row are dropped."""
    if not hits:
        return []
    by_id = _rows_by_id(db, workspace_id, [hit.chunk_id for hit in hits])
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
    prompt, rendered = rag_answer.render_answer(standalone, sources)
    candidates = list(retrieved.candidates) if retrieved.candidates else list(retrieved.chunks)
    return Turn(
        workspace_id=workspace_id,
        conversation=conversation,
        question=question,
        standalone_query=standalone,
        sources=sources,
        messages=rendered.messages,
        rewrite_usage=rewrite_usage,
        started=started,
        trace=retrieved.trace,
        prompt_ref=prompt.ref,
        prompt_hash=prompt.content_hash,
        prompt_version=prompt.version,
        temperature=rendered.model_params.temperature,
        max_output_tokens=rendered.model_params.max_output_tokens,
        mode=mode,
        k=k,
        reranked=retrieved.reranked,
        candidates=candidates,
    )


async def complete_ask(db: Session, turn: Turn) -> CompletedAnswer:
    gate = _gate_reason(turn)
    if gate is not None:
        return _save_refusal(db, turn, gate)
    llm_started = time.perf_counter()
    result = await asyncio.to_thread(
        _generate,
        turn.messages,
        temperature=turn.temperature,
        max_output_tokens=turn.max_output_tokens,
    )
    _mark_llm(turn, llm_started)
    resolved, grounding_usage = await _resolve(turn, result.text)
    return _save(
        db,
        turn,
        answer=resolved.answer,
        citations=_citations(turn, resolved.cited_indexes),
        usage=add_usage(add_usage(turn.rewrite_usage, result.usage), grounding_usage),
        model=result.model,
        status=resolved.status,
        refusal_reason=resolved.refusal_reason,
    )


async def iter_events(
    db: Session, turn: Turn, *, include_debug: bool = False
) -> AsyncIterator[tuple[str, dict[str, object]]]:
    """SSE payloads: retrieval, token, retract, citations, done. Errors are an `error` event.

    ``retract`` is sent only after tokens, when a check that runs once generation
    finishes replaces that text. A retrieval-gate refusal never calls the model,
    so its message is the only ``token`` and there is no ``retract``.
    """
    yield (SSE_RETRIEVAL, _retrieval_payload(turn))
    gate = _gate_reason(turn)
    if gate is not None:
        saved = _save_refusal(db, turn, gate)
        yield (SSE_TOKEN, {"text": saved.answer})
        yield (SSE_CITATIONS, {"citations": []})
        yield (SSE_DONE, _done_payload(saved, include_debug=include_debug))
        return

    citation_filter = CitationFilter({source.index for source in turn.sources})
    parts: list[str] = []
    llm_started = time.perf_counter()
    try:
        token_stream = llm_api.get_llm_client().stream(
            turn.messages,
            temperature=turn.temperature,
            max_output_tokens=turn.max_output_tokens,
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
        streamed = "".join(parts)
        _mark_llm(turn, llm_started)
        resolved, grounding_usage = await _resolve(turn, streamed)
        saved = _save(
            db,
            turn,
            answer=resolved.answer,
            citations=_citations(turn, resolved.cited_indexes),
            usage=add_usage(add_usage(turn.rewrite_usage, token_stream.usage), grounding_usage),
            model=token_stream.model,
            status=resolved.status,
            refusal_reason=resolved.refusal_reason,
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

    if saved.answer != streamed.strip():
        yield (SSE_RETRACT, _retract_payload(saved))
    yield (SSE_CITATIONS, {"citations": [citation_dict(source) for source in saved.citations]})
    yield (SSE_DONE, _done_payload(saved, include_debug=include_debug))


def _generate(
    messages: list[ChatMessage],
    *,
    temperature: float,
    max_output_tokens: int,
) -> LLMResult:
    return llm_api.get_llm_client().generate(
        messages,
        temperature=temperature,
        max_output_tokens=max_output_tokens,
    )


def _gate_reason(turn: Turn) -> RefusalReason | None:
    return retrieval_gate_reason(turn.sources, get_settings().refusal_min_score)


async def _resolve(turn: Turn, text: str) -> tuple[ReviewedAnswer, LLMUsage | None]:
    """Sentinel, citations, then the optional grounding call.

    Grounding runs only when the answer would otherwise be kept. A failed call
    or a JSON parse failure keeps that answer.
    """
    settings = get_settings()
    cleaned, _indexes = rag_answer.finalize_answer(text, turn.sources)
    reviewed = review_generation(
        cleaned,
        {source.index for source in turn.sources},
        max_share=settings.citation_uncited_max_share,
        policy=settings.citation_policy,
    )
    if reviewed.status is not AnswerStatus.ANSWERED or not settings.grounding_check_enabled:
        return reviewed, None
    citations = _citations(turn, reviewed.cited_indexes)
    verdict, usage = await _ground(reviewed.answer, citations, turn)
    if verdict is not None and not verdict.supported:
        logger.info(
            "grounding check rejected the answer",
            extra={
                **_ask_fields(turn, AnswerStatus.REFUSED, RefusalReason.UNGROUNDED_CLAIMS),
                "layer": "grounding",
                "grounding_supported": False,
                "unsupported_claims": len(verdict.unsupported_claims),
            },
        )
        return refused_answer(RefusalReason.UNGROUNDED_CLAIMS), usage
    return reviewed, usage


async def _ground(
    answer: str, citations: list[SourceChunk], turn: Turn
) -> tuple[GroundingVerdict | None, LLMUsage | None]:
    started = time.perf_counter()
    rendered = rag_answer.render_grounding(answer, citations)
    try:
        result = await asyncio.to_thread(
            _generate,
            rendered.messages,
            temperature=rendered.model_params.temperature,
            max_output_tokens=rendered.model_params.max_output_tokens,
        )
    except LLMError as exc:
        logger.warning(
            "grounding check failed open",
            extra={
                "workspace_id": str(turn.workspace_id),
                "conversation_id": str(turn.conversation.id),
                "layer": "grounding",
                "error": type(exc).__name__,
            },
        )
        return None, None
    _mark_llm(turn, started)
    verdict = parse_grounding(result.text)
    if verdict is None:
        logger.warning(
            "grounding check parse failed",
            extra={
                "workspace_id": str(turn.workspace_id),
                "conversation_id": str(turn.conversation.id),
                "layer": "grounding",
            },
        )
        return None, result.usage
    return verdict, result.usage


def _citations(turn: Turn, indexes: list[int]) -> list[SourceChunk]:
    return rag_answer.cited_sources(turn.sources, indexes)


def _save_refusal(db: Session, turn: Turn, reason: RefusalReason) -> CompletedAnswer:
    reviewed = refused_answer(reason)
    return _save(
        db,
        turn,
        answer=reviewed.answer,
        citations=[],
        usage=turn.rewrite_usage,
        model=None,
        status=reviewed.status,
        refusal_reason=reviewed.refusal_reason,
    )


def _save(
    db: Session,
    turn: Turn,
    *,
    answer: str,
    citations: list[SourceChunk],
    usage: LLMUsage | None,
    model: str | None,
    status: AnswerStatus,
    refusal_reason: RefusalReason | None,
) -> CompletedAnswer:
    latency_ms = int((time.perf_counter() - turn.started) * 1000)
    settings = get_settings()
    debug = build_debug(
        mode=turn.mode,
        trace=turn.trace,
        candidates=turn.candidates,
        rows=_rows_by_id(db, turn.workspace_id, [item.chunk_id for item in turn.candidates]),
        context_ids={source.chunk_id for source in turn.sources},
        model_called=model is not None,
        prompt_ref=turn.prompt_ref,
        model=model,
        usage=usage,
        status=status,
        refusal_reason=refusal_reason,
        k=turn.k,
        reranked=turn.reranked,
        refusal_min_score=settings.refusal_min_score,
        citation_uncited_max_share=settings.citation_uncited_max_share,
    )
    debug_row = debug.model_dump(mode="json")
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
        status=status,
        refusal_reason=refusal_reason,
        prompt_ref=turn.prompt_ref,
        prompt_hash=turn.prompt_hash,
        debug=debug_row,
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
            **_ask_fields(turn, status, refusal_reason),
            "model": model,
            "prompt_ref": turn.prompt_ref,
            "prompt_hash": turn.prompt_hash,
            "latency_ms": latency_ms,
            "prompt_tokens": None if usage is None else usage.prompt_tokens,
            "completion_tokens": None if usage is None else usage.completion_tokens,
            "citations": len(citations),
            "layer": _decision_layer(refusal_reason),
            "top_rerank_score": turn.sources[0].rerank_score if turn.sources else None,
            "refusal_min_score": settings.refusal_min_score,
            **turn.trace.as_dict(),
        },
    )
    closest = list(turn.sources[:CLOSEST_LIMIT]) if status is AnswerStatus.REFUSED else []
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
        status=status,
        refusal_reason=refusal_reason,
        closest_sources=closest,
        prompt_version=turn.prompt_version,
        debug=debug_row,
    )


def _usage_read(usage: LLMUsage | None) -> TokenUsageRead | None:
    if usage is None:
        return None
    return TokenUsageRead(
        prompt_tokens=usage.prompt_tokens,
        completion_tokens=usage.completion_tokens,
    )


def _usage_dict(usage: LLMUsage | None) -> dict[str, int | None] | None:
    read = _usage_read(usage)
    if read is None:
        return None
    return read.model_dump()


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


def _retract_payload(saved: CompletedAnswer) -> dict[str, object]:
    return RetractEvent(text=saved.answer, refusal_reason=saved.refusal_reason).model_dump(
        mode="json"
    )


def _done_payload(saved: CompletedAnswer, *, include_debug: bool) -> dict[str, object]:
    return DoneEvent(
        conversation_id=saved.conversation_id,
        message_id=saved.message_id,
        latency_ms=saved.latency_ms,
        usage=_usage_read(saved.usage),
        model=saved.model,
        retrieval_trace=RetrievalTraceRead.model_validate(saved.trace.as_dict()),
        status=saved.status,
        refusal_reason=saved.refusal_reason,
        prompt_version=saved.prompt_version,
        debug=included_debug(saved.debug, include=include_debug),
    ).model_dump(mode="json")


def _ask_fields(
    turn: Turn, status: AnswerStatus, refusal_reason: RefusalReason | None
) -> dict[str, object]:
    return {
        "workspace_id": str(turn.workspace_id),
        "conversation_id": str(turn.conversation.id),
        "status": status.value,
        "refusal_reason": None if refusal_reason is None else refusal_reason.value,
    }


def _decision_layer(reason: RefusalReason | None) -> str:
    if reason is RefusalReason.NO_RELEVANT_EVIDENCE:
        return "retrieval_gate"
    if reason is RefusalReason.MODEL_DECLINED:
        return "sentinel"
    if reason is RefusalReason.CITATION_VIOLATION:
        return "citation"
    if reason is RefusalReason.UNGROUNDED_CLAIMS:
        return "grounding"
    return "none"


def _mark_llm(turn: Turn, started: float) -> None:
    """Answer generation plus the optional grounding call. Not the rewrite."""
    turn.trace = replace(turn.trace, llm_ms=turn.trace.llm_ms + elapsed_ms(started))
