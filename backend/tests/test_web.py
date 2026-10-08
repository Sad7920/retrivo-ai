from pathlib import Path

import pytest

from app.ingestion.exceptions import UnsafeURLError
from app.ingestion.ssrf import validate_url
from app.ingestion.web import parse_html
from tests.conftest import FIXTURES_DIR

_ARTICLE = Path(FIXTURES_DIR / "article.html")


def test_html_blocks_carry_heading_path() -> None:
    parsed = parse_html(
        _ARTICLE.read_text(encoding="utf-8"),
        name="article.html",
        source_uri="https://example.com/routing",
    )

    by_text = {block.text: block.heading_path for block in parsed.blocks}

    assert by_text["Routing maps incoming URLs to page components in the tree."] == ["Routing"]
    assert by_text[
        "A dynamic segment is created by wrapping a folder name in square brackets."
    ] == [
        "Routing",
        "Dynamic Routes",
    ]
    assert by_text["Catch-all segments match nested paths under a single route."] == [
        "Routing",
        "Dynamic Routes",
        "Catch-all Segments",
    ]
    assert parsed.blocks[0].source_uri == "https://example.com/routing"


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://localhost/",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.1.2.3/secret",
        "http://192.168.0.1/",
        "ftp://example.com/file",
    ],
)
def test_private_and_non_http_urls_are_rejected(url: str) -> None:
    with pytest.raises(UnsafeURLError):
        validate_url(url)
