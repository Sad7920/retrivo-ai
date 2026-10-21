"""Ask a workspace a question. JSON by default, server-sent events when asked."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select

from app.api.ask_service import Turn, complete_ask, iter_events, prepare_turn
from app.api.debug_payload import included_debug
from app.api.deps import DbSession, OwnedWorkspace
from app.core.config import get_settings
from app.db.models import Conversation
from app.rag.answer import CompletedAnswer
from app.rag.citations import SourceChunk
from app.rag.refusal import CLOSEST_LABEL
from app.schemas.ask import (
    SSE_CITATIONS,
    SSE_DONE,
    SSE_ERROR,
    SSE_RETRACT,
    SSE_RETRIEVAL,
    SSE_TOKEN,
    AskRequest,
    AskResponse,
    CitationRead,
    CitationsEvent,
    ClosestSourceRead,
    DoneEvent,
    ErrorEvent,
    RetractEvent,
    RetrievalEvent,
    RetrievalTraceRead,
    RetrievedSourceRead,
    TokenEvent,
    TokenUsageRead,
)

router = APIRouter(prefix="/workspaces", tags=["ask"])

_TITLE_MAX_CHARS = 80

_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}
_SSE_MODELS: dict[str, type[BaseModel]] = {
    SSE_RETRIEVAL: RetrievalEvent,
    SSE_TOKEN: TokenEvent,
    SSE_RETRACT: RetractEvent,
    SSE_CITATIONS: CitationsEvent,
    SSE_DONE: DoneEvent,
    SSE_ERROR: ErrorEvent,
}


@router.post("/{workspace_id}/ask", response_model=None)
async def ask_workspace(
    workspace: OwnedWorkspace,
    payload: AskRequest,
    request: Request,
    db: DbSession,
    stream: Annotated[bool, Query()] = False,
    debug: Annotated[bool, Query()] = False,
) -> AskResponse | StreamingResponse:
    """Answer from the workspace's chunks.

    JSON is the default. `Accept: text/event-stream` or `?stream=true` switches
    to server-sent events: retrieval, token, retract, citations, done, and error.
    `retract` replaces tokens already sent when a check after generation changes
    the answer. `?debug=true` adds the retrieval trace to the JSON body and the
    `done` event. The caller is already the workspace owner; a stranger is 404
    before any debug payload is built. The payload is stored on the message
    either way.
    """
    conversation = _conversation(db, workspace.id, payload.conversation_id, payload.question)
    k = payload.k if payload.k is not None else get_settings().final_k
    turn = await prepare_turn(
        db,
        workspace_id=workspace.id,
        conversation=conversation,
        question=payload.question,
        k=k,
        mode=payload.mode,
        rerank=payload.rerank,
    )
    if _wants_stream(request, stream):
        return StreamingResponse(
            _sse(db, turn, include_debug=debug),
            media_type="text/event-stream",
            headers=_SSE_HEADERS,
        )
    return _response(await complete_ask(db, turn), include_debug=debug)


def _wants_stream(request: Request, stream: bool) -> bool:
    if stream:
        return True
    return "text/event-stream" in request.headers.get("accept", "").lower()


def _conversation(
    db: DbSession,
    workspace_id: uuid.UUID,
    conversation_id: uuid.UUID | None,
    question: str,
) -> Conversation:
    if conversation_id is None:
        return _new_conversation(workspace_id, question)
    row = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.workspace_id == workspace_id,
        )
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return row


def _new_conversation(workspace_id: uuid.UUID, question: str) -> Conversation:
    title = " ".join(question.split())[:_TITLE_MAX_CHARS] or "New conversation"
    return Conversation(id=uuid.uuid4(), workspace_id=workspace_id, title=title)


async def _sse(db: DbSession, turn: Turn, *, include_debug: bool) -> AsyncIterator[str]:
    async for event, data in iter_events(db, turn, include_debug=include_debug):
        yield _format_sse(event, data)


def _format_sse(event: str, data: object) -> str:
    payload = _SSE_MODELS[event].model_validate(data).model_dump(mode="json")
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


def _response(completed: CompletedAnswer, *, include_debug: bool) -> AskResponse:
    usage = None
    if completed.usage is not None:
        usage = TokenUsageRead(
            prompt_tokens=completed.usage.prompt_tokens,
            completion_tokens=completed.usage.completion_tokens,
        )
    return AskResponse(
        conversation_id=completed.conversation_id,
        message_id=completed.message_id,
        answer=completed.answer,
        status=completed.status,
        refusal_reason=completed.refusal_reason,
        citations=[_citation(source) for source in completed.citations],
        sources=[_source(source) for source in completed.sources],
        closest_sources=[_closest(source) for source in completed.closest_sources],
        latency_ms=completed.latency_ms,
        usage=usage,
        model=completed.model,
        prompt_version=completed.prompt_version,
        retrieval_trace=RetrievalTraceRead.model_validate(completed.trace.as_dict()),
        debug=included_debug(completed.debug, include=include_debug),
    )


def _citation(source: SourceChunk) -> CitationRead:
    return CitationRead(
        index=source.index,
        chunk_id=source.chunk_id,
        document_id=source.document_id,
        document_name=source.document_name,
        source_type=source.source_type,
        page_start=source.page_start,
        page_end=source.page_end,
        heading_path=list(source.heading_path),
        paragraph_start=source.paragraph_start,
        paragraph_end=source.paragraph_end,
        text=source.text,
        source_uri=source.source_uri,
        vector_score=source.vector_score,
        vector_rank=source.vector_rank,
        bm25_score=source.bm25_score,
        bm25_rank=source.bm25_rank,
        fused_score=source.fused_score,
        rerank_score=source.rerank_score,
        rerank_rank=source.rerank_rank,
    )


def _source(source: SourceChunk) -> RetrievedSourceRead:
    return RetrievedSourceRead(**_citation(source).model_dump(), score=source.score)


def _closest(source: SourceChunk) -> ClosestSourceRead:
    return ClosestSourceRead(**_source(source).model_dump(), label=CLOSEST_LABEL)
