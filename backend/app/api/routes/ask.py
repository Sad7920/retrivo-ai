"""Ask a workspace a question. JSON by default, server-sent events when asked."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.api.deps import DbSession, OwnedWorkspace
from app.core.config import get_settings
from app.db.models import Conversation
from app.rag.answer import (
    CompletedAnswer,
    Turn,
    complete_ask,
    iter_events,
    new_conversation,
    prepare_turn,
)
from app.rag.citations import SourceChunk
from app.schemas.ask import (
    AskRequest,
    AskResponse,
    CitationRead,
    RetrievedSourceRead,
    TokenUsageRead,
)

router = APIRouter(prefix="/workspaces", tags=["ask"])

_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


@router.post("/{workspace_id}/ask", response_model=None)
async def ask_workspace(
    workspace: OwnedWorkspace,
    payload: AskRequest,
    request: Request,
    db: DbSession,
    stream: Annotated[bool, Query()] = False,
) -> AskResponse | StreamingResponse:
    """Answer from the workspace's chunks.

    JSON is the default. `Accept: text/event-stream` or `?stream=true` switches
    to server-sent events: retrieval, token, citations, done, and error.
    """
    conversation = _conversation(db, workspace.id, payload.conversation_id, payload.question)
    k = payload.k if payload.k is not None else get_settings().retrieval_k
    turn = await prepare_turn(
        db,
        workspace_id=workspace.id,
        conversation=conversation,
        question=payload.question,
        k=k,
    )
    if _wants_stream(request, stream):
        return StreamingResponse(
            _sse(db, turn),
            media_type="text/event-stream",
            headers=_SSE_HEADERS,
        )
    return _response(await complete_ask(db, turn))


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
        return new_conversation(workspace_id, question)
    row = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.workspace_id == workspace_id,
        )
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return row


async def _sse(db: DbSession, turn: Turn) -> AsyncIterator[str]:
    async for event, data in iter_events(db, turn):
        yield _format_sse(event, data)


def _format_sse(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _response(completed: CompletedAnswer) -> AskResponse:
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
        citations=[_citation(source) for source in completed.citations],
        sources=[_source(source) for source in completed.sources],
        latency_ms=completed.latency_ms,
        usage=usage,
        model=completed.model,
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
    )


def _source(source: SourceChunk) -> RetrievedSourceRead:
    return RetrievedSourceRead(**_citation(source).model_dump(), score=source.score)
