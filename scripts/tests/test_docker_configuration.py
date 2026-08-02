"""Static safeguards for the minimal local Docker environment."""

from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[2]


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def service_names(compose: str) -> set[str]:
    match = re.search(r"(?ms)^services:\s*\n(.*?)(?=^volumes:)", compose)
    assert match is not None
    return set(re.findall(r"(?m)^  ([a-z][a-z0-9_-]*):\s*$", match.group(1)))


def test_required_files_exist() -> None:
    for path in ("Dockerfile", "compose.yaml", ".dockerignore", ".env.example"):
        assert (ROOT / path).is_file()


def test_dockerfile_uses_official_python_312_as_non_root() -> None:
    dockerfile = read("Dockerfile")
    assert re.search(r"(?m)^FROM python:3\.12(?:-|$)", dockerfile)
    assert re.search(r"(?m)^USER souschef$", dockerfile)
    assert "--host\", \"0.0.0.0" in dockerfile
    assert re.search(r"(?m)^EXPOSE 8000$", dockerfile)


def test_dockerfile_healthcheck_targets_liveness() -> None:
    dockerfile = read("Dockerfile")
    healthcheck = dockerfile[dockerfile.index("HEALTHCHECK") :]
    assert "/api/v1/health" in healthcheck
    assert "/api/v1/health/ready" not in healthcheck


def test_compose_has_only_api_and_postgres() -> None:
    compose = read("compose.yaml")
    assert service_names(compose) == {"api", "postgres"}
    assert not re.search(r"(?mi)^\s*(frontend|redis):", compose)


def test_compose_uses_official_postgres_and_expected_ports() -> None:
    compose = read("compose.yaml")
    assert re.search(r"(?m)^    image: postgres:18$", compose)
    assert "${POSTGRES_PORT:-5432}:5432" in compose
    assert "${API_PORT:-8000}:8000" in compose


def test_postgres_health_and_api_dependency_are_configured() -> None:
    compose = read("compose.yaml")
    assert "pg_isready" in compose
    assert re.search(
        r"(?ms)^  api:.*?depends_on:\s*\n      postgres:\s*\n        condition: service_healthy",
        compose,
    )


def test_compose_database_url_uses_postgres_hostname() -> None:
    compose = read("compose.yaml")
    url_line = next(
        line for line in compose.splitlines() if "SOUSCHEF_DATABASE_URL:" in line
    )
    assert "@postgres:5432/" in url_line
    assert "localhost" not in url_line


def test_named_postgres_volume_is_mounted() -> None:
    compose = read("compose.yaml")
    assert "postgres_data:/var/lib/postgresql" in compose
    assert re.search(r"(?m)^volumes:\s*\n  postgres_data:$", compose)


def test_entrypoint_waits_migrates_and_execs_without_schema_creation() -> None:
    entrypoint = read("docker/entrypoint.sh")
    assert "set -eu" in entrypoint
    assert "engine.connect()" in entrypoint
    assert "python -m alembic upgrade head" in entrypoint
    assert 'exec "$@"' in entrypoint
    assert "metadata.create_all" not in entrypoint
    assert "acquisition" not in entrypoint.lower()


def test_application_import_does_not_run_migrations_or_create_schema() -> None:
    main = read("app/main.py")
    assert "alembic" not in main.lower()
    assert "metadata.create_all" not in main


def test_env_is_ignored_and_example_is_explicitly_local() -> None:
    gitignore = read(".gitignore")
    example = read(".env.example")
    assert re.search(r"(?m)^\.env$", gitignore)
    assert "unsafe for production" in example
    assert not re.search(r"(?i)(production|prod)[_-]?(secret|password)\s*=", example)


def test_build_context_excludes_git_caches_and_local_data() -> None:
    ignored = set(read(".dockerignore").splitlines())
    assert {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "data"} <= ignored


def test_no_unsafe_container_capabilities_are_configured() -> None:
    compose = read("compose.yaml").lower()
    assert "privileged:" not in compose
    assert "/var/run/docker.sock" not in compose


def test_entrypoint_has_lf_line_endings() -> None:
    assert b"\r\n" not in (ROOT / "docker/entrypoint.sh").read_bytes()
