"""Token-aware chunking.

Pure functions: no database and no HTTP. Token counts come from the embedding
model's tokenizer, not from word splits. Sections are (heading path, page).
Blocks are never merged across a heading or a page. A block under the minimum
size is merged with its neighbour inside that section. Overlap is copied only
between chunks of the same section, as an exact character suffix, so the chunk
text stays a substring of the source.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from collections.abc import Sequence
from dataclasses import dataclass

_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+")

_counters: dict[str, TokenCounter] = {}
_counter_lock = threading.Lock()


@dataclass(frozen=True)
class SourceBlock:
    """One parsed block. `id` is the caller's stable block id, used in the chunk hash."""

    id: str
    text: str
    page: int | None
    paragraph_index: int
    heading_path: tuple[str, ...]
    is_code: bool = False


@dataclass(frozen=True)
class Chunk:
    id: str
    text: str
    token_count: int
    chunk_index: int
    page_start: int | None
    page_end: int | None
    heading_path: tuple[str, ...]
    paragraph_start: int
    paragraph_end: int
    block_ids: tuple[str, ...]


@dataclass(frozen=True)
class Span:
    block_id: str
    paragraph_index: int
    page: int | None
    start: int
    end: int


@dataclass(frozen=True)
class Piece:
    text: str
    spans: tuple[Span, ...]
    heading_path: tuple[str, ...]
    is_code: bool

    def cut(self, start: int, end: int) -> Piece:
        return Piece(
            text=self.text[start:end],
            spans=_clip_spans(self.spans, start, end),
            heading_path=self.heading_path,
            is_code=self.is_code,
        )


@dataclass(frozen=True)
class _Built:
    text: str
    spans: tuple[Span, ...]
    heading_path: tuple[str, ...]


class TokenCounter:
    """BGE WordPiece counts. Special tokens are excluded so the budget is content."""

    def __init__(self, model_name: str) -> None:
        from transformers import AutoTokenizer

        try:
            self._tokenizer = AutoTokenizer.from_pretrained(model_name, use_fast=True)
        except Exception as exc:
            raise RuntimeError(
                f"Could not load the tokenizer for {model_name}. "
                "The first run downloads it from Hugging Face."
            ) from exc

    def count(self, text: str) -> int:
        if not text:
            return 0
        return len(self.offsets(text))

    def offsets(self, text: str) -> list[tuple[int, int]]:
        if not text:
            return []
        encoded = self._tokenizer(
            text,
            add_special_tokens=False,
            return_offsets_mapping=True,
        )
        return [(int(start), int(end)) for start, end in encoded["offset_mapping"]]

    def suffix(self, text: str, n_tokens: int) -> str:
        """Exact character suffix covering the last `n_tokens` tokens."""
        if n_tokens <= 0 or not text:
            return ""
        spans = self.offsets(text)
        if not spans:
            return ""
        if len(spans) <= n_tokens:
            return text
        return text[spans[-n_tokens][0] :]


def get_token_counter(model_name: str) -> TokenCounter:
    counter = _counters.get(model_name)
    if counter is not None:
        return counter
    with _counter_lock:
        counter = _counters.get(model_name)
        if counter is None:
            counter = TokenCounter(model_name)
            _counters[model_name] = counter
        return counter


def chunk_blocks(
    blocks: Sequence[SourceBlock],
    *,
    target_tokens: int,
    max_tokens: int,
    overlap_tokens: int,
    min_tokens: int,
    model_name: str,
    namespace: str = "",
) -> list[Chunk]:
    """Split `blocks` into citation-sized chunks.

    `namespace` (the document id in the pipeline) is part of the content hash
    so two documents with the same text do not collide.
    """
    if not 0 < min_tokens < target_tokens <= max_tokens:
        raise ValueError("chunk bounds must satisfy 0 < min < target <= max")
    if not 0 <= overlap_tokens < target_tokens:
        raise ValueError("overlap must be >= 0 and smaller than the target")

    counter = get_token_counter(model_name)
    usable = [block for block in blocks if block.text and block.text.strip()]
    built: list[_Built] = []
    for section in _sections(usable):
        pieces = _section_pieces(section, counter, min_tokens, max_tokens, target_tokens)
        built.extend(
            _pack(
                pieces,
                section[0].heading_path,
                counter,
                target_tokens,
                max_tokens,
                overlap_tokens,
            )
        )

    chunks: list[Chunk] = []
    for item in built:
        chunks.append(_to_chunk(len(chunks), item, namespace, counter))
    return chunks


