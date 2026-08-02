from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import socket
from typing import Any
import urllib.request

import pytest

from app.acquisition import AdapterRegistry
from scripts import audit_ricardo_acquisition as audit


ROOT = Path(__file__).resolve().parents[2]


def load_manifest() -> dict[str, Any]:
    return audit.load_manifest()


@pytest.mark.anyio
async def test_audit_covers_every_reviewed_manifest_entry_and_passes() -> None:
    manifest = load_manifest()
    rows = await audit.audit_entries(manifest["fixtures"])
    report = audit.build_report(manifest, rows)
    assert [row.fixture_id for row in rows] == [
        entry["fixture_id"] for entry in manifest["fixtures"]
    ]
    assert report["fixture_count"] == 12
    assert report["passed_count"] == 12
    assert report["failed_count"] == 0


@pytest.mark.anyio
async def test_report_and_rendered_output_are_deterministic() -> None:
    manifest = load_manifest()
    first = audit.build_report(manifest, await audit.audit_entries(manifest["fixtures"]))
    second = audit.build_report(manifest, await audit.audit_entries(manifest["fixtures"]))
    assert first == second
    assert audit.render_report(first) == audit.render_report(second)


@pytest.mark.anyio
async def test_audit_fails_closed_on_status_mismatch() -> None:
    manifest = deepcopy(load_manifest())
    manifest["fixtures"][0]["expected_status"] = "UNSUPPORTED"
    rows = await audit.audit_entries(manifest["fixtures"])
    report = audit.build_report(manifest, rows)
    assert report["failed_count"] == 1
    assert rows[0].failures == ("status",)
    assert report["failures"] == [{"fixture_id": rows[0].fixture_id, "checks": ("status",)}]


@pytest.mark.anyio
async def test_audit_fails_closed_on_canonical_mismatch() -> None:
    manifest = deepcopy(load_manifest())
    manifest["fixtures"][-1]["expected_canonical_url"] = "https://www.ricardocuisine.com/en/recipes/wrong"
    rows = await audit.audit_entries(manifest["fixtures"])
    report = audit.build_report(manifest, rows)
    assert report["failed_count"] == 1
    assert rows[-1].failures == ("canonical_url",)


@pytest.mark.anyio
async def test_error_statuses_and_fixture_provenance_boundaries_are_preserved() -> None:
    manifest = load_manifest()
    rows = {row.fixture_id: row for row in await audit.audit_entries(manifest["fixtures"])}
    missing_title = rows["ricardo_missing_title"]
    missing_ingredients = rows["ricardo_missing_ingredients"]
    unsupported = rows["ricardo_no_recipe_evidence"]
    invalid_source = rows["ricardo_unrelated_source_host"]
    assert missing_title.actual_status == "EXTRACTION_FAILED"
    assert missing_ingredients.actual_status == "EXTRACTION_FAILED"
    assert unsupported.actual_status == "UNSUPPORTED"
    assert missing_title.raw_snapshot_reference is not None
    assert missing_ingredients.provenance_reference is not None
    assert unsupported.content_hash is not None
    assert invalid_source.actual_status == "INVALID_SOURCE"
    assert invalid_source.content_hash is None
    assert invalid_source.provenance_reference is None


@pytest.mark.anyio
async def test_empty_registry_makes_the_audit_fail_closed() -> None:
    manifest = load_manifest()
    rows = await audit.audit_entries(manifest["fixtures"], registry=AdapterRegistry())
    report = audit.build_report(manifest, rows)
    assert report["failed_count"] == 12
    assert all(not row.passed for row in rows)
    assert all(
        "status" in row.failures
        for row in rows
        if row.expected_status not in {"UNSUPPORTED", "INVALID_SOURCE"}
    )


def test_run_audit_denies_common_network_entry_points(monkeypatch: pytest.MonkeyPatch) -> None:
    def deny(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("test network sentinel called")

    monkeypatch.setattr(urllib.request, "urlopen", deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    report = audit.run_audit()
    assert report["failed_count"] == 0
    assert report["network_policy"] == "LIVE_NETWORK_ACQUISITION_NOT_APPROVED"


def test_rendered_output_has_no_absolute_paths_or_live_claims() -> None:
    output = audit.render_report(audit.run_audit())
    assert "C:" not in output
    assert str(ROOT) not in output
    assert "LIVE_NETWORK_ACQUISITION_NOT_APPROVED" in output
    assert "live_freshness_evidence=DEFERRED_NOT_APPROVED" in output
    assert "writes_repository_data=false" in output


def test_main_returns_success_and_writes_only_stdout(capsys: pytest.CaptureFixture[str]) -> None:
    before = {
        path.relative_to(ROOT).as_posix(): path.stat().st_mtime_ns
        for path in [
            audit.MANIFEST_PATH,
            ROOT / "scripts" / "audit_ricardo_acquisition.py",
        ]
    }
    assert audit.main() == 0
    captured = capsys.readouterr()
    assert "fixture_count=12" in captured.out
    assert "failed_count=0" in captured.out
    after = {
        path.relative_to(ROOT).as_posix(): path.stat().st_mtime_ns
        for path in [
            audit.MANIFEST_PATH,
            ROOT / "scripts" / "audit_ricardo_acquisition.py",
        ]
    }
    assert before == after
