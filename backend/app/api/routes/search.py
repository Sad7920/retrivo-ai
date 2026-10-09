"""Debug semantic search over one workspace's chunks."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.deps import DbSession, OwnedWorkspace
from app.db.models import Chunk, Document
from app.rag import embeddings
from app.rag.vector_store import get_vector_store
from app.schemas.search import SearchHit

router = APIRouter(prefix="/workspaces", tags=["search"])

_DEFAULT_K = 5
_MAX_K = 20


@router.get("/{workspace_id}/search", response_model=list[SearchHit])
def search_workspace(
    workspace: OwnedWorkspace,
    db: DbSession,
    q: Annotated[str, Query(min_length=1)],
    k: Annotated[int, Query(ge=1, le=_MAX_K)] = _DEFAULT_K,
) -> list[SearchHit]:
    vector = embeddings.get_embedder().embed_query(q)
    hits = get_vector_store().query(workspace.id, vector, k)
    if not hits:
        return []

    ids = [hit.chunk_id for hit in hits]
    rows = {
        chunk.id: chunk
        for chunk in db.scalars(
            select(Chunk).where(Chunk.id.in_(ids), Chunk.workspace_id == workspace.id)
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
