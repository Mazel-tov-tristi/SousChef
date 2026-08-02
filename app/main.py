"""FastAPI application entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.router import create_api_router
from app.config import Settings
from app.database.engine import create_database_engine
from app.database.session import create_session_factory


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct the application without external services or startup side effects."""
    resolved_settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            await application.state.database_engine.dispose()

    application = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.api_version,
        debug=resolved_settings.debug,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )
    database_engine = create_database_engine(resolved_settings)
    application.state.database_engine = database_engine
    application.state.database_session_factory = create_session_factory(database_engine)
    application.include_router(create_api_router(resolved_settings))
    return application


app = create_app()
