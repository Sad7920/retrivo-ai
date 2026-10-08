import pytest

from app.ingestion.exceptions import ParseError
from app.ingestion.pdf import parse_pdf
from tests.pdf_factory import make_empty_pdf, make_pdf


def test_page_numbers_are_one_based_and_paragraphs_stay_on_their_page() -> None:
    data = make_pdf(
        [
            "First page alpha.\n\nFirst page beta.",
            "Second page only.",
            "Third page gamma.\n\nThird page delta.",
        ],
        header="ACME CONFIDENTIAL",
    )

    parsed = parse_pdf(data, name="report.pdf")

    assert parsed.page_count == 3
    assert [block.page for block in parsed.blocks] == [1, 1, 2, 3, 3]
    assert [block.paragraph_index for block in parsed.blocks] == [0, 1, 0, 0, 1]
    assert parsed.blocks[0].text == "First page alpha."
    assert parsed.blocks[2].text == "Second page only."
    assert all("ACME CONFIDENTIAL" not in block.text for block in parsed.blocks)


def test_scanned_pdf_raises_a_readable_error() -> None:
    with pytest.raises(ParseError, match="scanned PDFs are not supported yet"):
        parse_pdf(make_empty_pdf(), name="scan.pdf")