def _sections(blocks: Sequence[SourceBlock]) -> list[list[SourceBlock]]:
    groups: list[list[SourceBlock]] = []
    current: list[SourceBlock] = []
    current_key: tuple[tuple[str, ...], int | None] | None = None
    for block in blocks:
        key = (block.heading_path, block.page)
        if current and key != current_key:
            groups.append(current)
            current = []
        current_key = key
        current.append(block)
    if current:
        groups.append(current)
    return groups


def _section_pieces(
    blocks: list[SourceBlock],
    counter: TokenCounter,
    min_tokens: int,
    max_tokens: int,
    target_tokens: int,
) -> list[Piece]:
    pieces: list[Piece] = []
    for group in _merge_small(blocks, counter, min_tokens, max_tokens):
        pieces.extend(_expand(_piece_from_blocks(group), counter, target_tokens, max_tokens))
    return [piece for piece in pieces if piece.text.strip()]


def _merge_small(
    blocks: list[SourceBlock],
    counter: TokenCounter,
    min_tokens: int,
    max_tokens: int,
) -> list[list[SourceBlock]]:
    """Attach a short block to its neighbour. Code stays intact, so a merge that
    would push a code block past the hard max is refused and split later instead.
    """
    groups: list[list[SourceBlock]] = []
    for block in blocks:
        if not groups:
            groups.append([block])
            continue
        previous = groups[-1]
        previous_tokens = counter.count(_join_block_text(previous))
        block_tokens = counter.count(block.text)
        if previous_tokens >= min_tokens and block_tokens >= min_tokens:
            groups.append([block])
            continue
        involves_code = block.is_code or any(item.is_code for item in previous)
        joined = counter.count(_join_block_text([*previous, block]))
        if involves_code and joined > max_tokens:
            groups.append([block])
            continue
        previous.append(block)
    return groups


def _expand(
    piece: Piece,
    counter: TokenCounter,
    target_tokens: int,
    max_tokens: int,
) -> list[Piece]:
    if not piece.text.strip():
        return []
    if counter.count(piece.text) <= max_tokens:
        return [piece]
    # Code is not split on punctuation. A prose block with no sentence boundary
    # falls through to the same token windows.
    if not piece.is_code:
        sentences = _sentence_pieces(piece)
        if len(sentences) > 1:
            pieces: list[Piece] = []
            for sentence in sentences:
                pieces.extend(_expand(sentence, counter, target_tokens, max_tokens))
            return pieces
    return _token_windows(piece, target_tokens, counter)


def _sentence_pieces(piece: Piece) -> list[Piece]:
    pieces: list[Piece] = []
    cursor = 0
    for match in _SENTENCE_BOUNDARY.finditer(piece.text):
        end = match.start()
        if piece.text[cursor:end].strip():
            pieces.append(piece.cut(cursor, end))
        cursor = match.end()
    if cursor < len(piece.text) and piece.text[cursor:].strip():
        pieces.append(piece.cut(cursor, len(piece.text)))
    return pieces


