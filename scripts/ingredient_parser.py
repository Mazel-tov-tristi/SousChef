"""Deterministic parser for the Ricardo pilot's raw ingredient lines."""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from unit_normalization import normalize_measurement, normalize_unit, parse_quantity


ParseStatus = Literal["PARSED", "PARTIAL", "AMBIGUOUS", "UNSUPPORTED", "INVALID"]
Confidence = Literal["HIGH", "MEDIUM", "LOW"]

QUANTITY_ATOM = r"(?:\d+\s+\d+/\d+|\d+(?:[.,]\d+)?|\d+/\d+|[\u00bd\u00bc\u00be])"
LEADING_QUANTITY = re.compile(
    rf"^(?P<minimum>{QUANTITY_ATOM})(?:\s*(?P<separator>-|\u2013|or)\s*(?P<maximum>{QUANTITY_ATOM}))?(?=\s|$)",
    re.IGNORECASE,
)
PARENTHETICAL = re.compile(r"^\s*\((?P<content>[^()]*)\)\s*")
UNSUPPORTED_UNITS = {
    "bag",
    "bags",
    "bunch",
    "bunches",
    "can",
    "cans",
    "clove",
    "cloves",
    "package",
    "packages",
    "sprig",
    "sprigs",
    "stalk",
    "stalks",
}
PREPARATION_EXPRESSIONS = (
    "at room temperature",
    "finely chopped",
    "chopped",
    "diced",
    "minced",
    "peeled",
    "grated",
    "sliced",
    "drained",
    "rinsed",
    "softened",
    "melted",
)
OPTIONAL_EXPRESSIONS = ("optional", "to taste", "for serving", "for garnish")


@dataclass(frozen=True)
class ParsedIngredient:
    recipe_id: str
    line_index: int
    original_text: str
    quantity_text: str | None
    quantity_min: Fraction | None
    quantity_max: Fraction | None
    unit_text: str | None
    unit_category: Literal["MASS", "VOLUME", "COUNT"] | None
    canonical_unit: Literal["gram", "millilitre", "unit"] | None
    normalized_quantity_min: Fraction | None
    normalized_quantity_max: Fraction | None
    ingredient_text: str | None
    preparation_text: str | None
    optional: bool
    status: ParseStatus
    confidence: Confidence
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "recipe_id": self.recipe_id,
            "line_index": self.line_index,
            "original_text": self.original_text,
            "quantity_text": self.quantity_text,
            "quantity_min": _json_number(self.quantity_min),
            "quantity_max": _json_number(self.quantity_max),
            "unit_text": self.unit_text,
            "unit_category": self.unit_category,
            "canonical_unit": self.canonical_unit,
            "normalized_quantity_min": _json_number(self.normalized_quantity_min),
            "normalized_quantity_max": _json_number(self.normalized_quantity_max),
            "ingredient_text": self.ingredient_text,
            "preparation_text": self.preparation_text,
            "optional": self.optional,
            "status": self.status,
            "confidence": self.confidence,
            "warnings": list(self.warnings),
        }


def _json_number(value: Fraction | None) -> int | float | None:
    if value is None:
        return None
    return value.numerator if value.denominator == 1 else float(value)


def _consume_supported_unit(text: str) -> tuple[str | None, str]:
    tokens = list(re.finditer(r"\S+", text))
    for token_count in range(min(3, len(tokens)), 0, -1):
        end = tokens[token_count - 1].end()
        candidate = text[:end]
        if normalize_unit(candidate) is not None:
            return candidate, text[end:].lstrip()
    return None, text


def _remove_optional_expressions(text: str) -> tuple[str, bool]:
    optional = False
    result = text
    for expression in OPTIONAL_EXPRESSIONS:
        pattern = re.compile(
            rf"(?:\s*\(\s*{re.escape(expression)}\s*\)|(?:,|\bor\b|\bplus\b)?\s*{re.escape(expression)}\b)",
            re.IGNORECASE,
        )
        if pattern.search(result):
            optional = True
            result = pattern.sub("", result)
    return result.strip(" ,"), optional


def _split_preparation(text: str) -> tuple[str, str | None]:
    parts = [part.strip() for part in text.split(",")]
    ingredient_parts: list[str] = []
    preparation_parts: list[str] = []
    for part in parts:
        lowered = part.casefold()
        if ingredient_parts and any(expression in lowered for expression in PREPARATION_EXPRESSIONS):
            preparation_parts.append(part)
        else:
            ingredient_parts.append(part)
    ingredient = ", ".join(part for part in ingredient_parts if part).strip()
    preparation = ", ".join(part for part in preparation_parts if part).strip()
    return ingredient, preparation or None


