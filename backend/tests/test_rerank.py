"""Cross-encoder re-ranking, fused-order fallback, and stage timings."""

import importlib.util
import logging
import sys
import uuid
from pathlib import Path
from types import ModuleType

import pytest

from app.core.config import Settings, get_settings
from app.rag.rerank import Reranker, RerankScore, rerank_chunks
from app.rag.retrieval.base import (
    TRACE_STAGES,
    RetrievalMode,
    RetrievalResult,
    RetrievalTrace,
    RetrievedChunk,
    Retriever,
)
from app.rag.retrieval.hybrid import HybridRetriever
from app.rag.retrieval.service import execute
from tests.conftest import AsUser
from tests.test_ask import _events, _stream, _upload_markdown
from tests.test_documents import _workspace

ANSWER = "The city pays a rebate of 2400 dollars for rooftop solar."
DISTRACTOR = "The utility exports a helper used by the build tool."
FILLER = "Pages are built on the server before they are sent to the browser."


class _Fixed:
    def __init__(self, hits: list[RetrievedChunk]) -> None:
        self._hits = hits

    def retrieve(self, _query: str, k: int) -> list[RetrievedChunk]:
        return self._hits[:k]


def _hit(chunk_id: str, text: str, **scores: float | int) -> RetrievedChunk:
    return RetrievedChunk(chunk_id=chunk_id, text=text, document_id="doc", **scores)


def _lists() -> tuple[list[RetrievedChunk], list[RetrievedChunk]]:
    vector = [
        _hit("distractor", DISTRACTOR, vector_score=0.9, vector_rank=1),
        _hit("filler", FILLER, vector_score=0.4, vector_rank=2),
        _hit("answer", ANSWER, vector_score=0.05, vector_rank=3),
    ]
    bm25 = [
        _hit("distractor", DISTRACTOR, bm25_score=8.0, bm25_rank=1),
        _hit("filler", FILLER, bm25_score=3.0, bm25_rank=2),
        _hit("answer", ANSWER, bm25_score=0.2, bm25_rank=3),
    ]
    return vector, bm25


class _PreferAnswer:
    def predict(self, pairs: list[tuple[str, str]], **_kwargs: object) -> list[float]:
        return [4.0 if "2400" in text else -4.0 for _query, text in pairs]


class _Logits:
    def __init__(self) -> None:
        self.pairs: list[tuple[str, str]] = []
        self.kwargs: dict[str, object] = {}

    def predict(self, pairs: list[tuple[str, str]], **kwargs: object) -> list[float]:
        self.pairs = list(pairs)
        self.kwargs = kwargs
        return [2.0, -2.0, 0.0]


class _Tokenizer:
    def encode(self, text: str, add_special_tokens: bool = False) -> list[int]:
        return [ord(char) for char in text]

    def decode(self, ids: list[int], skip_special_tokens: bool = True) -> str:
        return "".join(chr(item) for item in ids)

    def num_special_tokens_to_add(self, pair: bool = False) -> int:
        return 3


class _Truncating:
    def __init__(self) -> None:
        self.tokenizer = _Tokenizer()
        self.max_seq_length = 12
        self.pairs: list[tuple[str, str]] = []

    def predict(self, pairs: list[tuple[str, str]], **_kwargs: object) -> list[float]:
        self.pairs = list(pairs)
        return [0.0 for _pair in pairs]


class _Boom:
    model_name = "missing"

    def score(self, _query: str, _texts: list[str]) -> list[RerankScore]:
        raise RuntimeError("weights unavailable")


class _BoostSolar:
    def score(self, _query: str, texts: list[str]) -> list[RerankScore]:
        return [
            RerankScore(raw=4.0, normalized=0.98)
            if "2400" in text
            else RerankScore(raw=-4.0, normalized=0.02)
            for text in texts
        ]


