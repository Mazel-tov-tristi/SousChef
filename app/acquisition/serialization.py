"""Deterministic serialization and hashing for acquisition evidence."""

from datetime import datetime
from decimal import Decimal
from enum import Enum
import hashlib
import json
from pathlib import PurePath
from typing import Any

from pydantic import BaseModel


def _json_value(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return _json_value(value.model_dump(mode="python"))
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, datetime):
        return value.isoformat().replace("+00:00", "Z")
    if isinstance(value, PurePath):
        if value.is_absolute():
            raise ValueError("canonical payloads cannot contain absolute paths")
        return value.as_posix()
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(f"unsupported canonical JSON value: {type(value).__name__}")


def canonical_json(value: Any) -> str:
    """Serialize JSON-like evidence with stable UTF-8-compatible formatting."""
    return json.dumps(
        _json_value(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def raw_content_hash(content: bytes | str) -> str:
    """Return the SHA-256 digest of exact bytes or UTF-8 text."""
    encoded = content.encode("utf-8") if isinstance(content, str) else content
    return hashlib.sha256(encoded).hexdigest()


def canonical_payload_hash(value: Any) -> str:
    """Return the SHA-256 digest of canonical JSON encoded as UTF-8."""
    return raw_content_hash(canonical_json(value))


def _type_name(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, str):
        return "string"
    if isinstance(value, (int, float, Decimal)):
        return "number"
    return type(value).__name__


def _structure(value: Any, path: str = "$") -> list[str]:
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="python")
    if isinstance(value, dict):
        rows = [f"{path}:object"]
        for key in sorted(value, key=str):
            rows.extend(_structure(value[key], f"{path}.{key}"))
        return rows
    if isinstance(value, (list, tuple)):
        rows = [f"{path}:array"]
        for index, item in enumerate(value):
            rows.extend(_structure(item, f"{path}[{index}]"))
        return rows
    return [f"{path}:{_type_name(value)}"]


def json_structure_hash(value: Any) -> str:
    """Hash JSON field paths and container/value types, never ordinary values."""
    return raw_content_hash("\n".join(_structure(value)))
