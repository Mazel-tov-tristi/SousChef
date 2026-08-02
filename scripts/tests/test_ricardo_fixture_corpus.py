from __future__ import annotations

import hashlib
import json
import re
import socket
from pathlib import Path, PurePosixPath
from typing import Any
import urllib.request

import pytest

from app.acquisition import (
    AcquisitionRequest,
    AcquisitionSourceType,
    AcquisitionStatus,
    ExecutionMode,
    RicardoRecipeAdapter,
    canonical_json,
)
from app.acquisition.serialization import canonical_payload_hash


ROOT = Path(__file__).resolve().parents[2]
FIXTURE_ROOT = ROOT / "scripts" / "tests" / "fixtures" / "acquisition" / "recipes" / "ricardo"
FIXTURE_ROOT_REFERENCE = "scripts/tests/fixtures/acquisition/recipes/ricardo"
MANIFEST_PATH = FIXTURE_ROOT / "manifest.json"

CONTROLLED_CAPTURE_MODES = {"COMMITTED_FIXTURE"}
CONTROLLED_PROVENANCE_KINDS = {
    "REDUCED_REVIEWED_SOURCE_EVIDENCE",
    "FICTIONAL_SCHEMA_FIXTURE",
    "NEGATIVE_VALIDATION_FIXTURE",
}
CONTROLLED_STATUSES = {status.value for status in AcquisitionStatus}
ENTRY_KEYS = [
    "fixture_id",
    "relative_path",
    "scenario",
    "source_name",
    "source_type",
    "source_url",
    "capture_mode",
    "provenance_kind",
    "expected_status",
    "expected_title",
    "expected_ingredient_count",
    "expected_canonical_url",
    "expected_source_recipe_id",
    "expected_warning_codes",
    "expected_error_codes",
    "content_sha256",
    "notes",
]


def load_manifest() -> dict[str, Any]:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def fixture_entries() -> list[dict[str, Any]]:
    return load_manifest()["fixtures"]


def fixture_path(entry: dict[str, Any]) -> Path:
    return FIXTURE_ROOT / entry["relative_path"]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def safe_relative_path(value: str) -> PurePosixPath:
    assert "\\" not in value
    path = PurePosixPath(value)
    assert value
    assert not path.is_absolute()
    assert ".." not in path.parts
    assert ":" not in path.parts[0]
    return path


async def acquire(entry: dict[str, Any]):
    request = AcquisitionRequest(
        source_type=AcquisitionSourceType.RECIPE,
        source_name=entry["source_name"],
        source_url=entry["source_url"],
        execution_mode=ExecutionMode.FIXTURE,
        fixture_path=f"{FIXTURE_ROOT_REFERENCE}/{entry['relative_path']}",
    )
    return await RicardoRecipeAdapter().acquire(request)


def test_manifest_exists_and_is_valid_json() -> None:
    manifest = load_manifest()
    assert manifest["schema_version"] == 1
    assert manifest["fixture_root"] == FIXTURE_ROOT_REFERENCE
    assert isinstance(manifest["fixtures"], list)
    assert manifest["fixtures"]


def test_entries_are_ordered_and_have_stable_keys() -> None:
    entries = fixture_entries()
    fixture_ids = [entry["fixture_id"] for entry in entries]
    assert fixture_ids == sorted(fixture_ids)
    assert all(list(entry) == ENTRY_KEYS for entry in entries)
    assert canonical_payload_hash(load_manifest()) == canonical_payload_hash(load_manifest())


def test_fixture_ids_and_relative_paths_are_unique() -> None:
    entries = fixture_entries()
    assert len({entry["fixture_id"] for entry in entries}) == len(entries)
    assert len({entry["relative_path"] for entry in entries}) == len(entries)


def test_every_listed_fixture_exists_and_every_corpus_fixture_is_listed() -> None:
    listed = {entry["relative_path"] for entry in fixture_entries()}
    actual = {
        path.name
        for path in FIXTURE_ROOT.iterdir()
        if path.is_file() and path.name != "manifest.json"
    }
    assert listed == actual
    assert all(fixture_path(entry).is_file() for entry in fixture_entries())


def test_no_absolute_or_escaping_paths_exist() -> None:
    for entry in fixture_entries():
        safe_relative_path(entry["relative_path"])
        assert not Path(entry["relative_path"]).is_absolute()
        assert "/" not in entry["relative_path"]
        assert "\\" not in entry["content_sha256"]
        assert "C:" not in canonical_json(entry)


def test_all_byte_hashes_match() -> None:
    for entry in fixture_entries():
        assert sha256(fixture_path(entry)) == entry["content_sha256"]


def test_manifest_values_are_controlled() -> None:
    for entry in fixture_entries():
        assert entry["source_name"] == "ricardo"
        assert entry["source_type"] == "RECIPE"
        assert entry["capture_mode"] in CONTROLLED_CAPTURE_MODES
        assert entry["provenance_kind"] in CONTROLLED_PROVENANCE_KINDS
        assert entry["expected_status"] in CONTROLLED_STATUSES
        if entry["expected_status"] != "INVALID_SOURCE":
            assert entry["source_url"].startswith(
                ("https://www.ricardocuisine.com/en/recipes/", "https://www.ricardocuisine.com/fr/recettes/")
            )


def test_warning_codes_are_ordered() -> None:
    for entry in fixture_entries():
        warnings = entry["expected_warning_codes"]
        assert warnings == sorted(set(warnings))


