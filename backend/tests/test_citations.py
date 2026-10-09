"""Citation markers stay inside the retrieved set, including across token splits."""

import uuid

from app.db.models import SourceType
from app.rag.citations import CitationFilter, SourceChunk, clean_answer, format_source


def _source(index: int, text: str = "body") -> SourceChunk:
    return SourceChunk(
        index=index,
        chunk_id=f"chunk-{index}",
        document_id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
        document_name="report.pdf",
        source_type=SourceType.PDF,
        page_start=4,
        page_end=4,
        heading_path=["Intro"],
        paragraph_start=1,
        paragraph_end=2,
        text=text,
        source_uri=None,
        score=0.5,
    )


def test_format_source_includes_page_and_section() -> None:
    rendered = format_source(_source(1, "Hello"))
    assert rendered == "[1] (Document: report.pdf, page 4 / section Intro) Hello"


def test_format_source_uses_section_when_there_is_no_page() -> None:
    source = _source(1, "Rebate")
    source = SourceChunk(
        index=1,
        chunk_id=source.chunk_id,
        document_id=source.document_id,
        document_name="energy.md",
        source_type=SourceType.MARKDOWN,
        page_start=None,
        page_end=None,
        heading_path=["Household Energy"],
        paragraph_start=0,
        paragraph_end=0,
        text="Rebate",
        source_uri=None,
        score=0.2,
    )
    assert format_source(source) == "[1] (Document: energy.md, section Household Energy) Rebate"


def test_invalid_markers_are_dropped_and_cited_order_is_first_seen() -> None:
    cleaned, cited = clean_answer("See [2] then [1] then [2] and [9].", {1, 2})
    assert cleaned == "See [2] then [1] then [2] and ."
    assert cited == [2, 1]


def test_single_adjacent_comma_and_missing_markers() -> None:
    single, cited = clean_answer("The rebate is 2400 [1].", {1, 2})
    assert single == "The rebate is 2400 [1]."
    assert cited == [1]

    adjacent, cited = clean_answer("Both [1][2].", {1, 2})
    assert adjacent == "Both [1][2]."
    assert cited == [1, 2]

    # A comma inside the brackets is not an [n] marker, so the text stays and nothing is cited.
    comma, cited = clean_answer("Grouped [1, 2].", {1, 2})
    assert comma == "Grouped [1, 2]."
    assert cited == []

    missing, cited = clean_answer("Missing [9].", {1, 2})
    assert missing == "Missing ."
    assert cited == []


def test_marker_split_across_tokens_is_kept_when_valid() -> None:
    citation_filter = CitationFilter({1})
    parts = [
        citation_filter.push("See ["),
        citation_filter.push("1] and ["),
        citation_filter.push("9]."),
        citation_filter.finish(),
    ]
    assert "".join(parts) == "See [1] and ."
    assert citation_filter.cited == [1]
    assert "[9]" not in "".join(parts)


def test_incremental_filter_matches_a_single_pass() -> None:
    text = "Alpha [1] beta [3] gamma [2]"
    citation_filter = CitationFilter({1, 2})
    streamed = (
        citation_filter.push(text[:4]) + citation_filter.push(text[4:]) + citation_filter.finish()
    )
    cleaned, cited = clean_answer(text, {1, 2})
    assert streamed == cleaned
    assert citation_filter.cited == cited == [1, 2]
