from functools import lru_cache
from pathlib import PurePosixPath

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    app_name: str = "Al-Ramsha Parcel Network API"
    database_url: str = (
        "postgresql+psycopg://alramsha:local-development-only@localhost:5432/alramsha"
    )
    jwt_secret_key: SecretStr = SecretStr("development-only-change-this-secret-key")
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 20
    docs_enabled: bool = True
    cors_allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    media_storage_dir: str = "data/private-media"
    media_max_bytes: int = 10 * 1024 * 1024
    support_owner_email: str | None = None
    support_escalation_email: str | None = None
    support_coverage_timezone: str = "Africa/Tripoli"
    support_coverage_start: str = "09:00"
    support_coverage_end: str = "19:00"

    @field_validator("database_url", mode="before")
    @classmethod
    def use_psycopg_driver_for_postgres_urls(cls, value):
        """Normalize common provider Postgres URLs to the installed psycopg driver."""
        if isinstance(value, str):
            for prefix in ("postgres://", "postgresql://"):
                if value.startswith(prefix):
                    return "postgresql+psycopg://" + value[len(prefix) :]
        return value

    @field_validator("jwt_secret_key")
    @classmethod
    def secret_must_be_long_enough_in_production(cls, value: SecretStr, info):
        if info.data.get("app_env", "").lower() == "production":
            secret = value.get_secret_value()
            if len(secret) < 32:
                raise ValueError("JWT_SECRET_KEY must contain at least 32 characters in production")
            if "replace" in secret.lower() or "development" in secret.lower():
                raise ValueError("JWT_SECRET_KEY must be a real secret in production")
        return value

    @model_validator(mode="after")
    def production_configuration_is_explicit(self):
        if self.app_env.lower() == "production":
            if not self.database_url.startswith("postgresql+psycopg://"):
                raise ValueError("production requires a PostgreSQL DATABASE_URL")
            if self.docs_enabled:
                raise ValueError("API documentation must be disabled in production")
            if not self.allowed_origins:
                raise ValueError(
                    "CORS_ALLOWED_ORIGINS must list approved browser and Android origins"
                )
            if "*" in self.allowed_origins:
                raise ValueError("CORS_ALLOWED_ORIGINS must not use wildcard origins in production")
            if not PurePosixPath(self.media_storage_dir).is_absolute():
                raise ValueError("MEDIA_STORAGE_DIR must be an absolute private path in production")
            if (
                not self.support_owner_email
                or "replace" in self.support_owner_email.lower()
                or "@" not in self.support_owner_email
            ):
                raise ValueError("SUPPORT_OWNER_EMAIL must identify the production support owner")
            if (
                not self.support_escalation_email
                or "replace" in self.support_escalation_email.lower()
                or "@" not in self.support_escalation_email
            ):
                raise ValueError("SUPPORT_ESCALATION_EMAIL must identify the escalation contact")
        try:
            from zoneinfo import ZoneInfo

            ZoneInfo(self.support_coverage_timezone)
        except (KeyError, ValueError) as exc:
            raise ValueError("SUPPORT_COVERAGE_TIMEZONE must be a valid IANA timezone") from exc
        for name, value in (
            ("SUPPORT_COVERAGE_START", self.support_coverage_start),
            ("SUPPORT_COVERAGE_END", self.support_coverage_end),
        ):
            try:
                hour, minute = (int(part) for part in value.split(":"))
                if not (0 <= hour <= 23 and 0 <= minute <= 59) or len(value) != 5:
                    raise ValueError
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{name} must use 24-hour HH:MM format") from exc
        return self

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
