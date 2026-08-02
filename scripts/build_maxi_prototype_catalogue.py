"""Build the PT2 offline Maxi prototype catalogue and credibility audit."""

from __future__ import annotations

import json
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE_PATH = ROOT / "data/pilots/maxi_prototype_catalogue.json"
AUDIT_PATH = ROOT / "data/pilots/maxi_prototype_catalogue_audit.json"
DOC_PATH = ROOT / "docs/maxi_prototype_catalogue.md"

NON_BLOCKING_STATUSES = {"COSTED", "OPTIONAL_EXCLUDED", "PANTRY_CHECK", "PANTRY_STATE_UNKNOWN"}


def load(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def render(payload: dict[str, object]) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def money_cents(value: object) -> int | None:
    if value is None:
        return None
    try:
        cents = Decimal(str(value)) * Decimal("100")
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"invalid money value: {value!r}") from exc
    if cents != cents.to_integral_value():
        raise ValueError(f"money value is not exact cents: {value!r}")
    return int(cents)


def _source_ids(rows: Iterable[dict[str, object]], key: str) -> set[str]:
    return {str(row[key]) for row in rows}


def _blockers(result: dict[str, object]) -> list[dict[str, object]]:
    blockers = []
    for item in result["ingredient_costs"]:  # type: ignore[index]
        if item["optional"] or item["ingredient_cost_status"] in NON_BLOCKING_STATUSES:  # type: ignore[index]
            continue
        blockers.append({
            "line_index": item["line_index"],
            "original_text": item["original_text"],
            "canonical_id": item["canonical_id"],
            "canonical_name_en": item["canonical_name_en"],
            "status": item["ingredient_cost_status"],
            "required_quantity": item["required_quantity"],
            "required_unit": item["required_unit"],
            "message": item["message"],
        })
    return blockers


def _recipe_score(result: dict[str, object]) -> tuple[int, int, str]:
    ingredient_costs = result["ingredient_costs"]  # type: ignore[index]
    costed = sum(item["ingredient_cost_status"] == "COSTED" and not item["optional"] for item in ingredient_costs)  # type: ignore[index]
    blockers = len(_blockers(result))
    return (-costed, blockers, str(result["recipe_id"]))


def select_prototype_subset(recipe_results: list[dict[str, object]]) -> list[dict[str, object]]:
    ranked = sorted(recipe_results, key=_recipe_score)
    with_costed = [
        result for result in ranked
        if any(item["ingredient_cost_status"] == "COSTED" and not item["optional"] for item in result["ingredient_costs"])  # type: ignore[index]
    ]
    return (with_costed or ranked)[:1]


