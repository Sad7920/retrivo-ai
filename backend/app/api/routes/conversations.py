"""List, read and delete conversations. A miss is 404, including another user's."""

from __future__ import annotations

from fastapi import APIRouter, status
from sqlalchemy import select

from app.api.deps import DbSession, OwnedConversation, OwnedWorkspace
from app.db.models import Conversation, Message
from app.schemas.ask import ConversationRead, MessageRead

workspace_router = APIRouter(prefix="/workspaces", tags=["conversations"])
router = APIRouter(prefix="/conversations", tags=["conversations"])


@workspace_router.get("/{workspace_id}/conversations", response_model=list[ConversationRead])
def list_conversations(workspace: OwnedWorkspace, db: DbSession) -> list[Conversation]:
    return list(
        db.scalars(
            select(Conversation)
            .where(Conversation.workspace_id == workspace.id)
            .order_by(Conversation.created_at.desc())
        )
    )


@router.get("/{conversation_id}/messages", response_model=list[MessageRead])
def list_messages(conversation: OwnedConversation, db: DbSession) -> list[Message]:
    return list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at.asc(), Message.id.asc())
        )
    )


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(conversation: OwnedConversation, db: DbSession) -> None:
    db.delete(conversation)
    db.commit()
