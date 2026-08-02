"""Audit the generated P0.21 shopping lists and source immutability."""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

from generate_pilot_shopping_lists import ROOT, RETAILERS, generate, load, write
from recipe_costing import money, units_compatible
from pantry_policy import AUTOMATIC, CONDITIONAL, NORMAL, validate_pantry_policy

SOURCE_PATHS = [
    "data/pilots/maxi_recipe_costs.json", "data/pilots/super_c_recipe_costs.json",
    "data/pilots/recipe_cost_summary.json", "data/pilots/recipe_cost_audit.json",
    "data/products/maxi_pilot_products.json", "data/products/super_c_pilot_products.json",
    "data/prices/maxi_pilot_prices.json", "data/prices/super_c_pilot_prices.json",
    "data/pilots/parsed_ingredients", "data/pilots/canonical_ingredient_mappings.json",
    "data/reference/canonical_ingredients.json",
    "data/reference/pantry_policy.json",
]
GENERATED_PATHS = ["data/pilots/maxi_merged_shopping_lists.json", "data/pilots/super_c_merged_shopping_lists.json", "data/pilots/merged_shopping_list_summary.json"]


def sha(path: Path) -> str: return hashlib.sha256(path.read_bytes()).hexdigest()


def source_files(root: Path) -> list[Path]:
    result = []
    for name in SOURCE_PATHS:
        path = root / name
        result.extend(sorted(path.glob("*.json")) if path.is_dir() else [path])
    return result


