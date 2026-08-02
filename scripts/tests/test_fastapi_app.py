from __future__ import annotations

import hashlib
import socket
import sqlite3
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app.config import Settings
from app.main import app, create_app


ROOT = Path(__file__).resolve().parents[2]
PROTECTED_PATHS = (
    ROOT / "data/pilots",
    ROOT / "data/products",
    ROOT / "data/prices",
    ROOT / "data/reference/canonical_ingredients.json",
    ROOT / "data/reference/pantry_policy.json",
)
EXPECTED_HEALTH = {"status": "ok", "service": "SousChef API", "version": "1"}
EXPECTED_NOT_READY = {
    "status": "not_ready",
    "checks": {"application": "ok", "database": "unavailable"},
}


def protected_hashes() -> dict[Path, str]:
    files: list[Path] = []
    for path in PROTECTED_PATHS:
        files.extend(path.rglob("*") if path.is_dir() else (path,))
    return {
        path: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(files)
        if path.is_file()
    }


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(Settings(_env_file=None)))


def test_application_import_and_factory() -> None:
    assert isinstance(app, FastAPI)
    assert isinstance(create_app(Settings(_env_file=None)), FastAPI)
    assert app.title == "SousChef API"


def test_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for field in (
        "APP_NAME",
        "ENVIRONMENT",
        "DEBUG",
        "API_PREFIX",
        "API_VERSION",
        "DATABASE_URL",
    ):
        monkeypatch.delenv(f"SOUSCHEF_{field}", raising=False)
    settings = Settings(_env_file=None)
    assert settings.model_dump() == {
        "app_name": "SousChef API",
        "environment": "development",
        "debug": False,
        "api_prefix": "/api/v1",
        "api_version": "1",
        "database_url": SecretStr(
            "postgresql+psycopg://souschef:souschef@localhost:5432/souschef"
        ),
        "database_echo": False,
        "database_pool_size": 5,
        "database_max_overflow": 10,
        "database_pool_timeout_seconds": 30.0,
        "database_connect_timeout_seconds": 5,
    }


def test_settings_environment_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SOUSCHEF_ENVIRONMENT", "test")
    monkeypatch.setenv("SOUSCHEF_DEBUG", "true")
    monkeypatch.setenv("SOUSCHEF_API_PREFIX", "/api/test")
    settings = Settings(_env_file=None)
    assert (settings.environment, settings.debug, settings.api_prefix) == (
        "test",
        True,
        "/api/test",
    )


def test_invalid_environment_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SOUSCHEF_ENVIRONMENT", "staging")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_api_prefix_and_health_response(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == EXPECTED_HEALTH
    assert client.get("/health").status_code == 404


def test_readiness_reports_database_unavailable_without_postgresql(
    client: TestClient,
) -> None:
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.headers["content-type"] == "application/json"
    assert response.json() == EXPECTED_NOT_READY


def test_unknown_route_uses_standard_404(client: TestClient) -> None:
    response = client.get("/api/v1/missing")
    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}


def test_openapi_schema_contains_health_routes(client: TestClient) -> None:
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "SousChef API"
    assert schema["info"]["version"] == "1"
    assert set(schema["paths"]) == {"/api/v1/health", "/api/v1/health/ready"}


def test_app_creation_uses_no_network_or_database(monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected_access(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("application creation attempted external I/O")

    monkeypatch.setattr(socket, "socket", unexpected_access)
    monkeypatch.setattr(socket, "create_connection", unexpected_access)
    monkeypatch.setattr(sqlite3, "connect", unexpected_access)
    assert create_app(Settings(_env_file=None)).title == "SousChef API"


def test_app_creation_does_not_modify_pilot_outputs() -> None:
    before = protected_hashes()
    create_app(Settings(_env_file=None))
    assert protected_hashes() == before
