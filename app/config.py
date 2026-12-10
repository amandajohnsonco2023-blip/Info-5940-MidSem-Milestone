"""Application settings, read once from the environment and `.env` (L1, U1-MAINT-5)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SECRET_HELP = (
    "SESSION_SECRET must be at least 32 characters. Generate one with: "
    'python -c "import secrets; print(secrets.token_urlsafe(32))"'
)


class Settings(BaseSettings):
    """All settings in one validated place. Field names map to upper-case env variables."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # A missing secret becomes "" so it fails the same check, with the same help (U1-SEC-4).
    session_secret: SecretStr = Field(default=SecretStr(""), validate_default=True)
    bcrypt_rounds: int = Field(default=12, ge=4, le=15)
    database_url: str = "sqlite:///data/margins.db"
    job_max_workers: int = Field(default=4, ge=1, le=16)

    # Gemini settings are read now but used only from unit U2 on; U1 and CI need no key.
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-001"
    # U2 NFR requirements (tech-stack-decisions.md section 2). Changing the dimension means
    # re-indexing every source.
    gemini_embedding_dim: Literal[768, 1536, 3072] = 3072
    # U4-REL-2: 60 s (was 30) so the agent's final writing turn has room.
    gemini_timeout_seconds: int = Field(default=60, ge=5, le=120)
    gemini_embed_timeout_seconds: int = Field(default=20, ge=5, le=120)

    # U4 (tech-stack-decisions.md section 2.1). THIN_THRESHOLD is shared with U5's coverage view.
    thin_threshold: int = Field(default=2, ge=1)
    guide_time_budget_seconds: int = Field(default=150, ge=30, le=600)

    # U5 (tech-stack-decisions.md section 2). Chat runs inside the request, so it stops
    # searching after a short budget and its model calls fail fast (U5-PERF-4, U5-REL-1).
    chat_time_budget_seconds: int = Field(default=15, ge=5, le=60)
    chat_model_timeout_seconds: int = Field(default=30, ge=5, le=120)

    @field_validator("gemini_embedding_dim", mode="before")
    @classmethod
    def _dim_from_text(cls, value: object) -> object:
        """`.env` and environment values arrive as text ("3072"), which `Literal[int]` rejects;
        convert digits first. Found in U3's browser check: a copied .env.example stopped
        startup."""
        if isinstance(value, str) and value.strip().isdigit():
            return int(value.strip())
        return value

    @field_validator("gemini_api_key", mode="before")
    @classmethod
    def _empty_key_is_none(cls, value: object) -> object:
        """An empty GEMINI_API_KEY= line in .env means "no key" (U2-REL-5)."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("session_secret")
    @classmethod
    def _secret_long_enough(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError(SECRET_HELP)
        return value

    def secret_values(self) -> list[str]:
        """Current secret values, for the log redaction filter (S4)."""
        values = [self.session_secret.get_secret_value()]
        if self.gemini_api_key is not None:
            values.append(self.gemini_api_key.get_secret_value())
        return values


@lru_cache
def get_settings() -> Settings:
    """Build the settings once. A missing or short SESSION_SECRET stops startup (U1-SEC-4)."""
    return Settings()  # type: ignore[call-arg]
