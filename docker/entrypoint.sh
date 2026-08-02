#!/bin/sh
set -eu

python - <<'PY'
import asyncio

from sqlalchemy.ext.asyncio import create_async_engine

from app.config import Settings


async def wait_for_database() -> None:
    settings = Settings()
    engine = create_async_engine(settings.database_url.get_secret_value())
    try:
        for attempt in range(30):
            try:
                async with engine.connect():
                    return
            except Exception:
                if attempt == 29:
                    raise
                await asyncio.sleep(1)
    finally:
        await engine.dispose()


asyncio.run(wait_for_database())
PY

python -m alembic upgrade head
exec "$@"
