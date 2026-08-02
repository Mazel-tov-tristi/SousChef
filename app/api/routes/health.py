"""Dependency-free liveness and readiness endpoints."""

from typing import Literal

from fastapi import APIRouter, Request, status
from pydantic import BaseModel
from starlette.responses import JSONResponse

from app.config import Settings
from app.database.health import check_database_connection


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str


class ReadinessChecks(BaseModel):
    application: Literal["ok"]
    database: Literal["ok"]


class ReadinessResponse(BaseModel):
    status: Literal["ready"]
    checks: ReadinessChecks


class NotReadyChecks(BaseModel):
    application: Literal["ok"]
    database: Literal["unavailable"]


class NotReadyResponse(BaseModel):
    status: Literal["not_ready"]
    checks: NotReadyChecks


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

    @router.get(
        "/ready",
        response_model=ReadinessResponse,
        responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": NotReadyResponse}},
    )
    async def readiness(request: Request) -> ReadinessResponse | JSONResponse:
        database = await check_database_connection(
            request.app.state.database_engine
        )
        if database.status != "ok":
            unavailable = NotReadyResponse(
                status="not_ready",
                checks=NotReadyChecks(application="ok", database="unavailable"),
            )
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content=unavailable.model_dump(),
            )
        return ReadinessResponse(
            status="ready",
            checks=ReadinessChecks(application="ok", database="ok"),
        )

    return router