def _invalid(recipe_id: str, line_index: int, original_text: str, warning: str) -> ParsedIngredient:
    return ParsedIngredient(
        recipe_id,
        line_index,
        original_text,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        False,
        "INVALID",
        "LOW",
        (warning,),
    )


def parse_ingredient_line(
    original_text: str, recipe_id: str = "", line_index: int = 0
) -> ParsedIngredient:
    """Parse one line without changing its source text."""
    if not isinstance(original_text, str) or not original_text.strip():
        return _invalid(recipe_id, line_index, original_text, "empty_line")

    warnings: list[str] = []
    working = original_text.strip()
    if working.startswith("\u00c2") and len(working) > 1 and working[1] in "\u00bd\u00bc\u00be":
        working = working[1:]
        warnings.append("encoding_artifact_removed")

    quantity_match = LEADING_QUANTITY.match(working)
    if quantity_match is None:
        optional_text, optional = _remove_optional_expressions(working)
        ingredient, preparation = _split_preparation(optional_text)
        return ParsedIngredient(
            recipe_id,
            line_index,
            original_text,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            ingredient or None,
            preparation,
            optional,
            "AMBIGUOUS",
            "LOW",
            ("missing_quantity",),
        )

    minimum_text = quantity_match.group("minimum")
    maximum_text = quantity_match.group("maximum") or minimum_text
    quantity_text = quantity_match.group(0).strip()
    try:
        quantity_min = parse_quantity(minimum_text)
        quantity_max = parse_quantity(maximum_text)
    except ValueError:
        return _invalid(recipe_id, line_index, original_text, "invalid_quantity")
    if quantity_min > quantity_max:
        quantity_min, quantity_max = quantity_max, quantity_min
        warnings.append("range_reordered")

    remainder = working[quantity_match.end() :].lstrip()
    unit_text, remainder_after_unit = _consume_supported_unit(remainder)
    unsupported_unit: str | None = None
    if unit_text is None:
        first_word = re.match(r"(?P<unit>[A-Za-z]+)\b", remainder)
        if first_word and first_word.group("unit").casefold() in UNSUPPORTED_UNITS:
            unsupported_unit = first_word.group("unit")
            unit_text = unsupported_unit
            remainder_after_unit = remainder[first_word.end() :].lstrip()
        else:
            remainder_after_unit = remainder

    parenthetical = PARENTHETICAL.match(remainder_after_unit)
    if parenthetical:
        content = parenthetical.group("content").strip()
        remainder_after_unit = remainder_after_unit[parenthetical.end() :]
        equivalent_parts = content.split("/", maxsplit=1)
        equivalent_valid = _is_measurement(content) or all(
            _is_measurement(part.strip()) for part in equivalent_parts
        )
        warnings.append(
            "parenthetical_equivalent_ignored"
            if equivalent_valid
            else f"unparsed_parenthetical:{content}"
        )

    optional_text, optional = _remove_optional_expressions(remainder_after_unit)
    ingredient, preparation = _split_preparation(optional_text)
    if not ingredient:
        warnings.append("missing_ingredient_text")

    if unsupported_unit is not None:
        status: ParseStatus = "UNSUPPORTED"
        confidence: Confidence = "MEDIUM"
        warnings.append(f"unsupported_unit:{unsupported_unit.casefold()}")
        category = canonical = None
        normalized_min = normalized_max = None
    else:
        effective_unit = unit_text or "unit"
        minimum = normalize_measurement(minimum_text, effective_unit)
        maximum = normalize_measurement(maximum_text, effective_unit)
        category = minimum.unit_category
        canonical = minimum.canonical_unit
        normalized_min = minimum.normalized_quantity
        normalized_max = maximum.normalized_quantity
        degrading_warnings = [
            warning
            for warning in warnings
            if warning != "parenthetical_equivalent_ignored"
        ]
        status = "PARTIAL" if degrading_warnings else "PARSED"
        confidence = "MEDIUM" if degrading_warnings else "HIGH"

    return ParsedIngredient(
        recipe_id,
        line_index,
        original_text,
        quantity_text,
        quantity_min,
        quantity_max,
        unit_text,
        category,
        canonical,
        normalized_min,
        normalized_max,
        ingredient or None,
        preparation,
        optional,
        status,
        confidence,
        tuple(warnings),
    )


def _is_measurement(text: str) -> bool:
    match = LEADING_QUANTITY.match(text)
    if match is None:
        return False
    remainder = text[match.end() :].strip()
    unit_text, trailing = _consume_supported_unit(remainder)
    return unit_text is not None and not trailing
