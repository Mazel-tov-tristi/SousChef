"""Typed application settings."""

from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


Environment = Literal["development", "test", "production"]
DEFAULT_DATABASE_URL = (
    "postgresql+psycopg://souschef:souschef@localhost:5432/souschef"
)


class Settings(BaseSettings):
    """Configuration loaded from conservative defaults and SOUSCHEF_* variables."""

    model_config = SettingsConfigDict(env_prefix="SOUSCHEF_", extra="ignore")

    app_name: str = "SousChef API"
    environment: Environment = "development"
    debug: bool = False
    api_prefix: str = "/api/v1"
    api_version: str = "1"
    database_url: SecretStr = SecretStr(DEFAULT_DATABASE_URL)
    database_echo: bool = False
    database_pool_size: int = Field(default=5, gt=0)
    database_max_overflow: int = Field(default=10, ge=0)
    database_pool_timeout_seconds: float = Field(default=30.0, gt=0)
    database_connect_timeout_seconds: int = Field(default=5, gt=0)

    @model_validator(mode="after")
    def validate_database_configuration(self) -> "Settings":
        raw_url = self.database_url.get_secret_value()
        url = make_url(raw_url)
        if url.drivername != "postgresql+psycopg":
            raise ValueError("database_url must use the postgresql+psycopg driver")
        if not url.database or url.database == ":memory:":
            raise ValueError("database_url must include a PostgreSQL database name")
        if self.environment == "production" and raw_url == DEFAULT_DATABASE_URL:
            raise ValueError("production requires an explicit nondefault database_url")
        return self
