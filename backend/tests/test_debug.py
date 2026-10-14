"""Debug payload shape, persistence, and owner-only access. No real model."""

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Message, MessageRole
from app.rag.rerank import RerankScore
from tests.conftest import AsUser
from tests.test_ask import _events, _stream, _upload_markdown
from tests.test_documents import _workspace

_CANDIDATE_KEYS = {
    "chunk_id",
    "document_id",
    "document_name",
    "source_type",
    "page",
    "page_end",
    "heading",
    "heading_path",
    "paragraph_start",
    "paragraph_end",
    "snippet",
    "text",
    "source_uri",
    "vector_rank",
    "vector_score",
    "bm25_rank",
    "bm25_score",
    "fused_rank",
    "fused_score",
    "rerank_rank",
    "rerank_score",
    "used_in_context",
}
_TIMING_KEYS = {"embed_ms", "vector_ms", "bm25_ms", "fusion_ms", "rerank_ms", "llm_ms"}
_THRESHOLD_KEYS = {"refusal_min_score", "citation_uncited_max_share", "k", "rerank"}


class _RankByLength:
    """Longer passages score higher so re-rank can disagree with fusion."""

    def score(self, _query: str, texts: list[str]) -> list[RerankScore]:
        return [RerankScore(raw=float(len(text)), normalized=0.9) for text in texts]


