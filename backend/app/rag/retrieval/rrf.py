"""Reciprocal Rank Fusion. Pure: ids in, scores out."""

from __future__ import annotations

from collections.abc import Sequence

# Cormack, Clarke, and Buettcher. Settings.retrieval_rrf_k uses the same default.
RRF_K = 60


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[str]],
    *,
    k: int = RRF_K,
) -> list[tuple[str, float]]:
    """Fuse best-first id lists.

    Rank is 1-based. A document's score is the sum of `1 / (k + rank)` over
    the lists that contain it. A missing list contributes nothing. Equal scores
    break by id, ascending.
    """
    if k < 1:
        raise ValueError("rrf k must be >= 1")
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))
