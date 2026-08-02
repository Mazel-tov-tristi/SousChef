# FastAPI application foundation (P1.1)

## Structure and entry point

The production API foundation is isolated from the Epic 0 pilot under the root-level `app` package:

```text
app/
  __init__.py
  main.py
  config.py
  api/
    __init__.py
    router.py
    routes/
      __init__.py
      health.py
```

The stable ASGI entry point is `app.main:app`. `app.main.create_app()` constructs a fresh `FastAPI` instance, configures metadata and documentation URLs, and attaches the API router. Construction does not read pilot datasets, initialize OR-Tools, connect to a database, access the network, start background tasks, or generate files.

## API and settings

The single API prefix is `/api/v1`, and the project API version is `1`. Interactive documentation is available at `/docs`, ReDoc at `/redoc`, and OpenAPI JSON at `/openapi.json`.

`app.config.Settings` uses Pydantic Settings with the `SOUSCHEF_` environment-variable prefix. Its fields and defaults are:

| Field | Default |
|---|---|
| `app_name` | `SousChef API` |
| `environment` | `development` |
| `debug` | `false` |
| `api_prefix` | `/api/v1` |
| `api_version` | `1` |

`environment` accepts only `development`, `test`, or `production`. This foundation has no secrets and does not require an `.env` file.

## Health endpoints

- `GET /api/v1/health` is application liveness and returns `{"status":"ok","service":"SousChef API","version":"1"}`.
- `GET /api/v1/health/ready` is readiness and returns only the current application check: `{"status":"ready","checks":{"application":"ok"}}`.

Both endpoints use explicit Pydantic response models and deterministic responses without timestamps, paths, environment details, or dependency versions. Readiness intentionally makes no database, retailer, price, or optimizer claim.

## Local operation

From the repository root with Python 3.12:

```powershell
$python = "$env:LocalAppData\Programs\Python\Python312\python.exe"
& $python -m uvicorn app.main:app --reload
```

Run the focused and complete tests with:

```powershell
& $python -m pytest scripts/tests/test_fastapi_app.py
& $python -m pytest
```

The repository still cannot be installed with `pip install ".[test]"` because setuptools rejects its multi-directory flat layout. P1.1 does not restructure the repository; CI installs the declared dependency specifications directly from `pyproject.toml`.

## Current limitations and deferred work

This task supplies only the HTTP application foundation. It exposes no recipes, ingredients, products, prices, shopping lists, pantry state, optimizer behavior, database access, authentication, CORS, frontend integration, deployment, logging platform, or background jobs. PostgreSQL and every later Epic 1 capability remain separate TODO tasks. Production workflow expansion remains P1.10; P1.1 only extends the existing minimal CI dependency and compilation coverage.
