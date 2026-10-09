from pathlib import Path

from app.ingestion.markdown import parse_markdown
from tests.conftest import FIXTURES_DIR

_NESTED = Path(FIXTURES_DIR / "nested.md")


def test_heading_path_and_code_fence_and_front_matter() -> None:
    parsed = parse_markdown(_NESTED.read_bytes(), name="nested.md")

    assert parsed.page_count is None
    by_text = {block.text: block.heading_path for block in parsed.blocks}

    assert "title: Routing" not in by_text
    assert by_text["Routing maps incoming URLs to page components."] == ["Routing"]
    assert by_text[
        "A dynamic segment is created by wrapping a folder name in square brackets."
    ] == [
        "Routing",
        "Dynamic Routes",
    ]
    assert by_text["app/blog/[slug]/page.tsx"] == ["Routing", "Dynamic Routes"]
    code = next(block for block in parsed.blocks if block.text == "app/blog/[slug]/page.tsx")
    assert code.is_code is True
    prose = next(block for block in parsed.blocks if block.text.startswith("Routing maps"))
    assert prose.is_code is False
    assert by_text["Catch-all segments match nested paths under a single route."] == [
        "Routing",
        "Dynamic Routes",
        "Catch-all Segments",
    ]
    assert by_text["Use the Link component to navigate between routes without a full reload."] == [
        "Routing",
        "Linking",
    ]


def test_paragraph_index_resets_under_a_new_heading() -> None:
    parsed = parse_markdown(_NESTED.read_bytes(), name="nested.md")
    linking = [block for block in parsed.blocks if block.heading_path == ["Routing", "Linking"]]
    assert linking[0].paragraph_index == 0
