"""Document upload, URL ingest, listing, inspection and deletion.

Indexing runs in a FastAPI background task after the row is committed as
`pending`. A workspace you do not own is 404, same as a missing one.
"""

from __future__ import annotations

import uuid
from typing import Annotated
from urllib.parse import urlparse, urlunparse

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import DbSession, OwnedDocument, OwnedWorkspace
from app.core.config import Settings, get_settings
from app.db.models import Chunk, Document, DocumentBlock, DocumentStatus, SourceType
from app.ingestion.exceptions import UnsafeURLError
from app.ingestion.ssrf import validate_url
from app.ingestion.storage import (
    allowed_source_type,
    delete_upload,
    safe_filename,
    save_upload,
    sha256_hex,
)
from app.ingestion.tasks import parse_document_task
from app.rag.retrieval.cache import invalidate_bm25
from app.rag.vector_store import get_vector_store
from app.schemas.document import BlockList, BlockRead, DocumentRead, DuplicateDocument, UrlIngest

workspace_router = APIRouter(prefix="/workspaces/{workspace_id}/documents", tags=["documents"])
router = APIRouter(prefix="/documents", tags=["documents"])

_BLOCKS_DEFAULT_LIMIT = 50
_BLOCKS_MAX_LIMIT = 200


def _count_for_document(
    db: Session,
    model: type[DocumentBlock] | type[Chunk],
    document_id: uuid.UUID,
) -> int:
    return (
        db.scalar(select(func.count()).select_from(model).where(model.document_id == document_id))
        or 0
    )


def _counts(
    db: Session,
    model: type[DocumentBlock] | type[Chunk],
    document_ids: list[uuid.UUID],
) -> dict[uuid.UUID, int]:
    if not document_ids:
        return {}
    rows = db.execute(
        select(model.document_id, func.count())
        .where(model.document_id.in_(document_ids))
        .group_by(model.document_id)
    )
    return {document_id: int(count) for document_id, count in rows}


def _to_read(
    db: Session,
    document: Document,
    *,
    block_count: int | None = None,
    chunk_count: int | None = None,
) -> DocumentRead:
    return DocumentRead(
        id=document.id,
        workspace_id=document.workspace_id,
        name=document.name,
        source_type=document.source_type,
        source_uri=document.source_uri,
        status=document.status,
        error=document.error,
        page_count=document.page_count,
        block_count=(
            _count_for_document(db, DocumentBlock, document.id)
            if block_count is None
            else block_count
        ),
        chunk_count=(
            _count_for_document(db, Chunk, document.id) if chunk_count is None else chunk_count
        ),
        created_at=document.created_at,
    )


def _duplicate(db: Session, document: Document) -> HTTPException:
    body = DuplicateDocument(document=_to_read(db, document))
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=body.model_dump(mode="json"),
    )


def _reject_duplicate(db: Session, workspace_id: uuid.UUID, content_hash: str) -> None:
    existing = _existing_by_hash(db, workspace_id, content_hash)
    if existing is not None:
        raise _duplicate(db, existing)


def _existing_by_hash(db: Session, workspace_id: uuid.UUID, content_hash: str) -> Document | None:
    return db.scalar(
        select(Document).where(
            Document.workspace_id == workspace_id,
            Document.content_hash == content_hash,
        )
    )


def _canonical_url(url: str) -> str:
    parsed = urlparse(url)
    path = parsed.path or "/"
    return urlunparse(
        (parsed.scheme.lower(), parsed.netloc.lower(), path, parsed.params, parsed.query, "")
    )


def _insert_and_parse(
    db: Session,
    background_tasks: BackgroundTasks,
    document: Document,
    data: bytes | None,
    filename: str | None,
) -> Document:
    db.add(document)
    try:
        db.flush()
        if data is not None and filename is not None:
            document.storage_path = save_upload(document.workspace_id, document.id, filename, data)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if data is not None and document.storage_path:
            delete_upload(document.storage_path)
        existing = _existing_by_hash(db, document.workspace_id, document.content_hash)
        if existing is not None:
            raise _duplicate(db, existing) from exc
        raise
    db.refresh(document)
    background_tasks.add_task(parse_document_task, document.id)
    return document


