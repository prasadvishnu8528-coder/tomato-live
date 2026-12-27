from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Tomato Live"
    environment: Literal["development", "test", "production"] = "development"
    database_url: str
    redis_url: str
    jwt_secret_key: SecretStr = Field(min_length=32)
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    access_token_expire_minutes: int = Field(default=30, gt=0)
    mock_payment_enabled: bool = True
    eval_hook_enabled: bool = False
    payment_webhook_secret: SecretStr = SecretStr("whsec_aiopen_r2_test")

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value):
        if isinstance(value, str):
            if value.startswith("postgres://"):
                return value.replace("postgres://", "postgresql+asyncpg://", 1)
            if value.startswith("postgresql://"):
                return value.replace("postgresql://", "postgresql+asyncpg://", 1)
            if value.startswith("postgresql+psycopg://"):
                return value.replace("postgresql+psycopg://", "postgresql+asyncpg://", 1)
        return value

    @field_validator("redis_url", mode="before")
    @classmethod
    def normalize_redis_url(cls, value):
        if isinstance(value, str) and value and "://" not in value:
            return "redis://" + value
        return value
    @model_validator(mode="after")
    def validate_production_settings(self):
        if self.environment == "production":
            if self.mock_payment_enabled:
                raise ValueError("Mock payments must be disabled in production")

            secret = self.jwt_secret_key.get_secret_value()

            if len(set(secret)) < 16:
                raise ValueError(
                    "Production JWT secret must contain sufficient character diversity"
                )

            if len(secret) < 32:
                raise ValueError("Production JWT secret must be at least 32 characters")

        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
