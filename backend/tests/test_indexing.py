"""Ingest a markdown fixture, search it, and prove deletion drops the vectors."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Chunk
from app.ingestion.pipeline import ingest_document
from app.rag.embeddings import Embedder
from app.rag.vector_store import get_vector_store
from tests.conftest import FIXTURES_DIR, AsUser
from tests.fakes import FakeEmbedder
from tests.test_documents import _workspace


def test_reingest_is_idempotent(as_user: AsUser, db: Session) -> None:
    client, workspace_id = _workspace(as_user)
    markdown = (FIXTURES_DIR / "energy.md").read_bytes()
    created = client.post(
        f"/workspaces/{workspace_id}/documents",
        files={"file": ("energy.md", markdown, "text/markdown")},
    )
    assert created.status_code == 201
    document_id = uuid.UUID(created.json()["id"])

    db.rollback()
    first = list(
        db.scalars(
            select(Chunk).where(Chunk.document_id == document_id).order_by(Chunk.chunk_index)
        )
    )
    assert first
    assert created.json()["status"] == "pending"
    fetched = client.get(f"/documents/{document_id}")
    assert fetched.json()["status"] == "ready"
    assert fetched.json()["chunk_count"] == len(first)

    ingest_document(document_id)
    db.rollback()
    second = list(
        db.scalars(
            select(Chunk).where(Chunk.document_id == document_id).order_by(Chunk.chunk_index)
        )
    )
    assert [chunk.id for chunk in second] == [chunk.id for chunk in first]
    assert len(second) == len(first)


@pytest.mark.slow
def test_markdown_search_finds_a_paraphrase_and_delete_drops_vectors(
    as_user: AsUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    embedder = Embedder()
    monkeypatch.setattr("app.rag.embeddings.get_embedder", lambda: embedder)

    client, workspace_id = _workspace(as_user, name="Energy")
    markdown = (FIXTURES_DIR / "energy.md").read_bytes()
    created = client.post(
        f"/workspaces/{workspace_id}/documents",
        files={"file": ("energy.md", markdown, "text/markdown")},
    )
    assert created.status_code == 201
    document_id = created.json()["id"]
    fetched = client.get(f"/documents/{document_id}")
    assert fetched.json()["status"] == "ready"
    assert fetched.json()["chunk_count"] > 0

    found = client.get(
        f"/workspaces/{workspace_id}/search",
        params={
            "q": (
                "How much money do homeowners get back for putting photovoltaic panels on the roof?"
            )
        },
    )
    assert found.status_code == 200
    hits = found.json()
    assert hits
    assert "2400" in hits[0]["text"]
    assert hits[0]["document_name"] == "energy.md"
    assert hits[0]["heading_path"] == ["Household Energy"]
    assert hits[0]["page_start"] is None
    assert hits[0]["paragraph_end"] >= hits[0]["paragraph_start"]
    assert hits[0]["score"] > hits[-1]["score"] if len(hits) > 1 else hits[0]["score"] > 0

    query = embedder.embed_query("rooftop solar rebate")
    store = get_vector_store()
    assert store.query(uuid.UUID(workspace_id), query, k=5)

    assert client.delete(f"/documents/{document_id}").status_code == 204
    assert store.query(uuid.UUID(workspace_id), query, k=5) == []
    after = client.get(
        f"/workspaces/{workspace_id}/search",
        params={"q": "rooftop solar rebate"},
    )
    assert after.status_code == 200
    assert after.json() == []


def test_delete_workspace_removes_vectors(as_user: AsUser, db: Session) -> None:
    client, workspace_id = _workspace(as_user, name="Disposable")
    markdown = (FIXTURES_DIR / "energy.md").read_bytes()
    document_id = client.post(
        f"/workspaces/{workspace_id}/documents",
        files={"file": ("energy.md", markdown, "text/markdown")},
    ).json()["id"]
    db.rollback()
    chunk = db.scalar(select(Chunk).where(Chunk.document_id == uuid.UUID(document_id)))
    assert chunk is not None

    vector = FakeEmbedder().embed_documents([chunk.text])[0]
    store = get_vector_store()
    assert store.query(uuid.UUID(workspace_id), vector, k=5)

    assert client.delete(f"/workspaces/{workspace_id}").status_code == 204
    assert store.query(uuid.UUID(workspace_id), vector, k=5) == []


def test_search_empty_workspace_and_hidden_from_other_users(as_user: AsUser) -> None:
    authed, workspace_id = _workspace(as_user)
    empty = authed.get(f"/workspaces/{workspace_id}/search", params={"q": "solar"})
    assert empty.status_code == 200
    assert empty.json() == []
    assert authed.get(f"/workspaces/{workspace_id}/search", params={"q": ""}).status_code == 422
    assert (
        authed.get(f"/workspaces/{workspace_id}/search", params={"q": "solar", "k": 0}).status_code
        == 422
    )
    assert (
        authed.get(f"/workspaces/{workspace_id}/search", params={"q": "solar", "k": 21}).status_code
        == 422
    )

    stranger = as_user("b")
    response = stranger.get(f"/workspaces/{workspace_id}/search", params={"q": "solar"})
    assert response.status_code == 404


def test_search_requires_auth(client: TestClient) -> None:
    response = client.get(
        "/workspaces/00000000-0000-0000-0000-000000000000/search",
        params={"q": "solar"},
    )
    assert response.status_code == 401