def build_catalogue() -> dict[str, object]:
    product_payload = load(ROOT / "data/products/maxi_pilot_products.json")
    price_payload = load(ROOT / "data/prices/maxi_pilot_prices.json")
    mapping_payload = load(ROOT / "data/pilots/maxi_ingredient_product_mappings.json")
    costs_payload = load(ROOT / "data/pilots/maxi_recipe_costs.json")

    products = product_payload["products"]  # type: ignore[index]
    prices = price_payload["price_observations"]  # type: ignore[index]
    mappings = mapping_payload["mappings"]  # type: ignore[index]
    recipe_results = costs_payload["recipe_results"]  # type: ignore[index]
    price_by_product = {row["pilot_product_id"]: row for row in prices}  # type: ignore[index]
    mapping_by_product = {row["pilot_product_id"]: row for row in mappings}  # type: ignore[index]

    catalogue_rows = []
    for product in products:  # type: ignore[assignment]
        product_id = str(product["pilot_product_id"])
        price = price_by_product[product_id]
        mapping = mapping_by_product[product_id]
        catalogue_rows.append({
            "pilot_product_id": product_id,
            "canonical_id": product["canonical_id"],
            "canonical_name_en": mapping["canonical_name_en"],
            "retailer_product_name": product["retailer_product_name"],
            "brand": product["brand"],
            "retailer_id": product["retailer_id"],
            "store_id": product["store_id"],
            "price_observation_id": price["price_observation_id"],
            "currency": price["currency"],
            "current_price_cents": money_cents(price["current_price"]),
            "regular_price_cents": money_cents(price["regular_price"]),
            "member_price_cents": money_cents(price["member_price"]),
            "promotion_active": price["promotion_active"],
            "promotion_description": price["promotion_description"],
            "package_quantity": product["package_quantity"],
            "package_unit": product["package_unit"],
            "package_description": product["package_description"],
            "normalized_package_quantity": product["normalized_package_quantity"],
            "normalized_package_unit": product["normalized_package_unit"],
            "variable_weight": mapping["package_costing_status"] == "VARIABLE_WEIGHT",
            "eligible_for_costing": mapping["eligible_for_costing"],
            "package_costing_status": mapping["package_costing_status"],
            "package_costing_reason": mapping["package_costing_reason"],
            "observed_at": price["observed_at"],
            "source_url": price["source_url"],
            "source_type": price["source_type"],
            "collection_method": price["collection_method"],
            "confidence": price["confidence"],
            "provenance": {
                "source_dataset_versions": {
                    "products": product_payload["dataset_version"],
                    "prices": price_payload["dataset_version"],
                    "mappings": mapping_payload["mapping_version"],
                    "recipe_costs": costs_payload["costing_version"],
                },
                "retailer_product_id": product["retailer_product_id"],
                "image_url": product["image_url"],
                "notes": product["notes"],
            },
        })

    subset = []
    for result in select_prototype_subset(list(recipe_results)):  # type: ignore[arg-type]
        blockers = _blockers(result)
        status_counts = Counter(item["ingredient_cost_status"] for item in result["ingredient_costs"])  # type: ignore[index]
        subset.append({
            "recipe_id": result["recipe_id"],
            "recipe_name": result["recipe_name"],
            "recipe_status": result["status"],
            "costed_ingredient_count": result["costed_ingredient_count"],
            "blocked_ingredient_count": result["blocked_ingredient_count"],
            "automatic_pantry_check_count": result["automatic_pantry_check_count"],
            "conditional_pantry_check_count": result["conditional_pantry_check_count"],
            "consumed_cost_cents": money_cents(result["consumed_cost"]),
            "purchase_cost_cents": money_cents(result["purchase_cost"]),
            "status_frequency": dict(sorted(status_counts.items())),
            "explicit_blockers": blockers,
        })

    complete_count = sum(result["status"] == "COMPLETE" for result in recipe_results)  # type: ignore[index]
    partial_count = sum(result["status"] == "PARTIAL" for result in recipe_results)  # type: ignore[index]
    purchasable_line_count = sum(
        item["ingredient_cost_status"] == "COSTED" and not item["optional"]
        for result in recipe_results  # type: ignore[assignment]
        for item in result["ingredient_costs"]
    )
    credibility_criteria = {
        "has_complete_recipe_cost": complete_count > 0,
        "prototype_subset_has_no_normal_purchase_blockers": all(not row["explicit_blockers"] for row in subset),
        "has_multiple_purchasable_normal_purchase_lines": purchasable_line_count >= 5,
    }
    maxi_alone_credible = all(credibility_criteria.values())

    return {
        "catalogue_version": "PT2-1.0",
        "retailer_id": "RETAILER_MAXI",
        "store_id": "STORE_MAXI_001",
        "network_policy": "LIVE_NETWORK_ACQUISITION_NOT_APPROVED_FIXTURE_ONLY",
        "product_count": len(catalogue_rows),
        "price_observation_count": len(prices),  # type: ignore[arg-type]
        "catalogue_products": catalogue_rows,
        "prototype_recipe_subset_selection": {
            "method": "Select the single Maxi recipe result with the most required COSTED lines, then fewest explicit normal-purchase blockers, then stable recipe ID.",
            "recipe_count": len(subset),
            "recipes": subset,
        },
        "full_maxi_recipe_assessment": {
            "recipe_count": len(recipe_results),  # type: ignore[arg-type]
            "complete_recipe_count": complete_count,
            "partial_recipe_count": partial_count,
            "blocked_recipe_count": sum(result["status"] == "BLOCKED" for result in recipe_results),  # type: ignore[index]
            "purchasable_normal_purchase_line_count": purchasable_line_count,
            "blocker_frequency": dict(sorted(Counter(
                item["ingredient_cost_status"]
                for result in recipe_results  # type: ignore[assignment]
                for item in result["ingredient_costs"]
                if not item["optional"] and item["ingredient_cost_status"] not in NON_BLOCKING_STATUSES
            ).items())),
        },
        "maxi_alone_credibility": {
            "credible_for_pt3_skip": maxi_alone_credible,
            "criteria": credibility_criteria,
            "decision": (
                "Maxi alone is credible for the prototype comparison skip."
                if maxi_alone_credible
                else "Maxi alone is not credible enough to skip PT3; keep the Super C comparison decision eligible."
            ),
        },
    }


