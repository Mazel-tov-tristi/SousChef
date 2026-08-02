"""Exact deterministic aggregation and package purchasing for P0.21."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from fractions import Fraction
from typing import Iterable

from recipe_costing import decimal_value, diagnostic, money, units_compatible

UNIT_MAP = {"gram": "g", "g": "g", "millilitre": "ml", "ml": "ml", "unit": "unit"}


def _quantity(value: object) -> str | None:
    number = decimal_value(value)
    return format(number, "f") if number is not None else None


def aggregate_requirements(scenario_id: str, retailer_id: str,
                           lines: Iterable[dict[str, object]],
                           canonical_by_line: dict[tuple[str, int], dict[str, object] | None],
                           policy_by_id: dict[str, object] | None = None,
                           ) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Aggregate compatible, known requirements and retain every source line."""
    groups: dict[tuple[str, str, str], list[dict[str, object]]] = defaultdict(list)
    optional: list[dict[str, object]] = []
    for line in sorted(lines, key=lambda x: (str(x.get("recipe_id")), int(x.get("line_index", -1)))):
        recipe_id, index = str(line.get("recipe_id")), int(line.get("line_index", -1))
        mapping = canonical_by_line.get((recipe_id, index)) or {}
        canonical_id = mapping.get("canonical_id")
        policy = (policy_by_id or {}).get(str(canonical_id))
        purchasing_policy = getattr(policy, "purchasing_policy", "NORMAL_PURCHASE")
        age_restricted = bool(getattr(policy, "age_restricted", False))
        pantry = purchasing_policy in {"AUTOMATIC_PANTRY_CHECK", "CONDITIONAL_PANTRY_CHECK"}
        unit = UNIT_MAP.get(str(line.get("canonical_unit") or ""))
        quantity = decimal_value(line.get("normalized_quantity_min"))
        source = {
            "recipe_id": recipe_id, "line_index": index,
            "original_text": line.get("original_text"), "canonical_id": canonical_id,
            "quantity": _quantity(line.get("normalized_quantity_min")), "unit": unit,
            "purchasing_policy": purchasing_policy, "age_restricted": age_restricted,
            "pantry_state": "PANTRY_STATE_UNKNOWN" if pantry else "NOT_APPLICABLE",
            "pantry_check_required": pantry, "included_in_base_cost": not pantry,
        }
        if line.get("optional"):
            optional.append({**source, "status": "OPTIONAL_EXCLUDED", "warnings": list(line.get("warnings") or [])})
            continue
        # Unknowns and invalid quantities receive a unique key and can never collapse together.
        identity = str(canonical_id) if canonical_id else f"UNKNOWN:{recipe_id}:{index}"
        dimension = unit or f"INVALID:{recipe_id}:{index}"
        groups[(identity, dimension, f"{recipe_id}:{index}" if not canonical_id else "")].append(
            {"line": line, "mapping": mapping, "source": source, "quantity": quantity, "unit": unit})

    aggregated: list[dict[str, object]] = []
    for _, rows in sorted(groups.items(), key=lambda pair: (str(pair[0][0]), str(pair[0][1]), pair[0][2])):
        first, mapping = rows[0], rows[0]["mapping"]
        quantities = [row["quantity"] for row in rows]
        canonical_id = mapping.get("canonical_id")
        policy = (policy_by_id or {}).get(str(canonical_id))
        purchasing_policy = getattr(policy, "purchasing_policy", "NORMAL_PURCHASE")
        age_restricted = bool(getattr(policy, "age_restricted", False))
        pantry = purchasing_policy in {"AUTOMATIC_PANTRY_CHECK", "CONDITIONAL_PANTRY_CHECK"}
        valid = canonical_id is not None and all(q is not None and q > 0 for q in quantities) and first["unit"] is not None
        warnings = sorted({w for row in rows for w in (row["line"].get("warnings") or [])})
        if canonical_id is None:
            status = "BLOCKED"
            warnings.append("no_canonical_match")
        elif not valid:
            status = "INVALID" if any(row["line"].get("status") == "INVALID" for row in rows) else "BLOCKED"
            warnings.append("missing_or_invalid_normalized_quantity_or_unit")
        else:
            status = "READY"
        total = sum((q for q in quantities if q is not None), Decimal(0)) if valid else None
        sources = [row["source"] for row in rows]
        aggregated.append({
            "scenario_id": scenario_id, "retailer_id": retailer_id,
            "canonical_id": canonical_id, "canonical_name_en": mapping.get("canonical_name_en"),
            "canonical_name_fr": mapping.get("canonical_name_fr"),
            "canonical_category": mapping.get("canonical_category"),
            "required_quantity": _quantity(total), "required_unit": first["unit"],
            "source_requirements": sources, "status": status,
            "purchasing_policy": purchasing_policy,
            "pantry_state": "PANTRY_STATE_UNKNOWN" if pantry else "NOT_APPLICABLE",
            "pantry_check_required": pantry, "included_in_base_cost": not pantry,
            "age_restricted": age_restricted,
            "message": ("Verify that enough of this pantry staple is available." if purchasing_policy == "AUTOMATIC_PANTRY_CHECK" else
                        "Verify the available quantity. Add this item to the purchase list if stock is insufficient." if purchasing_policy == "CONDITIONAL_PANTRY_CHECK" else None),
            "warnings": list(dict.fromkeys(warnings)),
        })
    return aggregated, optional


