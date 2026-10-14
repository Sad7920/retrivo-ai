"""Application settings, read once from the environment at import time."""

from functools import lru_cache
from typing import Self

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.rag.refusal import CitationPolicy

# Ask can request at most this many chunks. The HTTP schema uses the same cap.
RETRIEVAL_MAX_K = 20

# `id=version` pairs, comma-separated. Empty follows prompts/manifest.yaml.
PROMPT_OVERRIDES_ENV = "PROMPT_OVERRIDES"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(alias="DATABASE_URL")

    clerk_jwks_url: str = Field(alias="CLERK_JWKS_URL")
    clerk_issuer: str = Field(alias="CLERK_ISSUER")

    frontend_origin: str = Field(default="http://localhost:3000", alias="FRONTEND_ORIGIN")

    app_version: str = Field(default="0.1.0", alias="APP_VERSION")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    max_upload_bytes: int = Field(default=20 * 1024 * 1024, alias="MAX_UPLOAD_BYTES")
    upload_dir: str = Field(default="data/uploads", alias="UPLOAD_DIR")

    fetch_timeout_seconds: float = Field(default=15.0, alias="FETCH_TIMEOUT_SECONDS")
    fetch_max_bytes: int = Field(default=20 * 1024 * 1024, alias="FETCH_MAX_BYTES")
    fetch_max_redirects: int = Field(default=5, alias="FETCH_MAX_REDIRECTS")
    fetch_user_agent: str = Field(
        default="RetrivoAI/0.1 (document-ingestion)",
        alias="FETCH_USER_AGENT",
    )

    # Token budgets for the chunker. The tokenizer is the embedding model's,
    # so these are BGE tokens, not words.
    chunk_target_tokens: int = Field(default=600, alias="CHUNK_TARGET_TOKENS", gt=0)
    chunk_max_tokens: int = Field(default=800, alias="CHUNK_MAX_TOKENS", gt=0)
    chunk_overlap_tokens: int = Field(default=100, alias="CHUNK_OVERLAP_TOKENS", ge=0)
    chunk_min_tokens: int = Field(default=50, alias="CHUNK_MIN_TOKENS", gt=0)

    embedding_model: str = Field(default="BAAI/bge-small-en-v1.5", alias="EMBEDDING_MODEL")
    embedding_batch_size: int = Field(default=32, alias="EMBEDDING_BATCH_SIZE", gt=0)
    # BGE retrieval instruction. Applied to queries only, never to documents.
    embedding_query_prefix: str = Field(
        default="Represent this sentence for searching relevant passages: ",
        alias="EMBEDDING_QUERY_PREFIX",
    )

    # Persistent Chroma directory. One collection per workspace lives under it.
    chroma_dir: str = Field(default="data/chroma", alias="CHROMA_DIR")

    # Older name for the ask depth. /ask reads final_k. Kept so an existing
    # RETRIEVAL_K value still loads.
    retrieval_k: int = Field(default=5, alias="RETRIEVAL_K", ge=1, le=RETRIEVAL_MAX_K)
    # Hybrid candidate lists. N1 is vector, N2 is BM25. RRF constant is retrieval_rrf_k.
    # retrieval_final_k caps the fused list when re-ranking is off.
    retrieval_n1: int = Field(default=20, alias="RETRIEVAL_N1", ge=1)
    retrieval_n2: int = Field(default=20, alias="RETRIEVAL_N2", ge=1)
    # 60 matches app.rag.retrieval.rrf.RRF_K. Core does not import the retriever.
    retrieval_rrf_k: int = Field(default=60, alias="RETRIEVAL_RRF_K", ge=1)
    retrieval_final_k: int = Field(default=20, alias="RETRIEVAL_FINAL_K", ge=1)
    # Cross-encoder after hybrid fusion. final_k is the default ask depth.
    # rerank_model can be swapped for BAAI/bge-reranker-base.
    rerank_enabled: bool = Field(default=True, alias="RERANK_ENABLED")
    rerank_model: str = Field(
        default="cross-encoder/ms-marco-MiniLM-L-6-v2",
        alias="RERANK_MODEL",
        min_length=1,
    )
    rerank_candidates: int = Field(default=24, alias="RERANK_CANDIDATES", ge=1, le=100)
    final_k: int = Field(default=5, alias="FINAL_K", ge=1, le=RETRIEVAL_MAX_K)
    # Prior turns passed to the follow-up rewrite. The answer itself does not see them.
    conversation_history_messages: int = Field(
        default=6, alias="CONVERSATION_HISTORY_MESSAGES", ge=0
    )
    # Top re-rank sigmoid below this refuses before the answer model is called.
    # 0.15 is a starting point; scripts/calibrate_threshold.py suggests a value.
    refusal_min_score: float = Field(default=0.15, alias="REFUSAL_MIN_SCORE", ge=0, le=1)
    # Share of factual sentences with no valid [n]. Above this, CITATION_POLICY applies.
    # 0 means any uncited factual sentence fails.
    citation_uncited_max_share: float = Field(
        default=0.0, alias="CITATION_UNCITED_MAX_SHARE", ge=0, le=1
    )
    citation_policy: CitationPolicy = Field(default=CitationPolicy.REFUSE, alias="CITATION_POLICY")
    # Second model call. Off by default so a free-tier quota is spent on the answer.
    grounding_check_enabled: bool = Field(default=False, alias="GROUNDING_CHECK_ENABLED")
    # Comma-separated id=version pairs. Empty follows prompts/manifest.yaml.
    # Example: answer=v2
    prompt_overrides: str = Field(default="", alias=PROMPT_OVERRIDES_ENV)

    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-3.8-flash", alias="GEMINI_MODEL")
    gemini_timeout_seconds: float = Field(default=30.0, alias="GEMINI_TIMEOUT_SECONDS", gt=0)
    # Retries after the first attempt, on 429 and 5xx only.
    gemini_max_retries: int = Field(default=3, alias="GEMINI_MAX_RETRIES", ge=0)
    gemini_retry_base_seconds: float = Field(default=0.5, alias="GEMINI_RETRY_BASE_SECONDS", gt=0)

    @model_validator(mode="after")
    def _chunk_bounds(self) -> Self:
        if not self.chunk_min_tokens < self.chunk_target_tokens <= self.chunk_max_tokens:
            raise ValueError("chunk token settings must satisfy min < target <= max")
        if self.chunk_overlap_tokens >= self.chunk_target_tokens:
            raise ValueError("chunk overlap must be smaller than the target size")
        return self

    @model_validator(mode="after")
    def _rerank_pool(self) -> Self:
        if self.rerank_candidates < self.final_k:
            raise ValueError("RERANK_CANDIDATES must be at least FINAL_K")
        return self

    @field_validator("clerk_issuer")
    @classmethod
    def _strip_trailing_slash(cls, value: str) -> str:
        # Clerk issues tokens with no trailing slash; PyJWT compares the claim literally.
        return value.rstrip("/")

    @property
    def allowed_origins(self) -> list[str]:
        """FRONTEND_ORIGIN as a list. Used for CORS and for the token's `azp` claim."""
        return [origin.strip() for origin in self.frontend_origin.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
