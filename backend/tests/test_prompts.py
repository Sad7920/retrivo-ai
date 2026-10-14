"""Prompt catalog: validation, render, hash, overrides, and the CLI."""

from __future__ import annotations

import hashlib
import logging
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from jinja2 import StrictUndefined
from jinja2.sandbox import SandboxedEnvironment

from app.core.config import get_settings
from app.db.models import Message, MessageRole
from app.prompts import PromptError, boot_prompts, get_prompt, validate_active_prompts
from app.prompts.loader import _ENV, load_manifest, prompts_dir
from app.prompts.models import MANIFEST_FILENAME
from app.rag.answer import rewrite_question
from app.rag.prompts import SENTINEL
from tests.fakes import FakeLLMClient

BACKEND = Path(__file__).resolve().parents[1]

_ANSWER_SYSTEM = """\
You answer questions using only the numbered sources in the user message.

Rules:
- Use only those sources. Never use outside knowledge.
- Every sentence that states a fact must end with a citation like [1].
- A sentence drawn from several sources cites each of them.
- If the sources do not support an answer, reply with exactly this sentinel and nothing else:
  INSUFFICIENT_EVIDENCE
- Do not add a citation to that sentinel.
- Be concise.
"""

_REWRITE_SYSTEM = """\
Rewrite the latest user question as one standalone search query.
Use the conversation only to resolve pronouns and omitted context.
Return the query only, with no citation markers and no explanation.
If the question is already standalone, return it unchanged.
"""

_GROUNDING_SYSTEM = """\
You check whether an answer is supported by the cited sources.
Return one JSON object and no other text:
{"supported": true, "unsupported_claims": []}
supported is false when a factual claim is not in the sources.
unsupported_claims lists those claims, and is empty when supported is true.
"""

_VALID = """\
id: answer
version: v1
description: A valid test prompt.
changelog:
  - version: v1
    date: 2026-10-13
    note: Fixture.
model_params:
  temperature: 0.2
  max_output_tokens: 32
variables:
  - question
templates:
  system: "Answer from the sources.\\n"
  user: "Question: {{ question }}\\n"
"""


def _catalog(tmp_path: Path, body: str, *, manifest: str = "answer: v1\n") -> None:
    (tmp_path / MANIFEST_FILENAME).write_text(manifest, encoding="utf-8")
    (tmp_path / "answer.v1.yaml").write_text(body, encoding="utf-8")


def _cli(*args: str, overrides: str | None = None) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    if overrides is not None:
        env["PROMPT_OVERRIDES"] = overrides
    return subprocess.run(
        [sys.executable, "-m", "app.prompts", *args],
        cwd=BACKEND,
        env=env,
        check=False,
        capture_output=True,
        text=True,
    )


def test_render_uses_strict_undefined() -> None:
    assert isinstance(_ENV, SandboxedEnvironment)
    assert _ENV.undefined is StrictUndefined


def test_good_file_loads_and_renders(tmp_path: Path) -> None:
    _catalog(tmp_path, _VALID)
    validate_active_prompts(tmp_path)
    rendered = get_prompt("answer", root=tmp_path).render(question="Hi")
    assert rendered.messages[0].content == "Answer from the sources.\n"
    assert rendered.messages[1].content == "Question: Hi\n"
    assert rendered.model_params.temperature == 0.2
    assert rendered.model_params.max_output_tokens == 32


def test_missing_variable_is_rejected(tmp_path: Path) -> None:
    body = _VALID.replace("  - question\n", "  - question\n  - audience\n")
    _catalog(tmp_path, body)
    with pytest.raises(PromptError, match="missing variable\\(s\\) audience") as raised:
        validate_active_prompts(tmp_path)
    assert "answer.v1.yaml" in str(raised.value)


def test_undeclared_variable_is_rejected(tmp_path: Path) -> None:
    body = _VALID.replace(
        'user: "Question: {{ question }}\\n"',
        'user: "Question: {{ question }} {{ secret }}\\n"',
    )
    _catalog(tmp_path, body)
    with pytest.raises(PromptError, match="undeclared variable\\(s\\) secret") as raised:
        validate_active_prompts(tmp_path)
    assert "answer.v1.yaml" in str(raised.value)


def test_malformed_file_is_rejected(tmp_path: Path) -> None:
    _catalog(tmp_path, "id: answer\nversion: v1\n")
    with pytest.raises(PromptError, match="malformed"):
        validate_active_prompts(tmp_path)


def test_filename_must_match_the_declared_version(tmp_path: Path) -> None:
    body = _VALID.replace("version: v1\n", "version: v2\n", 1).replace(
        "  - version: v1\n",
        "  - version: v2\n",
    )
    _catalog(tmp_path, body)
    with pytest.raises(PromptError, match="does not match the filename"):
        validate_active_prompts(tmp_path)


