"""Ask, stream, citations, ownership, persistence and rate limits. No real model."""

import json
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Chunk, Message, MessageRole
from app.llm.types import RATE_LIMIT_MESSAGE, LLMRateLimitError
from app.prompts import get_prompt
from app.rag.prompts import REFUSAL_MESSAGE
from app.rag.retrieval.base import RetrievalMode, RetrievalResult, Retriever
from app.rag.retrieval.service import execute as execute_retrieval
from tests.conftest import FIXTURES_DIR, AsUser
from tests.fakes import FakeLLMClient
from tests.pdf_factory import make_pdf
from tests.test_documents import _workspace


def _upload_markdown(client: TestClient, workspace_id: str) -> None:
    created = client.post(
        f"/workspaces/{workspace_id}/documents",
        files={"file": ("energy.md", (FIXTURES_DIR / "energy.md").read_bytes(), "text/markdown")},
    )
    assert created.status_code == 201
    fetched = client.get(f"/documents/{created.json()['id']}")
    assert fetched.json()["status"] == "ready"
    assert fetched.json()["chunk_count"] >= 2


def _events(body: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict]] = []
    for block in body.split("\n\n"):
        if not block.strip():
            continue
        event = "message"
        data = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                event = line.removeprefix("event:").strip()
            elif line.startswith("data:"):
                data += line.removeprefix("data:").strip()
        events.append((event, json.loads(data)))
    return events


def _stream(
    client: TestClient, workspace_id: str, payload: dict[str, object], **kwargs: object
) -> tuple[int, str, dict[str, str]]:
    with client.stream(
        "POST",
        f"/workspaces/{workspace_id}/ask",
        json=payload,
        **kwargs,  # type: ignore[arg-type]
    ) as response:
        headers = {key.lower(): value for key, value in response.headers.items()}
        return response.status_code, response.read().decode(), headers


def test_cited_answer_maps_to_the_chunk_and_drops_invalid_markers(
    as_user: AsUser, db: Session, llm: FakeLLMClient
) -> None:
    client, workspace_id = _workspace(as_user)
    _upload_markdown(client, workspace_id)
    llm.answer = "The rebate is 2400 dollars [1]. Also covered [2][9]."

    response = client.post(
        f"/workspaces/{workspace_id}/ask",
        json={"question": "What is the solar rebate?"},
    )
    assert response.status_code == 200
    body = response.json()
    assert "[9]" not in body["answer"]
    assert "[1]" in body["answer"]
    assert "[2]" in body["answer"]
    assert [item["index"] for item in body["citations"]] == [1, 2]
    assert body["model"] == "fake-gemini"
    assert body["usage"] == {"prompt_tokens": 10, "completion_tokens": 5}
    assert body["status"] == "answered"
    assert body["refusal_reason"] is None
    assert body["closest_sources"] == []

    prompt = next(message.content for message in llm.calls[-1] if message.role == "user")
    db.rollback()
    for citation in body["citations"]:
        assert citation["text"] in prompt
        assert f"[{citation['index']}]" in prompt
        chunk = db.scalar(select(Chunk).where(Chunk.id == citation["chunk_id"]))
        assert chunk is not None
        assert citation["text"] == chunk.text
        assert citation["document_name"] == "energy.md"
        assert citation["source_type"] == "markdown"
        assert citation["page_start"] is None
        assert citation["heading_path"]
        assert citation["paragraph_end"] >= citation["paragraph_start"]
        assert citation["source_uri"] is None
        assert citation["document_id"] == str(chunk.document_id)


def test_pdf_citation_includes_the_page(as_user: AsUser, llm: FakeLLMClient) -> None:
    client, workspace_id = _workspace(as_user, name="Reports")
    created = client.post(
        f"/workspaces/{workspace_id}/documents",
        files={
            "file": (
                "report.pdf",
                make_pdf(["The rebate is 2400 dollars for rooftop solar."]),
                "application/pdf",
            )
        },
    )
    assert created.status_code == 201
    llm.answer = "The rebate is 2400 dollars [1]."
    response = client.post(
        f"/workspaces/{workspace_id}/ask",
        json={"question": "What is the rebate?"},
    )
    assert response.status_code == 200
    citation = response.json()["citations"][0]
    assert citation["page_start"] == 1
    assert citation["document_name"] == "report.pdf"
    assert citation["source_type"] == "pdf"
    assert "2400" in citation["text"]


