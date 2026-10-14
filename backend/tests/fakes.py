"""Deterministic stand-ins for the embedder and the LLM.

Vectors are a hash of the text, so tests can index documents without
downloading model weights. They are not semantically meaningful.
The LLM returns a scripted answer and treats a rewrite prompt as an echo
of the question, so follow-up tests do not need a real model.
"""

from __future__ import annotations

import hashlib
import math

from app.llm.types import ChatMessage, LLMResult, LLMUsage


class FakeEmbedder:
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [_vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return _vector(f"query:{text}")


class FakeLLMClient:
    """Scripted model. `fail` is raised from both generate and stream."""

    def __init__(self, answer: str = "The city pays a rebate of 2400 dollars [1].") -> None:
        self.answer = answer
        self.fail: Exception | None = None
        self.calls: list[list[ChatMessage]] = []
        self.params: list[dict[str, object]] = []
        self.model = "fake-gemini"
        # JSON returned when the grounding prompt is used. None means supported.
        self.grounding: str | None = None

    def generate(self, messages: list[ChatMessage], **params: object) -> LLMResult:
        self.calls.append(list(messages))
        self.params.append(dict(params))
        if self.fail is not None:
            raise self.fail
        return LLMResult(
            text=self._reply(messages),
            usage=LLMUsage(prompt_tokens=10, completion_tokens=5),
            latency_ms=4,
            model=self.model,
        )

    def stream(self, messages: list[ChatMessage], **params: object) -> _FakeTokenStream:
        result = self.generate(messages, **params)
        return _FakeTokenStream(result.text, result.usage, result.model, result.latency_ms)

    def _reply(self, messages: list[ChatMessage]) -> str:
        system = "\n".join(message.content for message in messages if message.role == "system")
        if "standalone search query" in system:
            user = messages[-1].content
            if "Question:" in user:
                return user.rsplit("Question:", 1)[-1].strip()
            return user.strip()
        if "unsupported_claims" in system:
            if self.grounding is None:
                return '{"supported": true, "unsupported_claims": []}'
            return self.grounding
        return self.answer


class _FakeTokenStream:
    def __init__(self, text: str, usage: LLMUsage, model: str, latency_ms: int) -> None:
        self._parts = [text[index : index + 5] for index in range(0, len(text), 5)] or []
        self._index = 0
        self.usage = usage
        self.model = model
        self.latency_ms = latency_ms

    def __aiter__(self) -> _FakeTokenStream:
        return self

    async def __anext__(self) -> str:
        if self._index >= len(self._parts):
            raise StopAsyncIteration
        part = self._parts[self._index]
        self._index += 1
        return part


def _vector(text: str) -> list[float]:
    digest = hashlib.sha256(text.encode()).digest()
    raw = [(byte / 127.5) - 1.0 for byte in digest[:8]]
    norm = math.sqrt(sum(value * value for value in raw)) or 1.0
    return [value / norm for value in raw]
