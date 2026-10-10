"""Request dependencies: Clerk token verification and the current user.

Tokens are verified locally against the instance's JWKS. PyJWT's `PyJWKClient`
caches signing keys in memory and only re-fetches when it sees an unknown `kid`
or the cache lifespan expires, so the happy path makes no network call.
"""

import logging
import ssl
import uuid
from typing import Annotated, Any

import certifi
import jwt
from fastapi import Depends, HTTPException, Request, status
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientConnectionError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import Conversation, Document, User, Workspace
from app.db.session import get_db

logger = logging.getLogger(__name__)

_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Not authenticated",
    headers={"WWW-Authenticate": "Bearer"},
)

_UPSTREAM_UNAVAILABLE = HTTPException(
    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
    detail="Cannot reach the identity provider to verify the token.",
)

# PyJWT re-fetches when it sees an unknown kid or this lifespan ends.
_JWKS_CACHE_SECONDS = 300
_JWKS_TIMEOUT_SECONDS = 5

_jwks_client: PyJWKClient | None = None


def _get_jwks_client(settings: Settings) -> PyJWKClient:
    global _jwks_client
    if _jwks_client is None:
        _jwks_client = PyJWKClient(
            settings.clerk_jwks_url,
            cache_keys=True,
            lifespan=_JWKS_CACHE_SECONDS,
            timeout=_JWKS_TIMEOUT_SECONDS,
            # PyJWT fetches the JWKS with urllib, which uses the interpreter's
            # default trust store. The python.org macOS builds ship without one,
            # so pin certifi and behave the same everywhere.
            ssl_context=ssl.create_default_context(cafile=certifi.where()),
        )
    return _jwks_client


def _bearer_token(request: Request) -> str:
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise _UNAUTHORIZED
    return token


def verify_clerk_token(token: str, settings: Settings) -> dict[str, Any]:
    """Return the verified claims.

    Checks the RS256 signature against Clerk's JWKS, the issuer, and expiry. Also
    checks `azp` against the allowed origins when the claim is present: Clerk's
    manual-verification guidance calls this out as the defence against a token
    issued for our frontend being replayed from another site on the same device.

    Raises 401 when the token is bad, 503 when Clerk's JWKS is unreachable.
    """
    try:
        signing_key = _get_jwks_client(settings).get_signing_key_from_jwt(token)
        claims: dict[str, Any] = jwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            issuer=settings.clerk_issuer,
            options={
                "require": ["exp", "iat", "iss", "sub"],
                "verify_aud": False,
            },
        )
    except PyJWKClientConnectionError as exc:
        # Our problem, not the caller's. Answering 401 here would tell a user
        # with a perfectly good token that their session is invalid, and sends
        # whoever debugs it looking at the wrong end of the system.
        logger.error("jwks fetch failed", extra={"url": settings.clerk_jwks_url, "error": str(exc)})
        raise _UPSTREAM_UNAVAILABLE from exc
    except jwt.PyJWTError as exc:
        logger.info("clerk token rejected", extra={"reason": type(exc).__name__})
        raise _UNAUTHORIZED from exc

    azp = claims.get("azp")
    if azp is not None and azp not in settings.allowed_origins:
        logger.info("clerk token rejected", extra={"reason": "azp_not_allowed", "azp": azp})
        raise _UNAUTHORIZED

    return claims


def _upsert_user(db: Session, clerk_user_id: str, email: str | None) -> User:
    user = db.scalar(select(User).where(User.clerk_user_id == clerk_user_id))

    if user is None:
        user = User(clerk_user_id=clerk_user_id, email=email)
        db.add(user)
        try:
            db.commit()
        except IntegrityError:
            # A concurrent request for the same new user won the race.
            db.rollback()
            user = db.scalar(select(User).where(User.clerk_user_id == clerk_user_id))
            if user is None:
                raise
        else:
            db.refresh(user)
            return user

    if email is not None and user.email != email:
        user.email = email
        db.commit()
        db.refresh(user)

    return user


def get_current_user(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    claims = verify_clerk_token(_bearer_token(request), settings)

    clerk_user_id = claims.get("sub")
    if not clerk_user_id:
        raise _UNAUTHORIZED

    # Session tokens carry an email claim only when the instance is configured to
    # add one, which is why the column is nullable.
    email = claims.get("email") or claims.get("primary_email_address")

    return _upsert_user(db, clerk_user_id, email)


CurrentUser = Annotated[User, Depends(get_current_user)]
DbSession = Annotated[Session, Depends(get_db)]


def get_owned_workspace(
    workspace_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
) -> Workspace:
    workspace = db.scalar(
        select(Workspace).where(Workspace.id == workspace_id, Workspace.user_id == user.id)
    )
    if workspace is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    return workspace


def get_owned_document(
    document_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
) -> Document:
    document = db.scalar(
        select(Document)
        .join(Workspace)
        .where(Document.id == document_id, Workspace.user_id == user.id)
    )
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return document


def get_owned_conversation(
    conversation_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
) -> Conversation:
    conversation = db.scalar(
        select(Conversation)
        .join(Workspace)
        .where(Conversation.id == conversation_id, Workspace.user_id == user.id)
    )
    if conversation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return conversation


OwnedWorkspace = Annotated[Workspace, Depends(get_owned_workspace)]
OwnedDocument = Annotated[Document, Depends(get_owned_document)]
OwnedConversation = Annotated[Conversation, Depends(get_owned_conversation)]
