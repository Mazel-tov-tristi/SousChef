"""Typed application settings."""

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


Environment = Literal["development", "test", "production"]


class Settings(BaseSettings):
    """Configuration loaded from conservative defaults and SOUSCHEF_* variables."""

    model_config = SettingsConfigDict(env_prefix="SOUSCHEF_", extra="ignore")

    app_name: str = "SousChef API"
    environment: Environment = "development"
    debug: bool = False
    api_prefix: str = "/api/v1"
    api_version: str = "1"