def _token_windows(piece: Piece, size: int, counter: TokenCounter) -> list[Piece]:
    offsets = counter.offsets(piece.text)
    if len(offsets) <= size:
        return [piece]
    windows: list[Piece] = []
    start = 0
    while start < len(offsets):
        end = min(start + size, len(offsets))
        while end > start + 1:
            snippet = piece.text[offsets[start][0] : offsets[end - 1][1]]
            if counter.count(snippet) <= size:
                break
            end -= 1
        char_start = offsets[start][0]
        char_end = offsets[end - 1][1]
        if char_end <= char_start:
            char_end = min(len(piece.text), char_start + 1)
            end = start + 1
        cut = piece.cut(char_start, char_end)
        if cut.text:
            windows.append(cut)
        if end >= len(offsets):
            break
        start = max(end, start + 1)
    return windows


def _pack(
    pieces: list[Piece],
    heading_path: tuple[str, ...],
    counter: TokenCounter,
    target_tokens: int,
    max_tokens: int,
    overlap_tokens: int,
) -> list[_Built]:
    built: list[_Built] = []
    prefix = ""
    prefix_spans: tuple[Span, ...] = ()
    current: list[Piece] = []

    def close(parts: list[Piece], pref: str, pref_spans: tuple[Span, ...]) -> None:
        nonlocal prefix, prefix_spans, current
        text, spans = _compose(pref, pref_spans, parts)
        if text.strip():
            built.append(_Built(text, spans, heading_path))
            prefix, prefix_spans = _overlap_prefix(text, spans, overlap_tokens, counter)
        else:
            prefix, prefix_spans = "", ()
        current = []

    index = 0
    while index < len(pieces):
        piece = pieces[index]
        if not current:
            prefix, prefix_spans = _fit_prefix(
                prefix, prefix_spans, piece.text, max_tokens, counter
            )
            current = [piece]
            index += 1
            text, _spans = _compose(prefix, prefix_spans, current)
            if counter.count(text) >= target_tokens:
                close(current, prefix, prefix_spans)
            continue

        trial_text, _trial_spans = _compose(prefix, prefix_spans, [*current, piece])
        trial_count = counter.count(trial_text)
        current_count = counter.count(_compose(prefix, prefix_spans, current)[0])
        fits = trial_count <= target_tokens or (
            current_count < target_tokens and trial_count <= max_tokens
        )
        if fits:
            current.append(piece)
            index += 1
            if trial_count >= target_tokens:
                close(current, prefix, prefix_spans)
            continue

        close(current, prefix, prefix_spans)

    if current:
        text, spans = _compose(prefix, prefix_spans, current)
        if text.strip():
            built.append(_Built(text, spans, heading_path))
    return built


def _fit_prefix(
    prefix: str,
    prefix_spans: tuple[Span, ...],
    body: str,
    max_tokens: int,
    counter: TokenCounter,
) -> tuple[str, tuple[Span, ...]]:
    """Shrink the carried overlap until prefix + body stays within the hard max."""
    if counter.count(_render(prefix, [body])) <= max_tokens:
        return prefix, prefix_spans

    best = ""
    best_spans: tuple[Span, ...] = ()
    lo, hi = 0, counter.count(prefix)
    while lo <= hi:
        mid = (lo + hi) // 2
        candidate = counter.suffix(prefix, mid)
        if counter.count(_render(candidate, [body])) <= max_tokens:
            best = candidate
            best_spans = _spans_for_suffix(prefix, prefix_spans, candidate)
            lo = mid + 1
        else:
            hi = mid - 1
    return best, best_spans


def _overlap_prefix(
    text: str,
    spans: tuple[Span, ...],
    overlap_tokens: int,
    counter: TokenCounter,
) -> tuple[str, tuple[Span, ...]]:
    snippet = counter.suffix(text, overlap_tokens)
    if not snippet:
        return "", ()
    return snippet, _spans_for_suffix(text, spans, snippet)


def _spans_for_suffix(text: str, spans: tuple[Span, ...], snippet: str) -> tuple[Span, ...]:
    if not snippet:
        return ()
    if snippet == text:
        return spans
    start = len(text) - len(snippet)
    return _clip_spans(spans, start, len(text))


