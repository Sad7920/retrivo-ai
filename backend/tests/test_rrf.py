"""Hand-computed Reciprocal Rank Fusion scores. Rank is 1-based."""

import pytest

from app.rag.retrieval.rrf import reciprocal_rank_fusion


def test_rrf_matches_hand_computed_scores() -> None:
    fused = dict(reciprocal_rank_fusion([["a", "b", "c"], ["c", "a"]], k=60))
    # a is vector 1 and bm25 2; b is vector 2 only; c is vector 3 and bm25 1.
    assert fused["a"] == pytest.approx(1 / (60 + 1) + 1 / (60 + 2))
    assert fused["b"] == pytest.approx(1 / (60 + 2))
    assert fused["c"] == pytest.approx(1 / (60 + 3) + 1 / (60 + 1))
    assert fused["a"] > fused["c"] > fused["b"]


def test_rrf_rank_is_one_based() -> None:
    score = reciprocal_rank_fusion([["a"]], k=60)[0][1]
    assert score == pytest.approx(1 / 61)
    assert score != pytest.approx(1 / 60)


def test_a_missing_list_adds_nothing() -> None:
    fused = dict(reciprocal_rank_fusion([["only-vector"], []], k=60))
    assert fused == {"only-vector": pytest.approx(1 / 61)}


def test_equal_scores_break_by_id() -> None:
    fused = reciprocal_rank_fusion([["b"], ["a"]], k=60)
    assert [doc_id for doc_id, _score in fused] == ["a", "b"]
    assert fused[0][1] == pytest.approx(fused[1][1])


def test_empty_rankings_return_nothing() -> None:
    assert reciprocal_rank_fusion([[], []], k=60) == []
