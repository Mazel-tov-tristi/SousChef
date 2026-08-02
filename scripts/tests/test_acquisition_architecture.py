"""Contract tests for P2.1 acquisition architecture."""

from datetime import UTC, datetime
from decimal import Decimal
import importlib
from pathlib import Path
import socket
from typing import Any
import urllib.request

from pydantic import ValidationError
import pytest

from app.acquisition import (
    AcquisitionAdapter,
    AcquisitionError,
    AcquisitionErrorCode,
    AcquisitionErrorStage,
    AcquisitionRequest,
    AcquisitionResult,
    AcquisitionSourceType,
    AcquisitionStatus,
    AdapterRegistry,
    Currency,
    ExecutionMode,
    PriceObservationPayload,
    ProductPayload,
    Provenance,
    RecipePayload,
    SnapshotReference,
    canonical_payload_hash,
    json_structure_hash,
)


ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 8, 1, 12, tzinfo=UTC)


def fixture_request(**updates: Any) -> AcquisitionRequest:
    values: dict[str, Any] = {
        "source_type": AcquisitionSourceType.RECIPE,
        "source_name": "example",
        "source_url": "https://example.com/recipe/1",
        "execution_mode": ExecutionMode.FIXTURE,
        "fixture_path": "scripts/tests/fixtures/acquisition/recipes/example.json",
        "requested_at": NOW,
    }
    values.update(updates)
    return AcquisitionRequest(**values)


def test_controlled_enum_values_are_complete() -> None:
    assert {item.value for item in AcquisitionSourceType} == {
        "RECIPE", "RETAILER_STORE", "RETAILER_CATALOGUE", "RETAILER_PRODUCT", "RETAILER_PRICE"
    }
    assert {item.value for item in ExecutionMode} == {"FIXTURE", "LIVE"}
    assert {item.value for item in AcquisitionStatus} == {
        "SUCCESS", "PARTIAL", "NOT_FOUND", "UNSUPPORTED", "EXTRACTION_FAILED",
        "NETWORK_ERROR", "HTTP_ERROR", "RATE_LIMITED", "BLOCKED_BY_SOURCE",
        "INVALID_SOURCE", "INVALID_RESPONSE", "UNCHANGED", "CHANGED",
    }


def test_fixture_mode_requires_relative_fixture_path() -> None:
    with pytest.raises(ValidationError):
        fixture_request(fixture_path=None)
    with pytest.raises(ValidationError):
        fixture_request(fixture_path="../private.json")


def test_live_mode_is_explicit_and_prohibits_fixture_path() -> None:
    values = fixture_request().model_dump(exclude={"execution_mode", "request_id"})
    with pytest.raises(ValidationError):
        AcquisitionRequest(**values)
    with pytest.raises(ValidationError):
        fixture_request(execution_mode=ExecutionMode.LIVE)
    live = fixture_request(execution_mode=ExecutionMode.LIVE, fixture_path=None)
    assert live.execution_mode is ExecutionMode.LIVE


@pytest.mark.parametrize("url", ["file:///tmp/page", "ftp://example.com/page", "example.com/page"])
def test_invalid_source_url_schemes_are_rejected(url: str) -> None:
    with pytest.raises(ValidationError):
        fixture_request(source_url=url)


def test_url_credentials_and_sensitive_metadata_are_rejected() -> None:
    with pytest.raises(ValidationError):
        fixture_request(source_url="https://user:password@example.com/recipe")
    with pytest.raises(ValidationError):
        fixture_request(metadata={"authorization": "value"})


def test_request_ids_are_deterministic_and_ignore_request_time() -> None:
    first = fixture_request()
    second = fixture_request(requested_at=datetime(2025, 1, 1, tzinfo=UTC))
    assert first.request_id == second.request_id
    assert first.request_id != fixture_request(external_id="different").request_id


def test_unknown_payload_remains_null() -> None:
    request = fixture_request()
    result = AcquisitionResult(
        request_id=request.request_id or "",
        source_type=request.source_type,
        source_name=request.source_name,
        source_url=request.source_url,
        execution_mode=request.execution_mode,
        status=AcquisitionStatus.NOT_FOUND,
    )
    assert result.payload is None
    assert result.http_status is None


def test_success_cannot_be_claimed_without_evidence() -> None:
    request = fixture_request()
    with pytest.raises(ValidationError):
        AcquisitionResult(
            request_id=request.request_id or "",
            source_type=request.source_type,
            source_name=request.source_name,
            source_url=request.source_url,
            execution_mode=request.execution_mode,
            status=AcquisitionStatus.SUCCESS,
        )


def test_price_amount_is_positive_decimal_or_null_and_currency_is_controlled() -> None:
    missing = PriceObservationPayload(amount=None, currency=Currency.CAD)
    priced = PriceObservationPayload(amount="4.99", currency="CAD")
    assert missing.amount is None
    assert isinstance(priced.amount, Decimal)
    assert priced.amount == Decimal("4.99")
    with pytest.raises(ValidationError):
        PriceObservationPayload(amount="0", currency="CAD")
    with pytest.raises(ValidationError):
        PriceObservationPayload(amount="1.00", currency="USD")


def test_price_payload_makes_no_inventory_claim() -> None:
    assert "inventory" not in PriceObservationPayload.model_fields
    assert "available" not in PriceObservationPayload.model_fields


