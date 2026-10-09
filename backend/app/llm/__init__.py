"""LLM client. Callers use `get_llm_client()` and never the Gemini SDK."""

from __future__ import annotations

import threading

from app.llm.gemini import GeminiClient
from app.llm.types import (
    ChatMessage,
    LLMClient,
    LLMError,
    LLMRateLimitError,
    LLMResult,
    LLMStream,
    LLMUnavailableError,
    LLMUsage,
    add_usage,
)

_client: LLMClient | None = None
_lock = threading.Lock()


def get_llm_client() -> LLMClient:
    global _client
    if _client is None:
        with _lock:
            if _client is None:
                _client = GeminiClient()
    return _client


__all__ = [
    "ChatMessage",
    "GeminiClient",
    "LLMClient",
    "LLMError",
    "LLMRateLimitError",
    "LLMResult",
    "LLMStream",
    "LLMUnavailableError",
    "LLMUsage",
    "add_usage",
    "get_llm_client",
]
