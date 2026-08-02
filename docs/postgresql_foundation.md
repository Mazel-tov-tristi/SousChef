# PostgreSQL foundation (P1.2)

## Architecture

SousChef uses SQLAlchemy 2.x asynchronous engines and sessions with Psycopg 3 through the `postgresql+psycopg` dialect. The runtime is isolated in `app/database/`: `engine.py` constructs a lazy engine, `session.py` creates request sessions, and `health.py` performs the controlled `SELECT 1` readiness probe. No raw global Psycopg connection manager exists.

`create_app()` owns its engine and session factory through `app.state.database_engine` and `app.state.database_session_factory`. Engine construction does not connect. The FastAPI lifespan disposes the engine exactly once on shutdown and remains safe if the pool was never used.

## Settings and security

All variables use the existing `SOUSCHEF_` prefix:

| Setting | Default |
|---|---|
| `database_url` | local `souschef` PostgreSQL URL |
| `database_echo` | `false` |
| `database_pool_size` | `5` |
| `database_max_overflow` | `10` |
| `database_pool_timeout_seconds` | `30` |
| `database_connect_timeout_seconds` | `5` |

The main variable is `SOUSCHEF_DATABASE_URL`. URLs must use `postgresql+psycopg` and contain a database name; SQLite, in-memory databases, and other PostgreSQL drivers are rejected. Production settings reject the exact local development URL, requiring an explicit nondefault URL.

The URL is stored as a Pydantic `SecretStr`, so settings representations mask it. API health responses never include URLs, hosts, usernames, passwords, server versions, pool details, SQL, or raw exceptions. Application code may unwrap the secret only to construct the engine.

## Engine and session lifecycle

The async engine enables `pool_pre_ping` and applies the configured pool size, overflow, pool timeout, and Psycopg connect timeout. It does not create schema or issue DDL.

`create_session_factory()` uses `expire_on_commit=False` and disables autoflush. `get_database_session()` yields one async session per request, closes it through an async context manager, rolls back if request work raises, propagates the exception, and never commits automatically. Future route or service code must commit explicitly when its separately scoped task requires it.

## Health behavior

`GET /api/v1/health` is liveness and always remains independent of PostgreSQL. `GET /api/v1/health/ready` runs `SELECT 1`:

- available database: HTTP 200 with application and database both `ok`;
- unavailable database: HTTP 503 with application `ok` and database `unavailable`.

Failure responses are controlled and contain no underlying exception or connection information.

## Integration testing

Local real-database testing is opt-in and never falls back to the development database:

```powershell
$env:SOUSCHEF_TEST_DATABASE_URL = "postgresql+psycopg://souschef_test:souschef_test@localhost:5432/souschef_test"
& $python -m pytest scripts/tests/test_postgresql_foundation.py -m postgresql -rs
& $python -m pytest
```

Without `SOUSCHEF_TEST_DATABASE_URL`, the marked test skips with an explicit reason. CI supplies a PostgreSQL 18 service with test-only credentials, runs the marked test explicitly so a skip cannot appear green, and then runs the complete suite. The integration test opens a real async connection, executes `SELECT 1` through both a connection and session, checks readiness, and disposes resources without creating tables.

### Completed real-database verification

P1.2 was verified locally on 2026-08-02 against PostgreSQL 18.4 using EDB's certified Windows binary archive, an isolated loopback-only temporary cluster, and a test-only database. The credential-bearing URL had the redacted form `postgresql+psycopg://souschef_test:***@127.0.0.1:55432/souschef_test`.

The exact marked-test command was:

```powershell
& $python -m pytest scripts/tests/test_postgresql_foundation.py -m postgresql -rs -vv
```

Pytest collected one marked test and reported one passed, zero skipped. The complete suite then reported 404 passed with the same real database URL configured, proving the integration test also executed during the full run. Independent checks returned scalar `1` through both an async connection and async session, database health `ok`, HTTP 200 readiness with application/database `ok`, and sanitized HTTP 503 readiness against a deliberately unavailable port.

The temporary server was stopped after verification, and its archive, binaries, logs, and data directory were removed. No local PostgreSQL service remains installed; future local integration runs still require an explicitly supplied test instance or the configured CI service.

The repository still cannot use `pip install ".[test]"` because of its existing flat-layout package-discovery limitation. CI installs the declared specifications directly.

## Deferred work and limitations

P1.2 provides connectivity only. It adds no models, tables, repositories, CRUD routes, `metadata.create_all()`, persistent schema, database administration, or migrations. Alembic configuration and migration history remain explicitly deferred to P1.3. Local integration requires a separately managed test PostgreSQL instance; P1.2 does not install or leave one running.
