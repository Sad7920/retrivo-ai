"""Build the cited-answer prompt. Retrieval lives in app.rag.retrieval."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from app import llm as llm_api
from app.db.models import Conversation, Message, MessageRole
from app.llm.types import ChatMessage, LLMUsage
from app.prompts.loader import Prompt, RenderedPrompt, get_prompt
from app.prompts.models import PromptId
from app.rag.citations import SourceChunk, clean_answer, format_source, strip_markers
from app.rag.refusal import AnswerStatus, RefusalReason
from app.rag.retrieval.base import RetrievalMode, RetrievalTrace, RetrievedChunk

_REWRITE_MAX_CHARS = 500
_HISTORY_SNIPPET_CHARS = 400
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
    trace: RetrievalTrace
    prompt_ref: str
    prompt_hash: str
    prompt_version: str
    temperature: float
    max_output_tokens: int
    mode: RetrievalMode
    k: int
    reranked: bool
    candidates: list[RetrievedChunk]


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
    trace: RetrievalTrace
    status: AnswerStatus
    refusal_reason: RefusalReason | None
    closest_sources: list[SourceChunk]
    prompt_version: str
    debug: dict[str, Any]


def rewrite_question(history: list[Message], question: str) -> tuple[str, LLMUsage | None]:
    """One short call. Returns the original question when there is no history."""
    if not history:
        return question, None
    rendered = get_prompt(PromptId.QUERY_REWRITE).render(
        history=_history_turns(history),
        question=question,
    )
    result = llm_api.get_llm_client().generate(
        rendered.messages,
        temperature=rendered.model_params.temperature,
        max_output_tokens=rendered.model_params.max_output_tokens,
    )
    first_line = result.text.strip().splitlines()[0] if result.text.strip() else ""
    rewritten = " ".join(strip_markers(first_line).split())
    if not rewritten:
        return question, result.usage
    return rewritten[:_REWRITE_MAX_CHARS], result.usage


def new_conversation(workspace_id: uuid.UUID, question: str) -> Conversation:
    title = " ".join(question.split())[:_TITLE_MAX_CHARS] or "New conversation"
    return Conversation(id=uuid.uuid4(), workspace_id=workspace_id, title=title)


def render_answer(question: str, sources: list[SourceChunk]) -> tuple[Prompt, RenderedPrompt]:
    """The context builder. Retrieved text sits under Sources, apart from the instructions."""
    prompt = get_prompt(PromptId.ANSWER)
    context = "\n\n".join(format_source(source) for source in sources)
    return prompt, prompt.render(context=context, question=question)


def render_grounding(answer: str, citations: list[SourceChunk]) -> RenderedPrompt:
    """The optional second call. Only the chunks the answer actually cited."""
    context = "\n\n".join(format_source(source) for source in citations)
    return get_prompt(PromptId.GROUNDING_CHECK).render(answer=answer, context=context)


def _finalize(text: str, sources: list[SourceChunk]) -> tuple[str, list[SourceChunk]]:
    cleaned, indexes = _clean(text, {source.index for source in sources})
    return cleaned, _cited_sources(sources, indexes)


def _cited_sources(sources: list[SourceChunk], indexes: list[int]) -> list[SourceChunk]:
    by_index = {source.index: source for source in sources}
    return [by_index[number] for number in indexes]


def _clean(text: str, valid: set[int]) -> tuple[str, list[int]]:
    cleaned, cited = clean_answer(text, valid)
    return cleaned.strip(), cited


def _history_turns(history: list[Message]) -> list[dict[str, str]]:
    """Speaker and clipped text for the rewrite template. Markers are removed."""
    turns: list[dict[str, str]] = []
    for message in history:
        speaker = "User" if message.role == MessageRole.USER else "Assistant"
        content = " ".join(strip_markers(message.content).split())
        if len(content) > _HISTORY_SNIPPET_CHARS:
            content = content[:_HISTORY_SNIPPET_CHARS]
        turns.append({"speaker": speaker, "content": content})
    return turns
