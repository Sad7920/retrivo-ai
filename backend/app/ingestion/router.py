"""Dispatch a source to the parser for its type."""

from app.db.models import SourceType
from app.ingestion.exceptions import ParseError
from app.ingestion.markdown import parse_markdown
from app.ingestion.pdf import parse_pdf
from app.ingestion.schemas import ParsedDocument
from app.ingestion.web import parse_web


def parse_source(
    source_type: SourceType,
    *,
    name: str,
    data: bytes | None = None,
    url: str | None = None,
) -> ParsedDocument:
    if source_type is SourceType.PDF:
        if data is None:
            raise ParseError("PDF source requires file bytes")
        return parse_pdf(data, name=name)
    if source_type is SourceType.MARKDOWN:
        if data is None:
            raise ParseError("Markdown source requires file bytes")
        return parse_markdown(data, name=name)
    if source_type is SourceType.WEB:
        if url is None:
            raise ParseError("Web source requires a URL")
        return parse_web(url, name=name)
    raise ParseError(f"Unsupported source type: {source_type}")
