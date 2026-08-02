"""Data-driven purchasing policy for canonical ingredients."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
POLICY_PATH = ROOT / "data/reference/pantry_policy.json"
CANONICAL_PATH = ROOT / "data/reference/canonical_ingredients.json"
AUTOMATIC = "AUTOMATIC_PANTRY_CHECK"
CONDITIONAL = "CONDITIONAL_PANTRY_CHECK"
NORMAL = "NORMAL_PURCHASE"
PURCHASING_POLICIES = {AUTOMATIC, CONDITIONAL, NORMAL}
PANTRY_STATES = {"NOT_APPLICABLE", "PANTRY_STATE_UNKNOWN", "PANTRY_AVAILABLE", "PURCHASE_REQUIRED"}


@dataclass(frozen=True)
class PurchasingPolicy:
    canonical_id: str
    canonical_name_en: str
    canonical_name_fr: str
    canonical_category: str
    purchasing_policy: str
    age_restricted: bool


def load_pantry_policy(path: Path = POLICY_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_canonical_ingredients(path: Path = CANONICAL_PATH) -> list[dict[str, Any]]:
    return sorted(json.loads(path.read_text(encoding="utf-8"))["ingredients"], key=lambda row: row["canonical_id"])


def _assignments(policy: dict[str, Any], canonical: list[dict[str, Any]]) -> dict[str, str]:
    assignments: dict[str, str] = {}
    groups = (
        (AUTOMATIC, "automatic_pantry_check"),
        (CONDITIONAL, "conditional_pantry_check"),
        (NORMAL, "normal_purchase"),
    )
    for value, key in groups:
        section = policy[key]
        categories = set(section.get("canonical_categories", []))
        ids = set(section.get("canonical_ids", []))
        for row in canonical:
            if row["canonical_id"] in ids or row["category"] in categories:
                previous = assignments.get(row["canonical_id"])
                if previous is not None and previous != value:
                    raise ValueError(f"{row['canonical_id']} belongs to multiple purchasing groups")
                assignments[row["canonical_id"]] = value
    return assignments


def validate_pantry_policy(policy: dict[str, Any] | None = None,
                           canonical: list[dict[str, Any]] | None = None) -> dict[str, PurchasingPolicy]:
    policy = policy or load_pantry_policy()
    canonical = canonical or load_canonical_ingredients()
    known = {row["canonical_id"] for row in canonical}
    configured = {
        item for key in ("automatic_pantry_check", "conditional_pantry_check", "normal_purchase", "age_restricted")
        for item in policy[key].get("canonical_ids", [])
    }
    unknown = sorted(configured - known)
    if unknown:
        raise ValueError(f"unknown canonical IDs: {', '.join(unknown)}")
    assignments = _assignments(policy, canonical)
    missing = sorted(known - set(assignments))
    if missing:
        raise ValueError(f"canonical IDs without purchasing policy: {', '.join(missing)}")
    restricted = set(policy["age_restricted"]["canonical_ids"])
    result = {
        row["canonical_id"]: PurchasingPolicy(
            canonical_id=row["canonical_id"], canonical_name_en=row["canonical_name_en"],
            canonical_name_fr=row["canonical_name_fr"], canonical_category=row["category"],
            purchasing_policy=assignments[row["canonical_id"]], age_restricted=row["canonical_id"] in restricted,
        ) for row in canonical
    }
    wine = next((row for row in result.values() if row.canonical_name_en == "red wine"), None)
    if wine is None or wine.purchasing_policy != NORMAL or not wine.age_restricted:
        raise ValueError("red wine must be NORMAL_PURCHASE and age restricted")
    return result


def classify_purchasing_policy(canonical_id: str) -> str:
    try:
        return validate_pantry_policy()[canonical_id].purchasing_policy
    except KeyError as exc:
        raise ValueError(f"unknown canonical ID: {canonical_id}") from exc


def is_age_restricted(canonical_id: str) -> bool:
    try:
        return validate_pantry_policy()[canonical_id].age_restricted
    except KeyError as exc:
        raise ValueError(f"unknown canonical ID: {canonical_id}") from exc


def policy_record(canonical_id: str) -> PurchasingPolicy:
    try:
        return validate_pantry_policy()[canonical_id]
    except KeyError as exc:
        raise ValueError(f"unknown canonical ID: {canonical_id}") from exc
