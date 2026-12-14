"""Application settings loaded from environment variables.

The backend refuses to start with weak or missing secrets (REQUIREMENTS §8,
NFR-11). All values come from the environment; nothing is hardcoded except
safe defaults.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PLACEHOLDER_SECRETS = {
    "change-me-generate-a-long-random-password",
    "change-me-generate-this-32-bytes-or-more",
    "change-me-to-a-strong-password-of-10-plus",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, case_sensitive=False, extra="ignore")

    # Application
    app_env: str = "production"
    log_level: str = "INFO"
    app_timezone: str = "Asia/Jakarta"
    enable_docs: bool = False

    # Database
    postgres_host: str = "db"
    postgres_port: int = 5432
    postgres_db: str = "inventory"
    postgres_user: str = "inventory"
    postgres_password: str = ""

    # Auth / tokens
    jwt_secret: str = ""
    access_token_ttl_minutes: int = Field(default=15, ge=1, le=240)
    refresh_token_ttl_days: int = Field(default=7, ge=1, le=90)
    jwt_algorithm: str = "HS256"

    # Bootstrap admin
    bootstrap_admin_username: str = "admin"
    bootstrap_admin_password: str = ""
    bootstrap_admin_full_name: str = "Administrator"

    # Overridable in tests
    test_database_url: str | None = None

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def database_url(self) -> str:
        if self.test_database_url:
            return self.test_database_url
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @field_validator("log_level")
    @classmethod
    def _upper_level(cls, v: str) -> str:
        return v.upper()

    def validate_secrets(self) -> None:
        """Fail fast on missing/weak secrets. Called at startup in production."""
        problems: list[str] = []
        if not self.jwt_secret or len(self.jwt_secret) < 32:
            problems.append("JWT_SECRET must be set and at least 32 characters")
        if self.jwt_secret in _PLACEHOLDER_SECRETS:
            problems.append("JWT_SECRET is still the example placeholder")
        if not self.postgres_password:
            problems.append("POSTGRES_PASSWORD must be set")
        if self.postgres_password in _PLACEHOLDER_SECRETS:
            problems.append("POSTGRES_PASSWORD is still the example placeholder")
        if self.bootstrap_admin_password in _PLACEHOLDER_SECRETS:
            problems.append("BOOTSTRAP_ADMIN_PASSWORD is still the example placeholder")
        if self.bootstrap_admin_password and len(self.bootstrap_admin_password) < 10:
            problems.append("BOOTSTRAP_ADMIN_PASSWORD must be at least 10 characters")
        if problems:
            raise RuntimeError("Configuration error: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
