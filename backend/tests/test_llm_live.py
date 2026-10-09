"""Optional call to the real Gemini API. Skipped unless pytest is run with --live."""

import os

import pytest

from app.llm.gemini import GeminiClient
from app.llm.types import ChatMessage


@pytest.mark.live
def test_gemini_generate_live() -> None:
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        pytest.skip("GEMINI_API_KEY is not set")
    client = GeminiClient(api_key=api_key, max_retries=1)
    result = client.generate(
        [
            ChatMessage(role="system", content="Reply with the single word pong."),
            ChatMessage(role="user", content="ping"),
        ],
        temperature=0,
        max_output_tokens=16,
    )
    assert "pong" in result.text.lower()
    assert result.model
    assert result.latency_ms >= 0
