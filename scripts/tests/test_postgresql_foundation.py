from __future__ import annotations

import asyncio
import os
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

import psycopg
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

import app.api.routes.health as health_routes
import app.main as main_module
from app.config import DEFAULT_DATABASE_URL, Settings
from app.database.engine import create_database_engine
from app.database.health import DatabaseHealthResult, check_database_connection
from app.database.session import create_session_factory, get_database_session
from app.main import app, create_app


TEST_URL = "postgresql+psycopg://test_user:secret@localhost:5432/test_db"
READY = {"status": "ready", "checks": {"application": "ok", "database": "ok"}}
NOT_READY = {
    "status": "not_ready",
    "checks": {"application": "ok", "database": "unavailable"},
}


def test_default_and_overridden_database_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SOUSCHEF_DATABASE_URL", raising=False)
    defaults = Settings(_env_file=None)
    assert defaults.database_url.get_secret_value() == DEFAULT_DATABASE_URL

    monkeypatch.setenv("SOUSCHEF_DATABASE_URL", TEST_URL)
    monkeypatch.setenv("SOUSCHEF_DATABASE_POOL_SIZE", "7")
    overridden = Settings(_env_file=None)
    assert overridden.database_url.get_secret_value() == TEST_URL
    assert overridden.database_pool_size == 7


@pytest.mark.parametrize(
    "url",
    [
        "sqlite:///:memory:",
        "postgresql+asyncpg://user:password@localhost/db",
        "postgresql+psycopg://user:password@localhost",
    ],
)
def test_invalid_database_urls_are_rejected(url: str) -> None:
    with pytest.raises(ValidationError):
        Settings(database_url=url, _env_file=None)


def test_production_rejects_development_database_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SOUSCHEF_DATABASE_URL", raising=False)
    with pytest.raises(ValidationError, match="nondefault database_url"):
        Settings(environment="production", _env_file=None)
    assert Settings(
        environment="production", database_url=TEST_URL, _env_file=None
    ).environment == "production"


def test_database_credentials_are_secret_in_settings_representation() -> None:
    settings = Settings(database_url=TEST_URL, _env_file=None)
    rendered = f"{settings!r} {settings}"
    assert TEST_URL not in rendered
    assert "secret" not in rendered
    assert "**********" in rendered


def test_engine_factory_is_lazy_and_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connect = AsyncMock(side_effect=AssertionError("engine construction connected"))
    monkeypatch.setattr(psycopg.AsyncConnection, "connect", connect)
    settings = Settings(
        database_url=TEST_URL,
        database_pool_size=3,
        database_max_overflow=4,
        database_pool_timeout_seconds=11,
        _env_file=None,
    )
    engine = create_database_engine(settings)
    try:
        assert isinstance(engine, AsyncEngine)
        assert engine.pool._pre_ping is True
        assert engine.pool.size() == 3
        assert engine.pool._max_overflow == 4
        assert engine.pool._timeout == 11
        connect.assert_not_awaited()
    finally:
        asyncio.run(engine.dispose())


def test_session_factory_returns_async_sessions() -> None:
    engine = create_database_engine(Settings(database_url=TEST_URL, _env_file=None))
    try:
        factory = create_session_factory(engine)
        session = factory()
        assert isinstance(session, AsyncSession)
        assert session.sync_session.expire_on_commit is False
        assert session.sync_session.autoflush is False
        asyncio.run(session.close())
    finally:
        asyncio.run(engine.dispose())


class FakeSessionContext:
    def __init__(self, session: AsyncMock) -> None:
        self.session = session
        self.exited = False

    async def __aenter__(self) -> AsyncMock:
        return self.session

    async def __aexit__(self, *_args: object) -> None:
        self.exited = True


def test_session_dependency_closes_without_auto_commit() -> None:
    async def exercise() -> tuple[AsyncMock, FakeSessionContext]:
        session = AsyncMock(spec=AsyncSession)
        context = FakeSessionContext(session)
        request = SimpleNamespace(
            app=SimpleNamespace(
                state=SimpleNamespace(database_session_factory=lambda: context)
            )
        )
        dependency = get_database_session(request)  # type: ignore[arg-type]
        assert await anext(dependency) is session
        await dependency.aclose()
        return session, context

    session, context = asyncio.run(exercise())
    assert context.exited is True
    session.commit.assert_not_awaited()
    session.rollback.assert_not_awaited()


