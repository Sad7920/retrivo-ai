"""Hybrid retrieval, BM25 cache invalidation, and the search/ask mode switch."""

import math
import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.rag.retrieval.base import IndexChunk, RetrievalMode, RetrievedChunk
from app.rag.retrieval.bm25 import BM25Retriever
from app.rag.retrieval.cache import BM25Cache
from app.rag.retrieval.hybrid import HybridRetriever
from app.rag.retrieval.service import execute
from app.rag.retrieval.vector import VectorRetriever
from app.rag.vector_store import VectorHit
from tests.conftest import AsUser

IDENTIFIER = "getServerSideProps"
PARAPHRASE = "How is HTML prepared remotely prior to delivery?"

_IDENTIFIER_TEXT = "The page component exports getServerSideProps to load the request."
_CONCEPT_TEXT = "Pages are built on the server before they are sent to the browser."
_DISTRACTOR_TEXT = "The utility exports a helper used by the build tool."

_CORPUS = f"""# Identifier

{_IDENTIFIER_TEXT}

# Concept

{_CONCEPT_TEXT}

# Distractor

{_DISTRACTOR_TEXT}
"""

_EFFECT = "The component calls useEffect after the browser paints the frame.\n"


def _unit(values: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in values)) or 1.0
    return [value / norm for value in values]


