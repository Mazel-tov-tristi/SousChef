from __future__ import annotations

import sys
from fractions import Fraction
from pathlib import Path

import pytest


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS_DIR))

from unit_normalization import (  # noqa: E402
    normalize_measurement,
    normalize_unit,
    parse_quantity,
)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("1", Fraction(1)),
        ("1.5", Fraction(3, 2)),
        ("1,5", Fraction(3, 2)),
        ("1/2", Fraction(1, 2)),
        ("1 1/2", Fraction(3, 2)),
        ("1\u00bd", Fraction(3, 2)),
        ("\u00bd", Fraction(1, 2)),
        ("\u00bc", Fraction(1, 4)),
        ("\u00be", Fraction(3, 4)),
    ],
)
def test_parse_quantity(source: str, expected: Fraction) -> None:
    assert parse_quantity(source) == expected


@pytest.mark.parametrize(
    ("quantity", "unit", "expected"),
    [
        ("2", "kg", Fraction(2000)),
        ("1", "lb", Fraction("453.59237")),
        ("1", "l", Fraction(1000)),
        ("2", "tsp", Fraction(10)),
        ("2", "tbsp", Fraction(30)),
        ("1 1/2", "cups", Fraction(375)),
    ],
)
def test_conversions(quantity: str, unit: str, expected: Fraction) -> None:
    result = normalize_measurement(quantity, unit)
    assert result.status == "SUPPORTED"
    assert result.normalized_quantity == expected


@pytest.mark.parametrize(
    "unit",
    ["grammes", "kilogramme", "livres", "c. à thé", "cuillères à soupe", "tasses", "pièces"],
)
def test_french_unit_variants(unit: str) -> None:
    assert normalize_unit(unit) is not None


@pytest.mark.parametrize(
    "unit",
    ["grams", "kilograms", "ounces", "pounds", "teaspoons", "tablespoons", "cups", "pieces"],
)
def test_english_unit_variants(unit: str) -> None:
    assert normalize_unit(unit) is not None


def test_uppercase_and_whitespace() -> None:
    assert normalize_unit("  CUILLÈRES   À   THÉ  ") == normalize_unit("teaspoon")


@pytest.mark.parametrize("unit", ["tsp.", "tbsp.", "c. à thé."])
def test_periods_in_abbreviations(unit: str) -> None:
    assert normalize_unit(unit) is not None


def test_unsupported_unit_is_explicit() -> None:
    result = normalize_measurement("1", "pincée")
    assert result.status == "UNSUPPORTED_UNIT"
    assert result.unit_category is None
    assert result.canonical_unit is None
    assert result.normalized_quantity is None


@pytest.mark.parametrize("quantity", ["", "one", "1 2", "1/0", "1/2 cup"])
def test_invalid_quantity(quantity: str) -> None:
    with pytest.raises(ValueError, match="invalid quantity"):
        parse_quantity(quantity)


@pytest.mark.parametrize("unit", ["flour", "literally", "cupboard", "gramsized"])
def test_no_partial_word_match(unit: str) -> None:
    assert normalize_unit(unit) is None


def test_deterministic_repeated_calls() -> None:
    first = normalize_measurement("1,5", " Tasses. ")
    assert all(normalize_measurement("1,5", " Tasses. ") == first for _ in range(20))


def test_json_shape_uses_numbers() -> None:
    assert normalize_measurement("1 1/2", "tasses").to_dict() == {
        "original_quantity": "1 1/2",
        "original_unit": "tasses",
        "parsed_quantity": 1.5,
        "unit_category": "VOLUME",
        "canonical_unit": "millilitre",
        "normalized_quantity": 375,
        "status": "SUPPORTED",
    }
