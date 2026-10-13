"""Retrieval-gate status on a small handbook. No answer model."""

import pytest

from app.ingestion.markdown import parse_markdown
from app.rag.refusal import RefusalReason, retrieval_gate_reason
from app.rag.retrieval.base import IndexChunk
from app.rag.retrieval.bm25 import BM25Retriever
from app.rag.retrieval.tokenize import tokenize
from tests.conftest import FIXTURES_DIR
from tests.fakes import FakeLLMClient

# Query-token recall is in (0, 1), the same range as a re-rank sigmoid, so the
# gate can be scored without downloading the cross-encoder.
_ANSWERABLE = (
    "What is the solar rebate?",
    "When must rooftop solar be installed?",
    "Are home batteries covered by the solar rebate?",
    "When does the riverside park replace wooden benches?",
    "Do volunteers paint the park railings green?",
    "Does the central library loan books for three weeks?",
    "What is the library late fee?",
    "How often do route 14 buses run?",
    "What time do elementary schools start?",
    "Should residents boil tap water during a water main break?",
)
_UNANSWERABLE = (
    "What's the capital of Australia?",
    "Who won the 2019 cricket world cup?",
    "What is the speed of light?",
    "How do I bake sourdough bread?",
    "What is the population of Tokyo?",
    "When was the Eiffel Tower built?",
    "What is the chemical formula for caffeine?",
    "Who wrote Pride and Prejudice?",
    "What is the boiling point of nitrogen?",
    "How many moons does Jupiter have?",
)


class _Hit:
    def __init__(self, rerank_score: float) -> None:
        self.rerank_score = rerank_score


def _handbook() -> BM25Retriever:
    parsed = parse_markdown((FIXTURES_DIR / "handbook.md").read_bytes(), name="handbook.md")
    chunks = [
        IndexChunk(id=f"p{index}", text=block.text, document_id="handbook")
        for index, block in enumerate(parsed.blocks)
    ]
    return BM25Retriever(chunks)


def _recall(query: str, text: str) -> float:
    query_tokens = set(tokenize(query))
    if not query_tokens:
        return 0.0
    return len(query_tokens & set(tokenize(text))) / len(query_tokens)


def _status(retriever: BM25Retriever, question: str) -> str:
    hits = retriever.retrieve(question, 3)
    if not hits:
        ranked: list[_Hit] = []
    else:
        ranked = [_Hit(_recall(question, hits[0].text))]
    reason = retrieval_gate_reason(ranked, 0.15)
    if reason is not None:
        assert reason is RefusalReason.NO_RELEVANT_EVIDENCE
        return "refused"
    return "answered"


@pytest.fixture(scope="module")
def handbook() -> BM25Retriever:
    return _handbook()


@pytest.mark.parametrize("question", _ANSWERABLE)
def test_answerable_questions_pass_the_retrieval_gate(
    question: str, handbook: BM25Retriever, llm: FakeLLMClient
) -> None:
    assert _status(handbook, question) == "answered"
    assert llm.calls == []


@pytest.mark.parametrize("question", _UNANSWERABLE)
def test_unanswerable_questions_refuse_at_the_retrieval_gate(
    question: str, handbook: BM25Retriever, llm: FakeLLMClient
) -> None:
    assert _status(handbook, question) == "refused"
    assert llm.calls == []
