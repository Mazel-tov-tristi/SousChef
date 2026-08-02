"""Machine-readable logging helpers with conservative redaction."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
import logging
import re
from typing import Any, Literal

from pydantic import SecretStr

from app.acquisition.errors import AcquisitionError
from app.acquisition.models import AcquisitionRequest, AcquisitionResult
from app.acquisition.serialization import canonical_json
from app.config import Settings


STRUCTURED_LOG_SCHEMA_VERSION = 1
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]

_SENSITIVE_KEY_PATTERN = re.compile(
    r"(?i)(authorization|body|cookie|cookies|html|password|passwd|payload|raw|secret|set-cookie|token)"
)
_SENSITIVE_VALUE_PATTERN = re.compile(
    r"(?i)(authorization:|bearer\s+|cookie:|password=|secret=|set-cookie:|token=)"
)


def redact_log_context(value: Any) -> Any:
    """Remove secret, cookie, and body payload fields from log context."""
    if isinstance(value, SecretStr):
        return "[REDACTED]"
    if isinstance(value, Mapping):
        redacted: dict[str, Any] = {}
        for key, item in value.items():
            string_key = str(key)
            if _SENSITIVE_KEY_PATTERN.search(string_key):
                continue
            redacted[string_key] = redact_log_context(item)
        return redacted
    if isinstance(value, (list, tuple)):
        return [redact_log_context(item) for item in value]
    if isinstance(value, str) and _SENSITIVE_VALUE_PATTERN.search(value):
        return "[REDACTED]"
    return value


def structured_log_event(
    *,
    event: str,
    component: str,
    level: LogLevel = "INFO",
    context: Mapping[str, Any] | None = None,
    timestamp: datetime | None = None,
) -> dict[str, Any]:
    """Build a stable JSON-compatible log event."""
    payload: dict[str, Any] = {
        "schema_version": STRUCTURED_LOG_SCHEMA_VERSION,
        "level": level,
        "event": event,
        "component": component,
        "context": redact_log_context(context or {}),
    }
    if timestamp is not None:
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("log timestamp must be timezone-aware")
        payload["timestamp"] = timestamp.astimezone(UTC)
    return payload


def acquisition_request_log_context(request: AcquisitionRequest) -> dict[str, Any]:
    return {
        "request_id": request.request_id,
        "source_type": request.source_type.value,
        "source_name": request.source_name,
        "source_url": request.source_url,
        "execution_mode": request.execution_mode.value,
        "store_id": request.store_id,
        "external_id": request.external_id,
        "fixture_path": request.fixture_path,
    }


def acquisition_result_log_context(result: AcquisitionResult) -> dict[str, Any]:
    return {
        "request_id": result.request_id,
        "source_type": result.source_type.value,
        "source_name": result.source_name,
        "source_url": result.source_url,
        "execution_mode": result.execution_mode.value,
        "status": result.status.value,
        "http_status": result.http_status,
        "content_type": result.content_type,
        "content_hash": result.content_hash,
        "structure_hash": result.structure_hash,
        "raw_snapshot_reference": result.raw_snapshot_reference,
        "warning_count": len(result.warnings),
        "warnings": list(result.warnings),
        "error_codes": [error.code.value for error in result.errors],
        "error_stages": [error.stage.value for error in result.errors],
        "error_retryable": [error.retryable for error in result.errors],
        "provenance_reference": (
            result.provenance.fixture_or_snapshot_reference
            if result.provenance is not None
            else None
        ),
    }


def acquisition_error_log_context(error: AcquisitionError) -> dict[str, Any]:
    return {
        "code": error.code.value,
        "stage": error.stage.value,
        "retryable": error.retryable,
        "details": error.details,
    }


def application_log_context(settings: Settings) -> dict[str, Any]:
    return {
        "app_name": settings.app_name,
        "environment": settings.environment,
        "debug": settings.debug,
        "api_prefix": settings.api_prefix,
        "api_version": settings.api_version,
    }


class StructuredJsonFormatter(logging.Formatter):
    """Format LogRecord instances as canonical JSON structured events."""

    def format(self, record: logging.LogRecord) -> str:
        event_name = getattr(record, "event", None) or record.getMessage()
        component = getattr(record, "component", None) or record.name
        context = getattr(record, "context", None) or {}
        timestamp = datetime.fromtimestamp(record.created, UTC)
        payload = structured_log_event(
            event=str(event_name),
            component=str(component),
            level=record.levelname,  # type: ignore[arg-type]
            context=context,
            timestamp=timestamp,
        )
        return canonical_json(payload)
