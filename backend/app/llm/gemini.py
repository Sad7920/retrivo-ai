"""Gemini calls through the official Google Gen AI SDK.

`google-genai` 2.29 measures `HttpOptions.timeout` in milliseconds. Its own
retry is off (`HttpRetryOptions(attempts=1)`); this module retries 429 and 5xx
with exponential backoff and jitter, then raises `LLMRateLimitError` so the
API can answer 429 without the provider's error body.
"""

from __future__ import annotations

import asyncio
import logging
import random
import time
from collections.abc import Callable
from typing import Any

import httpx
from google import genai
from google.genai import errors, types

from app.core.config import Settings, get_settings
from app.llm.types import (
    ChatMessage,
    LLMError,
    LLMRateLimitError,
    LLMResult,
    LLMStream,
    LLMUnavailableError,
    LLMUsage,
)

logger = logging.getLogger(__name__)

# 408 and the 5xx set match the SDK's own retry list. 429 is included so a
# rate limit is retried before we tell the caller to wait.
_RETRYABLE_STATUS = frozenset({408, 429, 500, 502, 503, 504})
_BACKOFF_CAP_SECONDS = 8.0
_TRANSIENT = (httpx.TransportError, TimeoutError)


class GeminiClient:
    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
        max_retries: int | None = None,
        retry_base_seconds: float | None = None,
        sdk: Any = None,
    ) -> None:
        settings: Settings | None = None

        def settings_or_load() -> Settings:
            nonlocal settings
            if settings is None:
                settings = get_settings()
            return settings

        self.api_key = api_key if api_key is not None else settings_or_load().gemini_api_key
        self.model = model or settings_or_load().gemini_model
        timeout = (
            timeout_seconds
            if timeout_seconds is not None
            else settings_or_load().gemini_timeout_seconds
        )
        self.timeout_ms = int(timeout * 1000)
        self.max_retries = (
            max_retries if max_retries is not None else settings_or_load().gemini_max_retries
        )
        self.retry_base_seconds = (
            retry_base_seconds
            if retry_base_seconds is not None
            else settings_or_load().gemini_retry_base_seconds
        )
        self._sdk_client = sdk

    def generate(self, messages: list[ChatMessage], **params: Any) -> LLMResult:
        contents, config = _request(messages, params)
        started = time.perf_counter()

        def call() -> Any:
            return self._sdk().models.generate_content(
                model=self.model,
                contents=contents,
                config=config,
            )

        response = self._retry_sync(call)
        return LLMResult(
            text=response.text or "",
            usage=_usage_of(response),
            latency_ms=_millis(started),
            model=self.model,
        )

    def stream(self, messages: list[ChatMessage], **params: Any) -> LLMStream:
        return _GeminiTokenStream(self, messages, params)

    def _sdk(self) -> Any:
        if self._sdk_client is not None:
            return self._sdk_client
        if not self.api_key:
            raise LLMError("GEMINI_API_KEY is not set.")
        # attempts=1 disables the SDK retry so a 429 surfaces here, where we
        # can turn it into LLMRateLimitError after our own backoff.
        self._sdk_client = genai.Client(
            api_key=self.api_key,
            http_options=types.HttpOptions(
                timeout=self.timeout_ms,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        return self._sdk_client

    @property
    def _attempts(self) -> int:
        return self.max_retries + 1

    def _retry_sync(self, call: Callable[[], Any]) -> Any:
        for attempt in range(self._attempts):
            try:
                return call()
            except Exception as exc:
                self._give_up_or_wait(exc, attempt, time.sleep)
        raise LLMError("The model could not complete the answer. Try again.")

    def _give_up_or_wait(self, exc: Exception, attempt: int, sleep: Callable[[float], Any]) -> None:
        if not _is_provider_error(exc):
            raise exc
        if _is_retryable(exc) and attempt < self._attempts - 1:
            delay = backoff_seconds(attempt, self.retry_base_seconds)
            logger.info(
                "llm retrying",
                extra={"attempt": attempt + 1, "status": _status_code(exc), "delay_seconds": delay},
            )
            sleep(delay)
            return
        logger.warning(
            "llm call failed",
            extra={"status": _status_code(exc), "error": type(exc).__name__},
        )
        raise _to_error(exc) from exc


class _GeminiTokenStream:
    def __init__(
        self, client: GeminiClient, messages: list[ChatMessage], params: dict[str, Any]
    ) -> None:
        self._client = client
        self._contents, self._config = _request(messages, params)
        self._iterator: Any = None
        self._pending: list[Any] = []
        self._opened = False
        self._started = time.perf_counter()
        self.usage = LLMUsage()
        self.latency_ms = 0
        self.model = client.model

    def __aiter__(self) -> _GeminiTokenStream:
        return self

    async def __anext__(self) -> str:
        while True:
            try:
                chunk = await self._next_chunk()
            except StopAsyncIteration:
                self.latency_ms = _millis(self._started)
                raise
            self.usage = _prefer_usage(self.usage, chunk)
            text = chunk.text or ""
            if text:
                self.latency_ms = _millis(self._started)
                return text

    async def _next_chunk(self) -> Any:
        if not self._opened:
            await self._open()
        if self._pending:
            return self._pending.pop(0)
        if self._iterator is None:
            raise StopAsyncIteration
        return await self._iterator.__anext__()

    async def _open(self) -> None:
        for attempt in range(self._client._attempts):
            try:
                iterator = await self._client._sdk().aio.models.generate_content_stream(
                    model=self._client.model,
                    contents=self._contents,
                    config=self._config,
                )
                try:
                    first = await iterator.__anext__()
                except StopAsyncIteration:
                    self._iterator = None
                    self._opened = True
                    self.latency_ms = _millis(self._started)
                    return
            except StopAsyncIteration:
                raise
            except Exception as exc:
                await self._retry_or_raise(exc, attempt)
                continue
            self._pending.append(first)
            self._iterator = iterator
            self._opened = True
            return
        raise LLMError("The model could not complete the answer. Try again.")

    async def _retry_or_raise(self, exc: Exception, attempt: int) -> None:
        if not _is_provider_error(exc):
            raise exc
        if _is_retryable(exc) and attempt < self._client._attempts - 1:
            delay = backoff_seconds(attempt, self._client.retry_base_seconds)
            logger.info(
                "llm retrying",
                extra={"attempt": attempt + 1, "status": _status_code(exc), "delay_seconds": delay},
            )
            await asyncio.sleep(delay)
            return
        logger.warning(
            "llm call failed",
            extra={"status": _status_code(exc), "error": type(exc).__name__},
        )
        raise _to_error(exc) from exc


def backoff_seconds(attempt: int, base: float) -> float:
    """Exponential delay plus a small jitter. `attempt` is zero for the first retry."""
    exp = min(base * (2**attempt), _BACKOFF_CAP_SECONDS)
    return exp + random.uniform(0, base)


def _request(
    messages: list[ChatMessage], params: dict[str, Any]
) -> tuple[list[types.Content], types.GenerateContentConfig]:
    system_parts: list[str] = []
    contents: list[types.Content] = []
    for message in messages:
        if message.role == "system":
            system_parts.append(message.content)
            continue
        role = "model" if message.role == "assistant" else "user"
        contents.append(
            types.Content(role=role, parts=[types.Part.from_text(text=message.content)])
        )
    if not contents:
        raise LLMError("The model request had no user message.")
    config = types.GenerateContentConfig(
        system_instruction="\n\n".join(system_parts) or None,
        temperature=params.get("temperature"),
        max_output_tokens=params.get("max_output_tokens"),
        top_p=params.get("top_p"),
    )
    return contents, config


def _usage_of(response: Any) -> LLMUsage:
    meta = getattr(response, "usage_metadata", None)
    if meta is None:
        return LLMUsage()
    return LLMUsage(
        prompt_tokens=getattr(meta, "prompt_token_count", None),
        completion_tokens=getattr(meta, "candidates_token_count", None),
    )


def _prefer_usage(current: LLMUsage, response: Any) -> LLMUsage:
    fresh = _usage_of(response)
    if fresh.prompt_tokens is None and fresh.completion_tokens is None:
        return current
    return fresh


def _status_code(exc: Exception) -> int | None:
    if isinstance(exc, errors.APIError):
        code = exc.code
        return code if isinstance(code, int) else None
    return None


def _is_provider_error(exc: Exception) -> bool:
    return isinstance(exc, errors.APIError) or isinstance(exc, _TRANSIENT)


def _is_retryable(exc: Exception) -> bool:
    code = _status_code(exc)
    return code in _RETRYABLE_STATUS or isinstance(exc, _TRANSIENT)


def _to_error(exc: Exception) -> LLMError:
    code = _status_code(exc)
    if code == 429:
        return LLMRateLimitError()
    if code in _RETRYABLE_STATUS or isinstance(exc, _TRANSIENT):
        return LLMUnavailableError()
    if code in (401, 403):
        return LLMError("The model rejected the API key.")
    return LLMError("The model rejected the request.")


def _millis(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)
