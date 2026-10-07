"""Workspace CRUD.

Every query is filtered by the authenticated user's id, and a miss is a 404. A
workspace belonging to another user is therefore indistinguishable from one that
does not exist, which is the behaviour the ownership tests assert.
"""

import uuid

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentUser, DbSession
from app.db.models import Workspace
from app.schemas.workspace import WorkspaceCreate, WorkspaceRead, WorkspaceUpdate

router = APIRouter(prefix="/workspaces", tags=["workspaces"])

_NAME_TAKEN = HTTPException(
    status_code=status.HTTP_409_CONFLICT,
    detail="A workspace with that name already exists",
)


def _owned_or_404(db: DbSession, user_id: uuid.UUID, workspace_id: uuid.UUID) -> Workspace:
    workspace = db.scalar(
        select(Workspace).where(Workspace.id == workspace_id, Workspace.user_id == user_id)
    )
    if workspace is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    return workspace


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
    workspace_id: uuid.UUID,
    payload: WorkspaceUpdate,
    user: CurrentUser,
    db: DbSession,
) -> Workspace:
    workspace = _owned_or_404(db, user.id, workspace_id)
    workspace.name = payload.name.strip()
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise _NAME_TAKEN from exc
    db.refresh(workspace)
    return workspace


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace(workspace_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    workspace = _owned_or_404(db, user.id, workspace_id)
    db.delete(workspace)
    db.commit()
