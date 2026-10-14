"""Refusal layers. The model is the fake client; the gate never calls it."""

import json
import logging
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Chunk
from app.rag.prompts import REFUSAL_MESSAGE, SENTINEL
from app.rag.refusal import (
    AnswerStatus,
    CitationPolicy,
    RefusalReason,
    ThresholdSample,
    assess_citations,
    format_threshold_report,
    parse_grounding,
    retrieval_gate_reason,
    review_generation,
    suggest_threshold,
)
from app.rag.retrieval.base import RetrievalResult, RetrievalTrace, RetrievedChunk
from tests.conftest import FIXTURES_DIR, AsUser
from tests.fakes import FakeLLMClient
from tests.test_documents import _workspace


class _Hit:
    def __init__(self, rerank_score: float | None) -> None:
        self.rerank_score = rerank_score


def _upload(client: TestClient, workspace_id: str) -> None:
    created = client.post(
        f"/workspaces/{workspace_id}/documents",
        files={"file": ("energy.md", (FIXTURES_DIR / "energy.md").read_bytes(), "text/markdown")},
    )
    assert created.status_code == 201
    assert client.get(f"/documents/{created.json()['id']}").json()["status"] == "ready"


def _ask(client: TestClient, workspace_id: str, question: str) -> dict[str, Any]:
    response = client.post(
        f"/workspaces/{workspace_id}/ask",
        json={"question": question},
    )
    assert response.status_code == 200
    return response.json()


def _events(body: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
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
    client: TestClient, workspace_id: str, question: str
) -> list[tuple[str, dict[str, Any]]]:
    with client.stream(
        "POST",
        f"/workspaces/{workspace_id}/ask",
        json={"question": question},
        params={"stream": True},
    ) as response:
        assert response.status_code == 200
        return _events(response.read().decode())


def _settings(monkeypatch: pytest.MonkeyPatch, **values: str) -> None:
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()


def _low_score_hits(db: Session) -> RetrievalResult:
    db.rollback()
    chunk = db.scalar(select(Chunk))
    assert chunk is not None
    hits = [
        RetrievedChunk(
            chunk_id=chunk.id,
            text=chunk.text,
            document_id=str(chunk.document_id),
            rerank_score=0.02,
            rerank_rank=index,
        )
        for index in range(1, 5)
    ]
    return RetrievalResult(chunks=hits, trace=RetrievalTrace())


def test_retrieval_gate_compares_the_top_sigmoid() -> None:
    assert retrieval_gate_reason([], 0.15) is RefusalReason.NO_RELEVANT_EVIDENCE
    assert retrieval_gate_reason([_Hit(0.02)], 0.15) is RefusalReason.NO_RELEVANT_EVIDENCE
    assert retrieval_gate_reason([_Hit(0.15)], 0.15) is None
    assert retrieval_gate_reason([_Hit(None)], 0.15) is None


