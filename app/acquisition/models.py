"""Validated contracts shared by acquisition adapters."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from pathlib import PurePosixPath
import re
from typing import Any, Self
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.acquisition.errors import AcquisitionError


class AcquisitionSourceType(StrEnum):
    RECIPE = "RECIPE"
    RETAILER_STORE = "RETAILER_STORE"
    RETAILER_CATALOGUE = "RETAILER_CATALOGUE"
    RETAILER_PRODUCT = "RETAILER_PRODUCT"
    RETAILER_PRICE = "RETAILER_PRICE"


class ExecutionMode(StrEnum):
    FIXTURE = "FIXTURE"
    LIVE = "LIVE"


class AcquisitionStatus(StrEnum):
    SUCCESS = "SUCCESS"
    PARTIAL = "PARTIAL"
    NOT_FOUND = "NOT_FOUND"
    UNSUPPORTED = "UNSUPPORTED"
    EXTRACTION_FAILED = "EXTRACTION_FAILED"
    NETWORK_ERROR = "NETWORK_ERROR"
    HTTP_ERROR = "HTTP_ERROR"
    RATE_LIMITED = "RATE_LIMITED"
    BLOCKED_BY_SOURCE = "BLOCKED_BY_SOURCE"
    INVALID_SOURCE = "INVALID_SOURCE"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    UNCHANGED = "UNCHANGED"
    CHANGED = "CHANGED"


class Currency(StrEnum):
    CAD = "CAD"


class AcquisitionModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def _validate_public_url(value: str) -> str:
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("source URL must be an absolute HTTP or HTTPS URL")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("credentials are prohibited in source URLs")
    return value


def _validate_relative_path(value: str) -> str:
    if "\\" in value:
        raise ValueError("references must use repository-relative POSIX paths")
    path = PurePosixPath(value)
    if not value or path.is_absolute() or ".." in path.parts or ":" in path.parts[0]:
        raise ValueError("reference must be a safe repository-relative path")
    return value


def _validate_sha256(value: str | None) -> str | None:
    if value is not None and re.fullmatch(r"[0-9a-f]{64}", value) is None:
        raise ValueError("content hashes must be lowercase SHA-256 hex digests")
    return value


def _validate_utc(value: datetime | None) -> datetime | None:
    if value is not None and (value.tzinfo is None or value.utcoffset() is None):
        raise ValueError("timestamp must be timezone-aware")
    if value is not None and value.utcoffset() != UTC.utcoffset(value):
        raise ValueError("timestamp must be expressed in UTC")
    return value


def _reject_sensitive_metadata(value: Any) -> Any:
    prohibited = {"authorization", "cookie", "cookies", "password", "secret", "token"}
    if isinstance(value, dict):
        for key, item in value.items():
            if key.casefold().replace("-", "_") in prohibited:
                raise ValueError("metadata cannot contain credentials or session data")
            _reject_sensitive_metadata(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _reject_sensitive_metadata(item)
    return value


class AcquisitionRequest(AcquisitionModel):
    request_id: str | None = None
    source_type: AcquisitionSourceType
    source_name: str = Field(min_length=1)
    source_url: str
    execution_mode: ExecutionMode
    requested_at: datetime | None = None
    store_id: str | None = None
    external_id: str | None = None
    fixture_path: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("source_url")
    @classmethod
    def validate_source_url(cls, value: str) -> str:
        return _validate_public_url(value)

    @field_validator("requested_at")
    @classmethod
    def validate_requested_at(cls, value: datetime | None) -> datetime | None:
        return _validate_utc(value)

    @field_validator("fixture_path")
    @classmethod
    def validate_fixture_path(cls, value: str | None) -> str | None:
        return _validate_relative_path(value) if value is not None else None

    @field_validator("metadata")
    @classmethod
    def validate_metadata(cls, value: dict[str, Any]) -> dict[str, Any]:
        return _reject_sensitive_metadata(value)

    @model_validator(mode="after")
    def validate_mode_and_id(self) -> Self:
        if self.execution_mode is ExecutionMode.FIXTURE and self.fixture_path is None:
            raise ValueError("fixture_path is required in FIXTURE mode")
        if self.execution_mode is ExecutionMode.LIVE and self.fixture_path is not None:
            raise ValueError("fixture_path is prohibited in LIVE mode")
        if self.request_id is None:
            from app.acquisition.serialization import canonical_payload_hash

            stable_inputs = {
                "source_type": self.source_type,
                "source_name": self.source_name,
                "source_url": self.source_url,
                "execution_mode": self.execution_mode,
                "store_id": self.store_id,
                "external_id": self.external_id,
                "fixture_path": self.fixture_path,
                "metadata": self.metadata,
            }
            object.__setattr__(self, "request_id", canonical_payload_hash(stable_inputs))
        return self


class Provenance(AcquisitionModel):
    source_name: str
    source_url: str
    source_type: AcquisitionSourceType
    adapter_name: str
    adapter_version: str
    retrieved_at: datetime | None = None
    content_hash: str | None = None
    fixture_or_snapshot_reference: str | None = None

    _url = field_validator("source_url")(_validate_public_url)
    _time = field_validator("retrieved_at")(_validate_utc)
    _path = field_validator("fixture_or_snapshot_reference")(
        lambda value: _validate_relative_path(value) if value is not None else None
    )
    _hash = field_validator("content_hash")(_validate_sha256)


class SnapshotReference(AcquisitionModel):
    snapshot_id: str
    source_name: str
    source_type: AcquisitionSourceType
    source_url: str
    content_hash: str
    structure_hash: str
    captured_at: datetime
    relative_path: str

    _url = field_validator("source_url")(_validate_public_url)
    _time = field_validator("captured_at")(_validate_utc)
    _path = field_validator("relative_path")(_validate_relative_path)
    _hashes = field_validator("content_hash", "structure_hash")(_validate_sha256)


class RecipePayload(AcquisitionModel):
    source_recipe_id: str | None = None
    canonical_url: str | None = None
    title: str | None = None
    recipe_ingredients: tuple[str, ...] | None = None
    yield_text: str | None = None
    prep_time_text: str | None = None
    cook_time_text: str | None = None
    category_text: str | None = None
    structured_data_type: str | None = None
    source_language: str | None = None

    @field_validator("canonical_url")
    @classmethod
    def validate_canonical_url(cls, value: str | None) -> str | None:
        return _validate_public_url(value) if value is not None else None


class StorePayload(AcquisitionModel):
    external_store_id: str | None = None
    retailer_name: str | None = None
    store_name: str | None = None
    address_text: str | None = None
    timezone: str | None = None
    canonical_url: str | None = None

    @field_validator("canonical_url")
    @classmethod
    def validate_canonical_url(cls, value: str | None) -> str | None:
        return _validate_public_url(value) if value is not None else None


class ProductPayload(AcquisitionModel):
    external_product_id: str | None = None
    external_store_id: str | None = None
    name: str | None = None
    brand: str | None = None
    package_text: str | None = None
    canonical_url: str | None = None
    image_url: str | None = None
    age_restricted: bool | None = None
    variable_weight: bool | None = None

    @field_validator("canonical_url", "image_url")
    @classmethod
    def validate_urls(cls, value: str | None) -> str | None:
        return _validate_public_url(value) if value is not None else None


class PriceObservationPayload(AcquisitionModel):
    external_product_id: str | None = None
    external_store_id: str | None = None
    amount: Decimal | None = Field(default=None, gt=0)
    currency: Currency | None = None
    unit_price_text: str | None = None
    promotion_text: str | None = None
    observed_at: datetime | None = None
    canonical_url: str | None = None

    @field_validator("observed_at")
    @classmethod
    def validate_observed_at(cls, value: datetime | None) -> datetime | None:
        return _validate_utc(value)

    @field_validator("canonical_url")
    @classmethod
    def validate_canonical_url(cls, value: str | None) -> str | None:
        return _validate_public_url(value) if value is not None else None


class AcquisitionResult(AcquisitionModel):
    request_id: str
    source_type: AcquisitionSourceType
    source_name: str
    source_url: str
    execution_mode: ExecutionMode
    status: AcquisitionStatus
    http_status: int | None = Field(default=None, ge=100, le=599)
    content_type: str | None = None
    retrieved_at: datetime | None = None
    payload: Any | None = None
    raw_snapshot_reference: str | None = None
    content_hash: str | None = None
    structure_hash: str | None = None
    warnings: tuple[str, ...] = ()
    errors: tuple[AcquisitionError, ...] = ()
    provenance: Provenance | None = None

    _url = field_validator("source_url")(_validate_public_url)
    _time = field_validator("retrieved_at")(_validate_utc)
    _path = field_validator("raw_snapshot_reference")(
        lambda value: _validate_relative_path(value) if value is not None else None
    )
    _hashes = field_validator("content_hash", "structure_hash")(_validate_sha256)

    @field_validator("payload")
    @classmethod
    def reject_sensitive_payload_keys(cls, value: Any) -> Any:
        return _reject_sensitive_metadata(value)

    @field_validator("warnings")
    @classmethod
    def order_warnings(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(sorted(set(value)))

    @model_validator(mode="after")
    def validate_success_claim(self) -> Self:
        if self.status is AcquisitionStatus.SUCCESS and (
            self.payload is None or self.content_hash is None or self.provenance is None
        ):
            raise ValueError("SUCCESS requires payload, content_hash, and provenance")
        return self
