from __future__ import annotations

import importlib
import json
import socket
from pathlib import Path
from typing import Any
import urllib.request

import pytest

from app.acquisition import AcquisitionStatus, canonical_json
from app.acquisition.recipe_structured_data import (
    extract_recipe_structured_data,
    extract_recipe_structured_data_from_file,
)


ROOT = Path(__file__).resolve().parents[2]
FIXTURE_DIR = ROOT / "scripts" / "tests" / "fixtures" / "acquisition" / "recipes"


def recipe(**updates: Any) -> dict[str, Any]:
    value: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "Recipe",
        "@id": "fictional-recipe-1",
        "url": "https://example.com/recipes/fictional-stew",
        "name": "Fictional Stew",
        "recipeIngredient": [
            "  2 cups diced carrots. ",
            "1 tsp salt, or to taste",
        ],
        "recipeYield": "4 servings",
        "prepTime": "PT15M",
        "cookTime": "PT35M",
        "recipeCategory": ["Dinner", "Test Kitchen"],
        "inLanguage": "en-CA",
    }
    value.update(updates)
    return value


def html_with(*blocks: str, lang: str | None = None) -> str:
    language = f' lang="{lang}"' if lang else ""
    scripts = "".join(
        f'<script type="application/ld+json">{block}</script>' for block in blocks
    )
    return f"<html{language}><head>{scripts}</head><body><p>fixture</p></body></html>"


def payload_of(source: str | bytes, source_url: str | None = None):
    result = extract_recipe_structured_data(source, source_url=source_url)
    assert result.payload is not None
    return result.payload


def test_extracts_recipe_from_html_json_ld() -> None:
    result = extract_recipe_structured_data(html_with(json.dumps(recipe())))
    assert result.status is AcquisitionStatus.SUCCESS
    assert result.payload is not None
    assert result.payload.title == "Fictional Stew"
    assert result.payload.recipe_ingredients == (
        "2 cups diced carrots.",
        "1 tsp salt, or to taste",
    )


def test_extracts_raw_json_ld_object() -> None:
    payload = payload_of(json.dumps(recipe(name="Raw Object Soup")))
    assert payload.title == "Raw Object Soup"


def test_extracts_raw_json_ld_array() -> None:
    payload = payload_of(json.dumps([{"@type": "WebPage"}, recipe(name="Array Soup")]))
    assert payload.title == "Array Soup"


def test_extracts_recipe_inside_graph() -> None:
    graph = {"@context": "https://schema.org", "@graph": [{"@type": "WebPage"}, recipe(name="Graph Soup")]}
    payload = payload_of(html_with(json.dumps(graph)))
    assert payload.title == "Graph Soup"


@pytest.mark.parametrize(
    "schema_type",
    ["Recipe", "https://schema.org/Recipe", "http://schema.org/Recipe"],
)
def test_supports_recipe_type_variants(schema_type: str) -> None:
    payload = payload_of(json.dumps(recipe(**{"@type": schema_type})))
    assert payload.structured_data_type == schema_type


def test_supports_type_arrays() -> None:
    payload = payload_of(json.dumps(recipe(**{"@type": ["NewsArticle", "Recipe"]})))
    assert payload.structured_data_type == "Recipe"


def test_ignores_unrelated_json_ld_and_returns_unsupported_without_recipe() -> None:
    source = html_with(json.dumps({"@type": "WebPage", "name": "Not a recipe"}))
    result = extract_recipe_structured_data(source)
    assert result.status is AcquisitionStatus.UNSUPPORTED
    assert result.payload is None
    assert result.errors[0].stage == "STRUCTURED_DATA_DISCOVERY"


def test_missing_title_does_not_return_success() -> None:
    result = extract_recipe_structured_data(json.dumps(recipe(name="")))
    assert result.status is AcquisitionStatus.EXTRACTION_FAILED
    assert result.payload is None


def test_headline_is_conservative_title_fallback() -> None:
    payload = payload_of(json.dumps(recipe(name="", headline="Headline Stew")))
    assert payload.title == "Headline Stew"