def test_sentinel_and_citation_rules() -> None:
    valid = {1}
    sentinel = review_generation(SENTINEL, valid, max_share=0, policy=CitationPolicy.REFUSE)
    assert sentinel.refusal_reason is RefusalReason.MODEL_DECLINED
    assert (
        review_generation(
            f"{SENTINEL}.", valid, max_share=0, policy=CitationPolicy.REFUSE
        ).refusal_reason
        is RefusalReason.MODEL_DECLINED
    )
    assert (
        review_generation("  ", valid, max_share=0, policy=CitationPolicy.REFUSE).refusal_reason
        is RefusalReason.MODEL_DECLINED
    )
    longer = review_generation(
        f"The rebate is 2400 dollars [1]. Not {SENTINEL}.",
        valid,
        max_share=0,
        policy=CitationPolicy.REFUSE,
    )
    assert longer.status is AnswerStatus.REFUSED
    assert longer.refusal_reason is RefusalReason.CITATION_VIOLATION

    cited = "# Rebate\n\nIn summary.\n\nThe rebate is 2400 dollars [1]."
    assert review_generation(cited, valid, max_share=0, policy=CitationPolicy.REFUSE).status is (
        AnswerStatus.ANSWERED
    )
    coded = "```\nCanberra is the capital.\n```\n\nThe rebate is 2400 dollars [1]."
    assert review_generation(coded, valid, max_share=0, policy=CitationPolicy.REFUSE).status is (
        AnswerStatus.ANSWERED
    )
    code_only = review_generation(
        "```\nCanberra is the capital.\n```", valid, max_share=0, policy=CitationPolicy.REFUSE
    )
    assert code_only.refusal_reason is RefusalReason.CITATION_VIOLATION

    mixed = "The rebate is 2400 dollars [1]. Canberra is the capital."
    refused = review_generation(mixed, valid, max_share=0, policy=CitationPolicy.REFUSE)
    assert refused.refusal_reason is RefusalReason.CITATION_VIOLATION
    assert refused.answer == REFUSAL_MESSAGE
    stripped = review_generation(mixed, valid, max_share=0, policy=CitationPolicy.STRIP)
    assert stripped.status is AnswerStatus.ANSWERED
    assert "Canberra" not in stripped.answer
    assert stripped.cited_indexes == [1]
    allowed = review_generation(mixed, valid, max_share=0.5, policy=CitationPolicy.REFUSE)
    assert allowed.status is AnswerStatus.ANSWERED
    assert "Canberra" in allowed.answer
    emptied = review_generation(
        "Canberra is the capital.", valid, max_share=0, policy=CitationPolicy.STRIP
    )
    assert emptied.status is AnswerStatus.REFUSED
    assert emptied.answer == REFUSAL_MESSAGE

    review = assess_citations(mixed, valid, max_share=0)
    assert review.factual_count == 2
    assert review.uncited_count == 1
    assert review.triggered


def test_abbreviations_and_initials_stay_in_the_cited_sentence() -> None:
    valid = {1}
    degree = "Earned a B.S. in Computer Science [1]."
    review = assess_citations(degree, valid, max_share=0)
    assert review.factual_count == 1
    assert review.uncited_count == 0
    assert review_generation(degree, valid, max_share=0, policy=CitationPolicy.REFUSE).status is (
        AnswerStatus.ANSWERED
    )

    service = "Completed a Ph.D. in Physics and joined the U.S. Army [1]."
    assert assess_citations(service, valid, max_share=0).factual_count == 1
    initial = "J. Smith led the payments team [1]."
    assert assess_citations(initial, valid, max_share=0).uncited_count == 0
    dated = "Joined on Jan. 4. The team shipped the API [1]."
    dated_review = assess_citations(dated, valid, max_share=0)
    assert dated_review.factual_count == 2
    assert dated_review.uncited_count == 1

    decimal = "The rate rose by 3.5 percent [1]. Canberra is the capital."
    assert assess_citations(decimal, valid, max_share=0).factual_count == 2


def test_grounding_parser_fails_open_on_bad_json() -> None:
    parsed = parse_grounding(
        'Sure.\n```json\n{"supported": false, "unsupported_claims": ["x"]}\n```'
    )
    assert parsed is not None
    assert parsed.supported is False
    assert parsed.unsupported_claims == ["x"]
    supported = parse_grounding('{"supported": true}')
    assert supported is not None
    assert supported.unsupported_claims == []
    assert parse_grounding("not json") is None
    assert parse_grounding('{"supported": "yes"}') is None
    assert parse_grounding('{"supported": false, "unsupported_claims": [1]}') is None


def test_threshold_suggestion_uses_the_gap() -> None:
    samples = [
        ThresholdSample("rebate", True, 0.80),
        ThresholdSample("benches", True, 0.90),
        ThresholdSample("australia", False, 0.10),
        ThresholdSample("jupiter", False, 0.20),
    ]
    assert suggest_threshold(samples) == pytest.approx(0.5)
    report = format_threshold_report(samples)
    assert "answerable    n=2" in report
    assert "unanswerable  n=2" in report
    assert "suggested_threshold  0.500" in report