class _PlacedEmbedder:
    """Puts the identifier query next to the distractor, and the paraphrase next to the concept."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [_document_vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        if IDENTIFIER in text:
            return _unit([1.0, 0.0, 0.0])
        if "prepared remotely" in text:
            return _unit([0.0, 1.0, 0.0])
        return _unit([0.0, 0.0, 1.0])


def _document_vector(text: str) -> list[float]:
    if IDENTIFIER in text:
        return _unit([0.0, 0.0, 1.0])
    if "built on the server" in text:
        return _unit([0.0, 1.0, 0.0])
    return _unit([1.0, 0.0, 0.0])


class _MemoryVectors:
    def __init__(self, chunks: list[IndexChunk]) -> None:
        self._chunks = chunks

    def query(self, _workspace_id: uuid.UUID, embedding: list[float], k: int) -> list[VectorHit]:
        scored = []
        for chunk in self._chunks:
            score = sum(
                left * right
                for left, right in zip(embedding, _document_vector(chunk.text), strict=True)
            )
            scored.append((score, chunk))
        scored.sort(key=lambda item: (-item[0], item[1].id))
        return [
            VectorHit(
                chunk_id=chunk.id,
                score=score,
                document_id=chunk.document_id,
                text=chunk.text,
                page_start=None,
                heading_path="[]",
            )
            for score, chunk in scored[:k]
        ]


def _corpus() -> list[IndexChunk]:
    return [
        IndexChunk(id="identifier", text=_IDENTIFIER_TEXT, document_id="doc-identifier"),
        IndexChunk(id="concept", text=_CONCEPT_TEXT, document_id="doc-concept"),
        IndexChunk(id="distractor", text=_DISTRACTOR_TEXT, document_id="doc-distractor"),
    ]


def test_hybrid_returns_the_bm25_hit_and_the_vector_hit() -> None:
    chunks = _corpus()
    vector, bm25 = _stages(chunks)
    wide = _fuse(vector, bm25, n1=20)

    by_vector = vector.retrieve(IDENTIFIER, 20)
    assert by_vector[0].chunk_id == "distractor"
    identifier_rank = next(hit.vector_rank for hit in by_vector if hit.chunk_id == "identifier")
    assert identifier_rank is not None and identifier_rank > 1

    by_bm25 = bm25.retrieve(IDENTIFIER, 20)
    assert by_bm25[0].chunk_id == "identifier"

    fused_identifier = [hit.chunk_id for hit in wide.retrieve(IDENTIFIER, 5)]
    assert "identifier" in fused_identifier
    assert fused_identifier.index("identifier") < fused_identifier.index("distractor")

    # With only the vector top-1, the identifier is absent from that list and still fused in.
    narrow = _fuse(vector, bm25, n1=1)
    narrowed = narrow.retrieve(IDENTIFIER, 5)
    found = next(hit for hit in narrowed if hit.chunk_id == "identifier")
    assert found.vector_score is None
    assert found.bm25_rank == 1

    assert bm25.retrieve(PARAPHRASE, 20) == []
    assert vector.retrieve(PARAPHRASE, 20)[0].chunk_id == "concept"
    paraphrase_hybrid = wide.retrieve(PARAPHRASE, 5)
    assert paraphrase_hybrid[0].chunk_id == "concept"
    assert paraphrase_hybrid[0].bm25_score is None
    assert paraphrase_hybrid[0].vector_rank == 1


def _stages(chunks: list[IndexChunk]) -> tuple[VectorRetriever, BM25Retriever]:
    vector = VectorRetriever(
        uuid.uuid4(),
        embedder=_PlacedEmbedder(),
        store=_MemoryVectors(chunks),
    )
    return vector, BM25Retriever(chunks)


def _fuse(vector: VectorRetriever, bm25: BM25Retriever, *, n1: int) -> HybridRetriever:
    return HybridRetriever(vector, bm25, n1=n1, n2=20, rrf_k=60, final_k=20)


def test_bm25_matches_a_single_chunk() -> None:
    retriever = BM25Retriever([IndexChunk(id="a", text=_IDENTIFIER_TEXT, document_id="d1")])
    hits = retriever.retrieve(IDENTIFIER, 5)
    assert [hit.chunk_id for hit in hits] == ["a"]
    assert hits[0].bm25_score is not None and hits[0].bm25_score > 0


def test_cache_rebuilds_after_a_document_is_added_and_removed() -> None:
    cache = BM25Cache()
    workspace_id = uuid.uuid4()
    docs = [IndexChunk(id="a", text=_IDENTIFIER_TEXT, document_id="d1")]

    def load() -> list[IndexChunk]:
        return list(docs)

    def search(query: str) -> list[RetrievedChunk]:
        version = cache.version(workspace_id)
        retriever = cache.get(workspace_id, version)
        if retriever is None:
            retriever = BM25Retriever(load())
            assert cache.put(workspace_id, version, retriever)
        return retriever.retrieve(query, 5)

    assert search(IDENTIFIER)[0].chunk_id == "a"
    docs.append(IndexChunk(id="b", text=_EFFECT, document_id="d2"))
    assert search("useEffect") == []

    cache.invalidate(workspace_id)
    assert [hit.chunk_id for hit in search("useEffect")] == ["b"]

    docs.pop()
    cache.invalidate(workspace_id)
    assert search("useEffect") == []
    assert search(IDENTIFIER)[0].chunk_id == "a"


def test_execute_reads_fusion_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "retrieval_n1", 5)
    monkeypatch.setattr(settings, "retrieval_n2", 4)
    monkeypatch.setattr(settings, "retrieval_rrf_k", 10)
    monkeypatch.setattr(settings, "retrieval_final_k", 1)

    class _Vector:
        def retrieve(self, _query: str, k: int) -> list[RetrievedChunk]:
            assert k == 5
            return [
                RetrievedChunk(
                    chunk_id="a",
                    text="vector",
                    document_id="d",
                    vector_score=0.9,
                    vector_rank=1,
                )
            ]

    class _BM25:
        def retrieve(self, _query: str, k: int) -> list[RetrievedChunk]:
            assert k == 4
            return [
                RetrievedChunk(
                    chunk_id="a",
                    text="vector",
                    document_id="d",
                    bm25_score=3.0,
                    bm25_rank=1,
                )
            ]

    monkeypatch.setattr(
        "app.rag.retrieval.service.VectorRetriever",
        lambda _workspace_id: _Vector(),
    )
    result = execute(uuid.uuid4(), IDENTIFIER, 10, RetrievalMode.HYBRID, _BM25())
    assert len(result.chunks) == 1
    assert result.chunks[0].fused_score == pytest.approx(1 / (10 + 1) + 1 / (10 + 1))
    assert result.trace.fusion_ms >= 0
    assert result.trace.rerank_ms == 0


def _ready_markdown(client: TestClient, workspace_id: str, name: str, text: str) -> str:
    created = client.post(
        f"/workspaces/{workspace_id}/documents",
        files={"file": (name, text.encode(), "text/markdown")},
    )
    assert created.status_code == 201
    document_id = created.json()["id"]
    fetched = client.get(f"/documents/{document_id}")
    assert fetched.status_code == 200
    assert fetched.json()["status"] == "ready"
    assert fetched.json()["chunk_count"] > 0
    return str(document_id)


def test_search_and_ask_modes_and_index_refresh(
    as_user: AsUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.rag.embeddings.get_embedder", lambda: _PlacedEmbedder())
    client, workspace_id = _workspace(as_user)
    _ready_markdown(client, workspace_id, "corpus.md", _CORPUS)

    vector = _search(client, workspace_id, IDENTIFIER, mode="vector", k=1)
    assert IDENTIFIER not in vector[0]["text"]
    assert vector[0]["vector_rank"] == 1
    assert vector[0]["vector_score"] is not None
    assert vector[0]["bm25_score"] is None
    assert vector[0]["fused_score"] is None
    assert vector[0]["score"] == vector[0]["vector_score"]

    bm25 = _search(client, workspace_id, IDENTIFIER, mode="bm25", k=1)
    assert IDENTIFIER in bm25[0]["text"]
    assert bm25[0]["bm25_rank"] == 1
    assert bm25[0]["bm25_score"] is not None
    assert bm25[0]["vector_score"] is None
    assert bm25[0]["score"] == bm25[0]["bm25_score"]

    hybrid = _search(client, workspace_id, IDENTIFIER, mode="hybrid", k=1)
    assert IDENTIFIER in hybrid[0]["text"]
    assert hybrid[0]["fused_score"] is not None
    assert hybrid[0]["score"] == hybrid[0]["fused_score"]

    default = _search(client, workspace_id, IDENTIFIER, mode=None, k=1)
    assert IDENTIFIER in default[0]["text"]

    paraphrase_vector = _search(client, workspace_id, PARAPHRASE, mode="vector", k=1)
    assert "built on the server" in paraphrase_vector[0]["text"]
    paraphrase_bm25 = _search(client, workspace_id, PARAPHRASE, mode="bm25", k=5)
    assert paraphrase_bm25 == []
    paraphrase_hybrid = _search(client, workspace_id, PARAPHRASE, mode="hybrid", k=1)
    assert "built on the server" in paraphrase_hybrid[0]["text"]

    assert IDENTIFIER in _ask(client, workspace_id, IDENTIFIER, mode="bm25")
    assert "built on the server" in _ask(client, workspace_id, PARAPHRASE, mode="vector")
    assert IDENTIFIER in _ask(client, workspace_id, IDENTIFIER, mode="hybrid")
    assert "built on the server" in _ask(client, workspace_id, PARAPHRASE, mode="hybrid")

    assert _search(client, workspace_id, "useEffect", mode="bm25", k=5) == []
    effect_id = _ready_markdown(client, workspace_id, "effect.md", _EFFECT)
    found = _search(client, workspace_id, "useEffect", mode="bm25", k=5)
    assert found and "useEffect" in found[0]["text"]
    assert client.delete(f"/documents/{effect_id}").status_code == 204
    assert _search(client, workspace_id, "useEffect", mode="bm25", k=5) == []
    assert IDENTIFIER in _search(client, workspace_id, IDENTIFIER, mode="bm25", k=1)[0]["text"]

    assert (
        client.get(
            f"/workspaces/{workspace_id}/search",
            params={"q": IDENTIFIER, "mode": "keyword"},
        ).status_code
        == 422
    )
    rejected = client.post(
        f"/workspaces/{workspace_id}/ask",
        json={"question": IDENTIFIER, "mode": "keyword"},
    )
    assert rejected.status_code == 422


def _workspace(as_user: AsUser) -> tuple[TestClient, str]:
    client = as_user("a")
    workspace_id = client.post("/workspaces", json={"name": "Hybrid"}).json()["id"]
    return client, workspace_id


def _search(
    client: TestClient,
    workspace_id: str,
    query: str,
    *,
    mode: str | None,
    k: int,
) -> list[dict[str, object]]:
    params: dict[str, object] = {"q": query, "k": k}
    if mode is not None:
        params["mode"] = mode
    response = client.get(f"/workspaces/{workspace_id}/search", params=params)
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)
    return body


def _ask(client: TestClient, workspace_id: str, question: str, *, mode: str) -> str:
    response = client.post(
        f"/workspaces/{workspace_id}/ask",
        json={"question": question, "k": 1, "mode": mode},
    )
    assert response.status_code == 200
    sources = response.json()["sources"]
    assert sources
    text = sources[0]["text"]
    assert isinstance(text, str)
    return text