def test_no_timestamps_credentials_or_private_metadata_exist() -> None:
    prohibited = re.compile(
        r"(?i)(authorization|set-cookie|cookie:|password|passwd|secret|token|sessionid|bearer\s+|retrieved_at)"
    )
    timestamp = re.compile(r"20\d{2}-\d{2}-\d{2}[T ]\d{2}:\d{2}")
    for path in [MANIFEST_PATH, *[fixture_path(entry) for entry in fixture_entries()]]:
        text = path.read_text(encoding="utf-8")
        assert not prohibited.search(text)
        assert not timestamp.search(text)


def test_no_full_instructions_or_embedded_image_bytes_exist() -> None:
    prohibited = re.compile(
        r"(?i)(recipeInstructions|HowToStep|data:image|base64|gtag|google-analytics|tracking|reviews?|comments?)"
    )
    for entry in fixture_entries():
        assert not prohibited.search(fixture_path(entry).read_text(encoding="utf-8"))


def test_fixtures_are_small_named_and_utf8() -> None:
    for entry in fixture_entries():
        path = fixture_path(entry)
        assert path.stat().st_size <= 2048
        assert re.fullmatch(r"ricardo_[a-z0-9_]+\.(html|json)", path.name)
        path.read_text(encoding="utf-8")


@pytest.mark.anyio
async def test_adapter_results_match_manifest() -> None:
    for entry in fixture_entries():
        result = await acquire(entry)
        payload = result.payload
        ingredients = payload.recipe_ingredients if payload is not None else None
        assert result.status.value == entry["expected_status"]
        assert (payload.title if payload is not None else None) == entry["expected_title"]
        assert (len(ingredients) if ingredients is not None else None) == entry["expected_ingredient_count"]
        assert (payload.canonical_url if payload is not None else None) == entry["expected_canonical_url"]
        assert (payload.source_recipe_id if payload is not None else None) == entry["expected_source_recipe_id"]
        assert list(result.warnings) == entry["expected_warning_codes"]
        assert [error.code.value for error in result.errors] == entry["expected_error_codes"]
        if result.status is not AcquisitionStatus.INVALID_SOURCE:
            assert result.content_hash == entry["content_sha256"]
            assert result.raw_snapshot_reference == f"{FIXTURE_ROOT_REFERENCE}/{entry['relative_path']}"


@pytest.mark.anyio
async def test_accents_and_duplicate_ingredients_are_preserved() -> None:
    valid = await acquire(next(entry for entry in fixture_entries() if entry["fixture_id"] == "ricardo_valid_jsonld"))
    fallback = await acquire(next(entry for entry in fixture_entries() if entry["fixture_id"] == "ricardo_html_fallback"))
    assert valid.payload is not None
    assert fallback.payload is not None
    assert valid.payload.recipe_ingredients == (
        "250 ml (1 cup) diced carrots",
        "1 c. à soupe de beurre",
        "250 ml (1 cup) diced carrots",
    )
    assert fallback.payload.recipe_ingredients == (
        "250 ml de lait",
        "1 c. à soupe de beurre",
        "250 ml de lait",
    )


@pytest.mark.anyio
async def test_invalid_canonical_and_unrelated_hosts_are_rejected() -> None:
    invalid_canonical = await acquire(
        next(entry for entry in fixture_entries() if entry["fixture_id"] == "ricardo_invalid_canonical")
    )
    unrelated_host = await acquire(
        next(entry for entry in fixture_entries() if entry["fixture_id"] == "ricardo_unrelated_source_host")
    )
    assert invalid_canonical.payload is not None
    assert invalid_canonical.payload.canonical_url == "https://www.ricardocuisine.com/en/recipes/109-request"
    assert invalid_canonical.warnings == ("non-Ricardo canonical URL ignored",)
    assert unrelated_host.status is AcquisitionStatus.INVALID_SOURCE
    assert unrelated_host.payload is None


@pytest.mark.anyio
async def test_malformed_jsonld_missing_fields_and_no_evidence_are_controlled() -> None:
    by_id = {entry["fixture_id"]: await acquire(entry) for entry in fixture_entries()}
    assert by_id["ricardo_malformed_plus_valid"].status is AcquisitionStatus.SUCCESS
    assert by_id["ricardo_malformed_plus_valid"].warnings == ("malformed JSON-LD block ignored",)
    assert by_id["ricardo_malformed_jsonld"].status is AcquisitionStatus.INVALID_RESPONSE
    assert by_id["ricardo_missing_title"].status is AcquisitionStatus.EXTRACTION_FAILED
    assert by_id["ricardo_missing_ingredients"].status is AcquisitionStatus.EXTRACTION_FAILED
    assert by_id["ricardo_no_recipe_evidence"].status is AcquisitionStatus.UNSUPPORTED


@pytest.mark.anyio
async def test_repeated_validation_is_deterministic_and_no_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def deny(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("network access attempted")

    monkeypatch.setattr(urllib.request, "urlopen", deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    first = [canonical_json(await acquire(entry)) for entry in fixture_entries()]
    second = [canonical_json(await acquire(entry)) for entry in fixture_entries()]
    assert first == second


def test_no_p2_5_implementation_exists() -> None:
    assert not (ROOT / "plan" / "epic2" / "P2.5.md").exists()
    assert not (ROOT / "scripts" / "audit_recipe_acquisition.py").exists()
    assert not (ROOT / "docs" / "recipe_acquisition_audit.md").exists()
