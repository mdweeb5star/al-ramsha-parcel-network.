from functools import lru_cache
from pathlib import PurePosixPath
from urllib.parse import urlsplit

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
    cors_allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173,https://localhost"
    media_storage_dir: str = "data/private-media"
    media_max_bytes: int = 10 * 1024 * 1024
    support_owner_email: str | None = None
    support_escalation_email: str | None = None
    support_coverage_timezone: str = "Africa/Tripoli"
    support_coverage_start: str = "09:00"
    support_coverage_end: str = "19:00"
    brevo_api_key: SecretStr | None = None
    brevo_sms_api_key: SecretStr | None = None
    brevo_sms_sender: str | None = None
    password_reset_from_email: str | None = None
    password_reset_from_name: str = "Al-Ramsha"
    password_reset_base_url: str | None = None
    password_reset_ttl_minutes: int = 30
    password_reset_request_cooldown_seconds: int = 60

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
        if not 5 <= self.password_reset_ttl_minutes <= 120:
            raise ValueError("PASSWORD_RESET_TTL_MINUTES must be between 5 and 120")
        if not 30 <= self.password_reset_request_cooldown_seconds <= 3600:
            raise ValueError("PASSWORD_RESET_REQUEST_COOLDOWN_SECONDS must be between 30 and 3600")
        if self.password_reset_base_url:
            reset_url = urlsplit(self.password_reset_base_url)
            if (
                reset_url.scheme not in {"http", "https"}
                or not reset_url.hostname
                or reset_url.query
                or reset_url.fragment
            ):
                raise ValueError(
                    "PASSWORD_RESET_BASE_URL must be an HTTP(S) page URL "
                    "without query or fragment"
                )
            if self.app_env.lower() == "production" and reset_url.scheme != "https":
                raise ValueError("PASSWORD_RESET_BASE_URL must use HTTPS in production")
        if self.password_reset_from_email and (
            "@" not in self.password_reset_from_email
            or any(char.isspace() for char in self.password_reset_from_email)
        ):
            raise ValueError("PASSWORD_RESET_FROM_EMAIL must be a valid email address")
        if self.brevo_sms_sender and (
            len(self.brevo_sms_sender) > 11
            or not self.brevo_sms_sender.isascii()
            or not self.brevo_sms_sender.isalnum()
        ):
            raise ValueError("BREVO_SMS_SENDER must be 1-11 ASCII letters or digits")
        return self

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]

    @property
    def password_reset_email_configured(self) -> bool:
        return bool(
            self.brevo_api_key
            and self.brevo_api_key.get_secret_value().strip()
            and self.password_reset_from_email
            and self.password_reset_base_url
        )

    @property
    def password_reset_sms_configured(self) -> bool:
        return bool(
            self.brevo_sms_api_key
            and self.brevo_sms_api_key.get_secret_value().strip()
            and self.brevo_sms_sender
            and self.password_reset_base_url
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
