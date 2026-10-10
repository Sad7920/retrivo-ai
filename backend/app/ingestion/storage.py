"""Raw upload files live under `{upload_dir}/{workspace_id}/`."""

from __future__ import annotations

import hashlib
import logging
import re
import shutil
import uuid
from pathlib import Path

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")
_ALLOWED_EXTENSIONS = {".pdf": "pdf", ".md": "markdown", ".markdown": "markdown"}
_MAX_FILENAME_CHARS = 200


class UploadPathError(ValueError):
    """The stored path resolves outside the upload directory."""


def allowed_source_type(filename: str) -> str | None:
    suffix = Path(filename).suffix.lower()
    return _ALLOWED_EXTENSIONS.get(suffix)


def safe_filename(filename: str) -> str:
    base = Path(filename).name
    cleaned = _UNSAFE.sub("_", base).strip("._")
    if not cleaned:
        cleaned = "upload"
    return cleaned[:_MAX_FILENAME_CHARS]


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def upload_root() -> Path:
    path = Path(get_settings().upload_dir)
    if not path.is_absolute():
        path = Path.cwd() / path
    path.mkdir(parents=True, exist_ok=True)
    return path


def resolve_upload(storage_path: str) -> Path:
    """Absolute path under the upload root. Rejects `..` segments."""
    root = upload_root().resolve()
    path = (root / storage_path).resolve()
    if not path.is_relative_to(root):
        raise UploadPathError("Upload path is outside the upload directory")
    return path


def save_upload(workspace_id: uuid.UUID, document_id: uuid.UUID, filename: str, data: bytes) -> str:
    relative = f"{workspace_id}/{document_id}_{safe_filename(filename)}"
    dest = resolve_upload(relative)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return relative


def read_upload(storage_path: str) -> bytes:
    return resolve_upload(storage_path).read_bytes()


def delete_upload(storage_path: str | None) -> None:
    if not storage_path:
        return
    try:
        path = resolve_upload(storage_path)
    except UploadPathError:
        logger.warning("rejected upload path outside the upload directory")
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        parts = Path(storage_path).parts
        logger.warning(
            "failed to delete upload",
            extra={"workspace_id": parts[0] if parts else None},
        )
    parent = path.parent
    try:
        parent.rmdir()
    except OSError:
        pass


def delete_workspace_uploads(workspace_id: uuid.UUID) -> None:
    shutil.rmtree(upload_root() / str(workspace_id), ignore_errors=True)
