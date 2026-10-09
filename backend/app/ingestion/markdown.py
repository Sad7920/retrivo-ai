"""Markdown parser.

Headings maintain a `heading_path` stack (e.g. `["Routing", "Dynamic Routes"]`).
Fenced code blocks are kept as a single block. YAML front matter is stripped.
"""

from __future__ import annotations

import re

from app.db.models import SourceType
from app.ingestion.exceptions import ParseError
from app.ingestion.schemas import ParsedBlock, ParsedDocument

_FRONT_MATTER = re.compile(r"\A---[ \t]*\r?\n.*?\r?\n---[ \t]*\r?\n", re.DOTALL)
_ATX_HEADING = re.compile(r"^( {0,3})(#{1,6})(?:[ \t]+(.+?))?[ \t]*#*[ \t]*$")
_FENCE = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")


def parse_markdown(
    data: bytes,
    *,
    name: str,
    source_uri: str | None = None,
) -> ParsedDocument:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ParseError("Markdown file is not valid UTF-8") from exc

    text = _FRONT_MATTER.sub("", text, count=1)
    blocks = _blocks_from_markdown(text, source_uri=source_uri)
    if not blocks:
        raise ParseError("Markdown document contained no extractable text")

    return ParsedDocument(
        name=name,
        source_type=SourceType.MARKDOWN,
        blocks=blocks,
        page_count=None,
    )


def _blocks_from_markdown(text: str, *, source_uri: str | None) -> list[ParsedBlock]:
    lines = text.splitlines()
    blocks: list[ParsedBlock] = []
    heading_stack: list[tuple[int, str]] = []
    index_by_path: dict[tuple[str, ...], int] = {}
    i = 0

    def emit(body: str, *, is_code: bool = False) -> None:
        body = body.strip("\n")
        if not body.strip():
            return
        path = [title for _, title in heading_stack]
        key = tuple(path)
        index = index_by_path.get(key, 0)
        index_by_path[key] = index + 1
        blocks.append(
            ParsedBlock(
                text=body,
                page=None,
                paragraph_index=index,
                heading_path=path,
                source_uri=source_uri,
                is_code=is_code,
            )
        )

    while i < len(lines):
        line = lines[i]
        fence = _FENCE.match(line)
        if fence:
            marker = fence.group(2)[0]
            min_len = len(fence.group(2))
            i += 1
            code_lines: list[str] = []
            while i < len(lines):
                close = _FENCE.match(lines[i])
                if close and close.group(2)[0] == marker and len(close.group(2)) >= min_len:
                    i += 1
                    break
                code_lines.append(lines[i])
                i += 1
            emit("\n".join(code_lines), is_code=True)
            continue

        heading = _ATX_HEADING.match(line)
        if heading and heading.group(3):
            level = len(heading.group(2))
            title = heading.group(3).strip()
            heading_stack = [(lvl, text_) for lvl, text_ in heading_stack if lvl < level]
            heading_stack.append((level, title))
            i += 1
            continue

        if not line.strip():
            i += 1
            continue

        para: list[str] = []
        while i < len(lines):
            current = lines[i]
            if not current.strip():
                break
            heading_match = _ATX_HEADING.match(current)
            if heading_match and heading_match.group(3):
                break
            if _FENCE.match(current):
                break
            para.append(current.strip())
            i += 1
        emit(" ".join(para))

    return blocks
