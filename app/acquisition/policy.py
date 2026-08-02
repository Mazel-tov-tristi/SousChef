"""Shared bounded acquisition policy contracts."""

from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from typing import Self

from pydantic import Field, field_validator, model_validator

from app.acquisition.errors import (
    AcquisitionError,
    AcquisitionErrorCode,
    AcquisitionErrorStage,
)
from app.acquisition.models import (
    AcquisitionModel,
    AcquisitionRequest,
    AcquisitionResult,
    AcquisitionStatus,
    ExecutionMode,
)


class AcquisitionCacheMode(StrEnum):
    DISABLED = "DISABLED"
    READ_ONLY = "READ_ONLY"
    READ_WRITE = "READ_WRITE"


class BoundedHttpPolicy(AcquisitionModel):
    """Deterministic bounds for future live HTTP acquisition."""

    live_network_acquisition_approved: bool = False
    timeout_seconds: Decimal = Field(default=Decimal("5.0"), gt=0, le=Decimal("30.0"))
    max_retries: int = Field(default=1, ge=0, le=3)
    retry_backoff_seconds: Decimal = Field(
        default=Decimal("0.25"),
        ge=0,
        le=Decimal("5.0"),
    )
    rate_limit_per_minute: int = Field(default=30, gt=0, le=120)
    cache_mode: AcquisitionCacheMode = AcquisitionCacheMode.DISABLED
    cache_ttl_seconds: int | None = Field(default=None, gt=0, le=86_400)
    allowed_methods: tuple[str, ...] = ("GET",)
    retry_http_statuses: tuple[int, ...] = (429, 500, 502, 503, 504)

    @field_validator("allowed_methods")
    @classmethod
    def validate_allowed_methods(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        methods = tuple(dict.fromkeys(method.upper() for method in value))
        if not methods:
            raise ValueError("at least one HTTP method must be allowed")
        if any(method != "GET" for method in methods):
            raise ValueError("prototype acquisition allows GET requests only")
        return methods

    @field_validator("retry_http_statuses")
    @classmethod
    def validate_retry_http_statuses(cls, value: tuple[int, ...]) -> tuple[int, ...]:
        statuses = tuple(sorted(set(value)))
        if any(status < 100 or status > 599 for status in statuses):
            raise ValueError("retry HTTP statuses must be valid HTTP status codes")
        if any(400 <= status < 500 and status != 429 for status in statuses):
            raise ValueError("permanent HTTP 4xx failures must not be retried")
        return statuses

    @model_validator(mode="after")
    def validate_cache_contract(self) -> Self:
        if self.cache_mode is AcquisitionCacheMode.DISABLED and self.cache_ttl_seconds is not None:
            raise ValueError("disabled cache mode cannot define a TTL")
        if self.cache_mode is not AcquisitionCacheMode.DISABLED and self.cache_ttl_seconds is None:
            raise ValueError("enabled cache modes require a TTL")
        return self

    @property
    def minimum_interval_seconds(self) -> Decimal:
        return Decimal("60") / Decimal(self.rate_limit_per_minute)

    def retry_delay_seconds(self, attempt_number: int) -> Decimal | None:
        """Return the deterministic delay before a retry attempt, or null if exhausted."""
        if attempt_number < 1 or attempt_number > self.max_retries:
            return None
        return self.retry_backoff_seconds * Decimal(2 ** (attempt_number - 1))

    def should_retry_status(self, http_status: int) -> bool:
        return http_status in self.retry_http_statuses


DEFAULT_ACQUISITION_POLICY = BoundedHttpPolicy()


def enforce_acquisition_policy(
    request: AcquisitionRequest,
    policy: BoundedHttpPolicy = DEFAULT_ACQUISITION_POLICY,
) -> AcquisitionResult | None:
    """Return a controlled denial for unapproved live acquisition."""
    if (
        request.execution_mode is not ExecutionMode.LIVE
        or policy.live_network_acquisition_approved
    ):
        return None

    assert request.request_id is not None
    return AcquisitionResult(
        request_id=request.request_id,
        source_type=request.source_type,
        source_name=request.source_name,
        source_url=request.source_url,
        execution_mode=request.execution_mode,
        status=AcquisitionStatus.BLOCKED_BY_SOURCE,
        errors=(
            AcquisitionError(
                code=AcquisitionErrorCode.SOURCE_BLOCKED,
                stage=AcquisitionErrorStage.REQUEST_VALIDATION,
                message="LIVE network acquisition is not approved",
                retryable=False,
                details={
                    "network_policy": "LIVE_NETWORK_ACQUISITION_NOT_APPROVED",
                    "retryable_when_approved": False,
                },
            ),
        ),
    )
