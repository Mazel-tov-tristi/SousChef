"""Async session construction and FastAPI dependency."""

from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker


SessionFactory = async_sessionmaker[AsyncSession]


def create_session_factory(engine: AsyncEngine) -> SessionFactory:
    """Create sessions that retain loaded state and never auto-commit."""
    return async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


async def get_database_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Yield one request session, rolling back errors and always closing it."""
    session_factory: SessionFactory | None = getattr(
        request.app.state, "database_session_factory", None
    )
    if session_factory is None:
        raise RuntimeError("database session factory is unavailable")

    async with session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
