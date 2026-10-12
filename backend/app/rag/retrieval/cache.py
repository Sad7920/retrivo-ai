"""In-memory BM25 indexes, one per workspace.

A version counter is bumped when documents are ingested or deleted. The next
query rebuilds. The index itself is a `BM25Retriever` built from chunk text.
"""

from __future__ import annotations

import threading
import uuid

from app.rag.retrieval.bm25 import BM25Retriever


class BM25Cache:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._versions: dict[uuid.UUID, int] = {}
        self._indexes: dict[uuid.UUID, tuple[int, BM25Retriever]] = {}

    def version(self, workspace_id: uuid.UUID) -> int:
        with self._lock:
            return self._versions.get(workspace_id, 0)

    def invalidate(self, workspace_id: uuid.UUID) -> None:
        """Drop the cached index. The next query rebuilds."""
        with self._lock:
            self._versions[workspace_id] = self._versions.get(workspace_id, 0) + 1
            self._indexes.pop(workspace_id, None)

    def get(self, workspace_id: uuid.UUID, version: int) -> BM25Retriever | None:
        with self._lock:
            built = self._indexes.get(workspace_id)
            if built is None or built[0] != version:
                return None
            return built[1]

    def put(self, workspace_id: uuid.UUID, version: int, retriever: BM25Retriever) -> bool:
        """Store `retriever` if `version` is still current. False means it was dropped."""
        with self._lock:
            if self._versions.get(workspace_id, 0) != version:
                return False
            self._indexes[workspace_id] = (version, retriever)
            return True


_cache = BM25Cache()


def get_bm25_cache() -> BM25Cache:
    return _cache


def invalidate_bm25(workspace_id: uuid.UUID) -> None:
    _cache.invalidate(workspace_id)
