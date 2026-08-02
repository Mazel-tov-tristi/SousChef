"""Generate the six deterministic P0.21 pilot shopping lists."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

from shopping_list import aggregate_requirements, compare_isolated, money, select_purchase
from pantry_policy import validate_pantry_policy

ROOT = Path(__file__).resolve().parents[1]
RETAILERS = {"RETAILER_MAXI": ("STORE_MAXI_001", "maxi"), "RETAILER_SUPER_C": ("STORE_SUPER_C_001", "super_c")}


def load(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _unit_totals(items: list[dict[str, object]], field: str) -> dict[str, str]:
    totals: dict[str, Decimal] = defaultdict(Decimal)
    for item in items:
        value = item.get(field)
        unit = item.get("required_unit" if field == "required_quantity" else "package_unit")
        if value is not None and unit:
            totals[str(unit)] += Decimal(str(value))
    return {unit: format(value, "f") for unit, value in sorted(totals.items())}


def generate(root: Path = ROOT, *, write_files: bool = True) -> dict[str, object]:
    policies = validate_pantry_policy()
    definitions = load(root / "data/pilots/shopping_list_scenarios.json")
    canonical_rows = load(root / "data/pilots/canonical_ingredient_mappings.json")["records"]
    canonical = {(r["recipe_id"], int(r["line_index"])): r for r in canonical_rows}
    parsed = {p.stem: load(p)["ingredients"] for p in sorted((root / "data/pilots/parsed_ingredients").glob("*.json"))}
    all_results: list[dict[str, object]] = []
    retailer_payloads = {}
    for retailer_id, (store_id, slug) in RETAILERS.items():
        products = load(root / f"data/pilots/{slug}_ingredient_product_mappings.json")["mappings"]
        products_by_canonical: dict[str, list[dict[str, object]]] = defaultdict(list)
        for product in products: products_by_canonical[str(product["canonical_id"])].append(product)
        isolated_data = load(root / f"data/pilots/{slug}_recipe_costs.json")["recipe_results"]
        isolated = {(r["recipe_id"], int(c["line_index"])): c for r in isolated_data for c in r["ingredient_costs"]}
        results = []
        for scenario in definitions["scenarios"]:
            lines = [line for recipe_id in scenario["recipe_ids"] for line in parsed[recipe_id]]
            requirements, optional = aggregate_requirements(scenario["scenario_id"], retailer_id, lines, canonical, policies)
            purchases = [select_purchase(req, products_by_canonical.get(str(req["canonical_id"]), []), store_id) for req in requirements]
            automatic = [p for p in purchases if p["purchase_status"] == "PANTRY_CHECK"]
            conditional = [p for p in purchases if p["purchase_status"] == "PANTRY_STATE_UNKNOWN"]
            normal = [p for p in purchases if p["purchasing_policy"] == "NORMAL_PURCHASE"]
            purchasable = [p for p in normal if p["purchase_status"] == "PURCHASABLE"]
            blocked = [p for p in normal if p["purchase_status"] != "PURCHASABLE"]
            restricted = [p for p in normal if p["age_restricted"]]
            status = "COMPLETE" if not blocked else ("PARTIAL" if purchasable else "BLOCKED")
            purchase_total = sum((Decimal(p["purchase_cost"]) for p in purchasable), Decimal(0))
            leftovers: dict[str, Decimal] = defaultdict(Decimal)
            for p in purchasable: leftovers[str(p["package_unit"])] += Decimal(str(p["leftover_quantity"]))
            result = {
                "scenario_id": scenario["scenario_id"], "recipe_ids": scenario["recipe_ids"],
                "retailer_id": retailer_id, "store_id": store_id, "status": status,
                "recipe_count": len(scenario["recipe_ids"]), "raw_ingredient_line_count": len(lines),
                "source_requirement_count": sum(len(r["source_requirements"]) for r in requirements),
                "aggregated_requirement_count": len(requirements), "purchasable_requirement_count": len(purchasable),
                "blocked_requirement_count": len(blocked), "optional_excluded_count": len(optional),
                "automatic_pantry_check_count": len(automatic), "automatic_pantry_check_items": automatic,
                "conditional_pantry_check_count": len(conditional), "conditional_pantry_check_items": conditional,
                "age_restricted_item_count": len(restricted), "age_restricted_items": restricted,
                "total_purchase_cost": money(purchase_total) if purchasable else None,
                "total_purchased_quantity_by_unit": _unit_totals(purchasable, "purchased_quantity"),
                "total_required_quantity_by_unit": _unit_totals(requirements, "required_quantity"),
                "total_leftover_quantity_by_unit": {u: format(v, "f") for u, v in sorted(leftovers.items())},
                "aggregated_requirements": requirements, "purchase_items": purchasable,
                "blocked_items": blocked, "normal_purchase_items": normal, "optional_requirements": optional,
                **compare_isolated(normal, isolated),
                "warnings": [] if status == "COMPLETE" else ["partial_total_excludes_blocked_requirements"],
            }
            results.append(result); all_results.append(result)
        payload = {"shopping_list_version": "P0.21-1.1", "retailer_id": retailer_id, "store_id": store_id,
                   "scenario_count": len(results), "scenario_results": results}
        retailer_payloads[retailer_id] = payload
        if write_files: write(root / f"data/pilots/{slug}_merged_shopping_lists.json", payload)
    statuses = Counter(r["status"] for r in all_results)
    purchases = [p for r in all_results for p in r["purchase_items"]]
    blocked = [p for r in all_results for p in r["blocked_items"]]
    summary = {
        "summary_version": "P0.21-1.1", "scenario_count": len(definitions["scenarios"]),
        "retailer_count": len(RETAILERS), "scenario_retailer_result_count": len(all_results),
        "complete_result_count": statuses["COMPLETE"], "partial_result_count": statuses["PARTIAL"], "blocked_result_count": statuses["BLOCKED"],
        "total_source_requirement_count": sum(r["source_requirement_count"] for r in all_results),
        "aggregated_requirement_count": sum(r["aggregated_requirement_count"] for r in all_results),
        "purchasable_requirement_count": len(purchases), "blocked_requirement_count": len(blocked),
        "optional_excluded_count": sum(r["optional_excluded_count"] for r in all_results),
        "automatic_pantry_check_count": sum(r["automatic_pantry_check_count"] for r in all_results),
        "conditional_pantry_check_count": sum(r["conditional_pantry_check_count"] for r in all_results),
        "age_restricted_item_count": sum(r["age_restricted_item_count"] for r in all_results),
        "known_purchase_cost_by_retailer": {rid: money(sum((Decimal(r["total_purchase_cost"] or 0) for r in all_results if r["retailer_id"] == rid), Decimal(0))) for rid in RETAILERS},
        "known_savings_by_retailer": {rid: money(sum((Decimal(r["known_purchase_savings"] or 0) for r in all_results if r["retailer_id"] == rid), Decimal(0))) for rid in RETAILERS},
        "selected_product_frequency": dict(sorted(Counter(p["selected_product_id"] for p in purchases).items())),
        "blocker_frequency": dict(sorted(Counter(p["purchase_status"] for p in blocked).items())),
        "scenario_results": [{k: r[k] for k in ("scenario_id", "recipe_ids", "retailer_id", "status", "aggregated_requirement_count", "purchasable_requirement_count", "blocked_requirement_count", "total_purchase_cost", "comparison_status", "isolated_recipe_purchase_cost_sum", "merged_shopping_purchase_cost", "known_purchase_savings", "total_leftover_quantity_by_unit")} for r in all_results],
        "assumptions": ["Parsed normalized_quantity_min is the required quantity.", "Unknown canonical lines remain separate.", "Pantry checks remain visible with null costs and are excluded from purchase and savings totals while state is unknown.", "Partial known totals exclude blockers and are not complete basket prices.", "Comparison includes only equivalent safely costed normal-purchase requirements.", "Red wine remains an age-restricted normal-purchase blocker because no compliant pilot price is available."],
    }
    if write_files: write(root / "data/pilots/merged_shopping_list_summary.json", summary)
    return summary


if __name__ == "__main__": generate()