def test_missing_ingredients_does_not_return_success() -> None:
    result = extract_recipe_structured_data(json.dumps(recipe(recipeIngredient=[])))
    assert result.status is AcquisitionStatus.EXTRACTION_FAILED
    assert result.payload is None


def test_malformed_json_ld_is_controlled() -> None:
    result = extract_recipe_structured_data("{not valid json")
    assert result.status is AcquisitionStatus.INVALID_RESPONSE
    assert result.errors[0].code == "DECODE_FAILED"
    assert "Traceback" not in result.errors[0].message


def test_multiple_script_blocks_are_handled() -> None:
    payload = payload_of(
        html_with(
            json.dumps({"@type": "WebSite"}),
            json.dumps(recipe(name="Second Block Stew")),
        )
    )
    assert payload.title == "Second Block Stew"


def test_unrelated_malformed_script_does_not_corrupt_valid_recipe_block() -> None:
    result = extract_recipe_structured_data(
        html_with("{not valid json", json.dumps(recipe(name="Valid Later Stew")))
    )
    assert result.status is AcquisitionStatus.SUCCESS
    assert result.payload is not None
    assert result.payload.title == "Valid Later Stew"
    assert result.warnings == ("malformed JSON-LD block ignored",)


def test_ingredient_source_text_order_duplicates_and_whitespace_are_preserved() -> None:
    payload = payload_of(
        json.dumps(
            recipe(
                recipeIngredient=[
                    "  1 cup milk  ",
                    "2 tbsp. oil",
                    "1 cup milk",
                ]
            )
        )
    )
    assert payload.recipe_ingredients == ("1 cup milk", "2 tbsp. oil", "1 cup milk")


def test_non_string_ingredient_entries_create_warnings_and_partial_status() -> None:
    result = extract_recipe_structured_data(
        json.dumps(recipe(recipeIngredient=["1 cup lentils", {"name": "bad"}, "  "]))
    )
    assert result.status is AcquisitionStatus.PARTIAL
    assert result.payload is not None
    assert result.payload.recipe_ingredients == ("1 cup lentils",)
    assert result.warnings == (
        "empty recipeIngredient entry ignored",
        "non-string recipeIngredient entry ignored",
    )


def test_source_url_fallback_and_explicit_canonical_precedence() -> None:
    source_only = payload_of(
        json.dumps(recipe(url="", mainEntityOfPage=None, **{"@id": ""})),
        source_url="HTTPS://Example.COM/source#ignored",
    )
    explicit = payload_of(
        json.dumps(recipe(url="https://example.com/explicit", mainEntityOfPage="https://example.com/main")),
        source_url="https://example.com/source",
    )
    assert source_only.canonical_url == "https://example.com/source"
    assert explicit.canonical_url == "https://example.com/explicit"


def test_source_recipe_id_precedence_and_determinism() -> None:
    explicit = payload_of(json.dumps(recipe(**{"@id": "recipe-explicit-id"})))
    by_url = payload_of(json.dumps(recipe(**{"@id": ""})))
    fallback_one = payload_of(json.dumps(recipe(**{"@id": "", "url": "", "mainEntityOfPage": None})))
    fallback_two = payload_of(json.dumps(recipe(**{"@id": "", "url": "", "mainEntityOfPage": None})))
    assert explicit.source_recipe_id == "recipe-explicit-id"
    assert by_url.source_recipe_id == "https://example.com/recipes/fictional-stew"
    assert fallback_one.canonical_url is None
    assert fallback_one.source_recipe_id == fallback_two.source_recipe_id
    assert fallback_one.source_recipe_id.startswith("recipe:")


def test_yield_times_category_and_language_are_preserved() -> None:
    payload = payload_of(json.dumps(recipe()))
    assert payload.yield_text == "4 servings"
    assert payload.prep_time_text == "PT15M"
    assert payload.cook_time_text == "PT35M"
    assert payload.category_text == '["Dinner","Test Kitchen"]'
    assert payload.source_language == "en-CA"


def test_html_language_metadata_is_used_when_recipe_language_is_missing() -> None:
    payload = payload_of(html_with(json.dumps(recipe(inLanguage=None)), lang="fr-CA"))
    assert payload.source_language == "fr-CA"


