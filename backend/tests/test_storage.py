"""Upload paths stay inside the configured directory."""

import uuid
from pathlib import Path

import pytest

from app.core.config import get_settings
from app.ingestion.storage import UploadPathError, read_upload, safe_filename, save_upload


def test_safe_filename_drops_directories() -> None:
    assert safe_filename("../../etc/passwd.pdf") == "passwd.pdf"
    assert safe_filename("my report.md") == "my_report.md"


def test_save_upload_flattens_parent_segments(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path))
    relative = save_upload(uuid.uuid4(), uuid.uuid4(), "../../secret.pdf", b"hello")
    assert ".." not in relative
    stored = tmp_path / relative
    assert stored.read_bytes() == b"hello"
    assert stored.resolve().is_relative_to(tmp_path.resolve())


def test_read_upload_rejects_a_path_outside_the_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path))
    outside = tmp_path.parent / "outside-retrivo.txt"
    outside.write_text("nope", encoding="utf-8")
    try:
        with pytest.raises(UploadPathError):
            read_upload("../outside-retrivo.txt")
    finally:
        outside.unlink(missing_ok=True)
