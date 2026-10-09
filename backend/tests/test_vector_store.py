"""VectorStore against a temporary Chroma directory."""

import uuid
from pathlib import Path

from app.rag.vector_store import ChunkMetadata, VectorStore


def _store(tmp_path: Path) -> tuple[VectorStore, uuid.UUID]:
    return VectorStore(tmp_path / "chroma"), uuid.uuid4()


def test_query_ranks_cosine_similarity_and_keeps_metadata(tmp_path: Path) -> None:
    store, workspace_id = _store(tmp_path)
    store.add(
        workspace_id,
        ids=["near", "far"],
        embeddings=[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
        documents=["alpha passage", "beta passage"],
        metadatas=[
            ChunkMetadata(
                document_id="doc-a",
                chunk_id="near",
                page_start=4,
                heading_path='["Intro"]',
            ),
            ChunkMetadata(document_id="doc-b", chunk_id="far", heading_path="[]"),
        ],
    )

    hits = store.query(workspace_id, [1.0, 0.0, 0.0], k=2)

    assert [hit.chunk_id for hit in hits] == ["near", "far"]
    assert hits[0].score > hits[1].score
    assert hits[0].score == 1.0
    assert hits[0].text == "alpha passage"
    assert hits[0].page_start == 4
    assert hits[0].heading_path == '["Intro"]'
    assert hits[1].page_start is None


def test_add_is_idempotent(tmp_path: Path) -> None:
    store, workspace_id = _store(tmp_path)
    payload = {
        "ids": ["only"],
        "embeddings": [[1.0, 0.0, 0.0]],
        "documents": ["once"],
        "metadatas": [
            ChunkMetadata(document_id="doc", chunk_id="only", heading_path="[]"),
        ],
    }
    store.add(workspace_id, **payload)
    store.add(workspace_id, **payload)

    hits = store.query(workspace_id, [1.0, 0.0, 0.0], k=5)
    assert [hit.chunk_id for hit in hits] == ["only"]


def test_delete_by_document_leaves_the_other_document(tmp_path: Path) -> None:
    store, workspace_id = _store(tmp_path)
    doc_a = uuid.uuid4()
    doc_b = uuid.uuid4()
    store.add(
        workspace_id,
        ids=["a", "b"],
        embeddings=[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
        documents=["alpha", "beta"],
        metadatas=[
            ChunkMetadata(document_id=str(doc_a), chunk_id="a", heading_path="[]"),
            ChunkMetadata(document_id=str(doc_b), chunk_id="b", heading_path="[]"),
        ],
    )

    store.delete_by_document(workspace_id, doc_a)

    hits = store.query(workspace_id, [0.0, 1.0, 0.0], k=5)
    assert [hit.chunk_id for hit in hits] == ["b"]
    assert hits[0].document_id == str(doc_b)


def test_delete_workspace_removes_the_collection(tmp_path: Path) -> None:
    store, workspace_id = _store(tmp_path)
    other = uuid.uuid4()
    store.add(
        workspace_id,
        ids=["a"],
        embeddings=[[1.0, 0.0, 0.0]],
        documents=["alpha"],
        metadatas=[ChunkMetadata(document_id="doc", chunk_id="a", heading_path="[]")],
    )
    store.add(
        other,
        ids=["b"],
        embeddings=[[0.0, 1.0, 0.0]],
        documents=["beta"],
        metadatas=[ChunkMetadata(document_id="doc", chunk_id="b", heading_path="[]")],
    )

    store.delete_workspace(workspace_id)

    assert store.query(workspace_id, [1.0, 0.0, 0.0], k=5) == []
    assert [hit.chunk_id for hit in store.query(other, [0.0, 1.0, 0.0], k=5)] == ["b"]
    # Deleting a workspace that was never indexed is a no-op.
    store.delete_workspace(uuid.uuid4())


def test_query_on_empty_workspace_is_empty(tmp_path: Path) -> None:
    store, workspace_id = _store(tmp_path)
    assert store.query(workspace_id, [1.0, 0.0, 0.0], k=5) == []
