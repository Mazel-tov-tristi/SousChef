"""Controlled acquisition error classifications and safe error details."""

from enum import StrEnum
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator


class AcquisitionErrorCode(StrEnum):
    INVALID_REQUEST = "INVALID_REQUEST"
    NETWORK_FAILURE = "NETWORK_FAILURE"
    HTTP_FAILURE = "HTTP_FAILURE"
    RATE_LIMITED = "RATE_LIMITED"
    SOURCE_BLOCKED = "SOURCE_BLOCKED"
    DECODE_FAILED = "DECODE_FAILED"
    STRUCTURED_DATA_NOT_FOUND = "STRUCTURED_DATA_NOT_FOUND"
    EXTRACTION_FAILED = "EXTRACTION_FAILED"
    NORMALIZATION_FAILED = "NORMALIZATION_FAILED"
    SNAPSHOT_FAILED = "SNAPSHOT_FAILED"


class AcquisitionErrorStage(StrEnum):
    REQUEST_VALIDATION = "REQUEST_VALIDATION"
    FETCH = "FETCH"
    DECODE = "DECODE"
    STRUCTURED_DATA_DISCOVERY = "STRUCTURED_DATA_DISCOVERY"
    EXTRACTION = "EXTRACTION"
    NORMALIZATION = "NORMALIZATION"
    SNAPSHOT = "SNAPSHOT"


_SENSITIVE_WORDS = re.compile(
    r"(?i)(authorization|cookie|password|passwd|secret|set-cookie|stack trace|traceback)"
)
_ABSOLUTE_PATH = re.compile(r"(?:[A-Za-z]:[\\/]|(?:^|\s)/(?:[^\s/]+/)+)")


def _ensure_safe(value: Any) -> Any:
    if isinstance(value, str):
        if _SENSITIVE_WORDS.search(value) or _ABSOLUTE_PATH.search(value):
            raise ValueError("error content contains prohibited sensitive data")
    elif isinstance(value, dict):
        for key, item in value.items():
            if _SENSITIVE_WORDS.search(str(key)):
                raise ValueError("error details contain a prohibited key")
            _ensure_safe(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _ensure_safe(item)
    return value


class AcquisitionError(BaseModel):
    """A serializable error safe for logs, fixtures, and API boundaries."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    code: AcquisitionErrorCode
    stage: AcquisitionErrorStage
    message: str
    retryable: bool = False
    details: dict[str, Any] | None = None

    @field_validator("message", "details")
    @classmethod
    def reject_sensitive_content(cls, value: Any) -> Any:
        return _ensure_safe(value)
