"""PDF parser.

Pages are 1-based. `paragraph_index` is 0-based within the page. Repeated
header/footer lines (the same short line on the edge of most pages) are dropped
so they don't become citation targets.
"""

from __future__ import annotations

from collections import Counter

import pymupdf

from app.db.models import SourceType
from app.ingestion.exceptions import ParseError
from app.ingestion.schemas import ParsedBlock, ParsedDocument

_SCANNED = "scanned PDFs are not supported yet"
_EDGE_LINE_MAX_CHARS = 80


def parse_pdf(data: bytes, *, name: str) -> ParsedDocument:
    try:
        document = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise ParseError(f"Could not open PDF: {exc}") from exc

    try:
        if document.is_encrypted:
            raise ParseError("Encrypted PDFs are not supported")
        if document.page_count == 0:
            raise ParseError("PDF has no pages")

        page_paragraphs = [_page_paragraphs(page) for page in document]
        if not any(page_paragraphs):
            raise ParseError(_SCANNED)

        noise = _repeated_edge_lines(page_paragraphs)
        blocks: list[ParsedBlock] = []
        for page_number, paragraphs in enumerate(page_paragraphs, start=1):
            kept = [paragraph for paragraph in paragraphs if paragraph not in noise]
            for index, paragraph in enumerate(kept):
                blocks.append(
                    ParsedBlock(
                        text=paragraph,
                        page=page_number,
                        paragraph_index=index,
                        heading_path=[],
                    )
                )

        if not blocks:
            raise ParseError(_SCANNED)

        return ParsedDocument(
            name=name,
            source_type=SourceType.PDF,
            blocks=blocks,
            page_count=document.page_count,
        )
    finally:
        document.close()


def _page_paragraphs(page: pymupdf.Page) -> list[str]:
    paragraphs: list[str] = []
    for block in page.get_text("blocks"):
        # block: (x0, y0, x1, y1, text, block_no, block_type) — type 0 is text.
        if len(block) >= 7 and block[6] != 0:
            continue
        paragraphs.extend(_split_paragraphs(block[4]))
    return paragraphs


def _repeated_edge_lines(pages: list[list[str]]) -> set[str]:
    """Short lines that sit at the top or bottom of most pages are headers/footers."""
    if len(pages) < 2:
        return set()

    counts: Counter[str] = Counter()
    for paragraphs in pages:
        edge = set(paragraphs[:2] + paragraphs[-2:])
        for line in edge:
            if len(line) <= _EDGE_LINE_MAX_CHARS:
                counts[line] += 1

    threshold = max(2, (len(pages) + 1) // 2)
    return {line for line, n in counts.items() if n >= threshold}


def _split_paragraphs(raw: str) -> list[str]:
    paragraphs: list[str] = []
    buf: list[str] = []
    for line in raw.splitlines():
        if line.strip():
            buf.append(line.strip())
            continue
        if buf:
            paragraphs.append(" ".join(buf))
            buf = []
    if buf:
        paragraphs.append(" ".join(buf))
    return paragraphs
