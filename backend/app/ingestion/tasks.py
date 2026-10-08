"""Background parse: pending -> parsed | failed, then persist blocks."""

from __future__ import annotations

import logging
import uuid

from app.db import session as db_session
from app.db.models import Document, DocumentBlock, DocumentStatus, SourceType
from app.ingestion.exceptions import ParseError, UnsafeURLError
from app.ingestion.router import parse_source
from app.ingestion.schemas import ParsedDocument
from app.ingestion.storage import read_upload

logger = logging.getLogger(__name__)


def parse_document_task(document_id: uuid.UUID) -> None:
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
            document.status = DocumentStatus.FAILED
            document.error = str(exc)
            db.commit()
            logger.info("document parse failed", extra={**log_fields, "error": str(exc)})
            return
        except Exception as exc:
            document.status = DocumentStatus.FAILED
            document.error = f"Parsing failed: {exc}"
            db.commit()
            logger.exception("document parse crashed", extra=log_fields)
            return

        document.name = parsed.name
        document.page_count = parsed.page_count
        document.status = DocumentStatus.PARSED
        document.error = None
        for ordinal, block in enumerate(parsed.blocks):
            db.add(
                DocumentBlock(
                    document_id=document.id,
                    ordinal=ordinal,
                    text=block.text,
                    page=block.page,
                    paragraph_index=block.paragraph_index,
                    heading_path=block.heading_path,
                    source_uri=block.source_uri,
                )
            )
        db.commit()
        logger.info(
            "document parsed",
            extra={**log_fields, "blocks": len(parsed.blocks)},
        )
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
