
import pytest
import secrets
from pydantic import ValidationError

from app.core.config import Settings


def test_jwt_secret_must_be_at_least_32_characters():
    with pytest.raises(ValidationError):
        Settings(
            database_url="postgresql+asyncpg://test:test@localhost/test",
            redis_url="redis://localhost:6379/0",
            jwt_secret_key="short-secret",
        )


def test_jwt_secret_accepts_valid_length():
    settings = Settings(
        database_url="postgresql+asyncpg://test:test@localhost/test",
        redis_url="redis://localhost:6379/0",
        jwt_secret_key="a" * 48,
    )

    assert len(settings.jwt_secret_key.get_secret_value()) == 48


def test_access_token_expiry_must_be_positive():
    with pytest.raises(ValidationError):
        Settings(
            database_url="postgresql+asyncpg://test:test@localhost/test",
            redis_url="redis://localhost:6379/0",
            jwt_secret_key="a" * 48,
            access_token_expire_minutes=0,
        )


def test_invalid_environment_is_rejected():
    with pytest.raises(ValidationError):
        Settings(
            database_url="postgresql+asyncpg://test:test@localhost/test",
            redis_url="redis://localhost:6379/0",
            jwt_secret_key="a" * 48,
            environment="staging",
        )

    
import pytest
from pydantic import ValidationError

from app.core.config import Settings


def make_settings(**overrides):
    data = {
        "database_url": "postgresql+asyncpg://test:test@localhost/test",
        "redis_url": "redis://localhost:6379/0",
        "jwt_secret_key": "a" * 48,
    }
    data.update(overrides)
    return Settings(**data)


def test_jwt_secret_must_be_at_least_32_characters():
    with pytest.raises(ValidationError):
        make_settings(jwt_secret_key="short-secret")


def test_jwt_secret_accepts_valid_length():
    settings = make_settings()

    assert len(settings.jwt_secret_key.get_secret_value()) == 48


def test_access_token_expiry_must_be_positive():
    with pytest.raises(ValidationError):
        make_settings(access_token_expire_minutes=0)


def test_invalid_environment_is_rejected():
    with pytest.raises(ValidationError):
        make_settings(environment="staging")


def test_invalid_jwt_algorithm_is_rejected():
    with pytest.raises(ValidationError):
        make_settings(jwt_algorithm="none")



def test_production_rejects_mock_payments():
    with pytest.raises(ValidationError):
        make_settings(
            environment="production",
            mock_payment_enabled=True,
        )


def test_production_accepts_mock_payments_disabled():
    settings = make_settings(
        environment="production",
        mock_payment_enabled=False,
        jwt_secret_key=secrets.token_urlsafe(48),
    )

    assert settings.environment == "production"
    assert settings.mock_payment_enabled is False


def test_production_rejects_repeated_character_jwt_secret():
    with pytest.raises(ValidationError):
        make_settings(
            environment="production",
            mock_payment_enabled=False,
            jwt_secret_key="a" * 48,
        )

