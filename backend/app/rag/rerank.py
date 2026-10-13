"""Cross-encoder re-ranking on top of a fused candidate list.

The default model is ``cross-encoder/ms-marco-MiniLM-L-6-v2`` (see
``RERANK_MODEL``). ``BAAI/bge-reranker-base`` is the same kind of single-logit
scorer and can be swapped in without a code change. Weights load on the first
``score`` call and are shared. A load or scoring failure is the caller's to
catch; ``rerank_chunks`` logs it and keeps fused order.
"""

from __future__ import annotations

import logging
import math
import threading
import time
import uuid
from dataclasses import dataclass, replace
from typing import Any, Protocol

from app.core.config import get_settings
from app.rag.retrieval.base import RetrievedChunk, elapsed_ms

logger = logging.getLogger(__name__)

# Small enough for a CPU. predict() scores the whole candidate list in batches.
_BATCH_SIZE = 16
# BERT pair encoding reserves [CLS] query [SEP] passage [SEP] when the tokenizer
# does not say otherwise.
_PAIR_SPECIAL_TOKENS = 3
# Clamp so an extreme logit cannot overflow math.exp.
_SIGMOID_CLAMP = 60.0
# Used when the loaded model does not report a plausible max sequence length.
_DEFAULT_MAX_SEQ_LENGTH = 512
_MIN_REPORTED_MAX_LENGTH = 8
_MAX_REPORTED_MAX_LENGTH = 8192
# None lets sentence-transformers pick cuda, mps, or cpu.
_DEFAULT_DEVICE: str | None = None

_reranker: Reranker | None = None
_reranker_lock = threading.Lock()


@dataclass(frozen=True)
class RerankScore:
    """One passage. ``raw`` is the logit. ``normalized`` is sigmoid(raw), in (0, 1)."""

    raw: float
    normalized: float


class PassageScorer(Protocol):
    def score(self, query: str, texts: list[str]) -> list[RerankScore]: ...


class Reranker:
    def __init__(
        self,
        model_name: str | None = None,
        *,
        model: Any = None,
        batch_size: int | None = None,
        max_length: int | None = None,
    ) -> None:
        # Settings are read only when the caller did not pass a model name, so a
        # test can inject a stub without depending on the default.
        self.model_name = model_name if model_name is not None else get_settings().rerank_model
        if batch_size is not None and batch_size < 1:
            raise ValueError("rerank batch size must be >= 1")
        self.batch_size = _BATCH_SIZE if batch_size is None else batch_size
        self._model = model
        self._max_length = max_length
        self._lock = threading.Lock()

    def score(self, query: str, texts: list[str]) -> list[RerankScore]:
        """Score ``(query, text)`` pairs in one batched call.

        Passages are truncated so the pair fits the model max length. The
        cross-encoder's default activation is a sigmoid; this asks for the raw
        logit and applies the sigmoid here so both numbers are available.
        """
        if not texts:
            return []
        model = self._model_or_load()
        limit = self._limit(model)
        pairs = [_truncate_pair(model, query, text, limit) for text in texts]
        raw_scores = model.predict(
            pairs,
            batch_size=self.batch_size,
            show_progress_bar=False,
            activation_fn=_identity(),
            convert_to_numpy=True,
        )
        values = _as_floats(raw_scores)
        if len(values) != len(texts):
            raise RuntimeError("reranker returned a different number of scores")
        return [RerankScore(raw=value, normalized=_sigmoid(value)) for value in values]

    def _limit(self, model: Any) -> int:
        if self._max_length is not None:
            return self._max_length
        return _model_max_length(model)

    def _model_or_load(self) -> Any:
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is None:
                self._model = self._load()
            return self._model

    def _load(self) -> Any:
        from sentence_transformers import CrossEncoder

        started = time.perf_counter()
        try:
            model = CrossEncoder(self.model_name, device=_DEFAULT_DEVICE)
        except Exception as exc:
            raise RuntimeError(
                f"Could not load reranker {self.model_name}. "
                "The first run downloads it from Hugging Face."
            ) from exc
        if self._max_length is None:
            self._max_length = _model_max_length(model)
        logger.info(
            "reranker loaded",
            extra={
                "model": self.model_name,
                "max_length": self._max_length,
                "device": str(getattr(model, "device", "")),
                "load_seconds": round(time.perf_counter() - started, 3),
            },
        )
        return model


def get_reranker() -> Reranker:
    global _reranker
    if _reranker is None:
        with _reranker_lock:
            if _reranker is None:
                _reranker = Reranker()
    return _reranker


