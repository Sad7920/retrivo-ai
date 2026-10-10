"""Chunker: bounds, overlap, structure, and stable content hashes."""

import re

import pytest

from app.core.config import get_settings
from app.rag.chunking import Chunk, SourceBlock, TokenCounter, chunk_blocks, get_token_counter

pytestmark = pytest.mark.slow


def _chunk(blocks: list[SourceBlock], *, namespace: str = "") -> list[Chunk]:
    settings = get_settings()
    return chunk_blocks(
        blocks,
        target_tokens=settings.chunk_target_tokens,
        max_tokens=settings.chunk_max_tokens,
        overlap_tokens=settings.chunk_overlap_tokens,
        min_tokens=settings.chunk_min_tokens,
        model_name=settings.embedding_model,
        namespace=namespace,
    )


def _counter() -> TokenCounter:
    return get_token_counter(get_settings().embedding_model)


def _prose(counter: TokenCounter, tokens: int) -> str:
    sentence = "The municipal solar rebate is paid after a completed inspection. "
    text = sentence
    while counter.count(text) < tokens:
        text += sentence
    return text


def _code(counter: TokenCounter, low: int, high: int) -> str:
    # Period-space on purpose: a prose splitter would cut this every statement.
    unit = "result = obj.method(value).other(value). "
    text = ""
    while True:
        nxt = text + unit
        count = counter.count(nxt)
        if count > high:
            return text
        text = nxt
        if count >= low:
            return text


def test_chunk_defaults_match_the_milestone() -> None:
    settings = get_settings()
    assert settings.chunk_target_tokens == 600
    assert settings.chunk_max_tokens == 800
    assert settings.chunk_overlap_tokens == 100
    assert settings.chunk_min_tokens == 50
    assert settings.embedding_query_prefix == (
        "Represent this sentence for searching relevant passages: "
    )


def test_chunk_token_counts_stay_within_bounds() -> None:
    settings = get_settings()
    counter = _counter()
    blocks = [
        SourceBlock(
            id="body",
            text=_prose(counter, 3000),
            page=None,
            paragraph_index=0,
            heading_path=("Solar",),
        )
    ]

    chunks = _chunk(blocks)

    assert len(chunks) >= 3
    assert all(chunk.token_count <= settings.chunk_max_tokens for chunk in chunks)
    assert all(chunk.token_count == counter.count(chunk.text) for chunk in chunks)
    # Every chunk but the tail closes at the target. The tail is the remainder.
    assert all(
        settings.chunk_target_tokens <= chunk.token_count <= settings.chunk_max_tokens
        for chunk in chunks[:-1]
    )


def test_overlap_is_about_one_hundred_tokens_inside_a_section() -> None:
    settings = get_settings()
    counter = _counter()
    overlap = settings.chunk_overlap_tokens
    chunks = _chunk(
        [
            SourceBlock(
                id="body",
                text=_prose(counter, 2000),
                page=None,
                paragraph_index=0,
                heading_path=("Solar",),
            )
        ]
    )

    assert len(chunks) >= 2
    shared = counter.suffix(chunks[0].text, overlap)
    assert chunks[1].text.startswith(shared)
    assert chunks[0].text.endswith(shared)
    # The suffix is exactly `overlap` tokens of the previous chunk, measured
    # on that chunk rather than by re-tokenizing the slice on its own.
    head = chunks[0].text[: len(chunks[0].text) - len(shared)]
    assert counter.count(chunks[0].text) - counter.count(head) == overlap


def test_heading_boundary_is_respected_including_short_blocks() -> None:
    settings = get_settings()
    counter = _counter()
    small = "Too small to stand alone."
    parks_small = "Tiny parks note."
    assert counter.count(small) < settings.chunk_min_tokens
    assert counter.count(parks_small) < settings.chunk_min_tokens

    chunks = _chunk(
        [
            SourceBlock(
                id="a",
                text=_prose(counter, 400) + " SOLAR_ONLY_MARKER",
                page=None,
                paragraph_index=0,
                heading_path=("Solar",),
            ),
            SourceBlock(
                id="a-small",
                text=small,
                page=None,
                paragraph_index=1,
                heading_path=("Solar",),
            ),
            SourceBlock(
                id="b-small",
                text=parks_small,
                page=None,
                paragraph_index=0,
                heading_path=("Parks",),
            ),
            SourceBlock(
                id="b",
                text="PARKS_ONLY_MARKER " + _prose(counter, 400),
                page=None,
                paragraph_index=1,
                heading_path=("Parks",),
            ),
        ]
    )

    solar = [chunk for chunk in chunks if chunk.heading_path == ("Solar",)]
    parks = [chunk for chunk in chunks if chunk.heading_path == ("Parks",)]
    assert solar and parks
    assert any(small in chunk.text for chunk in solar)
    assert any(parks_small in chunk.text for chunk in parks)
    assert all(
        "PARKS_ONLY_MARKER" not in chunk.text and parks_small not in chunk.text for chunk in solar
    )
    assert all("SOLAR_ONLY_MARKER" not in chunk.text and small not in chunk.text for chunk in parks)
    # Overlap does not leak across the heading.
    leaked = counter.suffix(solar[-1].text, settings.chunk_overlap_tokens)
    assert not parks[0].text.startswith(leaked)


