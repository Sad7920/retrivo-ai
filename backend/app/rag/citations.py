"""Numbered sources and citation markers.

The model is told to cite with [n]. Anything outside the retrieved set is
removed from the answer, including when the marker is split across tokens.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

from app.db.models import SourceType

# A marker we are still reading is at most "[20]" (k is capped at 20).
_MAX_HOLD = 6
_MARKER = re.compile(r"\[(\d+)\]")


@dataclass(frozen=True)
class SourceChunk:
    """One retrieved chunk, already numbered for the prompt."""

    index: int
    chunk_id: str
    document_id: uuid.UUID
    document_name: str
    source_type: SourceType
    page_start: int | None
    page_end: int | None
    heading_path: list[str]
    paragraph_start: int
    paragraph_end: int
    text: str
    source_uri: str | None
    score: float
    vector_score: float | None = None
    vector_rank: int | None = None
    bm25_score: float | None = None
    bm25_rank: int | None = None
    fused_score: float | None = None


class CitationFilter:
    """Drops [n] markers whose n is not in the retrieved set.

    `push` may hold back a trailing incomplete marker so "[1]" split across
    tokens is still recognized. `cited` is the first-seen order of valid numbers.
    """

    def __init__(self, valid: set[int]) -> None:
        self._valid = valid
        self._buffer = ""
        self.cited: list[int] = []
        self._seen: set[int] = set()

    def push(self, text: str) -> str:
        self._buffer += text
        return self._drain(final=False)

    def finish(self) -> str:
        return self._drain(final=True)

    def _drain(self, *, final: bool) -> str:
        buf = self._buffer
        out: list[str] = []
        index = 0
        while index < len(buf):
            if buf[index] != "[":
                out.append(buf[index])
                index += 1
                continue
            close = buf.find("]", index + 1)
            if close == -1:
                pending = buf[index:]
                if not final and len(pending) <= _MAX_HOLD and _open_marker(pending):
                    self._buffer = pending
                    return "".join(out)
                out.append(buf[index])
                index += 1
                continue
            inner = buf[index + 1 : close]
            if inner.isdigit():
                number = int(inner)
                if number in self._valid:
                    if number not in self._seen:
                        self._seen.add(number)
                        self.cited.append(number)
                    out.append(buf[index : close + 1])
                index = close + 1
                continue
            out.append("[")
            index += 1
        self._buffer = ""
        return "".join(out)


def clean_answer(text: str, valid: set[int]) -> tuple[str, list[int]]:
    """Return the answer with invalid markers removed, and the cited indexes."""
    citation_filter = CitationFilter(valid)
    cleaned = f"{citation_filter.push(text)}{citation_filter.finish()}"
    return cleaned, list(citation_filter.cited)


def format_source(source: SourceChunk) -> str:
    """One context block: `[1] (Document: X, page Y / section Z) text`."""
    return f"[{source.index}] (Document: {source.document_name}, {_location(source)}) {source.text}"


def citation_dict(source: SourceChunk) -> dict[str, object]:
    """JSON-ready citation. UUIDs and enums are already strings."""
    return {
        "index": source.index,
        "chunk_id": source.chunk_id,
        "document_id": str(source.document_id),
        "document_name": source.document_name,
        "source_type": source.source_type.value,
        "page_start": source.page_start,
        "page_end": source.page_end,
        "heading_path": list(source.heading_path),
        "paragraph_start": source.paragraph_start,
        "paragraph_end": source.paragraph_end,
        "text": source.text,
        "source_uri": source.source_uri,
        "vector_score": source.vector_score,
        "vector_rank": source.vector_rank,
        "bm25_score": source.bm25_score,
        "bm25_rank": source.bm25_rank,
        "fused_score": source.fused_score,
    }


def strip_markers(text: str) -> str:
    return _MARKER.sub("", text)


def _location(source: SourceChunk) -> str:
    parts: list[str] = []
    if source.page_start is not None:
        if source.page_end is not None and source.page_end != source.page_start:
            parts.append(f"page {source.page_start}-{source.page_end}")
        else:
            parts.append(f"page {source.page_start}")
    if source.heading_path:
        parts.append("section " + " / ".join(source.heading_path))
    if not parts:
        return "no page or section"
    return " / ".join(parts)


def _open_marker(text: str) -> bool:
    if not text.startswith("["):
        return False
    return text == "[" or text[1:].isdigit()
