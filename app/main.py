"""FastAPI application entry point."""

from fastapi import FastAPI

from app.api.router import create_api_router
from app.config import Settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct the application without external services or startup side effects."""
    resolved_settings = settings or Settings()
    application = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.api_version,
        debug=resolved_settings.debug,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    application.include_router(create_api_router(resolved_settings))
    return application


app = create_app()
