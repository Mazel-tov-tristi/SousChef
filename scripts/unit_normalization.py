"""Deterministic quantity parsing and cooking-unit normalization for the pilot."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal


UnitCategory = Literal["MASS", "VOLUME", "COUNT"]
NormalizationStatus = Literal["SUPPORTED", "UNSUPPORTED_UNIT"]


@dataclass(frozen=True)
class UnitDefinition:
    category: UnitCategory
    canonical_unit: Literal["gram", "millilitre", "unit"]
    multiplier: Fraction


@dataclass(frozen=True)
class NormalizedMeasurement:
    original_quantity: str
    original_unit: str
    parsed_quantity: Fraction
    unit_category: UnitCategory | None
    canonical_unit: Literal["gram", "millilitre", "unit"] | None
    normalized_quantity: Fraction | None
    status: NormalizationStatus

    def to_dict(self) -> dict[str, str | int | float | None]:
        """Return the JSON-shaped representation used by pilot consumers."""
        return {
            "original_quantity": self.original_quantity,
            "original_unit": self.original_unit,
            "parsed_quantity": _json_number(self.parsed_quantity),
            "unit_category": self.unit_category,
            "canonical_unit": self.canonical_unit,
            "normalized_quantity": (
                _json_number(self.normalized_quantity)
                if self.normalized_quantity is not None
                else None
            ),
            "status": self.status,
        }


GRAM = UnitDefinition("MASS", "gram", Fraction(1))
KILOGRAM = UnitDefinition("MASS", "gram", Fraction(1000))
OUNCE = UnitDefinition("MASS", "gram", Fraction("28.349523125"))
POUND = UnitDefinition("MASS", "gram", Fraction("453.59237"))
MILLILITRE = UnitDefinition("VOLUME", "millilitre", Fraction(1))
LITRE = UnitDefinition("VOLUME", "millilitre", Fraction(1000))
TEASPOON = UnitDefinition("VOLUME", "millilitre", Fraction(5))
TABLESPOON = UnitDefinition("VOLUME", "millilitre", Fraction(15))
CUP = UnitDefinition("VOLUME", "millilitre", Fraction(250))
UNIT = UnitDefinition("COUNT", "unit", Fraction(1))


def _unit_key(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value).casefold()
    without_accents = "".join(
        character
        for character in normalized
        if not unicodedata.combining(character)
    )
    without_periods = without_accents.replace(".", "")
    return " ".join(without_periods.split())


def _aliases(definition: UnitDefinition, *values: str) -> dict[str, UnitDefinition]:
    return {_unit_key(value): definition for value in values}


UNIT_ALIASES: dict[str, UnitDefinition] = {
    **_aliases(GRAM, "g", "gram", "grams", "gramme", "grammes"),
    **_aliases(
        KILOGRAM, "kg", "kilogram", "kilograms", "kilogramme", "kilogrammes"
    ),
    **_aliases(OUNCE, "oz", "ounce", "ounces"),
    **_aliases(POUND, "lb", "lbs", "pound", "pounds", "livre", "livres"),
    **_aliases(MILLILITRE, "ml", "millilitre", "millilitres"),
    **_aliases(LITRE, "l", "litre", "litres"),
    **_aliases(
        TEASPOON,
        "tsp",
        "teaspoon",
        "teaspoons",
        "c. à thé",
        "cuillère à thé",
        "cuillères à thé",
    ),
    **_aliases(
        TABLESPOON,
        "tbsp",
        "tablespoon",
        "tablespoons",
        "c. à soupe",
        "cuillère à soupe",
        "cuillères à soupe",
    ),
    **_aliases(CUP, "cup", "cups", "tasse", "tasses"),
    **_aliases(
        UNIT,
        "unit",
        "units",
        "unité",
        "unités",
        "piece",
        "pieces",
        "pièce",
        "pièces",
    ),
}


_UNICODE_FRACTIONS = {"\u00bd": "1/2", "\u00bc": "1/4", "\u00be": "3/4"}
_QUANTITY_PATTERN = re.compile(
    r"(?:\d+(?:[.,]\d+)?|\d+/\d+)(?:\s+\d+/\d+)?|[\u00bd\u00bc\u00be]"
)


def parse_quantity(value: str) -> Fraction:
    """Parse a supported quantity into an exact rational number."""
    text = value
    for symbol, fraction in _UNICODE_FRACTIONS.items():
        text = text.replace(symbol, f" {fraction}")
    text = unicodedata.normalize("NFKC", text).strip()
    text = " ".join(text.split())
    if not text or not _QUANTITY_PATTERN.fullmatch(text):
        raise ValueError(f"invalid quantity: {value!r}")

    parts = text.replace(",", ".").split()
    try:
        return sum((Fraction(part) for part in parts), start=Fraction(0))
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError(f"invalid quantity: {value!r}") from exc


def normalize_unit(unit: str) -> UnitDefinition | None:
    """Resolve a complete unit expression; partial word matches are never used."""
    return UNIT_ALIASES.get(_unit_key(unit))


def normalize_measurement(quantity: str, unit: str) -> NormalizedMeasurement:
    parsed = parse_quantity(quantity)
    definition = normalize_unit(unit)
    if definition is None:
        return NormalizedMeasurement(
            quantity,
            unit,
            parsed,
            None,
            None,
            None,
            "UNSUPPORTED_UNIT",
        )
    return NormalizedMeasurement(
        quantity,
        unit,
        parsed,
        definition.category,
        definition.canonical_unit,
        parsed * definition.multiplier,
        "SUPPORTED",
    )


def _json_number(value: Fraction) -> int | float:
    return value.numerator if value.denominator == 1 else float(value)