def _fuse() -> list[RetrievedChunk]:
    vector, bm25 = _lists()
    hybrid = HybridRetriever(_Fixed(vector), _Fixed(bm25), n1=3, n2=3, rrf_k=60, final_k=3)
    return hybrid.retrieve("What is the solar rebate?", 3)


def test_rerank_lifts_a_passage_fusion_ranked_last() -> None:
    fused = _fuse()
    assert [hit.chunk_id for hit in fused] == ["distractor", "filler", "answer"]
    fused_rank = fused.index(next(hit for hit in fused if hit.chunk_id == "answer")) + 1
    assert fused_rank == 3

    reranked, elapsed = rerank_chunks(
        "What is the solar rebate?",
        fused,
        3,
        reranker=Reranker(model_name="stub", model=_PreferAnswer()),
    )
    assert reranked[0].chunk_id == "answer"
    assert reranked[0].rerank_rank == 1
    assert reranked[0].rerank_rank < fused_rank
    assert reranked[0].vector_rank == 3
    assert reranked[0].bm25_rank == 3
    assert reranked[0].fused_score == fused[-1].fused_score
    assert reranked[0].rerank_score is not None
    assert reranked[1].rerank_score is not None
    assert 0.0 < reranked[0].rerank_score < 1.0
    assert reranked[0].rerank_score > reranked[1].rerank_score
    assert elapsed >= 0


def test_reranker_returns_raw_and_normalized_scores() -> None:
    model = _Logits()
    scores = Reranker(model_name="stub", model=model, batch_size=4).score("q", ["a", "b", "c"])
    assert [score.raw for score in scores] == [2.0, -2.0, 0.0]
    assert scores[0].normalized > 0.5
    assert scores[1].normalized < 0.5
    assert scores[2].normalized == pytest.approx(0.5)
    assert all(0.0 < score.normalized < 1.0 for score in scores)
    assert len(model.pairs) == 3
    assert model.kwargs["batch_size"] == 4
    assert model.kwargs["show_progress_bar"] is False
    assert type(model.kwargs["activation_fn"]).__name__ == "Identity"


def test_reranker_truncates_to_the_model_max_length() -> None:
    model = _Truncating()
    Reranker(model_name="stub", model=model).score("hi", ["abcdefghij"])
    query, passage = model.pairs[0]
    # max length 12, three special tokens, query "hi" uses 2, so the passage keeps 7.
    assert query == "hi"
    assert passage == "abcdefg"


def test_rerank_falls_back_to_fused_order(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "rerank_enabled", True)
    monkeypatch.setattr(settings, "rerank_candidates", 5)
    monkeypatch.setattr(settings, "retrieval_n1", 5)
    monkeypatch.setattr(settings, "retrieval_n2", 5)
    vector, bm25 = _lists()
    monkeypatch.setattr(
        "app.rag.retrieval.service.VectorRetriever", lambda _workspace_id: _Fixed(vector)
    )
    monkeypatch.setattr("app.rag.rerank.get_reranker", lambda: _Boom())

    caplog.set_level(logging.WARNING, logger="app.rag.rerank")
    result = execute(
        uuid.uuid4(), "What is the solar rebate?", 2, RetrievalMode.HYBRID, _Fixed(bm25)
    )
    assert [hit.chunk_id for hit in result.chunks] == ["distractor", "filler"]
    assert all(hit.rerank_score is None and hit.rerank_rank is None for hit in result.chunks)
    assert result.chunks[0].fused_score is not None
    assert "fused order" in caplog.text
    for stage in TRACE_STAGES:
        assert getattr(result.trace, stage) >= 0