def test_french_ingredient_text_is_not_translated_or_normalized() -> None:
    payload = payload_of(
        json.dumps(
            recipe(
                name="Soupe fictive",
                recipeIngredient=["250 ml de lait", "1 c. à soupe de beurre"],
                inLanguage="fr-CA",
            )
        )
    )
    assert payload.recipe_ingredients == ("250 ml de lait", "1 c. à soupe de beurre")
    assert payload.source_language == "fr-CA"


def test_no_quantity_unit_or_canonical_ingredient_matching_occurs() -> None:
    payload = payload_of(
        json.dumps(recipe(recipeIngredient=["1 1/2 cups chopped tomatoes", "15 m olive oil"]))
    )
    assert payload.recipe_ingredients == ("1 1/2 cups chopped tomatoes", "15 m olive oil")
    assert not hasattr(payload, "canonical_ingredients")


def test_no_instructions_or_images_are_required_or_downloaded() -> None:
    result = extract_recipe_structured_data(
        json.dumps(recipe(recipeInstructions=[], image="https://example.com/image.jpg"))
    )
    assert result.status is AcquisitionStatus.SUCCESS
    assert result.payload is not None
    dumped = result.payload.model_dump()
    assert "recipeInstructions" not in dumped
    assert "image" not in dumped


def test_candidate_selection_prefers_canonical_url_match() -> None:
    first = recipe(name="First Complete", url="https://example.com/first", cookTime="PT1H")
    second = recipe(name="Matching Sparse", url="https://example.com/match", cookTime=None)
    payload = payload_of(json.dumps([first, second]), source_url="https://example.com/match")
    assert payload.title == "Matching Sparse"


def test_candidate_selection_prefers_completeness() -> None:
    sparse = recipe(name="Sparse", url="https://example.com/sparse", cookTime=None, recipeYield=None)
    complete = recipe(name="Complete", url="https://example.com/complete")
    payload = payload_of(json.dumps([sparse, complete]))
    assert payload.title == "Complete"


def test_candidate_selection_uses_document_order_as_final_tie_breaker() -> None:
    first = recipe(name="First Tie", url="https://example.com/one")
    second = recipe(name="Second Tie", url="https://example.com/two")
    payload = payload_of(json.dumps([first, second]))
    assert payload.title == "First Tie"


def test_warnings_serialize_deterministically_and_repeated_extraction_is_byte_identical() -> None:
    source = json.dumps(recipe(recipeIngredient=["1 cup beans", 3, ""]))
    first = extract_recipe_structured_data(source)
    second = extract_recipe_structured_data(source)
    assert first.warnings == second.warnings
    assert canonical_json(first) == canonical_json(second)


def test_extractor_import_performs_no_network_access(monkeypatch: pytest.MonkeyPatch) -> None:
    def deny(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("network access attempted")

    monkeypatch.setattr(urllib.request, "urlopen", deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    import app.acquisition.recipe_structured_data as module

    importlib.reload(module)


def test_extractor_execution_performs_no_network_access(monkeypatch: pytest.MonkeyPatch) -> None:
    def deny(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("network access attempted")

    monkeypatch.setattr(urllib.request, "urlopen", deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    result = extract_recipe_structured_data(json.dumps(recipe()))
    assert result.status is AcquisitionStatus.SUCCESS


def test_no_source_specific_logic_exists() -> None:
    source = (ROOT / "app" / "acquisition" / "recipe_structured_data.py").read_text(encoding="utf-8")
    lowered = source.casefold()
    assert "ricardo" not in lowered
    assert "maxi" not in lowered
    assert "super_c" not in lowered


def test_fixture_helper_reads_local_fixture_only() -> None:
    result = extract_recipe_structured_data_from_file(
        FIXTURE_DIR / "valid_single_recipe.html",
        source_url="https://example.com/recipes/fixture",
    )
    assert result.status is AcquisitionStatus.SUCCESS
    assert result.payload is not None
    assert result.payload.title == "Fixture Lentil Soup"