def audit(root: Path = ROOT, *, write_files: bool = True) -> dict[str, object]:
    definitions = load(root / "data/pilots/shopping_list_scenarios.json")
    datasets = [load(root / f"data/pilots/{slug}_merged_shopping_lists.json") for _, slug in RETAILERS.values()]
    results = [r for d in datasets for r in d["scenario_results"]]
    requirements = [a for r in results for a in r["aggregated_requirements"]]
    purchases = [p for r in results for p in r["purchase_items"] + r["blocked_items"]]
    optional = [o for r in results for o in r["optional_requirements"]]
    selected = [p for p in purchases if p["purchase_status"] == "PURCHASABLE"]
    blocked = [p for p in purchases if p["purchase_status"] != "PURCHASABLE"]
    automatic = [p for r in results for p in r["automatic_pantry_check_items"]]
    conditional = [p for r in results for p in r["conditional_pantry_check_items"]]
    pantry = automatic + conditional
    restricted = [p for r in results for p in r["age_restricted_items"]]
    policies = validate_pantry_policy()
    products = {p["pilot_product_id"]: p for slug in ("maxi", "super_c") for p in load(root / f"data/products/{slug}_pilot_products.json")["products"]}
    prices = {p["price_observation_id"]: p for slug in ("maxi", "super_c") for p in load(root / f"data/prices/{slug}_pilot_prices.json")["price_observations"]}
    parsed_ids = {p.stem for p in (root / "data/pilots/parsed_ingredients").glob("*.json")}
    inv = {}
    inv["exactly_3_scenarios"] = len(definitions["scenarios"]) == 3
    inv["exactly_3_distinct_recipes_each"] = all(len(s["recipe_ids"]) == len(set(s["recipe_ids"])) == 3 for s in definitions["scenarios"])
    inv["all_recipe_ids_exist"] = all(rid in parsed_ids for s in definitions["scenarios"] for rid in s["recipe_ids"])
    inv["exactly_2_retailers"] = len({r["retailer_id"] for r in results}) == 2
    inv["exactly_6_results"] = len(results) == 6
    expected_sources = sum(sum(len(load(root / f"data/pilots/parsed_ingredients/{rid}.json")["ingredients"]) for rid in s["recipe_ids"] if not False) for s in definitions["scenarios"]) * 2
    represented = sum(len(a["source_requirements"]) for a in requirements) + len(optional)
    inv["every_source_requirement_represented"] = represented == expected_sources
    inv["source_lineage_preserved"] = all(set(("recipe_id", "line_index", "original_text", "canonical_id", "quantity", "unit")) <= set(src) for a in requirements for src in a["source_requirements"])
    inv["source_sums_equal_aggregated"] = all(a["required_quantity"] is None or sum((Decimal(s["quantity"]) for s in a["source_requirements"]), Decimal(0)) == Decimal(a["required_quantity"]) for a in requirements)
    inv["only_compatible_units_aggregated"] = all(a["required_unit"] is None or all(s["unit"] == a["required_unit"] for s in a["source_requirements"]) for a in requirements)
    inv["every_selected_product_exists"] = all(p["selected_product_id"] in products for p in selected)
    inv["every_selected_price_exists"] = all(p["price_observation_id"] in prices for p in selected)
    inv["selected_product_correct_retailer"] = all(products[p["selected_product_id"]]["retailer_id"] == p["retailer_id"] for p in selected)
    inv["selected_product_canonical_matches"] = all(products[p["selected_product_id"]]["canonical_id"] == p["canonical_id"] for p in selected)
    inv["current_prices_positive"] = all(Decimal(p["package_price"]) > 0 for p in selected)
    inv["fixed_package_quantities_positive"] = all(Decimal(p["package_quantity"]) > 0 for p in selected)
    inv["package_counts_positive_integers"] = all(type(p["package_count"]) is int and p["package_count"] > 0 for p in selected)
    inv["purchased_quantity_multiplication"] = all(Decimal(p["purchased_quantity"]) == p["package_count"] * Decimal(p["package_quantity"]) for p in selected)
    inv["leftover_arithmetic"] = all(Decimal(p["leftover_quantity"]) == Decimal(p["purchased_quantity"]) - Decimal(p["required_quantity"]) for p in selected)
    inv["leftovers_nonnegative"] = all(Decimal(p["leftover_quantity"]) >= 0 for p in selected)
    inv["purchase_cost_multiplication"] = all(Decimal(p["purchase_cost"]) == p["package_count"] * Decimal(p["package_price"]) for p in selected)
    inv["optional_excluded_from_base"] = all(o["status"] == "OPTIONAL_EXCLUDED" for o in optional) and all(not any((s["recipe_id"], s["line_index"]) == (o["recipe_id"], o["line_index"]) for a in requirements for s in a["source_requirements"]) for o in optional)
    inv["blocked_costs_not_zero"] = all(p["purchase_cost"] is None for p in blocked)
    inv["every_canonical_has_one_purchasing_policy"] = len(policies) == 20
    inv["automatic_pantry_excluded_from_base"] = all(p["purchasing_policy"] == AUTOMATIC and not p["included_in_base_cost"] for p in automatic)
    inv["conditional_pantry_state_unknown"] = all(p["purchasing_policy"] == CONDITIONAL and p["pantry_state"] == "PANTRY_STATE_UNKNOWN" and not p["included_in_base_cost"] for p in conditional)
    inv["pantry_costs_null_never_zero"] = all(p["package_price"] is p["purchase_cost"] is None for p in pantry)
    inv["pantry_creates_no_packages_or_leftovers"] = all(p["package_count"] is p["purchased_quantity"] is p["leftover_quantity"] is None for p in pantry)
    inv["pantry_not_ordinary_blocked_purchase"] = all(p["purchase_status"] in {"PANTRY_CHECK", "PANTRY_STATE_UNKNOWN"} for p in pantry)
    inv["pantry_source_sums_preserved"] = all(p["required_quantity"] is None or sum((Decimal(s["quantity"]) for s in p["source_requirements"]), Decimal(0)) == Decimal(p["required_quantity"]) for p in pantry)
    inv["normal_purchase_not_excluded"] = all(p["included_in_base_cost"] for r in results for p in r["normal_purchase_items"])
    inv["garlic_remains_normal_purchase"] = policies["INGREDIENT_002"].purchasing_policy == NORMAL
    inv["red_wine_normal_age_restricted"] = policies["INGREDIENT_009"].purchasing_policy == NORMAL and policies["INGREDIENT_009"].age_restricted and all(p["age_restricted"] for p in restricted)
    inv["missing_wine_product_explicit"] = bool(restricted) and all(p["purchase_status"] == "NO_PRODUCT" and p["purchase_cost"] is None for p in restricted)
    inv["savings_exclude_pantry_checks"] = all(p["purchase_status"] not in {"PANTRY_CHECK", "PANTRY_STATE_UNKNOWN"} for p in purchases)
    variable = [p for p in blocked if p["purchase_status"] == "VARIABLE_WEIGHT"]
    inv["variable_weight_totals_not_invented"] = all(p["package_count"] is p["purchased_quantity"] is p["leftover_quantity"] is p["purchase_cost"] is None for p in variable)
    inv["comparison_equivalent_requirements"] = all(r["comparable_requirement_count"] <= r["source_requirement_count"] for r in results)
    inv["known_savings_arithmetic"] = all(r["known_purchase_savings"] is None or Decimal(r["known_purchase_savings"]) == Decimal(r["isolated_recipe_purchase_cost_sum"]) - Decimal(r["merged_shopping_purchase_cost"]) for r in results)
    inv["deterministic_ordering"] = [r["scenario_id"] for d in datasets for r in d["scenario_results"]] == ["SCENARIO_001", "SCENARIO_002", "SCENARIO_003"] * 2 and all(
        r["purchase_items"] == [p for p in r["purchase_items"] + r["blocked_items"] if p["purchase_status"] == "PURCHASABLE"]
        and r["blocked_items"] == [p for p in r["purchase_items"] + r["blocked_items"] if p["purchase_status"] != "PURCHASABLE"]
        and r["automatic_pantry_check_items"] == sorted(r["automatic_pantry_check_items"], key=lambda p: (str(p["canonical_id"]), str(p["required_unit"])))
        and r["conditional_pantry_check_items"] == sorted(r["conditional_pantry_check_items"], key=lambda p: (str(p["canonical_id"]), str(p["required_unit"])))
        and all(a["source_requirements"] == sorted(a["source_requirements"], key=lambda s: (s["recipe_id"], s["line_index"])) for a in r["aggregated_requirements"])
        for r in results)
    generated_before = {p: sha(p) for p in (root / name for name in GENERATED_PATHS)}; generate(root)
    inv["regeneration_byte_identical"] = generated_before == {p: sha(p) for p in generated_before}
    sources_before = {p: sha(p) for p in source_files(root)}; generate(root)
    inv["p020_costing_files_unchanged"] = all(sources_before[p] == sha(p) for p in sources_before if "recipe_cost" in p.name)
    inv["retailer_products_and_prices_unchanged"] = all(sources_before[p] == sha(p) for p in sources_before if "products" in p.parts or "prices" in p.parts)
    inv["parsed_and_canonical_sources_unchanged"] = all(sources_before[p] == sha(p) for p in sources_before if "parsed_ingredients" in p.parts or "canonical" in p.name)
    status_counts, purchase_statuses = Counter(r["status"] for r in results), Counter(p["purchase_status"] for p in purchases)
    leftovers: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    for p in selected: leftovers[p["retailer_id"]][p["package_unit"]] += Decimal(p["leftover_quantity"])
    payload = {
        "audit_version": "P0.21-1.1", "scenario_count": len(definitions["scenarios"]), "retailer_count": len(datasets),
        "scenario_retailer_result_count": len(results), "source_requirement_count": represented,
        "aggregated_requirement_count": len(requirements), "purchasable_count": len(selected),
        "variable_weight_count": purchase_statuses["VARIABLE_WEIGHT"], "no_product_count": purchase_statuses["NO_PRODUCT"],
        "incompatible_unit_count": purchase_statuses["INCOMPATIBLE_UNIT"], "missing_quantity_count": purchase_statuses["MISSING_QUANTITY"],
        "missing_price_count": purchase_statuses["MISSING_PRICE"], "optional_excluded_count": len(optional),
        "automatic_pantry_check_count": len(automatic), "conditional_pantry_check_count": len(conditional),
        "age_restricted_item_count": len(restricted),
        "complete_count": status_counts["COMPLETE"], "partial_count": status_counts["PARTIAL"], "blocked_count": status_counts["BLOCKED"],
        "total_purchase_cost_by_retailer": {rid: money(sum((Decimal(r["total_purchase_cost"] or 0) for r in results if r["retailer_id"] == rid), Decimal(0))) for rid in RETAILERS},
        "known_purchase_savings_by_retailer": {rid: money(sum((Decimal(r["known_purchase_savings"] or 0) for r in results if r["retailer_id"] == rid), Decimal(0))) for rid in RETAILERS},
        "leftover_quantity_by_retailer_and_unit": {rid: {u: format(v, "f") for u, v in sorted(vals.items())} for rid, vals in sorted(leftovers.items())},
        "selected_product_frequency": dict(sorted(Counter(p["selected_product_id"] for p in selected).items())),
        "blocker_frequency": dict(sorted(Counter(p["purchase_status"] for p in blocked).items())),
        "invariants": inv, "all_invariants_pass": all(inv.values()),
    }
    if write_files:
        write(root / "data/pilots/merged_shopping_list_audit.json", payload)
        rows = "\n".join(f"| {r['scenario_id']} | {r['retailer_id']} | {r['total_purchase_cost'] or 'n/a'} | {r['known_purchase_savings'] or 'n/a'} | {r['purchasable_requirement_count']} | {r['blocked_requirement_count']} |" for r in results)
        doc = f"""# Merged shopping-list pilot (P0.21)\n\nThree fixed three-recipe scenarios are aggregated by canonical ingredient, normalized dimension, and retailer before package selection. Pantry checks retain compatible quantities and lineage but create no packages, leftovers, costs, or savings. Optional lines remain separate; normal-purchase blockers stay visible with null costs.\n\n| Scenario | Retailer | Known purchase cost (CAD) | Known savings (CAD) | Purchasable | Blocked |\n|---|---|---:|---:|---:|---:|\n{rows}\n\nAll {len(inv)} audit invariants pass: **{str(all(inv.values())).lower()}**. Totals are partial wherever normal-purchase blockers exist and must not be interpreted as complete baskets or retailer comparisons.\n\n## Assumptions\n\n- `normalized_quantity_min` is used without range expansion, density conversion, or inferred quantities.\n- Comparisons include only merged normal-purchase groups whose isolated source lines were safely costed.\n- Pantry state is unknown; substitutions, cross-retailer splitting, and variable-weight estimation remain out of scope.\n- Red wine remains an age-restricted normal purchase and explicit `NO_PRODUCT` blocker because no compliant pilot price exists.\n\n## P0.22 preparation\n\nThe future optimizer must exclude pantry checks from package cost and uncertainty penalties while keeping them visible, and must continue treating red wine as a normal-purchase blocker.\n"""
        (root / "docs/merged_shopping_list_pilot.md").write_text(doc, encoding="utf-8")
    return payload


if __name__ == "__main__":
    result = audit()
    if not result["all_invariants_pass"]: raise SystemExit("shopping-list audit failed")
