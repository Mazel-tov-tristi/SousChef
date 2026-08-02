from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from build_offline_acquisition_pipeline import (  # noqa: E402
    AUDIT_PATH,
    RECORDS_PATH,
    build_audit,
    build_pipeline,
    live_denial,
    main,
    render,
    source_file_hashes,
    write_outputs,
)


def pipeline() -> dict[str, object]:
    return asyncio.run(build_pipeline())


def test_pipeline_processes_ricardo_and_pt3_retailer_sources_offline():
    payload = pipeline()
    summary = payload["summary"]
    assert payload["network_policy"] == "LIVE_NETWORK_ACQUISITION_NOT_APPROVED_FIXTURE_ONLY"
    assert summary["recipe_acquisition_fixture_count"] == 12
    assert summary["persistable_recipe_count"] == 7
    assert summary["retailers_included"] == ["RETAILER_MAXI", "RETAILER_SUPER_C"]
    assert summary["store_count"] == 2
    assert summary["product_count"] == 40
    assert summary["price_observation_count"] == 40


def test_acquisition_records_keep_controlled_failures_explicit():
    records = pipeline()["acquisition_records"]
    statuses = {row["status"] for row in records}
    assert {"INVALID_RESPONSE", "EXTRACTION_FAILED", "UNSUPPORTED", "INVALID_SOURCE"}.issubset(statuses)
    blocked = [row for row in records if row["status"] not in {"SUCCESS", "PARTIAL"}]
    assert blocked
    assert all(row["result"]["errors"] for row in blocked)


def test_domain_records_are_consumable_by_pt6_without_request_handlers():
    domain = pipeline()["domain_records"]
    assert set(domain) == {"retailers", "stores", "recipes", "products", "price_observations"}
    assert domain["recipes"][0]["recipe_ingredients"][0] == {
        "recipe_ingredient_record_id": "RECIPE_001_INGREDIENT_001",
        "line_index": 0,
        "original_text": "500 ml de bouillon",
    }
    assert domain["products"][0]["canonical_id"] == "INGREDIENT_001"
    assert domain["price_observations"][0]["current_price_cents"] == 899


def test_repeated_runs_are_byte_deterministic():
    first = render(pipeline())
    second = render(pipeline())
    assert first == second


def test_source_evidence_hashes_are_not_changed_by_generation():
    before = source_file_hashes()
    write_outputs()
    after = source_file_hashes()
    assert after == before


def test_audit_invariants_pass_and_hash_matches_payload():
    payload = pipeline()
    audit = build_audit(payload)
    assert audit["all_invariants_pass"] is True
    assert all(isinstance(value, bool) for value in audit["invariants"].values())
    assert all(audit["invariants"].values())
    assert audit["summary"] == payload["summary"]


def test_blocker_report_includes_acquisition_and_retailer_costing_blockers():
    blockers = pipeline()["blockers"]
    assert blockers["blocker_count"] > 0
    assert {row["status"] for row in blockers["acquisition_blockers"]} >= {
        "INVALID_RESPONSE",
        "EXTRACTION_FAILED",
        "UNSUPPORTED",
        "INVALID_SOURCE",
    }
    assert {row["status"] for row in blockers["retailer_costing_blockers"]} == {"VARIABLE_WEIGHT"}


def test_retailer_price_records_are_integer_cents_with_fixture_provenance():
    price_records = [
        row for row in pipeline()["acquisition_records"] if row["source_type"] == "RETAILER_PRICE"
    ]
    assert len(price_records) == 40
    assert all(row["domain_record"]["current_price_cents"] > 0 for row in price_records)
    assert all(row["result"]["raw_snapshot_reference"].startswith("data/prices/") for row in price_records)
    assert all(row["result"]["http_status"] is None for row in price_records)


def test_live_mode_is_denied_without_writing_outputs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setattr("build_offline_acquisition_pipeline.RECORDS_PATH", tmp_path / "records.json")
    monkeypatch.setattr("build_offline_acquisition_pipeline.AUDIT_PATH", tmp_path / "audit.json")
    monkeypatch.setattr("build_offline_acquisition_pipeline.DOC_PATH", tmp_path / "doc.md")
    assert main(["--mode", "live"]) == 2
    assert not any(tmp_path.iterdir())
    assert live_denial()["status"] == "BLOCKED_BY_SOURCE"


def test_check_mode_validates_without_writing_outputs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    monkeypatch.setattr("build_offline_acquisition_pipeline.RECORDS_PATH", tmp_path / "records.json")
    monkeypatch.setattr("build_offline_acquisition_pipeline.AUDIT_PATH", tmp_path / "audit.json")
    monkeypatch.setattr("build_offline_acquisition_pipeline.DOC_PATH", tmp_path / "doc.md")
    assert main(["--mode", "fixture", "--check"]) == 0
    assert not any(tmp_path.iterdir())
    assert json.loads(capsys.readouterr().out)["all_invariants_pass"] is True


def test_written_outputs_match_generated_payloads():
    write_outputs()
    assert RECORDS_PATH.read_bytes() == render(pipeline())
    assert AUDIT_PATH.read_bytes() == render(build_audit(pipeline()))
