"""Deterministic offline Ricardo acquisition orchestration audit."""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
import json
from pathlib import Path
import socket
import sys
from typing import Any
import urllib.request


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.acquisition import (  # noqa: E402
    AcquisitionRequest,
    AcquisitionResult,
    AcquisitionSourceType,
    AcquisitionStatus,
    AdapterRegistry,
    ExecutionMode,
    RicardoRecipeAdapter,
    canonical_payload_hash,
)
from scripts.audit_ricardo_acquisition_fixtures import (  # noqa: E402
    FIXTURE_ROOT_REFERENCE,
    MANIFEST_PATH,
    load_manifest,
    sha256,
    validate_manifest,
)


AUDIT_VERSION = "PT1-1.0"
NETWORK_POLICY = "LIVE_NETWORK_ACQUISITION_NOT_APPROVED"
LIVE_FRESHNESS_EVIDENCE = "DEFERRED_NOT_APPROVED"


@dataclass(frozen=True)
class AuditRow:
    fixture_id: str
    scenario: str
    expected_status: str
    actual_status: str
    ingredient_count: int | None
    canonical_url: str | None
    source_recipe_id: str | None
    content_hash: str | None
    raw_snapshot_reference: str | None
    provenance_reference: str | None
    warnings: tuple[str, ...]
    errors: tuple[str, ...]
    failures: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return not self.failures


def build_registry() -> AdapterRegistry:
    return AdapterRegistry([RicardoRecipeAdapter()])


def build_request(entry: dict[str, Any]) -> AcquisitionRequest:
    return AcquisitionRequest(
        source_type=AcquisitionSourceType.RECIPE,
        source_name=entry["source_name"],
        source_url=entry["source_url"],
        execution_mode=ExecutionMode.FIXTURE,
        fixture_path=f"{FIXTURE_ROOT_REFERENCE}/{entry['relative_path']}",
    )


async def acquire_entry(
    entry: dict[str, Any],
    registry: AdapterRegistry,
) -> AcquisitionResult:
    return await registry.acquire(build_request(entry))


def evaluate_entry(entry: dict[str, Any], result: AcquisitionResult) -> AuditRow:
    payload = result.payload
    ingredients = payload.recipe_ingredients if payload is not None else None
    ingredient_count = len(ingredients) if ingredients is not None else None
    expected_snapshot = f"{FIXTURE_ROOT_REFERENCE}/{entry['relative_path']}"
    expected_observed_fixture = result.status is not AcquisitionStatus.INVALID_SOURCE
    provenance_reference = (
        result.provenance.fixture_or_snapshot_reference
        if result.provenance is not None
        else None
    )
    checks = {
        "status": result.status.value == entry["expected_status"],
        "title": (payload.title if payload is not None else None)
        == entry["expected_title"],
        "ingredient_count": ingredient_count == entry["expected_ingredient_count"],
        "canonical_url": (payload.canonical_url if payload is not None else None)
        == entry["expected_canonical_url"],
        "source_recipe_id": (payload.source_recipe_id if payload is not None else None)
        == entry["expected_source_recipe_id"],
        "warnings": tuple(result.warnings) == tuple(entry["expected_warning_codes"]),
        "errors": tuple(error.code.value for error in result.errors)
        == tuple(entry["expected_error_codes"]),
        "content_hash": (
            result.content_hash == entry["content_sha256"]
            if expected_observed_fixture
            else result.content_hash is None
        ),
        "raw_snapshot_reference": (
            result.raw_snapshot_reference == expected_snapshot
            if expected_observed_fixture
            else result.raw_snapshot_reference is None
        ),
        "provenance_reference": (
            provenance_reference == expected_snapshot
            if expected_observed_fixture
            else result.provenance is None
        ),
        "offline_mode": result.execution_mode is ExecutionMode.FIXTURE,
        "no_live_http_status": result.http_status is None,
        "no_live_retrieved_at": result.retrieved_at is None,
    }
    return AuditRow(
        fixture_id=entry["fixture_id"],
        scenario=entry["scenario"],
        expected_status=entry["expected_status"],
        actual_status=result.status.value,
        ingredient_count=ingredient_count,
        canonical_url=payload.canonical_url if payload is not None else None,
        source_recipe_id=payload.source_recipe_id if payload is not None else None,
        content_hash=result.content_hash,
        raw_snapshot_reference=result.raw_snapshot_reference,
        provenance_reference=provenance_reference,
        warnings=tuple(result.warnings),
        errors=tuple(error.code.value for error in result.errors),
        failures=tuple(name for name, passed in checks.items() if not passed),
    )


