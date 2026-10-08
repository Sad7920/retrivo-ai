"""Application settings, read once from the environment at import time."""

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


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