def test_rerank_flag_overrides_the_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "rerank_enabled", True)
    monkeypatch.setattr(settings, "rerank_candidates", 5)
    monkeypatch.setattr(settings, "retrieval_n1", 5)
    monkeypatch.setattr(settings, "retrieval_n2", 5)
    vector, bm25 = _lists()
    monkeypatch.setattr(
        "app.rag.retrieval.service.VectorRetriever", lambda _workspace_id: _Fixed(vector)
    )
    monkeypatch.setattr(
        "app.rag.rerank.get_reranker",
        lambda: Reranker(model_name="stub", model=_PreferAnswer()),
    )

    skipped = execute(
        uuid.uuid4(),
        "What is the solar rebate?",
        3,
        RetrievalMode.HYBRID,
        _Fixed(bm25),
        False,
    )
    assert [hit.chunk_id for hit in skipped.chunks] == ["distractor", "filler", "answer"]
    assert skipped.chunks[0].rerank_score is None
    assert skipped.trace.rerank_ms == 0

    kept = execute(
        uuid.uuid4(), "What is the solar rebate?", 1, RetrievalMode.HYBRID, _Fixed(bm25), None
    )
    assert kept.chunks[0].chunk_id == "answer"
    assert kept.chunks[0].rerank_rank == 1
    assert kept.trace.rerank_ms >= 0


def test_rerank_settings_default_on() -> None:
    assert Settings.model_fields["rerank_enabled"].default is True
    assert Settings.model_fields["rerank_model"].default == "cross-encoder/ms-marco-MiniLM-L-6-v2"
    assert Settings.model_fields["final_k"].default == 5
    candidates = Settings.model_fields["rerank_candidates"].default
    assert isinstance(candidates, int)
    assert 20 <= candidates <= 30


def test_ask_passes_final_k_and_the_rerank_flag(
    as_user: AsUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, object] = {}

    def spy(
        workspace_id: uuid.UUID,
        query: str,
        k: int,
        mode: RetrievalMode,
        bm25: Retriever | None,
        rerank: bool | None = None,
    ) -> RetrievalResult:
        seen["k"] = k
        seen["rerank"] = rerank
        return RetrievalResult(chunks=[], trace=RetrievalTrace())

    monkeypatch.setattr("app.api.ask_service.execute", spy)
    settings = get_settings()
    monkeypatch.setattr(settings, "final_k", 4)
    monkeypatch.setattr(settings, "retrieval_k", 5)
    client, workspace_id = _workspace(as_user, name="Depth")

    omitted = client.post(
        f"/workspaces/{workspace_id}/ask", json={"question": "What is the solar rebate?"}
    )
    assert omitted.status_code == 200
    assert seen == {"k": 4, "rerank": None}
    trace = omitted.json()["retrieval_trace"]
    assert set(trace) == set(TRACE_STAGES)
    assert all(trace[stage] >= 0 for stage in TRACE_STAGES)

    explicit = client.post(
        f"/workspaces/{workspace_id}/ask",
        json={"question": "What is the solar rebate?", "k": 3, "rerank": False},
    )
    assert explicit.status_code == 200
    assert seen == {"k": 3, "rerank": False}


