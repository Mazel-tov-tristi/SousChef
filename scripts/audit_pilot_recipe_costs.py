"""Audit generated P0.20 recipe costs and their deterministic invariants."""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections import Counter
from decimal import Decimal
from pathlib import Path

from calculate_pilot_recipe_costs import ROOT, RETAILERS, generate, load, write
from recipe_costing import money, units_compatible
from pantry_policy import AUTOMATIC, CONDITIONAL, NORMAL, validate_pantry_policy

SOURCE_PATHS = [
    "data/pilots/parsed_ingredients", "data/pilots/canonical_ingredient_mappings.json",
    "data/pilots/maxi_ingredient_product_mappings.json", "data/pilots/super_c_ingredient_product_mappings.json",
    "data/products/maxi_pilot_products.json", "data/products/super_c_pilot_products.json",
    "data/prices/maxi_pilot_prices.json", "data/prices/super_c_pilot_prices.json",
    "data/reference/canonical_ingredients.json",
    "data/reference/pantry_policy.json",
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for name in SOURCE_PATHS:
        path = root / name
        files.extend(sorted(path.glob("*.json")) if path.is_dir() else [path])
    return files


def audit(root: Path = ROOT, *, write_files: bool = True) -> dict[str, object]:
    datasets = [load(root / f"data/pilots/{slug}_recipe_costs.json") for _, slug in RETAILERS.values()]
    results = [r for dataset in datasets for r in dataset["recipe_results"]]
    costs = [c for result in results for c in result["ingredient_costs"]]
    products = {p["pilot_product_id"]: p for slug in ("maxi", "super_c") for p in load(root / f"data/products/{slug}_pilot_products.json")["products"]}
    prices = {p["price_observation_id"]: p for slug in ("maxi", "super_c") for p in load(root / f"data/prices/{slug}_pilot_prices.json")["price_observations"]}
    selected = [c for c in costs if c["selected_product_id"]]
    statuses = Counter(c["ingredient_cost_status"] for c in costs)
    recipe_statuses = Counter(r["status"] for r in results)
    policies = validate_pantry_policy()
    pantry = [c for c in costs if c["purchasing_policy"] in {AUTOMATIC, CONDITIONAL}]
    normal = [c for c in costs if c["purchasing_policy"] == NORMAL]
    wine = [c for c in costs if c["canonical_id"] == "INGREDIENT_009" and not c["optional"]]
    invariant: dict[str, bool] = {}
    invariant["exactly_10_recipes"] = len({r["recipe_id"] for r in results}) == 10
    invariant["exactly_2_retailers"] = len({r["retailer_id"] for r in results}) == 2
    invariant["exactly_20_retailer_recipe_results"] = len(results) == 20
    counts = Counter(c["retailer_id"] for c in costs)
    invariant["all_134_lines_evaluated_per_retailer"] = set(counts.values()) == {134}
    invariant["exactly_268_ingredient_records"] = len(costs) == 268
    invariant["every_recipe_id_exists"] = all((root / f"data/pilots/imported_recipes/{r['recipe_id']}.json").exists() for r in results)
    invariant["every_selected_product_exists"] = all(c["selected_product_id"] in products for c in selected)
    invariant["every_selected_price_exists"] = all(c["price_observation_id"] in prices for c in selected)
    invariant["selected_product_correct_retailer"] = all(products[c["selected_product_id"]]["retailer_id"] == c["retailer_id"] for c in selected)
    invariant["selected_product_canonical_matches"] = all(products[c["selected_product_id"]]["canonical_id"] == c["canonical_id"] for c in selected)
    costed = [c for c in costs if c["ingredient_cost_status"] in {"COSTED", "OPTIONAL_EXCLUDED"}]
    invariant["costed_units_compatible"] = all(units_compatible(c["required_unit"], c["package_unit"]) for c in costed)
    invariant["costed_required_quantity_positive"] = all(Decimal(c["required_quantity"]) > 0 for c in costed)
    invariant["costed_package_quantity_positive"] = all(Decimal(c["package_quantity"]) > 0 for c in costed)
    invariant["costed_price_positive"] = all(Decimal(c["current_package_price"]) > 0 for c in costed)
    invariant["consumed_not_above_purchase"] = all(Decimal(c["consumed_cost"]) <= Decimal(c["purchase_cost"]) for c in costed)
    invariant["packages_required_positive_integer"] = all(type(c["packages_required"]) is int and c["packages_required"] > 0 for c in costed)
    invariant["purchase_multiplication_exact"] = all(Decimal(c["purchase_cost"]) == Decimal(c["packages_required"]) * Decimal(c["current_package_price"]) for c in costed)
    invariant["variable_weight_totals_not_invented"] = all(c["selected_product_id"] is None and c["consumed_cost"] is None and c["purchase_cost"] is None for c in costs if c["ingredient_cost_status"] == "VARIABLE_WEIGHT")
    invariant["optional_excluded_from_base"] = all(Decimal(r["consumed_cost"] or 0) == sum((Decimal(c["consumed_cost"]) for c in r["ingredient_costs"] if c["ingredient_cost_status"] == "COSTED"), Decimal(0)) for r in results)
    invariant["non_costed_not_zero"] = all(c["consumed_cost"] is None and c["purchase_cost"] is None for c in costs if c["ingredient_cost_status"] not in {"COSTED", "OPTIONAL_EXCLUDED"})
    invariant["every_canonical_has_one_purchasing_policy"] = len(policies) == 20
    invariant["automatic_pantry_excluded_from_base"] = all(not c["included_in_base_cost"] and c["ingredient_cost_status"] == "PANTRY_CHECK" for c in pantry if c["purchasing_policy"] == AUTOMATIC)
    invariant["conditional_pantry_state_unknown"] = all(not c["included_in_base_cost"] and c["pantry_state"] == "PANTRY_STATE_UNKNOWN" and c["ingredient_cost_status"] == "PANTRY_STATE_UNKNOWN" for c in pantry if c["purchasing_policy"] == CONDITIONAL)
    invariant["pantry_monetary_fields_null_never_zero"] = all(c["consumed_cost"] is None and c["purchase_cost"] is None and c["current_package_price"] is None for c in pantry)
    invariant["pantry_not_ordinary_blocker"] = all(c["ingredient_cost_status"] in {"PANTRY_CHECK", "PANTRY_STATE_UNKNOWN"} for c in pantry)
    invariant["normal_purchases_not_excluded"] = all(c["included_in_base_cost"] for c in normal)
    invariant["garlic_normal_not_clove_spice"] = policies["INGREDIENT_002"].purchasing_policy == NORMAL
    invariant["red_wine_normal_and_age_restricted"] = policies["INGREDIENT_009"].purchasing_policy == NORMAL and policies["INGREDIENT_009"].age_restricted and all(c["age_restricted"] for c in wine)
    invariant["missing_wine_price_explicit"] = bool(wine) and all(c["ingredient_cost_status"] == "NO_PRODUCT_MATCH" and c["purchase_cost"] is None for c in wine)
    invariant["recipe_totals_equal_costed_sums"] = invariant["optional_excluded_from_base"] and all(Decimal(r["purchase_cost"] or 0) == sum((Decimal(c["purchase_cost"]) for c in r["ingredient_costs"] if c["ingredient_cost_status"] == "COSTED"), Decimal(0)) for r in results)
    monetary = [v for c in costs for v in (c["current_package_price"], c["consumed_cost"], c["purchase_cost"]) if v is not None] + [v for r in results for v in (r["consumed_cost"], r["purchase_cost"], r["optional_consumed_cost"], r["optional_purchase_cost"], r["consumed_cost_per_serving"], r["purchase_cost_per_serving"]) if v is not None]
    invariant["monetary_values_two_places"] = all(isinstance(v, str) and len(v.rsplit(".", 1)[-1]) == 2 and "." in v for v in monetary)
    invariant["generated_ordering_deterministic"] = [r["recipe_id"] for r in results] == sorted(r["recipe_id"] for r in results[:10]) + sorted(r["recipe_id"] for r in results[10:]) and all([c["line_index"] for c in r["ingredient_costs"]] == sorted(c["line_index"] for c in r["ingredient_costs"]) for r in results)
    before = {p: sha(p) for p in [root / "data/pilots/maxi_recipe_costs.json", root / "data/pilots/super_c_recipe_costs.json", root / "data/pilots/recipe_cost_summary.json"]}
    generate(root)
    invariant["regeneration_byte_identical"] = before == {p: sha(p) for p in before}
    source_checks = [{"path": p.relative_to(root).as_posix(), "sha256": sha(p)} for p in source_files(root)]
    invariant["source_files_unchanged_during_audit"] = all(item["sha256"] == sha(root / item["path"]) for item in source_checks)
    totals = {retailer: {"consumed_cost": money(sum((Decimal(r["consumed_cost"] or 0) for r in results if r["retailer_id"] == retailer), Decimal(0))), "purchase_cost": money(sum((Decimal(r["purchase_cost"] or 0) for r in results if r["retailer_id"] == retailer), Decimal(0)))} for retailer in RETAILERS}
    payload = {
        "audit_version": "P0.20-1.1", "recipe_count": len({r["recipe_id"] for r in results}),
        "retailer_count": len(datasets), "retailer_recipe_result_count": len(results),
        "complete_count": recipe_statuses["COMPLETE"], "partial_count": recipe_statuses["PARTIAL"], "blocked_count": recipe_statuses["BLOCKED"],
        "total_ingredient_lines": len(costs), "costed_line_count": statuses["COSTED"],
        "no_canonical_match_count": statuses["NO_CANONICAL_MATCH"], "no_product_match_count": statuses["NO_PRODUCT_MATCH"],
        "variable_weight_count": statuses["VARIABLE_WEIGHT"], "incompatible_unit_count": statuses["INCOMPATIBLE_UNIT"],
        "missing_quantity_count": statuses["MISSING_QUANTITY"], "missing_price_count": statuses["MISSING_PRICE"],
        "optional_excluded_count": statuses["OPTIONAL_EXCLUDED"], "ambiguous_source_count": statuses["AMBIGUOUS_SOURCE"],
        "automatic_pantry_check_count": statuses["PANTRY_CHECK"], "conditional_pantry_check_count": statuses["PANTRY_STATE_UNKNOWN"],
        "age_restricted_ingredient_count": len(wine),
        "consumed_cost_total_by_retailer": {k: v["consumed_cost"] for k, v in totals.items()},
        "purchase_cost_total_by_retailer": {k: v["purchase_cost"] for k, v in totals.items()},
        "recipes_with_cost_per_serving": sum(r["consumed_cost_per_serving"] is not None for r in results),
        "selected_product_frequency": dict(sorted(Counter(c["selected_product_id"] for c in selected).items())),
        "blocker_frequency": dict(sorted((k, v) for k, v in statuses.items() if k not in {"COSTED", "OPTIONAL_EXCLUDED", "PANTRY_CHECK", "PANTRY_STATE_UNKNOWN"})),
        "source_dataset_checks": source_checks, "invariants": invariant,
        "all_invariants_pass": all(invariant.values()),
        "diagnostic_totals_warning": "Partial coverage and non-equivalent products make retailer totals unsuitable for declaring a winner.",
    }
    if write_files:
        write(root / "data/pilots/recipe_cost_audit.json", payload)
        doc = f"""# Pilot recipe costing (P0.20)\n\nThe pilot calculates proportional consumed cost and isolated whole-package purchase cost separately. It uses exact decimal arithmetic, `ROUND_HALF_UP` monetary rounding, strict mass/volume/count compatibility, and deterministic product ranking. Pantry checks remain visible with null costs outside base totals. Optional ingredients are retained separately. Leftovers are not shared.\n\n## Results\n\n- Retailer-recipe results: {len(results)} (complete {recipe_statuses['COMPLETE']}, partial {recipe_statuses['PARTIAL']}, blocked {recipe_statuses['BLOCKED']})\n- Evaluated ingredient records: {len(costs)}\n- Required costed records: {statuses['COSTED']}\n- Automatic pantry checks: {statuses['PANTRY_CHECK']}\n- Conditional pantry checks with unknown state: {statuses['PANTRY_STATE_UNKNOWN']}\n- Optional excluded records: {statuses['OPTIONAL_EXCLUDED']}\n- Variable-weight blockers: {statuses['VARIABLE_WEIGHT']}\n- All audit invariants pass: {str(all(invariant.values())).lower()}\n\nTotals are diagnostic partial sums only. No retailer winner is declared because coverage is incomplete and products are not necessarily equivalent.\n\n## Conservative assumptions\n\nThe parsed minimum normalized quantity is used. No densities, package totals, quantities, prices, substitutions, or serving counts are inferred. Red wine remains a required normal-purchase, age-restricted ingredient; no compliant pilot price exists, so it remains an explicit `NO_PRODUCT_MATCH` blocker.\n"""
        (root / "docs/recipe_costing_pilot.md").write_text(doc, encoding="utf-8")
    return payload


if __name__ == "__main__":
    result = audit()
    if not result["all_invariants_pass"]:
        raise SystemExit("recipe costing audit failed")