def _compose(
    prefix: str,
    prefix_spans: tuple[Span, ...],
    pieces: list[Piece],
) -> tuple[str, tuple[Span, ...]]:
    text = _render(prefix, [piece.text for piece in pieces])
    spans = list(prefix_spans)
    if not pieces:
        return text, tuple(spans)
    cursor = len(prefix) + (2 if prefix else 0)
    for index, piece in enumerate(pieces):
        if index:
            cursor += 2
        for span in piece.spans:
            spans.append(
                Span(
                    block_id=span.block_id,
                    paragraph_index=span.paragraph_index,
                    page=span.page,
                    start=span.start + cursor,
                    end=span.end + cursor,
                )
            )
        cursor += len(piece.text)
    return text, tuple(spans)


def _render(prefix: str, parts: list[str]) -> str:
    body = "\n\n".join(parts)
    if prefix and body:
        return f"{prefix}\n\n{body}"
    return prefix or body


def _clip_spans(spans: tuple[Span, ...] | list[Span], start: int, end: int) -> tuple[Span, ...]:
    clipped: list[Span] = []
    for span in spans:
        if span.end <= start or span.start >= end:
            continue
        clipped.append(
            Span(
                block_id=span.block_id,
                paragraph_index=span.paragraph_index,
                page=span.page,
                start=max(span.start, start) - start,
                end=min(span.end, end) - start,
            )
        )
    return tuple(clipped)


def _piece_from_blocks(blocks: list[SourceBlock]) -> Piece:
    texts: list[str] = []
    spans: list[Span] = []
    cursor = 0
    for index, block in enumerate(blocks):
        if index:
            texts.append("\n\n")
            cursor += 2
        start = cursor
        texts.append(block.text)
        cursor += len(block.text)
        spans.append(
            Span(
                block_id=block.id,
                paragraph_index=block.paragraph_index,
                page=block.page,
                start=start,
                end=cursor,
            )
        )
    return Piece(
        text="".join(texts),
        spans=tuple(spans),
        heading_path=blocks[0].heading_path,
        is_code=any(block.is_code for block in blocks),
    )


def _join_block_text(blocks: list[SourceBlock]) -> str:
    return "\n\n".join(block.text for block in blocks)


def _to_chunk(index: int, built: _Built, namespace: str, counter: TokenCounter) -> Chunk:
    paragraphs = [span.paragraph_index for span in built.spans]
    pages = [span.page for span in built.spans if span.page is not None]
    block_ids = _block_ids(built.spans)
    paragraph_start = min(paragraphs) if paragraphs else 0
    paragraph_end = max(paragraphs) if paragraphs else 0
    page_start = min(pages) if pages else None
    page_end = max(pages) if pages else None
    return Chunk(
        id=_content_id(
            namespace,
            index,
            built.text,
            built.heading_path,
            page_start,
            page_end,
            paragraph_start,
            paragraph_end,
            block_ids,
        ),
        text=built.text,
        token_count=counter.count(built.text),
        chunk_index=index,
        page_start=page_start,
        page_end=page_end,
        heading_path=built.heading_path,
        paragraph_start=paragraph_start,
        paragraph_end=paragraph_end,
        block_ids=block_ids,
    )


def _block_ids(spans: tuple[Span, ...]) -> tuple[str, ...]:
    seen: list[str] = []
    for span in spans:
        if span.block_id not in seen:
            seen.append(span.block_id)
    return tuple(seen)


def _content_id(
    namespace: str,
    chunk_index: int,
    text: str,
    heading_path: tuple[str, ...],
    page_start: int | None,
    page_end: int | None,
    paragraph_start: int,
    paragraph_end: int,
    block_ids: tuple[str, ...],
) -> str:
    payload = {
        "namespace": namespace,
        "chunk_index": chunk_index,
        "text": text,
        "heading_path": list(heading_path),
        "page_start": page_start,
        "page_end": page_end,
        "paragraph_start": paragraph_start,
        "paragraph_end": paragraph_end,
        "block_ids": list(block_ids),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode()).hexdigest()
