"""Print p50 and p95 latency for each retrieval stage.

The model load is not included: both models are warmed before the timed loop.
``llm_ms`` stays 0 because this bench stops before the answer model.

Usage (from backend/):

    uv run python scripts/bench_retrieval.py -n 20

The first run downloads the embedding model and the cross-encoder.
"""

from __future__ import annotations

import argparse
import math
import sys

from app.rag.retrieval.base import TRACE_STAGES, RetrievalTrace

# Short passages so every stage has something to score. Not a golden set.
_PASSAGES = (
    (
        "solar",
        "The city pays a rebate of 2400 dollars for rooftop solar installed after March 2024.",
    ),
    ("parks", "The riverside park replaces its wooden benches every April and plants tulips."),
    ("transit", "Buses on route 14 run every ten minutes until midnight on weekdays."),
    ("library", "The central library loans books for three weeks and charges one dollar a day."),
    ("water", "Residents should boil tap water for one minute during a water main break."),
    ("schools", "Elementary schools start at 8:15 in the morning and dismiss at 3:05."),
)

_QUERIES = (
    "What is the solar rebate?",
    "When are park benches replaced?",
    "How often do the buses run?",
    "How long can I borrow a library book?",
    "Should I boil the tap water?",
    "What time does school start?",
)


def percentile(values: list[int], pct: float) -> float:
    """Linear interpolation between the nearest ranks. ``pct`` is 0-100."""
    if not values:
        raise ValueError("percentile of an empty sample")
    if pct < 0 or pct > 100:
        raise ValueError("percentile must be between 0 and 100")
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    rank = (len(ordered) - 1) * (pct / 100.0)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return float(ordered[low])
    weight = rank - low
    return ordered[low] * (1.0 - weight) + ordered[high] * weight


def format_report(traces: list[RetrievalTrace], *, n: int) -> str:
    lines = [f"queries {n}", f"{'stage':<12} {'p50':>8} {'p95':>8}"]
    for stage in TRACE_STAGES:
        samples = [int(getattr(trace, stage)) for trace in traces]
        lines.append(f"{stage:<12} {percentile(samples, 50):8.1f} {percentile(samples, 95):8.1f}")
    return "\n".join(lines)


def collect(n: int) -> list[RetrievalTrace]:
    """Run ``n`` queries on a tiny local corpus. Downloads models on first use."""
    import tempfile
    import uuid
    from dataclasses import replace

    from app.core.config import get_settings
    from app.rag.embeddings import get_embedder
    from app.rag.rerank import get_reranker, rerank_chunks
    from app.rag.retrieval.base import IndexChunk
    from app.rag.retrieval.bm25 import BM25Retriever
    from app.rag.retrieval.hybrid import HybridRetriever
    from app.rag.retrieval.vector import VectorRetriever
    from app.rag.vector_store import ChunkMetadata, VectorStore

    settings = get_settings()
    chunks = [IndexChunk(id=key, text=text, document_id="bench-doc") for key, text in _PASSAGES]
    embedder = get_embedder()
    embedder.embed_query(_QUERIES[0])
    workspace_id = uuid.uuid4()
    with tempfile.TemporaryDirectory() as directory:
        store = VectorStore(directory)
        store.add(
            workspace_id,
            ids=[chunk.id for chunk in chunks],
            embeddings=embedder.embed_documents([chunk.text for chunk in chunks]),
            documents=[chunk.text for chunk in chunks],
            metadatas=[
                ChunkMetadata(document_id=chunk.document_id, chunk_id=chunk.id, heading_path="[]")
                for chunk in chunks
            ],
        )
        vector = VectorRetriever(workspace_id, embedder=embedder, store=store)
        hybrid = HybridRetriever(
            vector,
            BM25Retriever(chunks),
            n1=min(settings.retrieval_n1, len(chunks)),
            n2=min(settings.retrieval_n2, len(chunks)),
            rrf_k=settings.retrieval_rrf_k,
            final_k=max(settings.rerank_candidates, len(chunks)),
            workspace_id=workspace_id,
        )
        reranker = get_reranker()
        reranker.score(_QUERIES[0], [chunks[0].text])
        traces: list[RetrievalTrace] = []
        for index in range(n):
            query = _QUERIES[index % len(_QUERIES)]
            hits = hybrid.retrieve(query, settings.rerank_candidates)
            _kept, rerank_ms = rerank_chunks(query, hits, settings.final_k, reranker=reranker)
            traces.append(replace(hybrid.trace, rerank_ms=rerank_ms))
        return traces


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Per-stage retrieval latency, p50 and p95.")
    parser.add_argument("-n", type=int, default=20, help="number of queries to time")
    args = parser.parse_args(argv)
    if args.n < 1:
        parser.error("n must be >= 1")
    print(format_report(collect(args.n), n=args.n))


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from exc
