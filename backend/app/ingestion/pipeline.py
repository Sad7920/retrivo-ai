"""Parse a document, then chunk, embed, and store it.

The row is committed as `parsed` once blocks are in Postgres, and as `ready`
only after Chroma and the chunks table both have the new vectors. Running this
again for the same document keeps the block ids, so unchanged text produces
the same content-hash chunk ids and nothing is duplicated.
"""

from __future__ import annotations

import logging
import time
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import session as db_session
from app.db.models import Chunk, Document, DocumentBlock, DocumentStatus, SourceType
from app.ingestion.exceptions import ParseError, UnsafeURLError
from app.ingestion.router import parse_source
from app.ingestion.schemas import ParsedDocument
from app.ingestion.storage import read_upload
from app.rag import embeddings
from app.rag.chunking import SourceBlock, chunk_blocks
from app.rag.retrieval.cache import invalidate_bm25
from app.rag.vector_store import ChunkMetadata, get_vector_store

logger = logging.getLogger(__name__)

# Shown on the document row. The traceback stays on the log line, not in this text.
_PARSE_FAILED = "Parsing failed."
_INDEX_FAILED = "Indexing failed."


def ingest_document(document_id: uuid.UUID) -> None:
    db = db_session.SessionLocal()
    try:
        document = db.get(Document, document_id)
        if document is None:
            return
        log_fields = {
            "document_id": str(document.id),
            "workspace_id": str(document.workspace_id),
        }
        try:
            parsed = _parse(document)
        except (ParseError, UnsafeURLError) as exc:
            _mark_failed(db, document, str(exc))
            logger.info("document parse failed", extra={**log_fields, "error": str(exc)})
            return
        except Exception:
            _mark_failed(db, document, _PARSE_FAILED)
            logger.exception("document parse crashed", extra=log_fields)
            return

        document.name = parsed.name
        document.page_count = parsed.page_count
        document.error = None
        rows = _sync_blocks(db, document, parsed)
        document.status = DocumentStatus.PARSED
        db.commit()
        logger.info("document parsed", extra={**log_fields, "blocks": len(rows)})

        try:
            _index(db, document, rows, parsed, log_fields)
        except Exception:
            db.rollback()
            failed = db.get(Document, document_id)
            if failed is None:
                return
            _mark_failed(db, failed, _INDEX_FAILED)
            logger.exception("document indexing failed", extra=log_fields)
    finally:
        db.close()


def _parse(document: Document) -> ParsedDocument:
    if document.source_type is SourceType.WEB:
        if not document.source_uri:
            raise ParseError("Web document is missing a source URL")
        return parse_source(document.source_type, name=document.name, url=document.source_uri)
    if not document.storage_path:
        raise ParseError("Document is missing its stored file")
    data = read_upload(document.storage_path)
    return parse_source(document.source_type, name=document.name, data=data)


def _sync_blocks(db: Session, document: Document, parsed: ParsedDocument) -> list[DocumentBlock]:
    """Insert or update blocks by ordinal so a second run keeps the same ids."""
    existing = list(
        db.scalars(
            select(DocumentBlock)
            .where(DocumentBlock.document_id == document.id)
            .order_by(DocumentBlock.ordinal)
        )
    )
    by_ordinal = {block.ordinal: block for block in existing}
    rows: list[DocumentBlock] = []
    for ordinal, block in enumerate(parsed.blocks):
        row = by_ordinal.pop(ordinal, None)
        if row is None:
            row = DocumentBlock(
                document_id=document.id,
                ordinal=ordinal,
                text=block.text,
                page=block.page,
                paragraph_index=block.paragraph_index,
                heading_path=block.heading_path,
                source_uri=block.source_uri,
            )
            db.add(row)
        else:
            row.text = block.text
            row.page = block.page
            row.paragraph_index = block.paragraph_index
            row.heading_path = block.heading_path
            row.source_uri = block.source_uri
        rows.append(row)
    for stale in by_ordinal.values():
        db.delete(stale)
    db.flush()
    return rows


def _index(
    db: Session,
    document: Document,
    rows: list[DocumentBlock],
    parsed: ParsedDocument,
    log_fields: dict[str, str],
) -> None:
    settings = get_settings()
    sources = [
        SourceBlock(
            id=str(row.id),
            text=row.text,
            page=row.page,
            paragraph_index=row.paragraph_index,
            heading_path=tuple(row.heading_path or []),
            is_code=parsed.blocks[index].is_code,
        )
        for index, row in enumerate(rows)
    ]
    started = time.perf_counter()
    chunks = chunk_blocks(
        sources,
        target_tokens=settings.chunk_target_tokens,
        max_tokens=settings.chunk_max_tokens,
        overlap_tokens=settings.chunk_overlap_tokens,
        min_tokens=settings.chunk_min_tokens,
        model_name=settings.embedding_model,
        namespace=str(document.id),
    )
    if not chunks:
        raise RuntimeError("Document produced no chunks")

    embed_started = time.perf_counter()
    vectors = embeddings.get_embedder().embed_documents([chunk.text for chunk in chunks])
    embed_ms = round((time.perf_counter() - embed_started) * 1000)
    if len(vectors) != len(chunks):
        raise RuntimeError("Embedder returned a different number of vectors than chunks")

    store = get_vector_store()
    store.delete_by_document(document.workspace_id, document.id)
    store.add(
        document.workspace_id,
        ids=[chunk.id for chunk in chunks],
        embeddings=vectors,
        documents=[chunk.text for chunk in chunks],
        metadatas=[
            ChunkMetadata.from_chunk(
                document.id,
                chunk.id,
                chunk.heading_path,
                chunk.page_start,
            )
            for chunk in chunks
        ],
    )

    db.execute(delete(Chunk).where(Chunk.document_id == document.id))
    db.flush()
    for chunk in chunks:
        db.add(
            Chunk(
                id=chunk.id,
                document_id=document.id,
                workspace_id=document.workspace_id,
                chunk_index=chunk.chunk_index,
                text=chunk.text,
                token_count=chunk.token_count,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                heading_path=list(chunk.heading_path),
                paragraph_start=chunk.paragraph_start,
                paragraph_end=chunk.paragraph_end,
            )
        )
    document.status = DocumentStatus.READY
    document.error = None
    db.commit()
    invalidate_bm25(document.workspace_id)
    logger.info(
        "document indexed",
        extra={
            **log_fields,
            "chunk_count": len(chunks),
            "embed_ms": embed_ms,
            "index_seconds": round(time.perf_counter() - started, 3),
        },
    )


def _mark_failed(db: Session, document: Document, message: str) -> None:
    document.status = DocumentStatus.FAILED
    document.error = message
    db.commit()
