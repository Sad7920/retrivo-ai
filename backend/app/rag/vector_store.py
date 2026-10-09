"""Per-workspace Chroma collections.

We supply the vectors. Chroma's default embedding function is disabled so a
collection create does not download a second model. Distance is cosine;
`query` returns similarity (1 - distance), higher is closer.
"""

from __future__ import annotations

import json
import threading
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings
from chromadb.errors import NotFoundError

from app.core.config import get_settings

_clients: dict[str, Any] = {}
_clients_lock = threading.Lock()


@dataclass(frozen=True)
class VectorHit:
    chunk_id: str
    score: float
    document_id: str
    text: str
    page_start: int | None
    heading_path: str


@dataclass(frozen=True)
class ChunkMetadata:
    """Scalars stored next to a vector.

    Chroma rejects lists and None. `heading_path` is JSON text, and `page_start`
    is left out when the chunk has no page.
    """

    document_id: str
    chunk_id: str
    heading_path: str
    page_start: int | None = None

    def to_chroma(self) -> dict[str, str | int | float | bool]:
        metadata: dict[str, str | int | float | bool] = {
            "document_id": self.document_id,
            "chunk_id": self.chunk_id,
            "heading_path": self.heading_path,
        }
        if self.page_start is not None:
            metadata["page_start"] = self.page_start
        return metadata

    @classmethod
    def from_chunk(
        cls,
        document_id: uuid.UUID,
        chunk_id: str,
        heading_path: Sequence[str],
        page_start: int | None,
    ) -> ChunkMetadata:
        return cls(
            document_id=str(document_id),
            chunk_id=chunk_id,
            heading_path=json.dumps(list(heading_path)),
            page_start=page_start,
        )

    @classmethod
    def from_chroma(cls, raw: Mapping[str, Any]) -> ChunkMetadata:
        page = raw.get("page_start")
        return cls(
            document_id=str(raw.get("document_id", "")),
            chunk_id=str(raw.get("chunk_id", "")),
            heading_path=str(raw.get("heading_path", "[]")),
            page_start=int(page) if page is not None else None,
        )


class VectorStore:
    def __init__(self, path: str | Path | None = None) -> None:
        self._path = resolve_chroma_path(path)
        self._client = _client_for(self._path)

    def add(
        self,
        workspace_id: uuid.UUID,
        *,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: Sequence[ChunkMetadata],
    ) -> None:
        """Upsert vectors. Repeating an id replaces the previous vector."""
        if not ids:
            return
        collection = self._collection(workspace_id, create=True)
        collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=[item.to_chroma() for item in metadatas],
        )

    def query(self, workspace_id: uuid.UUID, embedding: list[float], k: int) -> list[VectorHit]:
        if k < 1:
            return []
        collection = self._collection(workspace_id, create=False)
        if collection is None or collection.count() == 0:
            return []
        result = collection.query(
            query_embeddings=[embedding],
            n_results=min(k, collection.count()),
            include=["documents", "metadatas", "distances"],
        )
        ids = (result.get("ids") or [[]])[0]
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]
        hits: list[VectorHit] = []
        for index, chunk_id in enumerate(ids):
            metadata = ChunkMetadata.from_chroma(metadatas[index] or {})
            hits.append(
                VectorHit(
                    chunk_id=str(chunk_id),
                    score=1.0 - float(distances[index]),
                    document_id=metadata.document_id,
                    text=str(documents[index] or ""),
                    page_start=metadata.page_start,
                    heading_path=metadata.heading_path,
                )
            )
        return hits

    def delete_by_document(self, workspace_id: uuid.UUID, document_id: uuid.UUID) -> None:
        collection = self._collection(workspace_id, create=False)
        if collection is None or collection.count() == 0:
            return
        collection.delete(where={"document_id": str(document_id)})

    def delete_workspace(self, workspace_id: uuid.UUID) -> None:
        try:
            self._client.delete_collection(_collection_name(workspace_id))
        except NotFoundError:
            return

    def _collection(self, workspace_id: uuid.UUID, *, create: bool) -> Any:
        name = _collection_name(workspace_id)
        if not create:
            try:
                return self._client.get_collection(name, embedding_function=None)
            except NotFoundError:
                return None
        return self._client.get_or_create_collection(
            name=name,
            embedding_function=None,
            configuration={"hnsw": {"space": "cosine"}},
        )


def get_vector_store() -> VectorStore:
    return VectorStore()


def resolve_chroma_path(path: str | Path | None = None) -> Path:
    resolved = Path(path) if path is not None else Path(get_settings().chroma_dir)
    if not resolved.is_absolute():
        resolved = Path.cwd() / resolved
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def _collection_name(workspace_id: uuid.UUID) -> str:
    # Chroma names are a short alphanumeric string. A UUID's hex fits.
    return f"w{workspace_id.hex}"


def _client_for(path: Path) -> Any:
    key = str(path)
    with _clients_lock:
        client = _clients.get(key)
        if client is None:
            client = chromadb.PersistentClient(
                path=key,
                settings=ChromaSettings(anonymized_telemetry=False),
            )
            _clients[key] = client
        return client
