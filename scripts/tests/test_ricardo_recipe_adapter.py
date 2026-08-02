from __future__ import annotations

import importlib
from pathlib import Path
import socket
from typing import Any
import urllib.request

import pytest

from app.acquisition import (
    AcquisitionAdapter,
    AcquisitionRequest,
    AcquisitionSourceType,
    AcquisitionStatus,
    AdapterRegistry,
    ExecutionMode,
    RicardoRecipeAdapter,
    RecipePayload,
    canonical_json,
)
from app.acquisition import ricardo as ricardo_module


ROOT = Path(__file__).resolve().parents[2]
FIXTURE_ROOT = "scripts/tests/fixtures/acquisition/recipes/ricardo"


def request_for(
    fixture: str = "ricardo_valid_jsonld.html",
    *,
    source_url: str = "https://www.ricardocuisine.com/en/recipes/100-valid-jsonld",
    source_name: str = "ricardo",
    mode: ExecutionMode = ExecutionMode.FIXTURE,
    source_type: AcquisitionSourceType = AcquisitionSourceType.RECIPE,
) -> AcquisitionRequest:
    values: dict[str, Any] = {
        "source_type": source_type,
        "source_name": source_name,
        "source_url": source_url,
        "execution_mode": mode,
    }
    if mode is ExecutionMode.FIXTURE:
        values["fixture_path"] = f"{FIXTURE_ROOT}/{fixture}"
    return AcquisitionRequest(**values)


async def acquire(request: AcquisitionRequest):
    return await RicardoRecipeAdapter().acquire(request)


@pytest.mark.anyio
async def test_adapter_contract_identity_and_recipe_only_support() -> None:
    adapter = RicardoRecipeAdapter()
    assert isinstance(adapter, AcquisitionAdapter)
    assert adapter.source_name == "ricardo"
    assert adapter.adapter_version == "1"
    assert adapter.supported_source_types == frozenset({AcquisitionSourceType.RECIPE})


@pytest.mark.anyio
async def test_registry_resolves_ricardo_recipe_and_unknown_source_is_unsupported() -> None:
    registry = AdapterRegistry([RicardoRecipeAdapter()])
    result = await registry.acquire(request_for())
    unknown = await registry.acquire(request_for(source_name="unknown"))
    assert result.status is AcquisitionStatus.SUCCESS
    assert isinstance(result.payload, RecipePayload)
    assert unknown.status is AcquisitionStatus.UNSUPPORTED


@pytest.mark.anyio
async def test_fixture_mode_succeeds_with_valid_ricardo_jsonld_fixture() -> None:
    result = await acquire(request_for())
    assert result.status is AcquisitionStatus.SUCCESS
    assert result.source_name == "ricardo"
    assert result.payload is not None
    assert result.payload.title == "Ricardo Fixture Soup"
    assert result.payload.source_recipe_id == "ricardo-jsonld-100"
    assert result.payload.canonical_url == "https://www.ricardocuisine.com/en/recipes/100-valid-jsonld"


