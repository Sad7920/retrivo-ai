"""Local BGE embeddings.

The model is loaded once, on the first call, and shared. Documents are encoded
as-is. Queries get the BGE retrieval instruction so short questions sit in the
same space as the passages.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

_embedder: Embedder | None = None
_embedder_lock = threading.Lock()


class Embedder:
    def __init__(
        self,
        model_name: str | None = None,
        batch_size: int | None = None,
        query_prefix: str | None = None,
    ) -> None:
        # Settings (and therefore DATABASE_URL) are read only for values the
        # caller did not pass, so /eval can construct an Embedder without a DB.
        settings: Settings | None = None

        def settings_or_load() -> Settings:
            nonlocal settings
            if settings is None:
                settings = get_settings()
            return settings

        self.model_name = model_name or settings_or_load().embedding_model
        self.batch_size = batch_size or settings_or_load().embedding_batch_size
        self.query_prefix = (
            settings_or_load().embedding_query_prefix if query_prefix is None else query_prefix
        )
        self._model: Any = None
        self._lock = threading.Lock()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Encode passages with no instruction prefix."""
        if not texts:
            return []
        return self._encode(texts)

    def embed_query(self, text: str) -> list[float]:
        """Encode one query, prefixed with the BGE retrieval instruction."""
        return self._encode([f"{self.query_prefix}{text}"])[0]

    def _encode(self, texts: list[str]) -> list[list[float]]:
        vectors = self._model_or_load().encode(
            texts,
            batch_size=self.batch_size,
            normalize_embeddings=True,
            show_progress_bar=False,
            convert_to_numpy=True,
        )
        return [[float(value) for value in row] for row in vectors]

    def _model_or_load(self) -> Any:
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is None:
                self._model = self._load()
            return self._model

    def _load(self) -> Any:
        from sentence_transformers import SentenceTransformer

        started = time.perf_counter()
        try:
            # device=None lets sentence-transformers pick cuda, mps, or cpu.
            model = SentenceTransformer(self.model_name)
        except Exception as exc:
            raise RuntimeError(
                f"Could not load embedding model {self.model_name}. "
                "The first run downloads it from Hugging Face."
            ) from exc
        logger.info(
            "embedding model loaded",
            extra={
                "model": self.model_name,
                "device": str(model.device),
                "load_seconds": round(time.perf_counter() - started, 3),
            },
        )
        return model


def get_embedder() -> Embedder:
    global _embedder
    if _embedder is None:
        with _embedder_lock:
            if _embedder is None:
                _embedder = Embedder()
    return _embedder