async def audit_entries(
    entries: Iterable[dict[str, Any]],
    *,
    registry: AdapterRegistry | None = None,
) -> list[AuditRow]:
    active_registry = registry or build_registry()
    rows: list[AuditRow] = []
    for entry in entries:
        rows.append(evaluate_entry(entry, await acquire_entry(entry, active_registry)))
    return rows


def _counter(values: Iterable[str]) -> dict[str, int]:
    return dict(sorted(Counter(values).items()))


def build_report(manifest: dict[str, Any], rows: list[AuditRow]) -> dict[str, Any]:
    manifest_failures = validate_manifest(manifest)
    row_payloads = [
        {
            "fixture_id": row.fixture_id,
            "scenario": row.scenario,
            "expected_status": row.expected_status,
            "actual_status": row.actual_status,
            "ingredient_count": row.ingredient_count,
            "canonical_url": row.canonical_url,
            "source_recipe_id": row.source_recipe_id,
            "content_hash": row.content_hash,
            "raw_snapshot_reference": row.raw_snapshot_reference,
            "provenance_reference": row.provenance_reference,
            "warnings": row.warnings,
            "errors": row.errors,
            "failures": row.failures,
        }
        for row in rows
    ]
    failures = [
        *[{"fixture_id": "manifest", "checks": (failure,)} for failure in manifest_failures],
        *[
            {"fixture_id": row.fixture_id, "checks": row.failures}
            for row in rows
            if not row.passed
        ],
    ]
    report: dict[str, Any] = {
        "audit_version": AUDIT_VERSION,
        "orchestrator": "AdapterRegistry[ricardo_recipe]",
        "network_policy": NETWORK_POLICY,
        "fixture_root": FIXTURE_ROOT_REFERENCE,
        "manifest_sha256": sha256(MANIFEST_PATH),
        "fixture_count": len(rows),
        "passed_count": sum(row.passed for row in rows),
        "failed_count": len(failures),
        "status_counts": _counter(row.actual_status for row in rows),
        "provenance_kind_counts": _counter(
            entry["provenance_kind"] for entry in manifest["fixtures"]
        ),
        "warning_counts": _counter(
            warning for row in rows for warning in row.warnings
        ),
        "error_counts": _counter(error for row in rows for error in row.errors),
        "live_freshness_evidence": LIVE_FRESHNESS_EVIDENCE,
        "writes_repository_data": False,
        "rows": row_payloads,
        "failures": failures,
    }
    report["evidence_hash"] = canonical_payload_hash(
        {key: value for key, value in report.items() if key != "evidence_hash"}
    )
    return report


def render_report(report: dict[str, Any]) -> str:
    lines = [
        f"ricardo_offline_acquisition_audit_version={report['audit_version']}",
        f"orchestrator={report['orchestrator']}",
        f"network_policy={report['network_policy']}",
        f"live_freshness_evidence={report['live_freshness_evidence']}",
        f"fixture_root={report['fixture_root']}",
        f"manifest_sha256={report['manifest_sha256']}",
        f"fixture_count={report['fixture_count']}",
        f"passed_count={report['passed_count']}",
        f"failed_count={report['failed_count']}",
        "status_counts="
        + ",".join(f"{key}:{value}" for key, value in report["status_counts"].items()),
        "warning_counts="
        + (
            ",".join(f"{key}:{value}" for key, value in report["warning_counts"].items())
            or "none"
        ),
        "error_counts="
        + (
            ",".join(f"{key}:{value}" for key, value in report["error_counts"].items())
            or "none"
        ),
        f"writes_repository_data={str(report['writes_repository_data']).lower()}",
        f"evidence_hash={report['evidence_hash']}",
        "fixture_id | expected_status | actual_status | ingredients | result | failures",
    ]
    for row in report["rows"]:
        lines.append(
            " | ".join(
                [
                    row["fixture_id"],
                    row["expected_status"],
                    row["actual_status"],
                    str(row["ingredient_count"] if row["ingredient_count"] is not None else "null"),
                    "PASS" if not row["failures"] else "FAIL",
                    ",".join(row["failures"]) or "none",
                ]
            )
        )
    for failure in report["failures"]:
        lines.append(f"failure={failure['fixture_id']}:{','.join(failure['checks'])}")
    return "\n".join(lines) + "\n"


def deny_network() -> None:
    def deny(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("network access attempted")

    urllib.request.urlopen = deny  # type: ignore[assignment]
    socket.create_connection = deny  # type: ignore[assignment]


def run_audit() -> dict[str, Any]:
    deny_network()
    manifest = load_manifest()
    rows = asyncio.run(audit_entries(manifest["fixtures"]))
    return build_report(manifest, rows)


def main() -> int:
    report = run_audit()
    print(render_report(report), end="")
    return 1 if report["failed_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