def test_k_limits_the_numbered_sources(as_user: AsUser, llm: FakeLLMClient) -> None:
    client, workspace_id = _workspace(as_user, name="Narrow")
    _upload_markdown(client, workspace_id)
    llm.answer = "Only the first source [1][2]."
    response = client.post(
        f"/workspaces/{workspace_id}/ask",
        json={"question": "What is the solar rebate?", "k": 1},
    )
    assert response.status_code == 200
    body = response.json()
    assert "[2]" not in body["answer"]
    assert [item["index"] for item in body["citations"]] == [1]
    prompt = next(message.content for message in llm.calls[-1] if message.role == "user")
    assert prompt.count("(Document:") == 1


def test_empty_workspace_refuses_without_calling_the_model(
    as_user: AsUser, db: Session, llm: FakeLLMClient
) -> None:
    client, workspace_id = _workspace(as_user, name="Empty")
    response = client.post(
        f"/workspaces/{workspace_id}/ask",
        json={"question": "What is the solar rebate?"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == REFUSAL_MESSAGE
    assert body["status"] == "refused"
    assert body["refusal_reason"] == "no_relevant_evidence"
    assert body["citations"] == []
    assert body["sources"] == []
    assert body["closest_sources"] == []
    assert body["model"] is None
    assert body["prompt_version"] == "v1"
    assert body["retrieval_trace"]["llm_ms"] == 0
    assert llm.calls == []
    db.rollback()
    stored = db.scalar(select(Message).where(Message.id == uuid.UUID(body["message_id"])))
    assert stored is not None
    assert stored.prompt_ref == "answer@v1"
    assert stored.prompt_hash == get_prompt("answer").content_hash


def test_sse_event_order_and_cleaned_tokens(as_user: AsUser, llm: FakeLLMClient) -> None:
    client, workspace_id = _workspace(as_user, name="Stream")
    _upload_markdown(client, workspace_id)
    llm.answer = "The rebate is 2400 dollars [1][9]."
    status, raw, headers = _stream(
        client,
        workspace_id,
        {"question": "What is the solar rebate?"},
        params={"stream": True},
    )
    assert status == 200
    assert headers["content-type"].startswith("text/event-stream")
    assert headers["cache-control"] == "no-cache"
    assert headers["x-accel-buffering"] == "no"
    assert "Traceback" not in raw
    events = _events(raw)
    names = [name for name, _payload in events]
    assert names[0] == "retrieval"
    assert "token" in names
    assert "retract" not in names
    last_token = max(index for index, name in enumerate(names) if name == "token")
    assert names.index("citations") > last_token
    assert names[-1] == "done"
    assert "error" not in names

    tokens = "".join(payload["text"] for name, payload in events if name == "token")
    assert "[1]" in tokens
    assert "[9]" not in tokens
    citations = next(payload for name, payload in events if name == "citations")["citations"]
    assert [item["index"] for item in citations] == [1]
    assert citations[0]["text"]
    assert citations[0]["document_name"] == "energy.md"
    done = events[-1][1]
    assert done["usage"] == {"prompt_tokens": 10, "completion_tokens": 5}
    assert done["status"] == "answered"
    assert done["prompt_version"] == "v1"
    assert done["refusal_reason"] is None
    assert isinstance(done["latency_ms"], int)
    retrieval = events[0][1]
    assert retrieval["chunks"]
    assert retrieval["chunks"][0]["text"]
    assert "score" in retrieval["chunks"][0]

    messages = client.get(f"/conversations/{done['conversation_id']}/messages")
    assert messages.status_code == 200
    assert messages.json()[1]["content"] == tokens


def test_accept_header_selects_the_event_stream(as_user: AsUser) -> None:
    client, workspace_id = _workspace(as_user, name="Accept")
    _upload_markdown(client, workspace_id)
    status, raw, _headers = _stream(
        client,
        workspace_id,
        {"question": "What is the solar rebate?"},
        headers={"Accept": "text/event-stream"},
    )
    assert status == 200
    assert _events(raw)[0][0] == "retrieval"
    assert _events(raw)[-1][0] == "done"


def test_persistence_follow_up_rewrite_and_delete(
    as_user: AsUser, llm: FakeLLMClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    queries: list[str] = []
    original = execute_retrieval

    def _spy(
        workspace_id: uuid.UUID,
        query: str,
        k: int,
        mode: RetrievalMode,
        bm25: Retriever | None,
        rerank: bool | None = None,
    ) -> RetrievalResult:
        queries.append(query)
        return original(workspace_id, query, k, mode, bm25, rerank)

    monkeypatch.setattr("app.api.ask_service.execute", _spy)

    client, workspace_id = _workspace(as_user, name="Thread")
    _upload_markdown(client, workspace_id)
    first = client.post(
        f"/workspaces/{workspace_id}/ask",
        json={"question": "What is the solar rebate?"},
    )
    assert first.status_code == 200
    conversation_id = first.json()["conversation_id"]

    second = client.post(
        f"/workspaces/{workspace_id}/ask",
        json={"question": "When does it apply?", "conversation_id": conversation_id},
    )
    assert second.status_code == 200
    assert queries[0] == "What is the solar rebate?"
    assert queries[1] == "When does it apply?"
    rewrite = llm.calls[-2]
    assert "standalone search query" in rewrite[0].content
    assert "What is the solar rebate?" in rewrite[1].content
    assert "When does it apply?" in rewrite[1].content
    assert second.json()["usage"] == {"prompt_tokens": 20, "completion_tokens": 10}

    listed = client.get(f"/workspaces/{workspace_id}/conversations")
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["title"] == "What is the solar rebate?"

    messages = client.get(f"/conversations/{conversation_id}/messages")
    assert messages.status_code == 200
    rows = messages.json()
    assert [row["role"] for row in rows] == ["user", "assistant", "user", "assistant"]
    assert rows[0]["content"] == "What is the solar rebate?"
    assert rows[0]["citations"] is None
    assert rows[0]["status"] is None
    assert rows[0]["refusal_reason"] is None
    assert rows[1]["status"] == "answered"
    assert rows[1]["refusal_reason"] is None
    assert rows[1]["citations"][0]["chunk_id"]
    assert rows[1]["latency_ms"] >= 0
    assert rows[2]["content"] == "When does it apply?"

    assert client.delete(f"/conversations/{conversation_id}").status_code == 204
    assert client.get(f"/conversations/{conversation_id}/messages").status_code == 404
    assert client.get(f"/workspaces/{workspace_id}/conversations").json() == []


def test_rate_limit_is_a_clean_429(as_user: AsUser, llm: FakeLLMClient) -> None:
    client, workspace_id = _workspace(as_user, name="Limited")
    _upload_markdown(client, workspace_id)
    llm.fail = LLMRateLimitError()
    response = client.post(
        f"/workspaces/{workspace_id}/ask",
        json={"question": "What is the solar rebate?"},
    )
    assert response.status_code == 429
    assert response.json() == {"detail": RATE_LIMIT_MESSAGE}
    assert "Traceback" not in response.text
    assert "quota" not in response.text
    assert client.get(f"/workspaces/{workspace_id}/conversations").json() == []


def test_stream_rate_limit_is_an_error_event(as_user: AsUser, llm: FakeLLMClient) -> None:
    client, workspace_id = _workspace(as_user, name="Limited stream")
    _upload_markdown(client, workspace_id)
    llm.fail = LLMRateLimitError()
    status, raw, _headers = _stream(
        client,
        workspace_id,
        {"question": "What is the solar rebate?"},
        params={"stream": True},
    )
    assert status == 200
    events = _events(raw)
    assert [name for name, _payload in events] == ["retrieval", "error"]
    assert events[-1][1] == {"message": RATE_LIMIT_MESSAGE}
    assert "Traceback" not in raw
    assert client.get(f"/workspaces/{workspace_id}/conversations").json() == []


def test_ownership(as_user: AsUser) -> None:
    owner, workspace_id = _workspace(as_user, name="Private")
    _upload_markdown(owner, workspace_id)
    asked = owner.post(
        f"/workspaces/{workspace_id}/ask",
        json={"question": "What is the solar rebate?"},
    )
    assert asked.status_code == 200
    conversation_id = asked.json()["conversation_id"]

    other = owner.post("/workspaces", json={"name": "Other"}).json()["id"]
    moved = owner.post(
        f"/workspaces/{other}/ask",
        json={"question": "When?", "conversation_id": conversation_id},
    )
    assert moved.status_code == 404

    stranger = as_user("b")
    missing = "00000000-0000-0000-0000-000000000000"
    assert (
        stranger.post(
            f"/workspaces/{workspace_id}/ask",
            json={"question": "What is the solar rebate?"},
        ).status_code
        == 404
    )
    assert stranger.get(f"/workspaces/{workspace_id}/conversations").status_code == 404
    assert stranger.get(f"/conversations/{conversation_id}/messages").status_code == 404
    assert stranger.delete(f"/conversations/{conversation_id}").status_code == 404
    assert stranger.get(f"/conversations/{missing}/messages").status_code == 404

    # as_user replaces the auth override, so the earlier client now acts as B.
    assert as_user("a").get(f"/conversations/{conversation_id}/messages").status_code == 200


def test_ask_requires_auth_and_rejects_a_blank_question(
    client: TestClient, as_user: AsUser
) -> None:
    assert (
        client.post(
            f"/workspaces/{uuid.uuid4()}/ask",
            json={"question": "hello"},
        ).status_code
        == 401
    )
    assert client.get(f"/workspaces/{uuid.uuid4()}/conversations").status_code == 401
    assert client.get(f"/conversations/{uuid.uuid4()}/messages").status_code == 401

    authed, workspace_id = _workspace(as_user, name="Blank")
    assert (
        authed.post(
            f"/workspaces/{workspace_id}/ask",
            json={"question": "   "},
        ).status_code
        == 422
    )
    assert (
        authed.post(
            f"/workspaces/{workspace_id}/ask",
            json={"question": "hello", "k": 0},
        ).status_code
        == 422
    )


def test_ask_stores_prompt_ref_and_hash(as_user: AsUser, db: Session, llm: FakeLLMClient) -> None:
    client, workspace_id = _workspace(as_user, name="Prompted")
    _upload_markdown(client, workspace_id)
    response = client.post(
        f"/workspaces/{workspace_id}/ask",
        json={"question": "What is the solar rebate?"},
    )
    assert response.status_code == 200
    body = response.json()
    prompt = get_prompt("answer")
    assert body["prompt_version"] == "v1"
    assert llm.params[-1]["temperature"] == prompt.model_params.temperature
    assert llm.params[-1]["max_output_tokens"] == prompt.model_params.max_output_tokens

    db.rollback()
    assistant = db.scalar(select(Message).where(Message.id == uuid.UUID(body["message_id"])))
    assert assistant is not None
    assert assistant.role == MessageRole.ASSISTANT
    assert assistant.prompt_ref == prompt.ref == "answer@v1"
    assert assistant.prompt_hash == prompt.content_hash
    user = db.scalar(
        select(Message).where(
            Message.conversation_id == assistant.conversation_id,
            Message.role == MessageRole.USER,
        )
    )
    assert user is not None
    assert user.prompt_ref is None
    assert user.prompt_hash is None

    rows = client.get(f"/conversations/{body['conversation_id']}/messages")
    assert rows.status_code == 200
    listed = rows.json()
    assert listed[0]["prompt_ref"] is None
    assert listed[0]["prompt_hash"] is None
    assert listed[1]["prompt_ref"] == "answer@v1"
    assert listed[1]["prompt_hash"] == prompt.content_hash


def test_prompt_override_switches_the_answer_version(
    as_user: AsUser, db: Session, llm: FakeLLMClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROMPT_OVERRIDES", "answer=v2")
    get_settings.cache_clear()
    client, workspace_id = _workspace(as_user, name="Override")
    _upload_markdown(client, workspace_id)
    response = client.post(
        f"/workspaces/{workspace_id}/ask",
        json={"question": "What is the solar rebate?"},
    )
    assert response.status_code == 200
    body = response.json()
    prompt = get_prompt("answer", "v2")
    assert body["prompt_version"] == "v2"
    system = next(message.content for message in llm.calls[-1] if message.role == "system")
    assert "Be brief." in system
    assert "Be concise." not in system
    db.rollback()
    stored = db.scalar(select(Message).where(Message.id == uuid.UUID(body["message_id"])))
    assert stored is not None
    assert stored.prompt_ref == "answer@v2"
    assert stored.prompt_hash == prompt.content_hash
