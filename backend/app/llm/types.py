"""LLM interface shared by Gemini and the test double.

`stream` yields text deltas. The iterator also carries `usage`, `latency_ms`
and `model`, filled in as tokens arrive and final once it is exhausted.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Literal, Protocol

RATE_LIMIT_MESSAGE = "The model is rate limited, try again shortly."
UNAVAILABLE_MESSAGE = "The model is unavailable. Try again shortly."


class LLMError(Exception):
    """The model call failed. The message is safe to show to the caller."""


class LLMRateLimitError(LLMError):
    def __init__(self, message: str = RATE_LIMIT_MESSAGE) -> None:
        super().__init__(message)


class LLMUnavailableError(LLMError):
    def __init__(self, message: str = UNAVAILABLE_MESSAGE) -> None:
        super().__init__(message)


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class LLMUsage:
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


@dataclass(frozen=True)
class LLMResult:
    text: str
    usage: LLMUsage
    latency_ms: int
    model: str


def add_usage(left: LLMUsage | None, right: LLMUsage | None) -> LLMUsage | None:
    """Sum token counts. A missing side is ignored; two missing counts stay missing."""
    if left is None and right is None:
        return None
    left = left or LLMUsage()
    right = right or LLMUsage()
    return LLMUsage(
        prompt_tokens=_sum_optional(left.prompt_tokens, right.prompt_tokens),
        completion_tokens=_sum_optional(left.completion_tokens, right.completion_tokens),
    )


def _sum_optional(left: int | None, right: int | None) -> int | None:
    if left is None:
        return right
    if right is None:
        return left
    return left + right


class LLMStream(Protocol):
    """Async iterator of text deltas, plus call metadata."""

    usage: LLMUsage
    latency_ms: int
    model: str

    def __aiter__(self) -> AsyncIterator[str]: ...

    async def __anext__(self) -> str: ...


class LLMClient(Protocol):
    def generate(self, messages: list[ChatMessage], **params: Any) -> LLMResult: ...

    def stream(self, messages: list[ChatMessage], **params: Any) -> LLMStream: ...
