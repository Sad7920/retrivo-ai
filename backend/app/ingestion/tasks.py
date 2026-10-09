"""Background ingestion entry point.

The upload route schedules this after the pending row is committed. Parsing,
chunking and embedding live in `app.ingestion.pipeline`.
"""

from __future__ import annotations

import uuid

from app.ingestion.pipeline import ingest_document


def parse_document_task(document_id: uuid.UUID) -> None:
    ingest_document(document_id)
