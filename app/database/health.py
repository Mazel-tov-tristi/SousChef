"""Controlled PostgreSQL connectivity check."""

from dataclasses import dataclass
from typing import Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


@dataclass(frozen=True)
class DatabaseHealthResult:
    status: Literal["ok", "unavailable"]


async def check_database_connection(engine: AsyncEngine) -> DatabaseHealthResult:
    """Run one minimal query without exposing connection or exception details."""
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception:
        return DatabaseHealthResult(status="unavailable")
    return DatabaseHealthResult(status="ok")
