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


def allowed_source_type(filename: str) -> str | None:
    suffix = Path(filename).suffix.lower()
    return _ALLOWED_EXTENSIONS.get(suffix)


def safe_filename(filename: str) -> str:
    base = Path(filename).name
    cleaned = _UNSAFE.sub("_", base).strip("._")
    if not cleaned:
        cleaned = "upload"
    return cleaned[:200]


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def upload_root() -> Path:
    path = Path(get_settings().upload_dir)
    if not path.is_absolute():
        path = Path.cwd() / path
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_upload(workspace_id: uuid.UUID, document_id: uuid.UUID, filename: str, data: bytes) -> str:
    relative = f"{workspace_id}/{document_id}_{filename}"
    dest = upload_root() / relative
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return relative


def read_upload(storage_path: str) -> bytes:
    return (upload_root() / storage_path).read_bytes()


def delete_upload(storage_path: str | None) -> None:
    if not storage_path:
        return
    path = upload_root() / storage_path
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning("failed to delete upload", extra={"path": str(path)})
    parent = path.parent
    try:
        parent.rmdir()
    except OSError:
        pass


def delete_workspace_uploads(workspace_id: uuid.UUID) -> None:
    shutil.rmtree(upload_root() / str(workspace_id), ignore_errors=True)
