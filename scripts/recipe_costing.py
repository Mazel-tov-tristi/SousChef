"""Exact, deterministic recipe costing for the SousChef pilot."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from fractions import Fraction
from typing import Iterable

MONEY = Decimal("0.01")
RATIO = Decimal("0.000001")
UNIT_MAP = {"gram": "g", "millilitre": "ml", "unit": "unit", "g": "g", "ml": "ml"}
INGREDIENT_STATUSES = {
    "PANTRY_CHECK", "PANTRY_STATE_UNKNOWN", "COSTED", "NO_CANONICAL_MATCH", "NO_PRODUCT_MATCH", "VARIABLE_WEIGHT",
    "INCOMPATIBLE_UNIT", "MISSING_QUANTITY", "MISSING_PRICE", "OPTIONAL_EXCLUDED",
    "AMBIGUOUS_SOURCE", "INVALID",
}

PANTRY_STATUSES = {"PANTRY_CHECK", "PANTRY_STATE_UNKNOWN"}


def decimal_value(value: object) -> Decimal | None:
    """Convert JSON scalar quantities exactly, rejecting invalid/non-finite values."""
    if value is None or isinstance(value, bool):
        return None
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return result if result.is_finite() else None


def money(value: Decimal) -> str:
    return format(value.quantize(MONEY, rounding=ROUND_HALF_UP), ".2f")


def diagnostic(value: Decimal) -> str:
    return format(value.quantize(RATIO, rounding=ROUND_HALF_UP).normalize(), "f")


def ceiling_ratio(required: Decimal, package: Decimal) -> int:
    ratio = Fraction(required) / Fraction(package)
    return (ratio.numerator + ratio.denominator - 1) // ratio.denominator


def calculate_costs(required: object, package: object, price: object) -> tuple[int, Decimal, Decimal]:
    """Return package count and unrounded exact Decimal costs."""
    required_d, package_d, price_d = map(decimal_value, (required, package, price))
    if required_d is None or required_d <= 0:
        raise ValueError("required quantity must be positive")
    if package_d is None or package_d <= 0:
        raise ValueError("package quantity must be positive")
    if price_d is None or price_d <= 0:
        raise ValueError("price must be positive")
    packages = ceiling_ratio(required_d, package_d)
    return packages, required_d / package_d * price_d, Decimal(packages) * price_d


def units_compatible(recipe_unit: object, package_unit: object) -> bool:
    return UNIT_MAP.get(str(recipe_unit)) == UNIT_MAP.get(str(package_unit))


def _candidate(candidate: dict[str, object], required: Decimal, recipe_unit: str,
               retailer_id: str, canonical_id: str) -> dict[str, object]:
    row = {
        "pilot_product_id": candidate.get("pilot_product_id"),
        "price_observation_id": candidate.get("price_observation_id"),
        "eligible_for_costing": False,
        "package_costing_status": candidate.get("package_costing_status"),
        "compatible_unit": False,
        "packages_required": None,
        "consumed_cost": None,
        "purchase_cost": None,
        "selected": False,
        "rejection_reasons": [],
    }
    reasons: list[str] = row["rejection_reasons"]  # type: ignore[assignment]
    if candidate.get("retailer_id") != retailer_id:
        reasons.append("wrong_retailer")
    if candidate.get("canonical_id") != canonical_id:
        reasons.append("canonical_mismatch")
    status = candidate.get("package_costing_status")
    if status != "READY":
        reasons.append(str(status or "not_costing_ready").lower())
    package = decimal_value(candidate.get("normalized_package_quantity"))
    price = decimal_value(candidate.get("current_price"))
    package_unit = candidate.get("normalized_package_unit")
    compatible = units_compatible(recipe_unit, package_unit)
    row["compatible_unit"] = compatible
    if not compatible:
        reasons.append("incompatible_unit")
    if package is None or package <= 0:
        reasons.append("invalid_package_quantity")
    if price is None or price <= 0:
        reasons.append("missing_or_invalid_price")
    if reasons:
        return row
    packages, consumed, purchase = calculate_costs(required, package, price)
    row.update(eligible_for_costing=True, packages_required=packages,
               consumed_cost=money(consumed), purchase_cost=money(purchase),
               diagnostic_ratio=diagnostic(required / package))
    row["_sort"] = (purchase, consumed, str(candidate.get("pilot_product_id")))
    return row


def cost_ingredient(parsed: dict[str, object], canonical_id: str | None,
                    candidates: Iterable[dict[str, object]], retailer_id: str,
                    store_id: str, policy_by_id: dict[str, object] | None = None) -> dict[str, object]:
    """Cost one parsed line while retaining every considered product."""
    required = decimal_value(parsed.get("normalized_quantity_min"))
    recipe_unit = str(parsed.get("canonical_unit") or "")
    policy = (policy_by_id or {}).get(str(canonical_id))
    purchasing_policy = getattr(policy, "purchasing_policy", "NORMAL_PURCHASE")
    age_restricted = bool(getattr(policy, "age_restricted", False))
    canonical_name_en = getattr(policy, "canonical_name_en", None)
    canonical_name_fr = getattr(policy, "canonical_name_fr", None)
    canonical_category = getattr(policy, "canonical_category", None)
    pantry = purchasing_policy in {"AUTOMATIC_PANTRY_CHECK", "CONDITIONAL_PANTRY_CHECK"}
    result: dict[str, object] = {
        "recipe_id": parsed.get("recipe_id"), "line_index": parsed.get("line_index"),
        "original_text": parsed.get("original_text"), "canonical_id": canonical_id,
        "canonical_name_en": canonical_name_en, "canonical_name_fr": canonical_name_fr,
        "canonical_category": canonical_category,
        "retailer_id": retailer_id, "store_id": store_id,
        "required_quantity": format(required, "f") if required is not None else None,
        "required_unit": UNIT_MAP.get(recipe_unit), "selected_product_id": None,
        "price_observation_id": None, "package_quantity": None, "package_unit": None,
        "current_package_price": None, "packages_required": None,
        "consumed_cost": None, "purchase_cost": None,
        "ingredient_cost_status": "INVALID", "candidate_products": [],
        "warnings": list(parsed.get("warnings") or []), "optional": bool(parsed.get("optional")),
        "purchasing_policy": purchasing_policy,
        "pantry_state": "PANTRY_STATE_UNKNOWN" if pantry else "NOT_APPLICABLE",
        "pantry_check_required": pantry, "included_in_base_cost": not pantry,
        "age_restricted": age_restricted,
        "message": ("Verify that enough of this pantry staple is available." if purchasing_policy == "AUTOMATIC_PANTRY_CHECK" else
                    "Verify the available quantity. Add this item to the purchase list if stock is insufficient." if purchasing_policy == "CONDITIONAL_PANTRY_CHECK" else None),
    }
    if canonical_id is None:
        result["ingredient_cost_status"] = "NO_CANONICAL_MATCH"
        return result
    if pantry:
        result["ingredient_cost_status"] = ("PANTRY_CHECK" if purchasing_policy == "AUTOMATIC_PANTRY_CHECK"
                                            else "PANTRY_STATE_UNKNOWN")
        if purchasing_policy == "CONDITIONAL_PANTRY_CHECK":
            result["warnings"].append("pantry_state_unknown_cost_may_need_to_be_added")  # type: ignore[union-attr]
        if required is None:
            result["warnings"].append("pantry_quantity_unknown")  # type: ignore[union-attr]
        return result
    if parsed.get("status") in {"AMBIGUOUS", "INVALID"}:
        result["ingredient_cost_status"] = "MISSING_QUANTITY" if required is None else "AMBIGUOUS_SOURCE"
        return result
    if required is None or required <= 0 or not recipe_unit:
        result["ingredient_cost_status"] = "MISSING_QUANTITY"
        return result
    source_candidates = sorted(candidates, key=lambda c: str(c.get("pilot_product_id", "")))
    if not source_candidates:
        result["ingredient_cost_status"] = "NO_PRODUCT_MATCH"
        return result
    evaluated = [_candidate(c, required, recipe_unit, retailer_id, canonical_id) for c in source_candidates]
    ready = [c for c in evaluated if c["eligible_for_costing"]]
    if not ready:
        statuses = {c.get("package_costing_status") for c in evaluated}
        reasons = {reason for c in evaluated for reason in c["rejection_reasons"]}  # type: ignore[union-attr]
        if "VARIABLE_WEIGHT" in statuses:
            status = "VARIABLE_WEIGHT"
        elif "missing_or_invalid_price" in reasons:
            status = "MISSING_PRICE"
        elif "incompatible_unit" in reasons:
            status = "INCOMPATIBLE_UNIT"
        else:
            status = "NO_PRODUCT_MATCH"
        result.update(ingredient_cost_status=status, candidate_products=evaluated)
        return result
    selected = min(ready, key=lambda c: c["_sort"])
    selected["selected"] = True
    source = next(c for c in source_candidates if c.get("pilot_product_id") == selected["pilot_product_id"])
    for row in evaluated:
        row.pop("_sort", None)
        if not row["selected"] and row["eligible_for_costing"]:
            row["rejection_reasons"].append("higher_deterministic_selection_rank")  # type: ignore[union-attr]
    result.update(
        selected_product_id=source.get("pilot_product_id"),
        price_observation_id=source.get("price_observation_id"),
        package_quantity=str(source.get("normalized_package_quantity")),
        package_unit=source.get("normalized_package_unit"),
        current_package_price=money(decimal_value(source.get("current_price")) or Decimal(0)),
        packages_required=selected["packages_required"], consumed_cost=selected["consumed_cost"],
        purchase_cost=selected["purchase_cost"],
        ingredient_cost_status="OPTIONAL_EXCLUDED" if parsed.get("optional") else "COSTED",
        candidate_products=evaluated,
    )
    return result


def cost_recipe(recipe_id: str, ingredients: list[dict[str, object]],
                canonical_by_line: dict[tuple[str, int], str | None],
                product_mappings: list[dict[str, object]], retailer_id: str,
                store_id: str, serving_count: Decimal | None = None,
                policy_by_id: dict[str, object] | None = None) -> dict[str, object]:
    by_canonical: dict[str, list[dict[str, object]]] = defaultdict(list)
    for mapping in product_mappings:
        by_canonical[str(mapping.get("canonical_id"))].append(mapping)
    costs = [cost_ingredient(line, canonical_by_line.get((recipe_id, int(line["line_index"]))),
                             by_canonical.get(str(canonical_by_line.get((recipe_id, int(line["line_index"])))), []),
                             retailer_id, store_id, policy_by_id) for line in ingredients]
    required = [c for c in costs if not c["optional"]]
    optional = [c for c in costs if c["optional"]]
    costed = [c for c in required if c["ingredient_cost_status"] == "COSTED"]
    blockers = [c for c in required if c["ingredient_cost_status"] not in {"COSTED", *PANTRY_STATUSES}]
    automatic = [c for c in required if c["purchasing_policy"] == "AUTOMATIC_PANTRY_CHECK"]
    conditional = [c for c in required if c["purchasing_policy"] == "CONDITIONAL_PANTRY_CHECK"]
    restricted = [c for c in required if c["age_restricted"]]
    optional_costed = [c for c in optional if c["ingredient_cost_status"] == "OPTIONAL_EXCLUDED"]
    consumed = sum((Decimal(str(c["consumed_cost"])) for c in costed), Decimal(0))
    purchase = sum((Decimal(str(c["purchase_cost"])) for c in costed), Decimal(0))
    optional_consumed = sum((Decimal(str(c["consumed_cost"])) for c in optional_costed), Decimal(0))
    optional_purchase = sum((Decimal(str(c["purchase_cost"])) for c in optional_costed), Decimal(0))
    status = "COMPLETE" if not blockers else ("PARTIAL" if costed else "BLOCKED")
    safe_servings = serving_count is not None and serving_count > 0
    warnings = [] if safe_servings else ["serving_yield_not_a_clear_positive_numeric_count"]
    return {
        "recipe_id": recipe_id, "retailer_id": retailer_id, "store_id": store_id,
        "status": status, "required_ingredient_count": len(required),
        "costed_ingredient_count": len(costed), "blocked_ingredient_count": len(blockers),
        "optional_ingredient_count": len(optional),
        "automatic_pantry_check_count": len(automatic),
        "automatic_pantry_check_items": automatic,
        "conditional_pantry_check_count": len(conditional),
        "conditional_pantry_check_items": conditional,
        "age_restricted_ingredient_count": len(restricted),
        "age_restricted_items": restricted,
        "consumed_cost": money(consumed) if costed else None,
        "purchase_cost": money(purchase) if costed else None,
        "optional_consumed_cost": money(optional_consumed) if optional_costed else None,
        "optional_purchase_cost": money(optional_purchase) if optional_costed else None,
        "serving_count": format(serving_count, "f") if safe_servings else None,
        "consumed_cost_per_serving": money(consumed / serving_count) if safe_servings and costed else None,
        "purchase_cost_per_serving": money(purchase / serving_count) if safe_servings and costed else None,
        "ingredient_costs": costs,
        "blockers": [{"line_index": c["line_index"], "status": c["ingredient_cost_status"]} for c in blockers],
        "warnings": warnings,
    }