def test_ask_reranks_and_stores_the_trace(as_user: AsUser, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.rag.rerank.get_reranker", lambda: _BoostSolar())
    client, workspace_id = _workspace(as_user, name="Rerank")
    _upload_markdown(client, workspace_id)

    off = client.post(
        f"/workspaces/{workspace_id}/ask",
        json={"question": "What is the solar rebate?", "k": 2, "rerank": False},
    )
    assert off.status_code == 200
    assert off.json()["sources"][0]["rerank_score"] is None
    assert off.json()["sources"][0]["score"] == off.json()["sources"][0]["fused_score"]

    status, raw, _headers = _stream(
        client,
        workspace_id,
        {"question": "What is the solar rebate?", "k": 2, "rerank": True},
        params={"stream": True},
    )
    assert status == 200
    events = _events(raw)
    assert events[-1][0] == "done"
    top = events[0][1]["chunks"][0]
    assert "2400" in top["text"]
    assert top["rerank_rank"] == 1
    assert top["rerank_score"] > 0.5
    assert top["fused_score"] is not None
    assert top["score"] == top["rerank_score"]
    done = events[-1][1]["retrieval_trace"]
    assert set(done) == set(TRACE_STAGES)
    assert all(isinstance(done[stage], int) and done[stage] >= 0 for stage in TRACE_STAGES)

    messages = client.get(f"/conversations/{events[-1][1]['conversation_id']}/messages")
    assert messages.status_code == 200
    rows = messages.json()
    assert rows[0]["retrieval_trace"] is None
    assert rows[1]["retrieval_trace"] == done

    searched = client.get(
        f"/workspaces/{workspace_id}/search",
        params={"q": "solar rebate", "k": 2, "rerank": True},
    )
    assert searched.status_code == 200
    assert searched.json()[0]["rerank_score"] is not None
    assert searched.json()[0]["score"] == searched.json()[0]["rerank_score"]


def test_ask_survives_a_reranker_failure(as_user: AsUser, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.rag.rerank.get_reranker", lambda: _Boom())
    client, workspace_id = _workspace(as_user, name="Fallback")
    _upload_markdown(client, workspace_id)
    off = client.post(
        f"/workspaces/{workspace_id}/ask",
        json={"question": "What is the solar rebate?", "k": 1, "rerank": False},
    )
    failed = client.post(
        f"/workspaces/{workspace_id}/ask",
        json={"question": "What is the solar rebate?", "k": 1, "rerank": True},
    )
    assert off.status_code == 200
    assert failed.status_code == 200
    assert failed.json()["sources"][0]["chunk_id"] == off.json()["sources"][0]["chunk_id"]
    assert failed.json()["sources"][0]["rerank_score"] is None
    assert failed.json()["retrieval_trace"]["rerank_ms"] >= 0


def test_rerank_handles_empty_short_tied_and_long_lists() -> None:
    assert rerank_chunks("q", [], 3) == ([], 0)
    one = [_hit("only", "solar rebate", fused_score=0.1)]
    assert rerank_chunks("  ", one, 3) == ([], 0)
    assert rerank_chunks("q", one, 0) == ([], 0)

    short, _elapsed = rerank_chunks(
        "q",
        one,
        5,
        reranker=Reranker(model_name="stub", model=_PreferAnswer()),
    )
    assert [hit.chunk_id for hit in short] == ["only"]
    assert short[0].rerank_rank == 1

    class _Ties:
        def predict(self, pairs: list[tuple[str, str]], **_kwargs: object) -> list[float]:
            return [1.0 for _pair in pairs]

    long = "alpha " * 80
    tied = [
        _hit("a", long, fused_score=0.2),
        _hit("a-copy", long, fused_score=0.2),
    ]
    ranked, _elapsed = rerank_chunks(
        "q",
        tied,
        5,
        reranker=Reranker(model_name="stub", model=_Ties(), max_length=16),
    )
    assert [hit.chunk_id for hit in ranked] == ["a", "a-copy"]
    assert [hit.rerank_rank for hit in ranked] == [1, 2]


def _bench() -> ModuleType:
    path = Path(__file__).resolve().parents[1] / "scripts" / "bench_retrieval.py"
    spec = importlib.util.spec_from_file_location("bench_retrieval", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["bench_retrieval"] = module
    spec.loader.exec_module(module)
    return module


def test_bench_report_prints_p50_and_p95() -> None:
    bench = _bench()
    traces = [
        RetrievalTrace(embed_ms=10, vector_ms=20, bm25_ms=30, fusion_ms=1, rerank_ms=40, llm_ms=0),
        RetrievalTrace(embed_ms=30, vector_ms=40, bm25_ms=50, fusion_ms=2, rerank_ms=80, llm_ms=0),
    ]
    text = bench.format_report(traces, n=2)
    assert "p50" in text
    assert "p95" in text
    for stage in TRACE_STAGES:
        assert stage in text
    embed = next(line for line in text.splitlines() if line.startswith("embed_ms"))
    assert "20.0" in embed
    assert "29.0" in embed
    assert bench.percentile([10], 95) == 10.0