def test_errors_use_controlled_stages_and_reject_unsafe_serialization() -> None:
    error = AcquisitionError(
        code=AcquisitionErrorCode.DECODE_FAILED,
        stage=AcquisitionErrorStage.DECODE,
        message="response could not be decoded",
    )
    assert error.model_dump(mode="json")["stage"] == "DECODE"
    with pytest.raises(ValidationError):
        AcquisitionError(code="OTHER", stage="FETCH", message="failure")
    with pytest.raises(ValidationError):
        AcquisitionError(code="HTTP_FAILURE", stage="FETCH", message="Traceback: failure")
    with pytest.raises(ValidationError):
        AcquisitionError(
            code="HTTP_FAILURE", stage="FETCH", message="failure", details={"path": "C:/private/page.html"}
        )


def test_provenance_contains_required_evidence_fields() -> None:
    provenance = Provenance(
        source_name="example",
        source_url="https://example.com/item",
        source_type="RETAILER_PRODUCT",
        adapter_name="example_adapter",
        adapter_version="1",
        retrieved_at=NOW,
        content_hash="a" * 64,
        fixture_or_snapshot_reference="scripts/tests/fixtures/acquisition/example.json",
    )
    assert set(Provenance.model_fields) == {
        "source_name", "source_url", "source_type", "adapter_name", "adapter_version",
        "retrieved_at", "content_hash", "fixture_or_snapshot_reference",
    }


def test_canonical_payload_hash_is_deterministic_and_value_sensitive() -> None:
    assert canonical_payload_hash({"b": 2, "a": 1}) == canonical_payload_hash({"a": 1, "b": 2})
    assert canonical_payload_hash({"a": 1}) != canonical_payload_hash({"a": 2})


def test_structure_hash_uses_shape_and_types_not_values() -> None:
    first = {"items": [{"name": "one", "price": Decimal("1.00")}], "active": True}
    same_shape = {"items": [{"name": "two", "price": Decimal("9.99")}], "active": False}
    changed_shape = {"items": [{"name": "two", "price": Decimal("9.99"), "brand": "x"}], "active": False}
    assert json_structure_hash(first) == json_structure_hash(same_shape)
    assert json_structure_hash(first) != json_structure_hash(changed_shape)


def test_warnings_are_unique_and_deterministically_ordered() -> None:
    request = fixture_request()
    result = AcquisitionResult(
        request_id=request.request_id or "",
        source_type=request.source_type,
        source_name=request.source_name,
        source_url=request.source_url,
        execution_mode=request.execution_mode,
        status="PARTIAL",
        warnings=("z-warning", "a-warning", "z-warning"),
    )
    assert result.warnings == ("a-warning", "z-warning")


def test_adapter_protocol_is_runtime_checkable() -> None:
    class Adapter:
        source_name = "example"
        adapter_version = "1"
        supported_source_types = frozenset({AcquisitionSourceType.RECIPE})

        async def acquire(self, request: AcquisitionRequest) -> AcquisitionResult:
            raise NotImplementedError

    assert isinstance(Adapter(), AcquisitionAdapter)


@pytest.mark.anyio
async def test_unknown_adapter_returns_unsupported_without_fallback() -> None:
    result = await AdapterRegistry().acquire(fixture_request())
    assert result.status is AcquisitionStatus.UNSUPPORTED
    assert result.payload is None
    assert result.errors[0].stage is AcquisitionErrorStage.REQUEST_VALIDATION


def test_recipe_payload_preserves_source_ingredients_without_instructions() -> None:
    ingredients = ("1 1/2 cups chopped tomatoes", "Salt, to taste")
    payload = RecipePayload(recipe_ingredients=ingredients)
    assert payload.recipe_ingredients == ingredients
    assert "instructions" not in RecipePayload.model_fields


def test_product_payload_preserves_restricted_and_variable_weight_metadata() -> None:
    payload = ProductPayload(age_restricted=True, variable_weight=True)
    assert payload.age_restricted is True
    assert payload.variable_weight is True


def test_snapshot_paths_are_repository_relative() -> None:
    valid = SnapshotReference(
        snapshot_id="snapshot-1",
        source_name="example",
        source_type="RECIPE",
        source_url="https://example.com/recipe",
        content_hash="a" * 64,
        structure_hash="b" * 64,
        captured_at=NOW,
        relative_path="scripts/tests/fixtures/acquisition/recipes/example.json",
    )
    assert valid.relative_path.startswith("scripts/tests/fixtures/")
    for path in ("C:/private/example.json", "/tmp/example.json", "../example.json"):
        with pytest.raises(ValidationError):
            valid.model_copy(update={"relative_path": path}).__class__(
                **{**valid.model_dump(), "relative_path": path}
            )


def test_application_and_acquisition_imports_perform_no_network_access(monkeypatch: pytest.MonkeyPatch) -> None:
    def deny(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("network access attempted during import")

    monkeypatch.setattr(urllib.request, "urlopen", deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    import app.acquisition
    import app.main

    importlib.reload(app.acquisition)
    importlib.reload(app.main)


def test_no_source_specific_adapter_modules_exist_yet() -> None:
    module_names = {path.stem.casefold() for path in (ROOT / "app" / "acquisition").glob("*.py")}
    assert not ({"ricardo", "maxi", "super_c"} & module_names)