def test_out_of_domain_question_refuses_without_calling_the_model(
    as_user: AsUser, db: Session, llm: FakeLLMClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, workspace_id = _workspace(as_user, name="Gate")
    _upload(client, workspace_id)
    result = _low_score_hits(db)

    def _execute(*_args: object, **_kwargs: object) -> RetrievalResult:
        return result

    monkeypatch.setattr("app.api.ask_service.execute", _execute)
    body = _ask(client, workspace_id, "What's the capital of Australia?")
    assert body["status"] == "refused"
    assert body["refusal_reason"] == "no_relevant_evidence"
    assert body["answer"] == REFUSAL_MESSAGE
    assert body["citations"] == []
    assert len(body["sources"]) == 4
    assert len(body["closest_sources"]) == 3
    assert {item["label"] for item in body["closest_sources"]} == {"related but insufficient"}
    assert llm.calls == []
    assert body["retrieval_trace"]["llm_ms"] == 0


def test_model_sentinel_is_a_refusal(as_user: AsUser, llm: FakeLLMClient) -> None:
    client, workspace_id = _workspace(as_user, name="Sentinel")
    _upload(client, workspace_id)
    llm.answer = SENTINEL
    body = _ask(client, workspace_id, "Are home batteries covered by the rebate?")
    assert body["status"] == "refused"
    assert body["refusal_reason"] == "model_declined"
    assert body["answer"] == REFUSAL_MESSAGE
    assert body["citations"] == []
    assert body["closest_sources"]
    assert body["closest_sources"][0]["label"] == "related but insufficient"
    assert len(llm.calls) == 1
    system = next(message.content for message in llm.calls[0] if message.role == "system")
    assert SENTINEL in system


def test_uncited_sentences_refuse_by_default(as_user: AsUser, llm: FakeLLMClient) -> None:
    client, workspace_id = _workspace(as_user, name="Uncited")
    _upload(client, workspace_id)
    llm.answer = "Home batteries are not covered. The capital of Australia is Canberra."
    body = _ask(client, workspace_id, "Are home batteries covered by the rebate?")
    assert body["status"] == "refused"
    assert body["refusal_reason"] == "citation_violation"
    assert body["answer"] == REFUSAL_MESSAGE
    assert body["citations"] == []
    assert len(llm.calls) == 1


def test_strip_policy_keeps_the_cited_sentences(
    as_user: AsUser, llm: FakeLLMClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _settings(monkeypatch, CITATION_POLICY="strip")
    client, workspace_id = _workspace(as_user, name="Strip")
    _upload(client, workspace_id)
    llm.answer = "The rebate is 2400 dollars [1]. Canberra is the capital of Australia."
    body = _ask(client, workspace_id, "What is the solar rebate?")
    assert body["status"] == "answered"
    assert body["refusal_reason"] is None
    assert "[1]" in body["answer"]
    assert "Canberra" not in body["answer"]
    assert [item["index"] for item in body["citations"]] == [1]
    assert body["closest_sources"] == []


def test_grounding_check_can_refuse(
    as_user: AsUser, llm: FakeLLMClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _settings(monkeypatch, GROUNDING_CHECK_ENABLED="true")
    client, workspace_id = _workspace(as_user, name="Grounded")
    _upload(client, workspace_id)
    llm.answer = "The rebate is 2400 dollars [1]."
    llm.grounding = '{"supported": false, "unsupported_claims": ["The rebate is 2400 dollars"]}'
    body = _ask(client, workspace_id, "What is the solar rebate?")
    assert body["status"] == "refused"
    assert body["refusal_reason"] == "ungrounded_claims"
    assert body["answer"] == REFUSAL_MESSAGE
    assert len(llm.calls) == 2
    assert "2400" in llm.calls[1][-1].content


def test_grounding_check_is_off_by_default(as_user: AsUser, llm: FakeLLMClient) -> None:
    client, workspace_id = _workspace(as_user, name="No ground")
    _upload(client, workspace_id)
    llm.answer = "The rebate is 2400 dollars [1]."
    llm.grounding = '{"supported": false, "unsupported_claims": ["The rebate is 2400 dollars"]}'
    body = _ask(client, workspace_id, "What is the solar rebate?")
    assert body["status"] == "answered"
    assert "[1]" in body["answer"]
    assert len(llm.calls) == 1


def test_grounding_parse_failure_keeps_the_answer(
    as_user: AsUser,
    llm: FakeLLMClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    _settings(monkeypatch, GROUNDING_CHECK_ENABLED="true")
    client, workspace_id = _workspace(as_user, name="Parse")
    _upload(client, workspace_id)
    llm.answer = "The rebate is 2400 dollars [1]."
    llm.grounding = "not json"
    with caplog.at_level(logging.WARNING):
        body = _ask(client, workspace_id, "What is the solar rebate?")
    assert body["status"] == "answered"
    assert "[1]" in body["answer"]
    assert "grounding check parse failed" in caplog.text


def test_grounding_is_skipped_after_an_earlier_refusal(
    as_user: AsUser, llm: FakeLLMClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _settings(monkeypatch, GROUNDING_CHECK_ENABLED="true")
    client, workspace_id = _workspace(as_user, name="Skip ground")
    _upload(client, workspace_id)
    llm.answer = "Home batteries are not covered."
    llm.grounding = '{"supported": false, "unsupported_claims": ["batteries"]}'
    body = _ask(client, workspace_id, "Are home batteries covered by the rebate?")
    assert body["refusal_reason"] == "citation_violation"
    assert len(llm.calls) == 1


def test_retract_replaces_streamed_text_when_validation_fails(
    as_user: AsUser, llm: FakeLLMClient
) -> None:
    client, workspace_id = _workspace(as_user, name="Retract")
    _upload(client, workspace_id)
    llm.answer = "The rebate is 2400 dollars [1]. Canberra is the capital of Australia."
    events = _stream(client, workspace_id, "What is the solar rebate?")
    names = [name for name, _payload in events]
    last_token = max(index for index, name in enumerate(names) if name == "token")
    retract_at = names.index("retract")
    assert names[0] == "retrieval"
    assert names.count("retract") == 1
    assert retract_at > last_token
    assert names.index("citations") > retract_at
    assert names[-1] == "done"
    assert "error" not in names
    streamed = "".join(payload["text"] for name, payload in events if name == "token")
    assert "Canberra" in streamed
    retract = next(payload for name, payload in events if name == "retract")
    assert retract == {"text": REFUSAL_MESSAGE, "refusal_reason": "citation_violation"}
    citations = next(payload for name, payload in events if name == "citations")
    assert citations["citations"] == []
    done = events[-1][1]
    assert done["status"] == "refused"
    assert done["refusal_reason"] == "citation_violation"
    stored = client.get(f"/conversations/{done['conversation_id']}/messages")
    assert stored.json()[1]["content"] == REFUSAL_MESSAGE
    assert stored.json()[1]["status"] == "refused"
    assert stored.json()[1]["refusal_reason"] == "citation_violation"


def test_sentinel_stream_retracts_to_the_fixed_message(as_user: AsUser, llm: FakeLLMClient) -> None:
    client, workspace_id = _workspace(as_user, name="Sentinel stream")
    _upload(client, workspace_id)
    llm.answer = SENTINEL
    events = _stream(client, workspace_id, "Are home batteries covered by the rebate?")
    streamed = "".join(payload["text"] for name, payload in events if name == "token")
    assert SENTINEL in streamed
    retract = next(payload for name, payload in events if name == "retract")
    assert retract["text"] == REFUSAL_MESSAGE
    assert retract["refusal_reason"] == "model_declined"
    assert events[-1][1]["status"] == "refused"


def test_gate_refusal_streams_the_message_without_retract_or_the_model(
    as_user: AsUser, db: Session, llm: FakeLLMClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, workspace_id = _workspace(as_user, name="Gate stream")
    _upload(client, workspace_id)
    result = _low_score_hits(db)

    def _execute(*_args: object, **_kwargs: object) -> RetrievalResult:
        return result

    monkeypatch.setattr("app.api.ask_service.execute", _execute)
    events = _stream(client, workspace_id, "What's the capital of Australia?")
    names = [name for name, _payload in events]
    assert names[0] == "retrieval"
    assert "retract" not in names
    assert "error" not in names
    assert names[-1] == "done"
    streamed = "".join(payload["text"] for name, payload in events if name == "token")
    assert streamed == REFUSAL_MESSAGE
    assert events[-1][1]["status"] == "refused"
    assert events[-1][1]["refusal_reason"] == "no_relevant_evidence"
    assert events[-1][1]["retrieval_trace"]["llm_ms"] == 0
    assert llm.calls == []
