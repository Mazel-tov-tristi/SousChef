"""Audit the reviewed Ricardo acquisition fixture corpus."""

from __future__ import annotations

import asyncio
from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import tempfile
from typing import Any
import urllib.request


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.acquisition import (  # noqa: E402
    AcquisitionRequest,
    AcquisitionSourceType,
    AcquisitionStatus,
    ExecutionMode,
    RicardoRecipeAdapter,
)


FIXTURE_ROOT_REFERENCE = "scripts/tests/fixtures/acquisition/recipes/ricardo"
FIXTURE_ROOT = ROOT / FIXTURE_ROOT_REFERENCE
MANIFEST_PATH = FIXTURE_ROOT / "manifest.json"
CONTROLLED_CAPTURE_MODES = {"COMMITTED_FIXTURE"}
CONTROLLED_PROVENANCE_KINDS = {
    "REDUCED_REVIEWED_SOURCE_EVIDENCE",
    "FICTIONAL_SCHEMA_FIXTURE",
    "NEGATIVE_VALIDATION_FIXTURE",
}
CONTROLLED_STATUSES = {status.value for status in AcquisitionStatus}
FORBIDDEN_CONTENT = re.compile(
    r"(?i)(recipeInstructions|HowToStep|data:image|base64|gtag|google-analytics|tracking|reviews?|comments?|authorization|set-cookie|cookie:|password|passwd|secret|token|sessionid|bearer\s+)"
)
TIMESTAMP = re.compile(r"20\d{2}-\d{2}-\d{2}[T ]\d{2}:\d{2}")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_manifest() -> dict[str, Any]:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def safe_relative_path(value: str) -> PurePosixPath:
    if "\\" in value:
        raise ValueError(f"{value}: backslash path")
    path = PurePosixPath(value)
    if not value or path.is_absolute() or ".." in path.parts or ":" in path.parts[0]:
        raise ValueError(f"{value}: unsafe path")
    return path


