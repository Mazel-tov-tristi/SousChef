"""Deterministic canonical ingredient dictionary and exact-alias matcher."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

Category = Literal["PROTEIN", "PRODUCE", "DAIRY", "PANTRY", "GRAIN", "SEASONING", "OTHER"]
MatchStatus = Literal["MATCHED", "NO_MATCH", "AMBIGUOUS", "INVALID"]
VALID_CATEGORIES = {"PROTEIN", "PRODUCE", "DAIRY", "PANTRY", "GRAIN", "SEASONING", "OTHER"}
DICTIONARY_PATH = Path(__file__).resolve().parents[1] / "data" / "reference" / "canonical_ingredients.json"
_APOSTROPHES = str.maketrans({"\u2018": "'", "\u2019": "'", "\u02bc": "'", "\uff07": "'"})


@dataclass(frozen=True)
class CanonicalIngredient:
    canonical_id: str
    canonical_name_en: str
    canonical_name_fr: str
    category: Category
    aliases: tuple[str, ...]
    excluded_aliases: tuple[str, ...]
    notes: str


@dataclass(frozen=True)
class CanonicalMatch:
    original_text: object
    normalized_text: str
    canonical_id: str | None
    canonical_name_en: str | None
    status: MatchStatus
    match_type: str | None
    confidence: float
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "original_text": self.original_text,
            "normalized_text": self.normalized_text,
            "canonical_id": self.canonical_id,
            "canonical_name_en": self.canonical_name_en,
            "status": self.status,
            "match_type": self.match_type,
            "confidence": self.confidence,
            "warnings": list(self.warnings),
        }


def normalize_ingredient_text(value: str) -> str:
    """Normalize text without removing ingredient descriptors or inferring variants."""
    if not isinstance(value, str):
        return ""
    value = unicodedata.normalize("NFC", value).translate(_APOSTROPHES).casefold()
    return re.sub(r"\s+", " ", value).strip()


def _from_dict(item: dict[str, object]) -> CanonicalIngredient:
    return CanonicalIngredient(
        canonical_id=str(item["canonical_id"]),
        canonical_name_en=str(item["canonical_name_en"]),
        canonical_name_fr=str(item["canonical_name_fr"]),
        category=item["category"],  # type: ignore[arg-type]
        aliases=tuple(str(value) for value in item["aliases"]),  # type: ignore[union-attr]
        excluded_aliases=tuple(str(value) for value in item["excluded_aliases"]),  # type: ignore[union-attr]
        notes=str(item["notes"]),
    )


def validate_canonical_ingredients(ingredients: tuple[CanonicalIngredient, ...]) -> None:
    if len(ingredients) != 20:
        raise ValueError("dictionary must contain exactly 20 canonical ingredients")
    if tuple(item.canonical_id for item in ingredients) != tuple(
        f"INGREDIENT_{number:03d}" for number in range(1, 21)
    ):
        raise ValueError("dictionary ordering and IDs must be deterministic")
    for field in ("canonical_id", "canonical_name_en", "canonical_name_fr"):
        values = [getattr(item, field) for item in ingredients]
        if len(values) != len(set(values)):
            raise ValueError(f"duplicate {field}")
    accepted: dict[str, str] = {}
    excluded: set[str] = set()
    for item in ingredients:
        if item.category not in VALID_CATEGORIES:
            raise ValueError(f"invalid category: {item.category}")
        normalized = [normalize_ingredient_text(alias) for alias in item.aliases]
        if not normalized or any(not alias for alias in normalized):
            raise ValueError(f"empty alias: {item.canonical_id}")
        if len(normalized) != len(set(normalized)):
            raise ValueError(f"duplicate alias within {item.canonical_id}")
        for alias in normalized:
            if alias in accepted:
                raise ValueError(f"alias collision: {alias}")
            accepted[alias] = item.canonical_id
        excluded.update(normalize_ingredient_text(alias) for alias in item.excluded_aliases)
    overlap = set(accepted) & excluded
    if overlap:
        raise ValueError(f"excluded aliases are accepted: {sorted(overlap)}")


def load_canonical_ingredients(path: Path = DICTIONARY_PATH) -> tuple[CanonicalIngredient, ...]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    ingredients = tuple(_from_dict(item) for item in payload["ingredients"])
    validate_canonical_ingredients(ingredients)
    return ingredients


def match_canonical_ingredient(
    value: str, ingredients: tuple[CanonicalIngredient, ...] | None = None
) -> CanonicalMatch:
    normalized = normalize_ingredient_text(value)
    if not isinstance(value, str) or not normalized:
        return CanonicalMatch(value, normalized, None, None, "INVALID", None, 0.0, ("empty_or_non_string_input",))
    dictionary = ingredients if ingredients is not None else load_canonical_ingredients()
    owners = [item for item in dictionary if normalized in {normalize_ingredient_text(a) for a in item.aliases}]
    if len(owners) > 1:
        return CanonicalMatch(value, normalized, None, None, "AMBIGUOUS", "EXACT_ALIAS", 0.0, ("alias_has_multiple_owners",))
    if not owners:
        return CanonicalMatch(value, normalized, None, None, "NO_MATCH", None, 0.0, ())
    owner = owners[0]
    return CanonicalMatch(value, normalized, owner.canonical_id, owner.canonical_name_en, "MATCHED", "EXACT_ALIAS", 1.0, ())
