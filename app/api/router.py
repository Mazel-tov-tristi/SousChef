"""Top-level API router construction."""

from fastapi import APIRouter

from app.api.routes.health import create_health_router
from app.config import Settings


def create_api_router(settings: Settings) -> APIRouter:
    """Build the API router from deterministic application settings."""
    router = APIRouter(prefix=settings.api_prefix)
    router.include_router(create_health_router(settings))
    return router
