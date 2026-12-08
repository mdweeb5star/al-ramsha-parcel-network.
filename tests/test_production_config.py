import pytest
from pydantic import ValidationError

from app.core.config import Settings


def _production_settings(**overrides):
    values = {
        "app_env": "production",
        "database_url": "postgresql+psycopg://app:secure@db:5432/alramsha",
        "jwt_secret_key": "a-real-random-production-secret-with-more-than-32-chars",
        "docs_enabled": False,
        "cors_allowed_origins": "https://parcel.example.com,https://localhost",
        "media_storage_dir": "/var/lib/alramsha/private-media",
        "support_owner_email": "ops@example.org",
        "support_escalation_email": "admin@example.org",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_production_configuration_accepts_explicit_safe_settings():
    settings = _production_settings()

    assert settings.app_env == "production"
    assert settings.docs_enabled is False


@pytest.mark.parametrize(
    "override",
    [
        {"database_url": "sqlite:///./local.db"},
        {"docs_enabled": True},
        {"cors_allowed_origins": "*"},
        {"media_storage_dir": "data/private-media"},
        {"jwt_secret_key": "REPLACE_WITH_A_RANDOM_SECRET_OF_AT_LEAST_32_CHARACTERS"},
        {"support_owner_email": None},
        {"support_owner_email": "REPLACE_WITH_ACCOUNTABLE_SUPPORT_CONTACT"},
    ],
)
def test_production_configuration_rejects_unsafe_defaults(override):
    with pytest.raises(ValidationError):
        _production_settings(**override)
