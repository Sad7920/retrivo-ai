"""Workspace CRUD.

Every query is filtered by the authenticated user's id, and a miss is a 404. A
workspace belonging to another user is therefore indistinguishable from one that
does not exist, which is the behaviour the ownership tests assert.
"""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentUser, DbSession, OwnedWorkspace
from app.db.models import Workspace
from app.ingestion.storage import delete_workspace_uploads
from app.rag.retrieval.cache import invalidate_bm25
from app.rag.vector_store import get_vector_store
from app.schemas.workspace import WorkspaceCreate, WorkspaceRead, WorkspaceUpdate

router = APIRouter(prefix="/workspaces", tags=["workspaces"])

_NAME_TAKEN = HTTPException(
    status_code=status.HTTP_409_CONFLICT,
    detail="A workspace with that name already exists",
)


@router.get("", response_model=list[WorkspaceRead])
def list_workspaces(user: CurrentUser, db: DbSession) -> list[Workspace]:
    return list(
        db.scalars(
            select(Workspace)
            .where(Workspace.user_id == user.id)
            .order_by(Workspace.created_at.desc())
        )
    )


@router.post("", response_model=WorkspaceRead, status_code=status.HTTP_201_CREATED)
def create_workspace(payload: WorkspaceCreate, user: CurrentUser, db: DbSession) -> Workspace:
    workspace = Workspace(user_id=user.id, name=payload.name.strip())
    db.add(workspace)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise _NAME_TAKEN from exc
    db.refresh(workspace)
    return workspace


@router.patch("/{workspace_id}", response_model=WorkspaceRead)
def update_workspace(
    workspace: OwnedWorkspace,
    payload: WorkspaceUpdate,
    db: DbSession,
) -> Workspace:
    workspace.name = payload.name.strip()
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise _NAME_TAKEN from exc
    db.refresh(workspace)
    return workspace


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace(workspace: OwnedWorkspace, db: DbSession) -> None:
    workspace_id = workspace.id
    get_vector_store().delete_workspace(workspace_id)
    db.delete(workspace)
    db.commit()
    invalidate_bm25(workspace_id)
    delete_workspace_uploads(workspace_id)
