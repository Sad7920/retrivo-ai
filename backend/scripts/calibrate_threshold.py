"""Suggest REFUSAL_MIN_SCORE from a labeled question file.

Each JSONL row is {"question": "...", "answerable": true|false}. The script
retrieves against the markdown corpus, reads the top re-rank sigmoid, and
prints score distributions for answerable and unanswerable questions plus a
suggested threshold. The first run downloads the embedding model and the
cross-encoder.

Usage (from backend/):

    uv run python scripts/calibrate_threshold.py questions.jsonl --corpus handbook.md
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import uuid
from pathlib import Path

from app.core.config import Settings
from app.rag.refusal import ThresholdSample, format_threshold_report
from app.rag.retrieval.base import IndexChunk


def load_questions(path: Path) -> list[tuple[str, bool]]:
    """JSONL of {question, answerable}. Blank lines are skipped."""
    rows: list[tuple[str, bool]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"line {number} is not JSON") from exc
        if not isinstance(payload, dict):
            raise ValueError(f"line {number} is not an object")
        question = payload.get("question")
        answerable = payload.get("answerable")
        if not isinstance(question, str) or not question.strip():
            raise ValueError(f"line {number} needs a question")
        if not isinstance(answerable, bool):
            raise ValueError(f"line {number} needs answerable true or false")
        rows.append((question.strip(), answerable))
    return rows


def collect_scores(
    questions: list[tuple[str, bool]], corpus_paths: list[Path]
) -> list[ThresholdSample]:
    """Top re-rank sigmoid for each question. No hit scores 0."""
    from app.core.config import get_settings
    from app.rag.embeddings import get_embedder
    from app.rag.rerank import get_reranker, rerank_chunks
    from app.rag.retrieval.bm25 import BM25Retriever
    from app.rag.retrieval.hybrid import HybridRetriever
    from app.rag.retrieval.vector import VectorRetriever
    from app.rag.vector_store import ChunkMetadata, VectorStore

    settings = get_settings()
    chunks = _passages(corpus_paths, settings)
    embedder = get_embedder()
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
        samples: list[ThresholdSample] = []
        for question, answerable in questions:
            hits = hybrid.retrieve(question, settings.rerank_candidates)
            kept, _rerank_ms = rerank_chunks(question, hits, 1, reranker=reranker)
            score = 0.0 if not kept or kept[0].rerank_score is None else kept[0].rerank_score
            samples.append(ThresholdSample(question, answerable, score))
        return samples


def _passages(paths: list[Path], settings: Settings) -> list[IndexChunk]:
    from app.ingestion.markdown import parse_markdown
    from app.rag.chunking import SourceBlock, chunk_blocks

    passages: list[IndexChunk] = []
    for path in paths:
        parsed = parse_markdown(path.read_bytes(), name=path.name)
        blocks = [
            SourceBlock(
                id=f"{path.name}:{index}",
                text=block.text,
                page=block.page,
                paragraph_index=block.paragraph_index,
                heading_path=tuple(block.heading_path),
                is_code=block.is_code,
            )
            for index, block in enumerate(parsed.blocks)
        ]
        chunks = chunk_blocks(
            blocks,
            target_tokens=settings.chunk_target_tokens,
            max_tokens=settings.chunk_max_tokens,
            overlap_tokens=settings.chunk_overlap_tokens,
            min_tokens=settings.chunk_min_tokens,
            model_name=settings.embedding_model,
            namespace=path.name,
        )
        passages.extend(
            IndexChunk(id=chunk.id, text=chunk.text, document_id=path.name) for chunk in chunks
        )
    if not passages:
        raise RuntimeError("Corpus has no text to score")
    return passages


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Suggest REFUSAL_MIN_SCORE from labeled questions."
    )
    parser.add_argument("questions", help="JSONL file of {question, answerable}")
    parser.add_argument(
        "--corpus",
        required=True,
        nargs="+",
        help="Markdown files to retrieve against",
    )
    args = parser.parse_args(argv)
    questions_path = Path(args.questions)
    corpus = [Path(item) for item in args.corpus]
    for path in [questions_path, *corpus]:
        if not path.is_file():
            parser.error(f"not a file: {path}")
    try:
        questions = load_questions(questions_path)
    except ValueError as exc:
        parser.error(str(exc))
    if not questions:
        parser.error("questions file is empty")
    print(format_threshold_report(collect_scores(questions, corpus)))


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from exc