@workspace_router.get("", response_model=list[DocumentRead])
def list_documents(workspace: OwnedWorkspace, db: DbSession) -> list[DocumentRead]:
    documents = list(
        db.scalars(
            select(Document)
            .where(Document.workspace_id == workspace.id)
            .order_by(Document.created_at.desc())
        )
    )
    ids = [document.id for document in documents]
    block_counts = _counts(db, DocumentBlock, ids)
    chunk_counts = _counts(db, Chunk, ids)
    return [
        _to_read(
            db,
            document,
            block_count=block_counts.get(document.id, 0),
            chunk_count=chunk_counts.get(document.id, 0),
        )
        for document in documents
    ]


@workspace_router.post("", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
def upload_document(
    workspace: OwnedWorkspace,
    db: DbSession,
    background_tasks: BackgroundTasks,
    settings: Annotated[Settings, Depends(get_settings)],
    file: Annotated[UploadFile, File()],
) -> DocumentRead:
    original_name = file.filename or "upload"
    source_type_value = allowed_source_type(original_name)
    if source_type_value is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Allowed extensions are .pdf, .md, .markdown",
        )
    filename = safe_filename(original_name)

    data = file.file.read()
    if not data:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="File is empty"
        )
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"File exceeds the {settings.max_upload_bytes} byte limit",
        )

    content_hash = sha256_hex(data)
    _reject_duplicate(db, workspace.id, content_hash)

    document = Document(
        workspace_id=workspace.id,
        name=filename,
        source_type=SourceType(source_type_value),
        content_hash=content_hash,
        status=DocumentStatus.PENDING,
    )
    document = _insert_and_parse(db, background_tasks, document, data, filename)
    return _to_read(db, document)


@workspace_router.post("/url", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
def ingest_url(
    payload: UrlIngest,
    workspace: OwnedWorkspace,
    db: DbSession,
    background_tasks: BackgroundTasks,
) -> DocumentRead:
    url = _canonical_url(str(payload.url))
    try:
        validate_url(url)
    except UnsafeURLError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    content_hash = sha256_hex(url.encode("utf-8"))
    _reject_duplicate(db, workspace.id, content_hash)

    parsed = urlparse(url)
    name = parsed.netloc or url
    document = Document(
        workspace_id=workspace.id,
        name=name,
        source_type=SourceType.WEB,
        source_uri=url,
        content_hash=content_hash,
        status=DocumentStatus.PENDING,
    )
    document = _insert_and_parse(db, background_tasks, document, data=None, filename=None)
    return _to_read(db, document)


@router.get("/{document_id}", response_model=DocumentRead)
def get_document(document: OwnedDocument, db: DbSession) -> DocumentRead:
    return _to_read(db, document)


@router.get("/{document_id}/blocks", response_model=BlockList)
def list_blocks(
    document: OwnedDocument,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=_BLOCKS_MAX_LIMIT)] = _BLOCKS_DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> BlockList:
    total = _count_for_document(db, DocumentBlock, document.id)
    blocks = list(
        db.scalars(
            select(DocumentBlock)
            .where(DocumentBlock.document_id == document.id)
            .order_by(DocumentBlock.ordinal)
            .limit(limit)
            .offset(offset)
        )
    )
    return BlockList(
        items=[BlockRead.model_validate(block) for block in blocks],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document: OwnedDocument, db: DbSession) -> None:
    storage_path = document.storage_path
    workspace_id = document.workspace_id
    document_id = document.id
    get_vector_store().delete_by_document(workspace_id, document_id)
    db.delete(document)
    db.commit()
    invalidate_bm25(workspace_id)
    delete_upload(storage_path)