def build_audit(catalogue: dict[str, object] | None = None) -> dict[str, object]:
    catalogue = catalogue or build_catalogue()
    source_products = load(ROOT / "data/products/maxi_pilot_products.json")["products"]  # type: ignore[index]
    source_prices = load(ROOT / "data/prices/maxi_pilot_prices.json")["price_observations"]  # type: ignore[index]
    source_mappings = load(ROOT / "data/pilots/maxi_ingredient_product_mappings.json")["mappings"]  # type: ignore[index]
    products = catalogue["catalogue_products"]  # type: ignore[index]
    subset = catalogue["prototype_recipe_subset_selection"]["recipes"]  # type: ignore[index]
    assessment = catalogue["full_maxi_recipe_assessment"]  # type: ignore[index]
    credibility = catalogue["maxi_alone_credibility"]  # type: ignore[index]
    source_price_ids = _source_ids(source_prices, "price_observation_id")
    source_product_ids = _source_ids(source_products, "pilot_product_id")
    mapping_product_ids = _source_ids(source_mappings, "pilot_product_id")
    invariants = {
        "reuses_exactly_20_p0_products": len(products) == 20 and _source_ids(products, "pilot_product_id") == source_product_ids,
        "reuses_exactly_20_p0_price_observations": _source_ids(products, "price_observation_id") == source_price_ids,
        "every_catalogue_product_has_mapping": _source_ids(products, "pilot_product_id") == mapping_product_ids,
        "prices_are_integer_cents": all(isinstance(row["current_price_cents"], int) and row["current_price_cents"] > 0 for row in products),
        "optional_money_fields_are_null_or_integer_cents": all(
            row[field] is None or isinstance(row[field], int)
            for row in products
            for field in ("regular_price_cents", "member_price_cents")
        ),
        "package_context_present": all(
            row["package_description"]
            and (
                row["variable_weight"]
                or (row["normalized_package_quantity"] is not None and row["normalized_package_unit"] in {"g", "ml", "unit"})
            )
            for row in products
        ),
        "provenance_present": all(
            row["source_url"].startswith("https://www.maxi.ca/")
            and row["observed_at"]
            and row["source_type"] == "OFFICIAL_MAXI_PUBLIC_WEB"
            and row["collection_method"] == "MANUAL_PUBLIC_WEB"
            for row in products
        ),
        "variable_weight_kept_as_blocker": any(
            row["variable_weight"] and not row["eligible_for_costing"] and row["package_costing_status"] == "VARIABLE_WEIGHT"
            for row in products
        ),
        "prototype_subset_documented": len(subset) == 1 and all(row["recipe_id"] and row["recipe_name"] for row in subset),
        "prototype_subset_blockers_explicit": all(
            len(row["explicit_blockers"]) == row["blocked_ingredient_count"]
            and all(blocker["status"] for blocker in row["explicit_blockers"])
            for row in subset
        ),
        "credibility_decision_is_deterministic": credibility["credible_for_pt3_skip"] == all(credibility["criteria"].values()),
        "maxi_not_credible_without_complete_recipe": (
            bool(credibility["credible_for_pt3_skip"]) is False
            if assessment["complete_recipe_count"] == 0
            else True
        ),
        "fixture_only_no_live_acquisition": catalogue["network_policy"] == "LIVE_NETWORK_ACQUISITION_NOT_APPROVED_FIXTURE_ONLY",
    }
    return {
        "audit_version": "PT2-1.0",
        "retailer_id": "RETAILER_MAXI",
        "store_id": "STORE_MAXI_001",
        "product_count": len(products),
        "price_observation_count": len(source_prices),  # type: ignore[arg-type]
        "prototype_subset_recipe_ids": [row["recipe_id"] for row in subset],
        "maxi_alone_credible_for_pt3_skip": credibility["credible_for_pt3_skip"],
        "credibility_decision": credibility["decision"],
        "full_recipe_assessment": assessment,
        "invariants": invariants,
        "all_invariants_pass": all(invariants.values()),
    }


def write_outputs() -> None:
    catalogue = build_catalogue()
    audit = build_audit(catalogue)
    if not audit["all_invariants_pass"]:
        failed = [key for key, value in audit["invariants"].items() if not value]  # type: ignore[union-attr]
        raise ValueError(f"Maxi prototype catalogue audit failed: {failed}")
    CATALOGUE_PATH.write_bytes(render(catalogue))
    AUDIT_PATH.write_bytes(render(audit))
    DOC_PATH.write_text(
        "# Maxi prototype catalogue (PT2)\n\n"
        "PT2 reuses the committed P0.17 Maxi 20-product, 20-price point-in-time pilot and P0.19/P0.20 matching and costing evidence. "
        "It does not perform live HTTP, fixture refresh, scraping, authentication, or cart operations.\n\n"
        f"- Catalogue rows: {catalogue['product_count']}\n"
        f"- Prototype subset recipe: {audit['prototype_subset_recipe_ids'][0]}\n"
        f"- Maxi alone credible for PT3 skip: {str(audit['maxi_alone_credible_for_pt3_skip']).lower()}\n"
        f"- Decision: {audit['credibility_decision']}\n\n"
        "All product prices are projected as integer cents while preserving package quantity, normalized package context, observed timestamp, source URL, and manual public-web provenance. "
        "Variable-weight zucchini remains matched but not costing-ready because no fixed package total was inferred.\n\n"
        "The deterministic recipe subset is selected by highest count of required costed lines, then fewest normal-purchase blockers, then recipe ID. "
        "Current evidence selects `RICARDO_0009`, which has a partial egg cost and explicit blockers; the full Maxi recipe assessment has no complete recipe costs. "
        "Therefore PT2 does not justify skipping PT3.\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    write_outputs()
    print("Built PT2 Maxi prototype catalogue and audit.")
