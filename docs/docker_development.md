# Local Docker development environment (P1.4)

## Prerequisites and architecture

Install Docker Desktop (or Docker Engine with the Compose plugin) and confirm it is available:

```powershell
docker version
docker compose version
```

Compose runs exactly two services: `api`, built from the root `Dockerfile` on the official `python:3.12-slim` image, and `postgres`, using the official `postgres:18` image. The API is available on host port 8000 and PostgreSQL on host port 5432 by default. PostgreSQL data is stored in the named `postgres_data` volume, mounted at PostgreSQL 18's `/var/lib/postgresql` volume location.

## Local configuration and security

No `.env` file is required. Compose supplies development defaults equivalent to those in `.env.example`:

- `SOUSCHEF_ENVIRONMENT=development`
- `SOUSCHEF_DATABASE_URL=postgresql+psycopg://souschef:souschef@postgres:5432/souschef`
- database name, user, and password: `souschef`
- `POSTGRES_PORT=5432` and `API_PORT=8000`

Copy `.env.example` to `.env` only to override local values or host ports. `.env` is ignored by Git. These credentials are intentionally convenient local-development values, are unsafe for production, and must never be used for deployment. No production secrets are baked into the image.

The repository's flat layout prevents reliable `pip install ".[test]"` package discovery. The Dockerfile therefore installs only the six runtime dependency ranges synchronized with `pyproject.toml`: Alembic, FastAPI, Pydantic Settings, Psycopg 3, SQLAlchemy, and Uvicorn. OR-Tools is omitted because neither application startup nor migrations import it; pytest is not installed in the runtime image.

## Build, start, and inspect

```powershell
docker compose build
docker compose up -d
docker compose ps
docker compose logs api
```

PostgreSQL reports healthy only after `pg_isready` succeeds. Compose waits for that health state before starting the API. The API entrypoint also retries database connectivity, runs `python -m alembic upgrade head`, and starts Uvicorn only when migration succeeds. Repeated upgrades are idempotent; migrations are not generated and application import never runs them.

Check:

- liveness: <http://localhost:8000/api/v1/health>
- database readiness: <http://localhost:8000/api/v1/health/ready>
- OpenAPI: <http://localhost:8000/openapi.json>
- interactive docs: <http://localhost:8000/docs>

The image health check targets liveness, so a later database outage does not incorrectly mark the API process dead. Readiness reports HTTP 503 while PostgreSQL is unavailable.

## Restart, persistence, and reset

`docker compose down` removes the project containers and network but preserves `postgres_data`. A later `docker compose up -d` reuses the migrated database. To explicitly remove all project database state:

```powershell
docker compose down --volumes
```

This removes only this Compose project's containers, network, and named volume. It does not delete unrelated Docker state. Rebuild stale application code with `docker compose build --no-cache` followed by `docker compose up -d`.

## Troubleshooting

- Port 5432 is already used: set `POSTGRES_PORT` to another free host port in `.env`; the API still connects internally to `postgres:5432`.
- Port 8000 is already used: set `API_PORT` to another free host port and use that port in browser requests.
- PostgreSQL is unhealthy: inspect `docker compose logs postgres`; verify local credentials agree and reset only the project volume if old initialization values must be discarded.
- Migration failure: inspect `docker compose logs api`; fix the database/configuration or migration error, then restart. Uvicorn does not start after a failed migration.
- Readiness returns 503: check `docker compose ps` and PostgreSQL logs; liveness can remain 200 because it intentionally excludes database state.
- Stale image: run `docker compose build --no-cache` and recreate with `docker compose up -d`.
- Reset local data: run `docker compose down --volumes`, then `docker compose up -d`. Do not prune global volumes.
- Windows script errors: `docker/entrypoint.sh` must retain LF line endings. The Dockerfile also sets its executable permission inside the Linux image.

The base environment deliberately has no source bind mount or reload mode, avoiding platform-specific mount behavior. It also contains no frontend, authentication, Redis, worker, acquisition job, monitoring, proxy, Docker socket, privileged mode, or production infrastructure. It supplies the API/database/migration foundation that later Epic 2 acquisition work can use, but starts no acquisition behavior itself.