def test_session_dependency_rolls_back_and_propagates_errors() -> None:
    async def exercise() -> tuple[AsyncMock, FakeSessionContext]:
        session = AsyncMock(spec=AsyncSession)
        context = FakeSessionContext(session)
        request = SimpleNamespace(
            app=SimpleNamespace(
                state=SimpleNamespace(database_session_factory=lambda: context)
            )
        )
        dependency = get_database_session(request)  # type: ignore[arg-type]
        await anext(dependency)
        with pytest.raises(RuntimeError, match="request failed"):
            await dependency.athrow(RuntimeError("request failed"))
        return session, context

    session, context = asyncio.run(exercise())
    session.rollback.assert_awaited_once()
    session.commit.assert_not_awaited()
    assert context.exited is True


def test_application_owns_lazy_engine_without_connecting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connect = AsyncMock(side_effect=AssertionError("application creation connected"))
    monkeypatch.setattr(psycopg.AsyncConnection, "connect", connect)
    application = create_app(Settings(database_url=TEST_URL, _env_file=None))
    assert isinstance(app.state.database_engine, AsyncEngine)
    assert isinstance(application.state.database_engine, AsyncEngine)
    assert application.state.database_session_factory is not None
    connect.assert_not_awaited()
    asyncio.run(application.state.database_engine.dispose())


def test_lifespan_disposes_engine_once(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = SimpleNamespace(dispose=AsyncMock())
    monkeypatch.setattr(main_module, "create_database_engine", lambda _settings: engine)
    monkeypatch.setattr(main_module, "create_session_factory", lambda _engine: object())
    application = main_module.create_app(Settings(database_url=TEST_URL, _env_file=None))
    with TestClient(application):
        pass
    engine.dispose.assert_awaited_once()


def test_liveness_is_independent_of_postgresql() -> None:
    with TestClient(create_app(Settings(database_url=TEST_URL, _env_file=None))) as client:
        response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_readiness_success_and_openapi(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def healthy(_engine: AsyncEngine) -> DatabaseHealthResult:
        return DatabaseHealthResult(status="ok")

    monkeypatch.setattr(health_routes, "check_database_connection", healthy)
    with TestClient(create_app(Settings(database_url=TEST_URL, _env_file=None))) as client:
        response = client.get("/api/v1/health/ready")
        schema = client.get("/openapi.json").json()
    assert response.status_code == 200
    assert response.json() == READY
    documented = schema["paths"]["/api/v1/health/ready"]["get"]["responses"]
    assert {"200", "503"} <= set(documented)


def test_readiness_failure_is_sanitized(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def unavailable(_engine: AsyncEngine) -> DatabaseHealthResult:
        return DatabaseHealthResult(status="unavailable")

    monkeypatch.setattr(health_routes, "check_database_connection", unavailable)
    with TestClient(create_app(Settings(database_url=TEST_URL, _env_file=None))) as client:
        response = client.get("/api/v1/health/ready")
    rendered = response.text
    assert response.status_code == 503
    assert response.json() == NOT_READY
    assert TEST_URL not in rendered
    assert "secret" not in rendered
    assert "exception" not in rendered.lower()


def test_connectivity_check_executes_select_one() -> None:
    class Connection:
        def __init__(self) -> None:
            self.statement = ""

        async def __aenter__(self) -> "Connection":
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def execute(self, statement: object) -> None:
            self.statement = str(statement)

    connection = Connection()
    engine = SimpleNamespace(connect=lambda: connection)
    result = asyncio.run(check_database_connection(engine))  # type: ignore[arg-type]
    assert result == DatabaseHealthResult(status="ok")
    assert connection.statement == "SELECT 1"


def test_connectivity_check_sanitizes_failure() -> None:
    class BrokenEngine:
        def connect(self) -> object:
            raise RuntimeError(f"could not connect to {TEST_URL}")

    result = asyncio.run(
        check_database_connection(BrokenEngine())  # type: ignore[arg-type]
    )
    assert result == DatabaseHealthResult(status="unavailable")
    assert TEST_URL not in repr(result)
    assert "secret" not in repr(result)


@pytest.mark.postgresql
def test_real_postgresql_connection_session_and_readiness() -> None:
    database_url = os.getenv("SOUSCHEF_TEST_DATABASE_URL")
    if not database_url:
        if os.getenv("CI"):
            pytest.fail("CI must configure SOUSCHEF_TEST_DATABASE_URL")
        pytest.skip("SOUSCHEF_TEST_DATABASE_URL is not configured")

    async def exercise() -> None:
        settings = Settings(
            environment="test", database_url=database_url, _env_file=None
        )
        engine = create_database_engine(settings)
        factory = create_session_factory(engine)
        try:
            async with engine.connect() as connection:
                assert (await connection.execute(text("SELECT 1"))).scalar_one() == 1
            async with factory() as session:
                assert (await session.execute(text("SELECT 1"))).scalar_one() == 1
            assert await check_database_connection(engine) == DatabaseHealthResult(
                status="ok"
            )
        finally:
            await engine.dispose()

    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(exercise(), loop_factory=loop_factory)