@pytest.mark.anyio
async def test_live_mode_returns_controlled_block_without_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def deny(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("network access attempted")

    monkeypatch.setattr(urllib.request, "urlopen", deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    result = await acquire(request_for(mode=ExecutionMode.LIVE))
    assert result.status is AcquisitionStatus.BLOCKED_BY_SOURCE
    assert result.payload is None
    assert result.errors[0].code == "SOURCE_BLOCKED"


@pytest.mark.anyio
async def test_missing_unsafe_and_missing_file_fixture_paths_are_controlled() -> None:
    base = request_for().model_dump()
    missing_path = AcquisitionRequest.model_construct(**{**base, "fixture_path": None})
    unsafe = AcquisitionRequest.model_construct(
        **{**base, "fixture_path": "../private/recipe.html"}
    )
    missing_file = request_for("missing-file.html")
    assert (await acquire(missing_path)).status is AcquisitionStatus.INVALID_RESPONSE
    assert (await acquire(unsafe)).status is AcquisitionStatus.INVALID_RESPONSE
    assert (await acquire(missing_file)).status is AcquisitionStatus.NOT_FOUND


@pytest.mark.anyio
async def test_unrelated_host_and_valid_hosts_are_classified() -> None:
    unrelated = await acquire(request_for(source_url="https://example.com/en/recipes/100"))
    english = await acquire(request_for())
    french = await acquire(
        request_for(
            "ricardo_html_fallback.html",
            source_url="https://www.ricardocuisine.com/fr/recettes/105-fallback",
        )
    )
    assert unrelated.status is AcquisitionStatus.INVALID_SOURCE
    assert english.status is AcquisitionStatus.SUCCESS
    assert french.status is AcquisitionStatus.SUCCESS


@pytest.mark.anyio
async def test_generic_extractor_is_called_before_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    real = ricardo_module.recipe_structured_data.extract_recipe_structured_data

    def wrapped(*args: Any, **kwargs: Any):
        calls.append("generic")
        return real(*args, **kwargs)

    monkeypatch.setattr(
        ricardo_module.recipe_structured_data,
        "extract_recipe_structured_data",
        wrapped,
    )
    result = await acquire(
        request_for(
            "ricardo_html_fallback.html",
            source_url="https://www.ricardocuisine.com/fr/recettes/105-fallback",
        )
    )
    assert calls == ["generic"]
    assert result.payload is not None
    assert result.payload.title == "Soupe aux légumes"


@pytest.mark.anyio
async def test_ingredient_text_order_duplicates_accents_and_raw_quantities_are_preserved() -> None:
    result = await acquire(request_for())
    assert result.payload is not None
    assert result.payload.recipe_ingredients == (
        "250 ml (1 cup) diced carrots",
        "1 c. à soupe de beurre",
        "250 ml (1 cup) diced carrots",
    )
    assert not hasattr(result.payload, "canonical_ingredients")


@pytest.mark.anyio
async def test_optional_metadata_and_language_are_preserved() -> None:
    result = await acquire(request_for())
    assert result.payload is not None
    assert result.payload.yield_text == "4 servings"
    assert result.payload.prep_time_text == "PT15M"
    assert result.payload.cook_time_text == "PT30M"
    assert result.payload.category_text == "Soup"
    assert result.payload.source_language == "en-CA"


@pytest.mark.anyio
async def test_canonical_url_uses_metadata_fallback_and_cannot_escape_host() -> None:
    fallback = await acquire(
        request_for(
            "ricardo_canonical_metadata.html",
            source_url="https://www.ricardocuisine.com/fr/recettes/104-request",
        )
    )
    escaping = await acquire(
        request_for(
            "ricardo_invalid_canonical.html",
            source_url="https://www.ricardocuisine.com/en/recipes/109-request",
        )
    )
    assert fallback.payload is not None
    assert fallback.payload.canonical_url == "https://www.ricardocuisine.com/fr/recettes/104-canonique"
    assert escaping.payload is not None
    assert escaping.payload.canonical_url == "https://www.ricardocuisine.com/en/recipes/109-request"
    assert escaping.payload.source_recipe_id == "https://www.ricardocuisine.com/en/recipes/109-request"
    assert escaping.warnings == ("non-Ricardo canonical URL ignored",)


@pytest.mark.anyio
async def test_source_recipe_id_precedence_and_determinism() -> None:
    explicit = await acquire(request_for())
    by_url_one = await acquire(
        request_for(
            "ricardo_canonical_metadata.html",
            source_url="https://www.ricardocuisine.com/fr/recettes/104-request",
        )
    )
    by_url_two = await acquire(
        request_for(
            "ricardo_canonical_metadata.html",
            source_url="https://www.ricardocuisine.com/fr/recettes/104-request",
        )
    )
    fallback_id = await acquire(
        request_for(
            "ricardo_html_fallback.html",
            source_url="https://www.ricardocuisine.com/fr/recettes/105-fallback",
        )
    )
    assert explicit.payload is not None
    assert fallback_id.payload is not None
    assert explicit.payload.source_recipe_id == "ricardo-jsonld-100"
    assert by_url_one.payload is not None and by_url_two.payload is not None
    assert by_url_one.payload.source_recipe_id == by_url_two.payload.source_recipe_id
    assert by_url_one.payload.source_recipe_id == "https://www.ricardocuisine.com/fr/recettes/104-canonique"
    assert fallback_id.payload.source_recipe_id == "ricardo-fallback-105"


@pytest.mark.anyio
async def test_graph_multiple_objects_and_malformed_unrelated_jsonld_are_supported() -> None:
    graph = await acquire(request_for("ricardo_graph_recipe.json"))
    multiple = await acquire(request_for("ricardo_multiple_candidates.json"))
    malformed = await acquire(request_for("ricardo_malformed_plus_valid.html"))
    assert graph.payload is not None
    assert graph.payload.title == "Ricardo Graph Recipe"
    assert multiple.payload is not None
    assert multiple.payload.title == "Complete Ricardo Recipe"
    assert malformed.payload is not None
    assert malformed.payload.title == "Valid After Malformed"
    assert malformed.warnings == ("malformed JSON-LD block ignored",)


@pytest.mark.anyio
async def test_missing_required_fields_no_evidence_and_malformed_fixture_are_controlled() -> None:
    missing_title = await acquire(request_for("ricardo_missing_title.json"))
    missing_ingredients = await acquire(request_for("ricardo_missing_ingredients.json"))
    unsupported = await acquire(request_for("ricardo_no_recipe_evidence.html"))
    malformed = await acquire(request_for("ricardo_malformed_jsonld.json"))
    assert missing_title.status is AcquisitionStatus.EXTRACTION_FAILED
    assert missing_ingredients.status is AcquisitionStatus.EXTRACTION_FAILED
    assert unsupported.status is AcquisitionStatus.UNSUPPORTED
    assert malformed.status is AcquisitionStatus.INVALID_RESPONSE


@pytest.mark.anyio
async def test_warnings_and_serialized_output_are_deterministic() -> None:
    first = await acquire(
        request_for(
            "ricardo_invalid_canonical.html",
            source_url="https://www.ricardocuisine.com/en/recipes/109-request",
        )
    )
    second = await acquire(
        request_for(
            "ricardo_invalid_canonical.html",
            source_url="https://www.ricardocuisine.com/en/recipes/109-request",
        )
    )
    assert first.warnings == second.warnings
    assert canonical_json(first) == canonical_json(second)


@pytest.mark.anyio
async def test_provenance_is_complete_relative_and_sanitized() -> None:
    result = await acquire(request_for())
    assert result.provenance is not None
    assert result.provenance.source_name == "ricardo"
    assert result.provenance.adapter_name == "ricardo_recipe"
    assert result.provenance.adapter_version == "1"
    assert result.provenance.fixture_or_snapshot_reference == f"{FIXTURE_ROOT}/ricardo_valid_jsonld.html"
    assert "C:" not in canonical_json(result)


@pytest.mark.anyio
async def test_result_excludes_instructions_images_and_performs_no_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def deny(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("network access attempted")

    monkeypatch.setattr(urllib.request, "urlopen", deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    result = await acquire(request_for())
    dumped = result.payload.model_dump() if result.payload is not None else {}
    assert "recipeInstructions" not in dumped
    assert "image" not in dumped


def test_import_performs_no_network_access(monkeypatch: pytest.MonkeyPatch) -> None:
    def deny(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("network access attempted")

    monkeypatch.setattr(urllib.request, "urlopen", deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    import app.acquisition.ricardo as module

    importlib.reload(module)


def test_no_http_client_retailer_logic_or_p2_5_implementation_exists() -> None:
    source = (ROOT / "app" / "acquisition" / "ricardo.py").read_text(encoding="utf-8")
    lowered = source.casefold()
    assert "requests" not in lowered
    assert "httpx" not in lowered
    assert "urlopen" not in lowered
    assert "maxi" not in lowered
    assert "super_c" not in lowered
    assert not (ROOT / "plan" / "epic2" / "P2.5.md").exists()