def test_unknown_version_is_rejected() -> None:
    with pytest.raises(PromptError, match=r"answer\.v9\.yaml"):
        get_prompt("answer", "v9")


def test_boot_refuses_a_broken_prompt_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    body = _VALID.replace(
        'user: "Question: {{ question }}\\n"',
        'user: "Question: {{ question }} {{ secret }}\\n"',
    )
    _catalog(tmp_path, body)
    monkeypatch.setattr("app.prompts.loader.prompts_dir", lambda: tmp_path)
    match = "Refusing to start: .*undeclared variable"
    with caplog.at_level(logging.ERROR, logger="app.prompts.loader"):
        with pytest.raises(RuntimeError, match=match) as raised:
            boot_prompts()
    assert "answer.v1.yaml" in str(raised.value)
    failed = [record for record in caplog.records if record.message == "prompt validation failed"]
    assert failed
    assert "answer.v1.yaml" in failed[0].error


def test_app_checks_prompts_before_serving() -> None:
    source = (BACKEND / "app" / "main.py").read_text(encoding="utf-8")
    assert "boot_prompts()" in source


def test_shipped_prompts_match_the_migrated_text() -> None:
    validate_active_prompts()
    assert load_manifest(prompts_dir()).versions == {
        "answer": "v1",
        "query_rewrite": "v1",
        "grounding_check": "v1",
    }
    answer = get_prompt("answer")
    assert answer.ref == "answer@v1"
    assert answer.version == "v1"
    rendered = answer.render(context="CTX", question="Q")
    assert rendered.ref == answer.ref
    assert rendered.content_hash == answer.content_hash
    assert rendered.messages[0].content == _ANSWER_SYSTEM
    assert SENTINEL in rendered.messages[0].content
    assert rendered.messages[1].content == "Sources:\nCTX\n\nQuestion: Q\n"
    assert rendered.model_params.temperature == 0.2
    assert rendered.model_params.max_output_tokens == 1024

    rewrite = get_prompt("query_rewrite").render(
        history=[{"speaker": "User", "content": "Hi"}],
        question="When?",
    )
    assert rewrite.messages[0].content == _REWRITE_SYSTEM
    assert rewrite.messages[1].content == "Conversation:\nUser: Hi\nQuestion: When?"
    assert rewrite.model_params.temperature == 0
    assert rewrite.model_params.max_output_tokens == 128

    grounding = get_prompt("grounding_check").render(answer="A", context="C")
    assert grounding.messages[0].content == _GROUNDING_SYSTEM
    assert grounding.messages[1].content == "Answer:\nA\n\nSources:\nC\n"
    assert grounding.model_params.max_output_tokens == 256


def test_content_hash_is_the_file_sha256() -> None:
    path = prompts_dir() / "answer.v1.yaml"
    prompt = get_prompt("answer", "v1")
    assert prompt.content_hash == hashlib.sha256(path.read_bytes()).hexdigest()
    assert get_prompt("answer", "v1").content_hash == prompt.content_hash
    assert len(prompt.content_hash) == 64


def test_v2_stays_inactive_until_overridden(monkeypatch: pytest.MonkeyPatch) -> None:
    assert get_prompt("answer").version == "v1"
    assert (prompts_dir() / "answer.v2.yaml").is_file()
    variant = get_prompt("answer", "v2")
    assert "Be brief." in variant.render(context="c", question="q").messages[0].content
    assert variant.content_hash != get_prompt("answer", "v1").content_hash

    monkeypatch.setenv("PROMPT_OVERRIDES", "answer=v2")
    get_settings.cache_clear()
    selected = get_prompt("answer")
    assert selected.ref == "answer@v2"
    assert get_prompt("answer", "v1").version == "v1"
    rendered = selected.render(context="c", question="q")
    assert "Be brief." in rendered.messages[0].content
    assert "Be concise." not in rendered.messages[0].content


def test_render_rejects_a_missing_or_extra_variable() -> None:
    prompt = get_prompt("answer")
    with pytest.raises(PromptError, match="missing variable"):
        prompt.render(context="only")
    with pytest.raises(PromptError, match="undeclared variable"):
        prompt.render(context="c", question="q", extra="no")


