"""Dependency-free liveness and readiness endpoints."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app.config import Settings


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str


class ReadinessChecks(BaseModel):
    application: Literal["ok"]


class ReadinessResponse(BaseModel):
    status: Literal["ready"]
    checks: ReadinessChecks


def create_health_router(settings: Settings) -> APIRouter:
    """Create health routes without probing future external dependencies."""
    router = APIRouter(prefix="/health", tags=["health"])

    @router.get("", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            service=settings.app_name,
            version=settings.api_version,
        )

    @router.get("/ready", response_model=ReadinessResponse)
    def readiness() -> ReadinessResponse:
        return ReadinessResponse(
            status="ready",
            checks=ReadinessChecks(application="ok"),
        )

    return router
