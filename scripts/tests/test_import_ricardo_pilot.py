from __future__ import annotations

import importlib.util
import json
import socket
from pathlib import Path
from typing import Any

import pytest


SCRIPT_PATH = Path(__file__).resolve().parents[1] / "import_ricardo_pilot.py"
SPEC = importlib.util.spec_from_file_location("import_ricardo_pilot", SCRIPT_PATH)
assert SPEC and SPEC.loader
importer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(importer)


def html_with(*blocks: str) -> str:
    scripts = "".join(
        f'<script type="application/ld+json">{block}</script>' for block in blocks
    )
    return f"<html><head>{scripts}</head><body></body></html>"


def recipe(**overrides: Any) -> dict[str, Any]:
    value = {
        "@type": "Recipe",
        "name": "Raw Test Recipe",
        "recipeIngredient": ["30 ml (2 tbsp.) olive oil", "1 onion, chopped"],
    }
    value.update(overrides)
    return value


def row(recipe_id: str = "RICARDO_TEST") -> dict[str, str]:
    return {
        "recipe_id": recipe_id,
        "source": "RICARDO",
        "url": "https://example.test/recipe",
    }


def test_valid_json_ld_recipe_extraction() -> None:
    expected = recipe()
    actual = importer.extract_recipe_from_html(html_with(json.dumps(expected)))
    assert actual == expected


def test_recipe_object_inside_graph() -> None:
    expected = recipe()
    block = {"@context": "https://schema.org", "@graph": [{"@type": "WebPage"}, expected]}
    assert importer.extract_recipe_from_html(html_with(json.dumps(block))) == expected


def test_multiple_json_ld_blocks() -> None:
    expected = recipe()
    actual = importer.extract_recipe_from_html(
        html_with(json.dumps({"@type": "WebSite"}), json.dumps(expected))
    )
    assert actual == expected


def test_missing_optional_fields_are_null_and_ingredients_are_exact() -> None:
    source = recipe()
    output = importer.build_output(source, row(), "2026-08-01T00:00:00Z")
    assert output["ingredients"] == source["recipeIngredient"]
    assert output["description"] is None
    assert output["recipe_cuisine"] is None
    assert output["date_modified"] is None


def test_missing_required_name() -> None:
    with pytest.raises(importer.ImportFailure, match="missing required field.*name"):
        importer.build_output(recipe(name=""), row(), "2026-08-01T00:00:00Z")


def test_empty_ingredient_list() -> None:
    with pytest.raises(importer.ImportFailure, match="nonempty array"):
        importer.build_output(recipe(recipeIngredient=[]), row(), "2026-08-01T00:00:00Z")


def test_invalid_json_ld() -> None:
    with pytest.raises(importer.ImportFailure, match="no valid JSON-LD Recipe"):
        importer.extract_recipe_from_html(html_with("{not valid json"))


def test_network_timeout_handling(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = 0

    def timeout(*_args: Any, **_kwargs: Any) -> None:
        nonlocal calls
        calls += 1
        raise socket.timeout("timed out")

    monkeypatch.setattr(importer.urllib.request, "urlopen", timeout)
    with pytest.raises(importer.ImportFailure, match="after 3 attempts"):
        importer.fetch_html(
            "https://example.test/recipe", max_retries=2, sleep=lambda _seconds: None
        )
    assert calls == 3


def test_batch_continues_after_one_failure(tmp_path: Path) -> None:
    rows = [row("RICARDO_OK_1"), row("RICARDO_BAD"), row("RICARDO_OK_2")]

    def load(item: dict[str, str]) -> tuple[dict[str, Any], str]:
        if item["recipe_id"] == "RICARDO_BAD":
            raise importer.ImportFailure("expected failure")
        return recipe(name=item["recipe_id"]), "2026-08-01T00:00:00Z"

    output_dir = tmp_path / "outputs"
    summary = importer.run_batch(
        rows,
        load,
        output_dir=output_dir,
        summary_path=tmp_path / "summary.json",
        request_delay=0,
    )

    assert summary["total_requested"] == 3
    assert summary["total_successful"] == 2
    assert summary["total_failed"] == 1
    assert [path.name for path in sorted(output_dir.glob("*.json"))] == [
        "RICARDO_OK_1.json",
        "RICARDO_OK_2.json",
    ]


def test_offline_sample_mode_does_not_access_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sample = {
        "source_url": "https://example.test/sample",
        "retrieval_date": "2026-08-01",
        "recipe": recipe(keywords=""),
    }
    sample_path = tmp_path / "sample.json"
    sample_path.write_text(json.dumps(sample), encoding="utf-8")
    monkeypatch.setattr(
        importer,
        "fetch_html",
        lambda _url: pytest.fail("sample mode accessed the network"),
    )

    summary = importer.run_sample(
        sample_path=sample_path,
        output_dir=tmp_path / "outputs",
        summary_path=tmp_path / "summary.json",
    )
    output = json.loads(
        (tmp_path / "outputs" / "RICARDO_0002.json").read_text(encoding="utf-8")
    )

    assert summary["total_requested"] == 1
    assert summary["total_successful"] == 1
    assert output["keywords"] is None
    assert "recipeInstructions" not in output
    assert "image" not in output