def test_unknown_override_and_bad_syntax_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PROMPT_OVERRIDES", "nope=v1")
    get_settings.cache_clear()
    with pytest.raises(PromptError, match="unknown prompt"):
        validate_active_prompts()

    monkeypatch.setenv("PROMPT_OVERRIDES", "answer")
    get_settings.cache_clear()
    with pytest.raises(PromptError, match="answer=v2"):
        get_prompt("answer")

    monkeypatch.setenv("PROMPT_OVERRIDES", "answer=v2,query_rewrite=v1")
    get_settings.cache_clear()
    assert get_prompt("answer").ref == "answer@v2"
    assert get_prompt("query_rewrite").ref == "query_rewrite@v1"

    monkeypatch.setenv("PROMPT_OVERRIDES", "answer=v9")
    get_settings.cache_clear()
    with pytest.raises(PromptError, match=r"answer\.v9\.yaml"):
        get_prompt("answer")

    monkeypatch.setenv("PROMPT_OVERRIDES", "answer=v2,answer=v1")
    get_settings.cache_clear()
    with pytest.raises(PromptError, match="repeats 'answer'"):
        get_prompt("answer")
    get_settings.cache_clear()


def test_boot_logs_active_refs_and_warns_on_override(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    get_settings.cache_clear()
    with caplog.at_level(logging.INFO, logger="app.prompts.loader"):
        boot_prompts()
    active = {
        record.prompt_ref: record.prompt_hash
        for record in caplog.records
        if record.message == "active prompt"
    }
    assert active == {
        "answer@v1": get_prompt("answer", "v1").content_hash,
        "query_rewrite@v1": get_prompt("query_rewrite").content_hash,
        "grounding_check@v1": get_prompt("grounding_check").content_hash,
    }
    assert not any(record.message == "prompt override active" for record in caplog.records)

    caplog.clear()
    monkeypatch.setenv("PROMPT_OVERRIDES", "answer=v2")
    get_settings.cache_clear()
    with caplog.at_level(logging.INFO, logger="app.prompts.loader"):
        boot_prompts()
    warnings = [record for record in caplog.records if record.message == "prompt override active"]
    assert len(warnings) == 1
    assert warnings[0].levelno == logging.WARNING
    assert warnings[0].prompt_ref == "answer@v2"
    assert warnings[0].prompt_hash == get_prompt("answer", "v2").content_hash
    monkeypatch.setenv("PROMPT_OVERRIDES", "")
    get_settings.cache_clear()


def test_rewrite_transcript_keeps_the_old_shape(llm: FakeLLMClient) -> None:
    history = [
        Message(
            conversation_id=uuid.uuid4(),
            role=MessageRole.USER,
            content="What is the rebate?",
        ),
        Message(
            conversation_id=uuid.uuid4(),
            role=MessageRole.ASSISTANT,
            content="It is 2400 [1].",
        ),
    ]
    rewritten, usage = rewrite_question(history, "When does it apply?")
    assert rewritten == "When does it apply?"
    assert usage is not None
    assert llm.calls[-1][1].content == (
        "Conversation:\n"
        "User: What is the rebate?\n"
        "Assistant: It is 2400 .\n"
        "Question: When does it apply?"
    )
    assert llm.params[-1]["temperature"] == 0
    assert llm.params[-1]["max_output_tokens"] == 128

    long = Message(
        conversation_id=uuid.uuid4(),
        role=MessageRole.USER,
        content="word " * 200,
    )
    rewrite_question([long], "Next?")
    line = llm.calls[-1][1].content.splitlines()[1]
    assert line.startswith("User: ")
    assert len(line.removeprefix("User: ")) == 400

    untouched, skipped = rewrite_question([], "Hello")
    assert untouched == "Hello"
    assert skipped is None


def test_cli_list_show_and_diff() -> None:
    listed = _cli("list")
    assert listed.returncode == 0, listed.stderr
    assert "answer@v1" in listed.stdout
    assert "query_rewrite@v1" in listed.stdout
    assert "grounding_check@v1" in listed.stdout
    assert "answer@v2" not in listed.stdout

    shown = _cli("show", "answer")
    assert shown.returncode == 0, shown.stderr
    assert "ref: answer@v1" in shown.stdout
    assert "hash: " in shown.stdout
    assert "Be concise." in shown.stdout
    assert "max_output_tokens: 1024" in shown.stdout

    diffed = _cli("diff", "answer", "v1", "v2")
    assert diffed.returncode == 0, diffed.stderr
    assert "answer.v1.yaml" in diffed.stdout
    assert "answer.v2.yaml" in diffed.stdout
    assert "Be concise." in diffed.stdout
    assert "Be brief." in diffed.stdout

    missing = _cli("diff", "answer", "v1", "v9")
    assert missing.returncode == 1
    assert "answer.v9.yaml" in missing.stderr

    overridden = _cli("list", overrides="answer=v2")
    assert overridden.returncode == 0, overridden.stderr
    assert "answer@v2 (override)" in overridden.stdout
    assert "query_rewrite@v1" in overridden.stdout