def rerank_chunks(
    query: str,
    chunks: list[RetrievedChunk],
    top_k: int,
    reranker: PassageScorer | None = None,
    *,
    workspace_id: uuid.UUID | None = None,
) -> tuple[list[RetrievedChunk], int]:
    """Return the top ``top_k`` passages by cross-encoder score.

    On any failure, log and return the fused prefix. ``rerank_ms`` is how long
    the attempt took, including a failed load. ``workspace_id`` is for the log only.
    """
    if top_k < 1 or not chunks or not query.strip():
        return [], 0
    started = time.perf_counter()
    model_name: str | None = None
    try:
        ranker = reranker if reranker is not None else get_reranker()
        model_name = getattr(ranker, "model_name", None)
        scores = ranker.score(query, [chunk.text for chunk in chunks])
        if len(scores) != len(chunks):
            raise RuntimeError("reranker returned a different number of scores")
    except Exception as exc:
        logger.warning(
            "reranker failed; using fused order",
            extra={
                "workspace_id": None if workspace_id is None else str(workspace_id),
                "model": model_name,
                "candidates": len(chunks),
                "reason": _failure_reason(exc),
            },
            exc_info=True,
        )
        return list(chunks[:top_k]), elapsed_ms(started)
    order = sorted(range(len(chunks)), key=lambda index: (-scores[index].raw, index))
    ranked = [
        replace(
            chunks[index],
            rerank_score=scores[index].normalized,
            rerank_rank=rank,
        )
        for rank, index in enumerate(order[:top_k], start=1)
    ]
    return ranked, elapsed_ms(started)


def _identity() -> Any:
    import torch

    return torch.nn.Identity()


def _failure_reason(exc: Exception) -> str:
    """Exception type and first line. Chunk text is not included."""
    detail = str(exc).splitlines()[0][:160]
    if not detail:
        return type(exc).__name__
    return f"{type(exc).__name__}: {detail}"


def _sigmoid(value: float) -> float:
    if value >= 0:
        z = math.exp(-min(value, _SIGMOID_CLAMP))
        return 1.0 / (1.0 + z)
    z = math.exp(max(value, -_SIGMOID_CLAMP))
    return z / (1.0 + z)


def _as_floats(raw: Any) -> list[float]:
    if isinstance(raw, (float, int)):
        return [float(raw)]
    if hasattr(raw, "tolist"):
        listed = raw.tolist()
        if isinstance(listed, (float, int)):
            return [float(listed)]
        return [float(value) for value in listed]
    return [float(value) for value in raw]


def _model_max_length(model: Any) -> int:
    length = getattr(model, "max_seq_length", None)
    if (
        isinstance(length, int)
        and not isinstance(length, bool)
        and _MIN_REPORTED_MAX_LENGTH <= length <= _MAX_REPORTED_MAX_LENGTH
    ):
        return length
    return _DEFAULT_MAX_SEQ_LENGTH


def _truncate_pair(model: Any, query: str, text: str, limit: int) -> tuple[str, str]:
    tokenizer = getattr(model, "tokenizer", None)
    if tokenizer is None:
        return query, text
    special = _special_tokens(tokenizer)
    query_budget = max(1, limit - special - 1)
    query_ids = _encode(tokenizer, query)[:query_budget]
    passage_budget = max(1, limit - special - len(query_ids))
    return _decode_limited(tokenizer, query, query_ids), _fit(tokenizer, text, passage_budget)


def _special_tokens(tokenizer: Any) -> int:
    counter = getattr(tokenizer, "num_special_tokens_to_add", None)
    if counter is None:
        return _PAIR_SPECIAL_TOKENS
    try:
        return int(counter(pair=True))
    except TypeError:
        return int(counter())


def _fit(tokenizer: Any, text: str, limit: int) -> str:
    ids = _encode(tokenizer, text)
    if len(ids) <= limit:
        return text
    return _decode(tokenizer, ids[:limit])


def _decode_limited(tokenizer: Any, text: str, ids: list[int]) -> str:
    original = _encode(tokenizer, text)
    if len(original) <= len(ids):
        return text
    return _decode(tokenizer, ids)


def _encode(tokenizer: Any, text: str) -> list[int]:
    encoded = tokenizer.encode(text, add_special_tokens=False)
    return [int(token) for token in encoded]


def _decode(tokenizer: Any, ids: list[int]) -> str:
    return str(tokenizer.decode(ids, skip_special_tokens=True))
