import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_production_rejects_missing_or_insecure_defaults():
    with pytest.raises(ValidationError) as exc:
        Settings(APP_ENV="production", DATABASE_URL="", JWT_SECRET_KEY="", CORS_ORIGINS="")
    msg = str(exc.value)
    assert "DATABASE_URL" in msg
    assert "JWT_SECRET_KEY" in msg
    assert "CORS_ORIGINS" in msg


def test_production_rejects_sqlite_and_wildcard_cors():
    weak_secret = "change-me-in-env-at-least-32-chars-long"
    with pytest.raises(ValidationError) as exc:
        Settings(
            APP_ENV="production",
            DATABASE_URL="sqlite+aiosqlite:///./cerpa_local.db",
            JWT_SECRET_KEY=weak_secret,
            CORS_ORIGINS="*",
        )
    msg = str(exc.value)
    assert "DATABASE_URL" in msg
    assert "JWT_SECRET_KEY" in msg
    assert "CORS_ORIGINS" in msg
    # Secret value must never be echoed in validation error
    assert weak_secret not in msg


def test_production_accepts_valid_postgresql_and_strong_key():
    s = Settings(
        APP_ENV="production",
        DATABASE_URL="postgresql+asyncpg://user:pass@hermes-db:5432/cerpa_db",
        JWT_SECRET_KEY="x9K#m2P!q7R$v4N@z8L%c6B^w3T&y5H1",
        CORS_ORIGINS="https://brunoconter.tech",
    )
    assert s.is_production is True
    assert s.cors_origin_list == ["https://brunoconter.tech"]


def test_invalid_app_env_rejected():
    with pytest.raises(ValidationError):
        Settings(APP_ENV="staging-unknown")
