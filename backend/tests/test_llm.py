"""Gemini client retries and error translation. The SDK is mocked; no network."""

import asyncio
from types import SimpleNamespace

import pytest
from google.genai import errors

from app.llm.gemini import GeminiClient
from app.llm.types import (
    RATE_LIMIT_MESSAGE,
    ChatMessage,
    LLMError,
    LLMRateLimitError,
    LLMUnavailableError,
)


def _client(**kwargs: object) -> GeminiClient:
    defaults: dict[str, object] = {
        "api_key": "test-key",
        "model": "gemini-2.5-flash",
        "timeout_seconds": 5,
        "max_retries": 2,
        "retry_base_seconds": 0.5,
    }
    defaults.update(kwargs)
    return GeminiClient(**defaults)  # type: ignore[arg-type]


def _response(text: str = "pong") -> SimpleNamespace:
    return SimpleNamespace(
        text=text,
        usage_metadata=SimpleNamespace(prompt_token_count=11, candidates_token_count=3),
    )


def _rate_limit() -> errors.ClientError:
    return errors.ClientError(429, {"message": "quota secret", "status": "RESOURCE_EXHAUSTED"})


def test_retries_429_then_returns_the_success(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []
    monkeypatch.setattr("app.llm.gemini.time.sleep", lambda seconds: slept.append(seconds))
    monkeypatch.setattr("app.llm.gemini.random.uniform", lambda _a, _b: 0.0)
    calls = {"n": 0}

    def generate_content(**_kwargs: object) -> SimpleNamespace:
        calls["n"] += 1
        if calls["n"] < 3:
            raise _rate_limit()
        return _response()

    client = _client(sdk=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))
    result = client.generate([ChatMessage(role="user", content="hi")])
    assert result.text == "pong"
    assert result.usage.prompt_tokens == 11
    assert result.usage.completion_tokens == 3
    assert result.model == "gemini-2.5-flash"
    assert result.latency_ms >= 0
    assert calls["n"] == 3
    assert slept == [0.5, 1.0]


def test_exhausted_429_is_a_rate_limit_error_without_the_upstream_body(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.llm.gemini.time.sleep", lambda _seconds: None)
    calls = {"n": 0}

    def generate_content(**_kwargs: object) -> SimpleNamespace:
        calls["n"] += 1
        raise _rate_limit()

    client = _client(sdk=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))
    with pytest.raises(LLMRateLimitError) as caught:
        client.generate([ChatMessage(role="user", content="hi")])
    assert str(caught.value) == RATE_LIMIT_MESSAGE
    assert "secret" not in str(caught.value)
    assert calls["n"] == 3


def test_client_error_is_not_retried(monkeypatch: pytest.MonkeyPatch) -> None:
    slept: list[float] = []
    monkeypatch.setattr("app.llm.gemini.time.sleep", lambda seconds: slept.append(seconds))
    calls = {"n": 0}

    def generate_content(**_kwargs: object) -> SimpleNamespace:
        calls["n"] += 1
        raise errors.ClientError(400, {"message": "bad secret", "status": "INVALID_ARGUMENT"})

    client = _client(sdk=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))
    with pytest.raises(LLMError) as caught:
        client.generate([ChatMessage(role="user", content="hi")])
    assert not isinstance(caught.value, LLMRateLimitError)
    assert "secret" not in str(caught.value)
    assert calls["n"] == 1
    assert slept == []


def test_server_error_becomes_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.llm.gemini.time.sleep", lambda _seconds: None)

    def generate_content(**_kwargs: object) -> SimpleNamespace:
        raise errors.ServerError(503, {"message": "down", "status": "UNAVAILABLE"})

    client = _client(
        max_retries=0,
        sdk=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)),
    )
    with pytest.raises(LLMUnavailableError):
        client.generate([ChatMessage(role="user", content="hi")])


def test_stream_retries_then_yields_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _no_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr("app.llm.gemini.asyncio.sleep", _no_sleep)
    calls = {"n": 0}

    async def generate_content_stream(**_kwargs: object):
        calls["n"] += 1
        if calls["n"] == 1:
            raise _rate_limit()

        async def chunks():
            yield SimpleNamespace(text="po", usage_metadata=None)
            yield SimpleNamespace(
                text="ng",
                usage_metadata=SimpleNamespace(prompt_token_count=2, candidates_token_count=1),
            )

        return chunks()

    sdk = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content_stream=generate_content_stream))
    )
    client = _client(sdk=sdk)

    async def collect() -> tuple[str, int | None]:
        stream = client.stream([ChatMessage(role="user", content="hi")])
        text = "".join([part async for part in stream])
        return text, stream.usage.completion_tokens

    text, completion_tokens = asyncio.run(collect())
    assert text == "pong"
    assert completion_tokens == 1
    assert calls["n"] == 2


def test_missing_api_key_is_a_clean_error() -> None:
    client = GeminiClient(api_key="", model="gemini-2.5-flash", max_retries=0)
    with pytest.raises(LLMError, match="GEMINI_API_KEY"):
        client.generate([ChatMessage(role="user", content="hi")])


def test_sdk_timeout_is_milliseconds_and_sdk_retry_is_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: dict[str, object] = {}

    class _Captured:
        def __init__(self, **kwargs: object) -> None:
            created.update(kwargs)

    monkeypatch.setattr("app.llm.gemini.genai.Client", _Captured)
    client = GeminiClient(api_key="k", model="gemini-2.5-flash", timeout_seconds=12)
    client._sdk()
    options = created["http_options"]
    assert options.timeout == 12000  # type: ignore[attr-defined]
    assert options.retry_options.attempts == 1  # type: ignore[attr-defined]