def test_debug_payload_shape_is_stored_and_owner_only(
    as_user: AsUser, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.rag.rerank.get_reranker", lambda: _RankByLength())
    client, workspace_id = _workspace(as_user, name="Debug")
    _upload_markdown(client, workspace_id)

    quiet = client.post(
        f"/workspaces/{workspace_id}/ask",
        json={"question": "What is the solar rebate?"},
    )
    assert quiet.status_code == 200
    assert quiet.json()["debug"] is None

    response = client.post(
        f"/workspaces/{workspace_id}/ask",
        params={"debug": True},
        json={"question": "What is the solar rebate?", "k": 1, "rerank": True},
    )
    assert response.status_code == 200
    debug = response.json()["debug"]
    _assert_debug(debug, mode="hybrid", status="answered", rerank=True)
    assert debug["model"] == "fake-gemini"
    assert debug["token_usage"] == {"prompt_tokens": 10, "completion_tokens": 5}
    assert debug["prompt_ref"] == "answer@v1"
    assert debug["refusal_reason"] is None
    assert debug["thresholds"]["k"] == 1
    assert debug["timings"]["llm_ms"] >= 0
    used = [item for item in debug["candidates"] if item["used_in_context"]]
    unused = [item for item in debug["candidates"] if not item["used_in_context"]]
    assert len(used) == 1
    assert unused
    assert used[0]["rerank_rank"] == 1
    for item in debug["candidates"]:
        assert isinstance(item["fused_rank"], int)
        assert item["fused_rank"] >= 1
    assert any(item["heading"] for item in debug["candidates"])
    for item in debug["candidates"]:
        flat = " ".join(item["text"].split())
        assert item["snippet"]
        assert flat.startswith(item["snippet"].rstrip("…"))

    db.rollback()
    message_id = uuid.UUID(response.json()["message_id"])
    stored = db.scalar(select(Message).where(Message.id == message_id))
    assert stored is not None
    assert stored.debug is not None
    assert stored.debug["mode"] == "hybrid"
    assert stored.debug["candidates"]

    messages = client.get(f"/conversations/{response.json()['conversation_id']}/messages")
    assert messages.status_code == 200
    rows = messages.json()
    assert rows[0]["role"] == "user"
    assert rows[0]["debug"] is None
    assistant = next(row for row in rows if row["id"] == response.json()["message_id"])
    assert assistant["debug"]["prompt_ref"] == "answer@v1"
    assert assistant["debug"]["candidates"][0]["chunk_id"] == debug["candidates"][0]["chunk_id"]

    stranger = as_user("b")
    hidden = stranger.post(
        f"/workspaces/{workspace_id}/ask",
        params={"debug": True},
        json={"question": "What is the solar rebate?"},
    )
    assert hidden.status_code == 404
    assert "candidates" not in hidden.text
    conversation_id = response.json()["conversation_id"]
    assert stranger.get(f"/conversations/{conversation_id}/messages").status_code == 404


def test_debug_on_a_stream_and_a_vector_refusal(as_user: AsUser) -> None:
    client, workspace_id = _workspace(as_user, name="Stream debug")
    _upload_markdown(client, workspace_id)

    status, raw, _headers = _stream(
        client,
        workspace_id,
        {"question": "What is the solar rebate?", "mode": "vector"},
        params={"stream": True, "debug": True},
    )
    assert status == 200
    done = _events(raw)[-1][1]
    _assert_debug(done["debug"], mode="vector", status="answered", rerank=False)
    for item in done["debug"]["candidates"]:
        assert item["fused_rank"] is None
        assert item["rerank_rank"] is None
    assert all(item["used_in_context"] for item in done["debug"]["candidates"])

    omitted = _stream(
        client,
        workspace_id,
        {"question": "What is the solar rebate?", "mode": "bm25"},
        params={"stream": True},
    )
    assert _events(omitted[1])[-1][1]["debug"] is None

    empty_client, empty_id = _workspace(as_user, name="Empty debug")
    refused = empty_client.post(
        f"/workspaces/{empty_id}/ask",
        params={"debug": True},
        json={"question": "What is the solar rebate?"},
    )
    assert refused.status_code == 200
    debug = refused.json()["debug"]
    _assert_debug(debug, mode="hybrid", status="refused", rerank=False)
    assert debug["refusal_reason"] == "no_relevant_evidence"
    assert debug["model"] is None
    assert debug["token_usage"] is None
    assert debug["candidates"] == []
    assert debug["timings"]["llm_ms"] == 0


def test_user_message_leaves_debug_null(as_user: AsUser, db: Session) -> None:
    client, workspace_id = _workspace(as_user, name="Roles")
    _upload_markdown(client, workspace_id)
    response = client.post(
        f"/workspaces/{workspace_id}/ask",
        params={"debug": True},
        json={"question": "What is the solar rebate?"},
    )
    assert response.status_code == 200
    db.rollback()
    conversation_id = uuid.UUID(response.json()["conversation_id"])
    rows = list(db.scalars(select(Message).where(Message.conversation_id == conversation_id)))
    user = next(row for row in rows if row.role is MessageRole.USER)
    assistant = next(row for row in rows if row.role is MessageRole.ASSISTANT)
    assert user.debug is None
    assert assistant.debug is not None


def _assert_debug(debug: object, *, mode: str, status: str, rerank: bool) -> None:
    assert isinstance(debug, dict)
    assert set(debug) == {
        "mode",
        "timings",
        "candidates",
        "prompt_ref",
        "model",
        "token_usage",
        "status",
        "refusal_reason",
        "thresholds",
    }
    assert debug["mode"] == mode
    assert debug["status"] == status
    assert isinstance(debug["prompt_ref"], str) and "@" in debug["prompt_ref"]
    assert set(debug["timings"]) == _TIMING_KEYS
    for key in _TIMING_KEYS:
        assert isinstance(debug["timings"][key], int)
        assert debug["timings"][key] >= 0
    assert set(debug["thresholds"]) == _THRESHOLD_KEYS
    assert debug["thresholds"]["rerank"] is rerank
    assert isinstance(debug["candidates"], list)
    for candidate in debug["candidates"]:
        assert set(candidate) == _CANDIDATE_KEYS
        assert isinstance(candidate["used_in_context"], bool)
        assert isinstance(candidate["chunk_id"], str)
        assert isinstance(candidate["document_name"], str)
