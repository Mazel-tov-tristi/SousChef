from __future__ import annotations

import asyncio
import ast
import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import alembic
import psycopg
import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url

from app.config import Settings
from app.database.base import Base, NAMING_CONVENTION
from app.database.engine import create_database_engine


ROOT = Path(__file__).resolve().parents[2]
ALEMBIC_CONFIG = ROOT / "alembic.ini"
VERSIONS = ROOT / "alembic" / "versions"
EXPECTED_HEAD = "0001_baseline"
DOMAIN_TERMS = {
    "user",
    "recipe",
    "ingredient",
    "product",
    "price",
    "pantry",
    "plan",
}


def _script_directory() -> ScriptDirectory:
    return ScriptDirectory.from_config(Config(ALEMBIC_CONFIG))


def _revision_files() -> list[Path]:
    return sorted(path for path in VERSIONS.glob("*.py") if path.name != "__init__.py")


def _revision_ast() -> ast.Module:
    return ast.parse(_revision_files()[0].read_text(encoding="utf-8"))


def _function(name: str) -> ast.FunctionDef:
    return next(
        node
        for node in _revision_ast().body
        if isinstance(node, ast.FunctionDef) and node.name == name
    )


def _run_alembic(*arguments: str, database_url: str) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["SOUSCHEF_DATABASE_URL"] = database_url
    return subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        cwd=ROOT,
        env=environment,
        text=True,
        capture_output=True,
        check=True,
    )


def _assert_safe_test_database(database_url: str) -> None:
    url = make_url(database_url)
    database = (url.database or "").lower()
    host = (url.host or "").lower()
    assert "test" in database, "migration cleanup requires a test-named database"
    assert host in {"localhost", "127.0.0.1", "::1"} or os.getenv("CI"), (
        "migration cleanup requires loopback PostgreSQL or an explicit CI environment"
    )


def test_alembic_dependency_and_conventional_structure() -> None:
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '"alembic>=1.18,<2"' in project
    assert ALEMBIC_CONFIG.is_file()
    assert (ROOT / "alembic" / "env.py").is_file()
    assert (ROOT / "alembic" / "script.py.mako").is_file()
    assert VERSIONS.is_dir()
    assert len(_revision_files()) == 1


def test_initial_revision_is_empty_root_without_machine_paths() -> None:
    revision_file = _revision_files()[0]
    source = revision_file.read_text(encoding="utf-8")
    tree = _revision_ast()
    assignments = {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
    }
    annotated = {
        node.target.id: ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.AnnAssign)
        and isinstance(node.target, ast.Name)
        and node.value is not None
    }
    values = assignments | annotated
    assert values["revision"] == EXPECTED_HEAD
    assert values["down_revision"] is None
    assert values["branch_labels"] is None
    assert values["depends_on"] is None
    for name in ("upgrade", "downgrade"):
        body = [node for node in _function(name).body if not isinstance(node, ast.Expr)]
        assert len(body) == 1 and isinstance(body[0], ast.Pass)
    assert not DOMAIN_TERMS.intersection(source.lower().split())
    assert "C:\\" not in source and "/home/" not in source


def test_metadata_is_empty_named_and_targeted_by_alembic() -> None:
    assert Base.metadata.tables == {}
    assert Base.metadata.naming_convention == NAMING_CONVENTION
    assert {"ix", "uq", "ck", "fk", "pk"} <= set(NAMING_CONVENTION)
    env_tree = ast.parse((ROOT / "alembic" / "env.py").read_text(encoding="utf-8"))
    targets = [
        node
        for node in env_tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "target_metadata" for target in node.targets)
    ]
    assert len(targets) == 1
    assert ast.unparse(targets[0].value) == "Base.metadata"


def test_alembic_uses_application_settings_without_committed_credentials() -> None:
    ini = ALEMBIC_CONFIG.read_text(encoding="utf-8")
    env = (ROOT / "alembic" / "env.py").read_text(encoding="utf-8")
    assert "Settings()" in env
    assert "settings.database_url.get_secret_value()" in env
    assert "souschef_test" not in ini
    assert "souschef:souschef" not in ini
    assert "placeholder.invalid" in ini
    with pytest.raises(ValueError, match=r"postgresql\+psycopg"):
        Settings(database_url="sqlite:///:memory:", _env_file=None)


def test_application_and_migration_module_imports_do_not_connect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connect = AsyncMock(side_effect=AssertionError("module import connected"))
    monkeypatch.setattr(psycopg.AsyncConnection, "connect", connect)
    import app.main  # noqa: F401

    revision_file = _revision_files()[0]
    spec = importlib.util.spec_from_file_location("initial_revision", revision_file)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    connect.assert_not_awaited()


def test_revision_graph_has_exactly_one_unbranched_head() -> None:
    script = _script_directory()
    assert script.get_heads() == [EXPECTED_HEAD]
    revisions = list(script.walk_revisions())
    assert len(revisions) == 1
    assert revisions[0].down_revision is None
    assert revisions[0].branch_labels == set()


@pytest.mark.postgresql
def test_real_postgresql_empty_migration_lifecycle() -> None:
    database_url = os.getenv("SOUSCHEF_TEST_DATABASE_URL")
    if not database_url:
        if os.getenv("CI"):
            pytest.fail("CI must configure SOUSCHEF_TEST_DATABASE_URL")
        pytest.skip("SOUSCHEF_TEST_DATABASE_URL is not configured")
    _assert_safe_test_database(database_url)

    settings = Settings(environment="test", database_url=database_url, _env_file=None)
    engine = create_database_engine(settings)

    async def reset_and_inspect() -> tuple[list[str], str | None]:
        async with engine.begin() as connection:
            await connection.execute(text("DROP TABLE IF EXISTS alembic_version"))

        async with engine.connect() as connection:
            assert (await connection.execute(text("SELECT 1"))).scalar_one() == 1

            def snapshot(sync_connection: object) -> tuple[list[str], str | None]:
                inspector = inspect(sync_connection)
                tables = inspector.get_table_names()
                return tables, None

            return await connection.run_sync(snapshot)

    async def state() -> tuple[list[str], str | None]:
        async with engine.connect() as connection:
            def snapshot(sync_connection: object) -> tuple[list[str], str | None]:
                inspector = inspect(sync_connection)
                tables = inspector.get_table_names()
                if "alembic_version" not in tables:
                    return tables, None
                revision = sync_connection.execute(
                    text("SELECT version_num FROM alembic_version")
                ).scalar_one_or_none()
                return tables, revision

            return await connection.run_sync(snapshot)

    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    try:
        tables, revision = asyncio.run(reset_and_inspect(), loop_factory=loop_factory)
        assert revision is None
        assert tables == []

        _run_alembic("upgrade", "head", database_url=database_url)
        tables, revision = asyncio.run(state(), loop_factory=loop_factory)
        assert tables == ["alembic_version"]
        assert revision == EXPECTED_HEAD

        current = _run_alembic("current", database_url=database_url).stdout
        assert EXPECTED_HEAD in current and "(head)" in current
        heads = _run_alembic("heads", database_url=database_url).stdout
        assert heads.count("(head)") == 1

        _run_alembic("downgrade", "base", database_url=database_url)
        tables, revision = asyncio.run(state(), loop_factory=loop_factory)
        assert revision is None
        assert set(tables) <= {"alembic_version"}

        _run_alembic("upgrade", "head", database_url=database_url)
        tables, revision = asyncio.run(state(), loop_factory=loop_factory)
        assert tables == ["alembic_version"]
        assert revision == EXPECTED_HEAD
    finally:
        asyncio.run(engine.dispose(), loop_factory=loop_factory)
