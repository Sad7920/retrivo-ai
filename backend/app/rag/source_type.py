"""Where a document came from. Shared by ingestion and citations, stored as text."""

import enum


class SourceType(enum.StrEnum):
    PDF = "pdf"
    MARKDOWN = "markdown"
    WEB = "web"