def _candidate(product: dict[str, object], required: Decimal, required_unit: str,
               retailer_id: str, canonical_id: str) -> dict[str, object]:
    reasons: list[str] = []
    if product.get("retailer_id") != retailer_id: reasons.append("wrong_retailer")
    if product.get("canonical_id") != canonical_id: reasons.append("canonical_mismatch")
    status = product.get("package_costing_status")
    if status != "READY": reasons.append(str(status or "not_costing_ready").lower())
    package = decimal_value(product.get("normalized_package_quantity"))
    price = decimal_value(product.get("current_price"))
    compatible = units_compatible(required_unit, product.get("normalized_package_unit"))
    if not compatible: reasons.append("incompatible_unit")
    if package is None or package <= 0: reasons.append("invalid_package_quantity")
    if price is None or price <= 0: reasons.append("missing_or_invalid_price")
    row = {
        "pilot_product_id": product.get("pilot_product_id"),
        "price_observation_id": product.get("price_observation_id"),
        "package_costing_status": status, "eligible_for_purchase": not reasons,
        "compatible_unit": compatible, "package_count": None, "purchased_quantity": None,
        "leftover_quantity": None, "purchase_cost": None, "proportional_consumed_cost": None,
        "selected": False, "rejection_reasons": reasons,
    }
    if not reasons:
        count_fraction = Fraction(required) / Fraction(package)
        count = (count_fraction.numerator + count_fraction.denominator - 1) // count_fraction.denominator
        purchased, leftover, cost = Decimal(count) * package, Decimal(count) * package - required, Decimal(count) * price
        consumed = required / package * price
        row.update(package_count=count, purchased_quantity=_quantity(purchased), leftover_quantity=_quantity(leftover),
                   purchase_cost=money(cost), proportional_consumed_cost=money(consumed),
                   diagnostic_ratio=diagnostic(required / package),
                   _sort=(cost, leftover, consumed, str(product.get("pilot_product_id"))))
    return row


