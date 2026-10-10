"""Debug semantic search over one workspace's chunks."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.deps import DbSession, OwnedWorkspace
from app.db.models import Chunk, Document
from app.rag import embeddings
from app.rag.vector_store import VectorHit, get_vector_store
from app.schemas.search import SearchHit, SearchQuery

router = APIRouter(prefix="/workspaces", tags=["search"])


@router.get("/{workspace_id}/search", response_model=list[SearchHit])
def search_workspace(
    workspace: OwnedWorkspace,
    db: DbSession,
    params: Annotated[SearchQuery, Query()],
) -> list[SearchHit]:
    vector = embeddings.get_embedder().embed_query(params.q)
    hits = get_vector_store().query(workspace.id, vector, params.k)
    return _hits(db, workspace.id, hits)


def _hits(db: DbSession, workspace_id: uuid.UUID, hits: list[VectorHit]) -> list[SearchHit]:
    if not hits:
        return []

    ids = [hit.chunk_id for hit in hits]
    rows = {
        chunk.id: chunk
        for chunk in db.scalars(
            select(Chunk).where(Chunk.id.in_(ids), Chunk.workspace_id == workspace_id)
        )
    }
    document_ids = {row.document_id for row in rows.values()}
    names: dict[uuid.UUID, str] = {}
    if document_ids:
        names = {
            document.id: document.name
            for document in db.scalars(select(Document).where(Document.id.in_(document_ids)))
        }

    results: list[SearchHit] = []
    for hit in hits:
        row = rows.get(hit.chunk_id)
        if row is None:
            continue
        results.append(
            SearchHit(
                id=row.id,
                score=hit.score,
                document_id=row.document_id,
                document_name=names.get(row.document_id, ""),
                page_start=row.page_start,
                page_end=row.page_end,
                heading_path=list(row.heading_path or []),
                paragraph_start=row.paragraph_start,
                paragraph_end=row.paragraph_end,
                text=row.text,
            )
        )
    return results