def validate_manifest(manifest: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    entries = manifest.get("fixtures")
    if manifest.get("schema_version") != 1:
        failures.append("manifest schema version mismatch")
    if manifest.get("fixture_root") != FIXTURE_ROOT_REFERENCE:
        failures.append("manifest fixture root mismatch")
    if not isinstance(entries, list) or not entries:
        return failures + ["manifest has no fixtures"]

    fixture_ids = [entry.get("fixture_id") for entry in entries]
    relative_paths = [entry.get("relative_path") for entry in entries]
    if fixture_ids != sorted(fixture_ids):
        failures.append("fixture IDs are not sorted")
    if len(set(fixture_ids)) != len(fixture_ids):
        failures.append("fixture IDs are not unique")
    if len(set(relative_paths)) != len(relative_paths):
        failures.append("fixture paths are not unique")

    listed = set(relative_paths)
    actual = {path.name for path in FIXTURE_ROOT.iterdir() if path.is_file() and path.name != "manifest.json"}
    if listed != actual:
        failures.append("listed fixture set does not match corpus files")

    for entry in entries:
        try:
            relative_path = safe_relative_path(entry["relative_path"])
        except (KeyError, ValueError) as exc:
            failures.append(str(exc))
            continue
        path = FIXTURE_ROOT / relative_path
        if not path.is_file():
            failures.append(f"{entry.get('fixture_id')}: fixture missing")
            continue
        if path.name != entry["relative_path"]:
            failures.append(f"{entry['fixture_id']}: nested fixture path")
        if not re.fullmatch(r"ricardo_[a-z0-9_]+\.(html|json)", path.name):
            failures.append(f"{entry['fixture_id']}: invalid fixture name")
        if path.stat().st_size > 2048:
            failures.append(f"{entry['fixture_id']}: fixture exceeds size limit")
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            failures.append(f"{entry['fixture_id']}: fixture is not UTF-8")
            continue
        if FORBIDDEN_CONTENT.search(text) or TIMESTAMP.search(text):
            failures.append(f"{entry['fixture_id']}: forbidden content")
        if sha256(path) != entry.get("content_sha256"):
            failures.append(f"{entry['fixture_id']}: content hash mismatch")
        if entry.get("source_name") != "ricardo":
            failures.append(f"{entry['fixture_id']}: source name mismatch")
        if entry.get("source_type") != "RECIPE":
            failures.append(f"{entry['fixture_id']}: source type mismatch")
        if entry.get("capture_mode") not in CONTROLLED_CAPTURE_MODES:
            failures.append(f"{entry['fixture_id']}: capture mode mismatch")
        if entry.get("provenance_kind") not in CONTROLLED_PROVENANCE_KINDS:
            failures.append(f"{entry['fixture_id']}: provenance kind mismatch")
        if entry.get("expected_status") not in CONTROLLED_STATUSES:
            failures.append(f"{entry['fixture_id']}: expected status mismatch")
        if entry.get("expected_warning_codes") != sorted(set(entry.get("expected_warning_codes", []))):
            failures.append(f"{entry['fixture_id']}: warnings are not ordered")
        if "C:" in json.dumps(entry, ensure_ascii=False):
            failures.append(f"{entry['fixture_id']}: absolute path metadata")
    return failures


async def acquire(entry: dict[str, Any]):
    request = AcquisitionRequest(
        source_type=AcquisitionSourceType.RECIPE,
        source_name=entry["source_name"],
        source_url=entry["source_url"],
        execution_mode=ExecutionMode.FIXTURE,
        fixture_path=f"{FIXTURE_ROOT_REFERENCE}/{entry['relative_path']}",
    )
    return await RicardoRecipeAdapter().acquire(request)


async def audit_entries(entries: list[dict[str, Any]]) -> tuple[list[str], list[str], Counter[str], Counter[str], Counter[str]]:
    rows: list[str] = []
    failures: list[str] = []
    statuses: Counter[str] = Counter()
    provenance: Counter[str] = Counter()
    codes: Counter[str] = Counter()

    for entry in entries:
        result = await acquire(entry)
        payload = result.payload
        ingredients = payload.recipe_ingredients if payload is not None else None
        actual_errors = [error.code.value for error in result.errors]
        actual_warnings = list(result.warnings)
        checks = {
            "status": result.status.value == entry["expected_status"],
            "title": (payload.title if payload is not None else None) == entry["expected_title"],
            "ingredient_count": (len(ingredients) if ingredients is not None else None)
            == entry["expected_ingredient_count"],
            "canonical_url": (payload.canonical_url if payload is not None else None)
            == entry["expected_canonical_url"],
            "source_recipe_id": (payload.source_recipe_id if payload is not None else None)
            == entry["expected_source_recipe_id"],
            "warnings": actual_warnings == entry["expected_warning_codes"],
            "errors": actual_errors == entry["expected_error_codes"],
            "content_hash": (
                result.content_hash == entry["content_sha256"]
                if result.status is not AcquisitionStatus.INVALID_SOURCE
                else result.content_hash is None
            ),
        }
        row_result = "PASS" if all(checks.values()) else "FAIL"
        if row_result == "FAIL":
            failed_checks = ",".join(name for name, passed in checks.items() if not passed)
            failures.append(f"{entry['fixture_id']}: {failed_checks}")
        rows.append(
            " | ".join(
                [
                    entry["fixture_id"],
                    entry["expected_status"],
                    result.status.value,
                    str(len(ingredients) if ingredients is not None else 0),
                    entry["content_sha256"],
                    row_result,
                ]
            )
        )
        statuses[entry["expected_status"]] += 1
        provenance[entry["provenance_kind"]] += 1
        codes.update(actual_warnings)
        codes.update(actual_errors)
    return rows, failures, statuses, provenance, codes


def deny_network() -> None:
    def deny(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("network access attempted")

    urllib.request.urlopen = deny  # type: ignore[assignment]
    socket.create_connection = deny  # type: ignore[assignment]


def ordered(counter: Counter[str]) -> str:
    return ",".join(f"{key}:{counter[key]}" for key in sorted(counter)) or "none"


def main() -> int:
    deny_network()
    with tempfile.TemporaryDirectory():
        manifest_hash = sha256(MANIFEST_PATH)
        manifest = load_manifest()
        manifest_failures = validate_manifest(manifest)
        rows, result_failures, statuses, provenance, codes = asyncio.run(
            audit_entries(manifest["fixtures"])
        )

    print("fixture_id | expected_status | actual_status | ingredients | hash | result")
    for row in rows:
        print(row)

    failures = manifest_failures + result_failures
    print(f"fixtures={len(manifest['fixtures'])}")
    print(f"passed={len(manifest['fixtures']) - len(result_failures)}")
    print(f"failed={len(failures)}")
    print(f"statuses={ordered(statuses)}")
    print(f"provenance={ordered(provenance)}")
    print(f"codes={ordered(codes)}")
    print(f"manifest_sha256={manifest_hash}")
    for failure in failures:
        print(f"failure={failure}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
