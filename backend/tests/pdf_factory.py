"""Build small PDFs in memory for parser and API tests."""

import pymupdf


def make_pdf(pages: list[str], *, header: str | None = None) -> bytes:
    """Each `\n\n`-separated paragraph is drawn as its own text block."""
    document = pymupdf.open()
    for body in pages:
        page = document.new_page()
        if header:
            page.insert_text((72, 36), header, fontsize=10)
        y = 72.0
        for paragraph in body.split("\n\n"):
            paragraph = paragraph.strip()
            if not paragraph:
                continue
            page.insert_text((72, y), paragraph, fontsize=12)
            y += 56
    data = document.tobytes()
    document.close()
    return data


def make_empty_pdf(page_count: int = 2) -> bytes:
    document = pymupdf.open()
    for _ in range(page_count):
        document.new_page()
    data = document.tobytes()
    document.close()
    return data