def select_purchase(requirement: dict[str, object], products: Iterable[dict[str, object]],
                    store_id: str) -> dict[str, object]:
    """Select fixed packages after aggregation and preserve rejected alternatives."""
    base = {
        "scenario_id": requirement.get("scenario_id"), "retailer_id": requirement.get("retailer_id"),
        "store_id": store_id, "canonical_id": requirement.get("canonical_id"),
        "canonical_name_en": requirement.get("canonical_name_en"),
        "canonical_name_fr": requirement.get("canonical_name_fr"),
        "required_quantity": requirement.get("required_quantity"), "required_unit": requirement.get("required_unit"),
        "selected_product_id": None, "price_observation_id": None,
        "package_quantity": None, "package_unit": None, "package_count": None,
        "purchased_quantity": None, "leftover_quantity": None, "package_price": None,
        "purchase_cost": None, "purchase_status": "INVALID", "candidate_products": [],
        "source_requirements": requirement.get("source_requirements", []), "warnings": list(requirement.get("warnings") or []),
        "purchasing_policy": requirement.get("purchasing_policy", "NORMAL_PURCHASE"),
        "pantry_state": requirement.get("pantry_state", "NOT_APPLICABLE"),
        "pantry_check_required": requirement.get("pantry_check_required", False),
        "included_in_base_cost": requirement.get("included_in_base_cost", True),
        "age_restricted": requirement.get("age_restricted", False), "message": requirement.get("message"),
    }
    if requirement.get("purchasing_policy") in {"AUTOMATIC_PANTRY_CHECK", "CONDITIONAL_PANTRY_CHECK"}:
        base["purchase_status"] = ("PANTRY_CHECK" if requirement.get("purchasing_policy") == "AUTOMATIC_PANTRY_CHECK"
                                   else "PANTRY_STATE_UNKNOWN")
        return base
    required = decimal_value(requirement.get("required_quantity"))
    canonical_id = requirement.get("canonical_id")
    if canonical_id is None:
        base["purchase_status"] = "NO_PRODUCT"
        return base
    if required is None or required <= 0 or not requirement.get("required_unit"):
        base["purchase_status"] = "MISSING_QUANTITY"
        return base
    candidates = sorted(products, key=lambda x: str(x.get("pilot_product_id", "")))
    if not candidates:
        base["purchase_status"] = "NO_PRODUCT"
        return base
    evaluated = [_candidate(p, required, str(requirement["required_unit"]), str(requirement["retailer_id"]), str(canonical_id)) for p in candidates]
    ready = [row for row in evaluated if row["eligible_for_purchase"]]
    if not ready:
        statuses = {row["package_costing_status"] for row in evaluated}
        reasons = {reason for row in evaluated for reason in row["rejection_reasons"]}
        base["purchase_status"] = ("VARIABLE_WEIGHT" if "VARIABLE_WEIGHT" in statuses else
                                   "MISSING_PRICE" if "missing_or_invalid_price" in reasons else
                                   "INCOMPATIBLE_UNIT" if "incompatible_unit" in reasons else "NO_PRODUCT")
        base["candidate_products"] = evaluated
        return base
    selected = min(ready, key=lambda row: row["_sort"])
    selected["selected"] = True
    source = next(p for p in candidates if p.get("pilot_product_id") == selected["pilot_product_id"])
    for row in evaluated:
        row.pop("_sort", None)
        if row["eligible_for_purchase"] and not row["selected"]:
            row["rejection_reasons"].append("higher_deterministic_selection_rank")
    base.update(selected_product_id=source.get("pilot_product_id"), price_observation_id=source.get("price_observation_id"),
                package_quantity=_quantity(source.get("normalized_package_quantity")), package_unit=source.get("normalized_package_unit"),
                package_count=selected["package_count"], purchased_quantity=selected["purchased_quantity"],
                leftover_quantity=selected["leftover_quantity"], package_price=money(decimal_value(source.get("current_price")) or Decimal(0)),
                purchase_cost=selected["purchase_cost"], purchase_status="PURCHASABLE", candidate_products=evaluated)
    return base


def compare_isolated(purchases: list[dict[str, object]], isolated_by_line: dict[tuple[str, int], dict[str, object]]) -> dict[str, object]:
    """Compare only whole aggregated groups with equivalent safely costed source lines."""
    comparable: list[tuple[dict[str, object], list[dict[str, object]]]] = []
    included_sources = sum((len(p["source_requirements"]) for p in purchases), 0)
    for purchase in purchases:
        isolated = [isolated_by_line.get((str(s["recipe_id"]), int(s["line_index"]))) for s in purchase["source_requirements"]]
        if purchase["purchase_status"] == "PURCHASABLE" and all(row and row.get("ingredient_cost_status") == "COSTED" for row in isolated):
            comparable.append((purchase, isolated))  # type: ignore[arg-type]
    count = sum(len(rows) for _, rows in comparable)
    if not comparable:
        status = "NOT_COMPARABLE"
        isolated_total = merged_total = savings = None
    else:
        isolated_value = sum((Decimal(str(row["purchase_cost"])) for _, rows in comparable for row in rows), Decimal(0))
        merged_value = sum((Decimal(str(p["purchase_cost"])) for p, _ in comparable), Decimal(0))
        isolated_total, merged_total, savings = money(isolated_value), money(merged_value), money(isolated_value - merged_value)
        status = "COMPLETE" if count == included_sources else "PARTIAL"
    warnings = [] if status == "COMPLETE" else ["comparison_excludes_blocked_or_non_equivalent_requirements"]
    return {"comparison_status": status, "comparable_requirement_count": count,
            "isolated_recipe_purchase_cost_sum": isolated_total, "merged_shopping_purchase_cost": merged_total,
            "known_purchase_savings": savings, "comparison_warnings": warnings}
