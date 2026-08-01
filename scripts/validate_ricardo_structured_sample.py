"""Validate the sanitized Ricardo JSON-LD parser fixture."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


SAMPLE_PATH = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "pilots"
    / "ricardo_recipe_sample.json"
)


def find_recipes(value: Any) -> list[dict[str, Any]]:
    """Return every object whose @type includes Recipe."""
    found: list[dict[str, Any]] = []
    if isinstance(value, dict):
        object_type = value.get("@type")
        if object_type == "Recipe" or (
            isinstance(object_type, list) and "Recipe" in object_type
        ):
            found.append(value)
        for child in value.values():
            found.extend(find_recipes(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(find_recipes(child))
    return found


def require_nonempty_string(container: dict[str, Any], key: str) -> None:
    value = container.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be a nonempty string")


def validate() -> None:
    with SAMPLE_PATH.open(encoding="utf-8") as sample_file:
        sample = json.load(sample_file)

    if not isinstance(sample, dict):
        raise ValueError("sample root must be a JSON object")

    require_nonempty_string(sample, "source_url")
    require_nonempty_string(sample, "retrieval_date")

    recipes = find_recipes(sample)
    if len(recipes) != 1:
        raise ValueError(f"sample must contain exactly one Recipe object; found {len(recipes)}")

    recipe = recipes[0]
    require_nonempty_string(recipe, "name")
    ingredients = recipe.get("recipeIngredient")
    if not isinstance(ingredients, list) or not ingredients:
        raise ValueError("recipeIngredient must be a nonempty list")


if __name__ == "__main__":
    validate()
    print(f"PASS: {SAMPLE_PATH} contains one valid Recipe sample")
