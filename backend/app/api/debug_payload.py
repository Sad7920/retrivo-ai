"""Build the debug payload stored on an assistant message.

The HTTP layer decides whether `/ask` includes it. The message row always
keeps a copy, and only the workspace owner can read that row.
"""

from __future__ import annotations

from app.db.models import Chunk, Document
from app.llm.types import LLMUsage
from app.rag.refusal import AnswerStatus, RefusalReason
from app.rag.retrieval.base import RetrievalMode, RetrievalTrace, RetrievedChunk
from app.schemas.ask import (
    DebugCandidateRead,
    DebugRead,
    DebugThresholdsRead,
    RetrievalTraceRead,
    TokenUsageRead,
)

# Long enough to recognise the passage in the table. The source panel uses `text`.
_SNIPPET_CHARS = 180


def build_debug(
    *,
    mode: RetrievalMode,
    trace: RetrievalTrace,
    candidates: list[RetrievedChunk],
    rows: dict[str, tuple[Chunk, Document]],
    context_ids: set[str],
    model_called: bool,
    prompt_ref: str,
    model: str | None,
    usage: LLMUsage | None,
    status: AnswerStatus,
    refusal_reason: RefusalReason | None,
    k: int,
    reranked: bool,
    refusal_min_score: float,
    citation_uncited_max_share: float,
) -> DebugRead:
    built: list[DebugCandidateRead] = []
    for candidate in candidates:
        pair = rows.get(candidate.chunk_id)
        if pair is None:
            continue
        chunk, document = pair
        built.append(
            _candidate(
                candidate,
                chunk,
                document,
                context_ids=context_ids,
                model_called=model_called,
            )
        )
    usage_read = None
    if usage is not None:
        usage_read = TokenUsageRead(
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
        )
    return DebugRead(
        mode=mode,
        timings=RetrievalTraceRead.model_validate(trace.as_dict()),
        candidates=built,
        prompt_ref=prompt_ref,
        model=model,
        token_usage=usage_read,
        status=status,
        refusal_reason=refusal_reason,
        thresholds=DebugThresholdsRead(
            refusal_min_score=refusal_min_score,
            citation_uncited_max_share=citation_uncited_max_share,
            k=k,
            rerank=reranked,
        ),
    )


def included_debug(stored: object, *, include: bool) -> DebugRead | None:
    """The stored payload, or nothing when the request did not ask for it.

    JSON `/ask` and the SSE `done` event both go through this so the two
    responses cannot drift.
    """
    if not include:
        return None
    return DebugRead.model_validate(stored)


def _candidate(
    candidate: RetrievedChunk,
    chunk: Chunk,
    document: Document,
    *,
    context_ids: set[str],
    model_called: bool,
) -> DebugCandidateRead:
    path = [part for part in list(chunk.heading_path or []) if part]
    return DebugCandidateRead(
        chunk_id=candidate.chunk_id,
        document_id=document.id,
        document_name=document.name,
        source_type=document.source_type,
        page=chunk.page_start,
        page_end=chunk.page_end,
        heading=_heading(path),
        heading_path=path,
        paragraph_start=chunk.paragraph_start,
        paragraph_end=chunk.paragraph_end,
        snippet=_snippet(chunk.text),
        text=chunk.text,
        source_uri=document.source_uri,
        vector_rank=candidate.vector_rank,
        vector_score=candidate.vector_score,
        bm25_rank=candidate.bm25_rank,
        bm25_score=candidate.bm25_score,
        fused_rank=candidate.fused_rank,
        fused_score=candidate.fused_score,
        rerank_rank=candidate.rerank_rank,
        rerank_score=candidate.rerank_score,
        used_in_context=model_called and candidate.chunk_id in context_ids,
    )


def _heading(path: list[str]) -> str | None:
    if not path:
        return None
    return " › ".join(path)


def _snippet(text: str) -> str:
    flat = " ".join(text.split())
    if len(flat) <= _SNIPPET_CHARS:
        return flat
    return flat[:_SNIPPET_CHARS].rstrip() + "…"