def test_page_metadata_does_not_cross_pages() -> None:
    chunks = _chunk(
        [
            SourceBlock(
                id="p1",
                text="Page one discusses budgets. " * 5,
                page=1,
                paragraph_index=0,
                heading_path=(),
            ),
            SourceBlock(
                id="p1b",
                text="Still on the first page of the report.",
                page=1,
                paragraph_index=1,
                heading_path=(),
            ),
            SourceBlock(
                id="p2",
                text="PAGE_TWO_MARKER appears only here.",
                page=2,
                paragraph_index=0,
                heading_path=(),
            ),
        ]
    )

    page_one = [chunk for chunk in chunks if chunk.page_start == 1]
    page_two = [chunk for chunk in chunks if chunk.page_start == 2]
    assert page_one and page_two
    assert all(chunk.page_start == chunk.page_end == 1 for chunk in page_one)
    assert all(chunk.page_start == chunk.page_end == 2 for chunk in page_two)
    assert all("PAGE_TWO_MARKER" not in chunk.text for chunk in page_one)
    assert any("PAGE_TWO_MARKER" in chunk.text for chunk in page_two)
    assert page_one[0].paragraph_start == 0
    assert page_one[0].paragraph_end == 1
    assert "p1" in page_one[0].block_ids
    assert "p1b" in page_one[0].block_ids
    assert page_two[0].block_ids == ("p2",)


def test_same_input_produces_the_same_chunks_and_content_hashes() -> None:
    counter = _counter()
    blocks = [
        SourceBlock(
            id="b1",
            text=_prose(counter, 900),
            page=1,
            paragraph_index=0,
            heading_path=("Routing", "Dynamic"),
        ),
        SourceBlock(
            id="b2",
            text="A short closing paragraph.",
            page=1,
            paragraph_index=1,
            heading_path=("Routing", "Dynamic"),
        ),
    ]

    first = _chunk(blocks, namespace="doc-1")
    second = _chunk(blocks, namespace="doc-1")

    assert first == second
    assert [chunk.id for chunk in first] == [chunk.id for chunk in second]
    assert len({chunk.id for chunk in first}) == len(first)
    assert all(re.fullmatch(r"[0-9a-f]{64}", chunk.id) for chunk in first)

    other_document = _chunk(blocks, namespace="doc-2")
    assert [chunk.text for chunk in other_document] == [chunk.text for chunk in first]
    assert [chunk.id for chunk in other_document] != [chunk.id for chunk in first]


def test_code_blocks_stay_intact_until_the_hard_max() -> None:
    settings = get_settings()
    counter = _counter()
    intact = _code(counter, settings.chunk_target_tokens + 1, settings.chunk_max_tokens)
    assert settings.chunk_target_tokens < counter.count(intact) <= settings.chunk_max_tokens

    one = _chunk(
        [
            SourceBlock(
                id="code",
                text=intact,
                page=None,
                paragraph_index=0,
                heading_path=("Code",),
                is_code=True,
            )
        ]
    )
    assert len(one) == 1
    assert one[0].text == intact
    assert one[0].token_count <= settings.chunk_max_tokens

    oversize = intact + _code(counter, 300, 400)
    assert counter.count(oversize) > settings.chunk_max_tokens
    split = _chunk(
        [
            SourceBlock(
                id="code-long",
                text=oversize,
                page=None,
                paragraph_index=0,
                heading_path=("Code",),
                is_code=True,
            )
        ]
    )
    assert len(split) >= 2
    assert all(chunk.token_count <= settings.chunk_max_tokens for chunk in split)
    assert oversize.startswith(split[0].text)
    assert "\n\n" not in split[0].text
