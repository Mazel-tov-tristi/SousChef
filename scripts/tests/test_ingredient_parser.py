from __future__ import annotations

import sys
from fractions import Fraction
from pathlib import Path

import pytest


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS_DIR))

from ingredient_parser import parse_ingredient_line  # noqa: E402
from parse_pilot_ingredients import parse_recipe  # noqa: E402


@pytest.mark.parametrize(
    ("line", "category", "canonical", "normalized"),
    [
        ("500 g ground beef", "MASS", "gram", Fraction(500)),
        ("30 ml olive oil", "VOLUME", "millilitre", Fraction(30)),
        ("2 onions", "COUNT", "unit", Fraction(2)),
        ("1.5 kg potatoes", "MASS", "gram", Fraction(1500)),
        ("1,5 l water", "VOLUME", "millilitre", Fraction(1500)),
        ("1/2 cup milk", "VOLUME", "millilitre", Fraction(125)),
        ("1 1/2 cups flour", "VOLUME", "millilitre", Fraction(375)),
        ("\u00bd tsp salt", "VOLUME", "millilitre", Fraction("2.5")),
    ],
)
def test_measurements(
    line: str, category: str, canonical: str, normalized: Fraction
) -> None:
    result = parse_ingredient_line(line)
    assert result.status == "PARSED"
    assert result.unit_category == category
    assert result.canonical_unit == canonical
    assert result.normalized_quantity_min == normalized


def test_parenthetical_equivalent_uses_primary_measurement() -> None:
    result = parse_ingredient_line("30 ml (2 tbsp.) vegetable oil")
    assert result.normalized_quantity_min == 30
    assert result.ingredient_text == "vegetable oil"
    assert result.status == "PARSED"
    assert result.warnings == ("parenthetical_equivalent_ignored",)


def test_quantity_range() -> None:
    result = parse_ingredient_line("2-3 onions")
    assert result.quantity_min == 2
    assert result.quantity_max == 3
    assert result.normalized_quantity_min == 2
    assert result.normalized_quantity_max == 3


def test_quantity_using_or_with_unsupported_descriptor() -> None:
    result = parse_ingredient_line("2 or 3 cloves garlic")
    assert result.quantity_min == 2
    assert result.quantity_max == 3
    assert result.status == "UNSUPPORTED"
    assert result.ingredient_text == "garlic"


def test_quantity_without_unit() -> None:
    result = parse_ingredient_line("3 eggs")
    assert result.unit_text is None
    assert result.canonical_unit == "unit"


def test_preparation_suffix() -> None:
    result = parse_ingredient_line("1 onion, finely chopped")
    assert result.ingredient_text == "onion"
    assert result.preparation_text == "finely chopped"


def test_optional_ingredient() -> None:
    result = parse_ingredient_line("1 egg (optional)")
    assert result.optional is True
    assert result.ingredient_text == "egg"


def test_to_taste_without_quantity() -> None:
    result = parse_ingredient_line("salt and pepper to taste")
    assert result.optional is True
    assert result.status == "AMBIGUOUS"
    assert result.ingredient_text == "salt and pepper"


def test_unsupported_packaging_unit() -> None:
    result = parse_ingredient_line("1 can tomatoes")
    assert result.status == "UNSUPPORTED"
    assert result.unit_text == "can"
    assert result.normalized_quantity_min is None


def test_empty_line() -> None:
    assert parse_ingredient_line(" ").status == "INVALID"


def test_missing_quantity() -> None:
    result = parse_ingredient_line("Salt and pepper")
    assert result.quantity_text is None
    assert result.status == "AMBIGUOUS"


def test_ambiguous_expression() -> None:
    result = parse_ingredient_line("about two onions")
    assert result.status == "AMBIGUOUS"
    assert "missing_quantity" in result.warnings


def test_original_text_preservation() -> None:
    source = "  1\tonion, chopped  "
    assert parse_ingredient_line(source, "R", 7).original_text == source


def test_partial_word_protection() -> None:
    result = parse_ingredient_line("1 cupboard rice")
    assert result.unit_text is None
    assert result.ingredient_text == "cupboard rice"
    assert result.canonical_unit == "unit"


def test_deterministic_output() -> None:
    source = "1 1/2 cups flour, sifted"
    first = parse_ingredient_line(source, "R", 1).to_dict()
    assert all(parse_ingredient_line(source, "R", 1).to_dict() == first for _ in range(20))


def test_batch_continues_after_one_bad_line() -> None:
    recipe = {"recipe_id": "R", "ingredients": ["1 egg", "2 onions", "3 lemons"]}

    def fail_on_second(line: str, recipe_id: str, line_index: int):
        if line_index == 1:
            raise RuntimeError("expected test failure")
        return parse_ingredient_line(line, recipe_id, line_index)

    results = parse_recipe(recipe, fail_on_second)
    assert [result.status for result in results] == ["PARSED", "INVALID", "PARSED"]
    assert results[1].original_text == "2 onions"


def test_all_134_pilot_lines_remain_represented() -> None:
    recipe_dir = SCRIPTS_DIR.parent / "data" / "pilots" / "imported_recipes"
    import json

    results = []
    for path in sorted(recipe_dir.glob("*.json")):
        recipe = json.loads(path.read_text(encoding="utf-8"))
        results.extend(parse_recipe(recipe))
    assert len(results) == 134
    assert all(result.original_text for result in results)
