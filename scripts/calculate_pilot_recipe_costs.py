"""Generate point-in-time recipe costs for both pilot retailers."""

from __future__ import annotations

import json
import re
from collections import Counter
from decimal import Decimal
from pathlib import Path

from recipe_costing import cost_recipe
from pantry_policy import validate_pantry_policy

ROOT = Path(__file__).resolve().parents[1]
RETAILERS = {
    "RETAILER_MAXI": ("STORE_MAXI_001", "maxi"),
    "RETAILER_SUPER_C": ("STORE_SUPER_C_001", "super_c"),
}


def load(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def serving_count(recipe: dict[str, object]) -> Decimal | None:
    match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s+serving\(s\)\s*", str(recipe.get("recipe_yield", "")), re.I)
    value = Decimal(match.group(1)) if match else None
    return value if value is not None and value > 0 else None


def generate(root: Path = ROOT, *, write_files: bool = True) -> dict[str, object]:
    policies = validate_pantry_policy()
    canonical = load(root / "data/pilots/canonical_ingredient_mappings.json")["records"]
    canonical_by_line = {(row["recipe_id"], int(row["line_index"])): row.get("canonical_id") for row in canonical}
    all_results: list[dict[str, object]] = []
    by_retailer: dict[str, list[dict[str, object]]] = {}
    for retailer_id, (store_id, slug) in RETAILERS.items():
        mappings = load(root / f"data/pilots/{slug}_ingredient_product_mappings.json")["mappings"]
        results = []
        for parsed_path in sorted((root / "data/pilots/parsed_ingredients").glob("*.json")):
            parsed = load(parsed_path)
            recipe_id = str(parsed["recipe_id"])
            imported = load(root / f"data/pilots/imported_recipes/{recipe_id}.json")
            result = cost_recipe(recipe_id, parsed["ingredients"], canonical_by_line, mappings,
                                 retailer_id, store_id, serving_count(imported), policies)
            result["recipe_name"] = imported.get("name")
            result["recipe_yield"] = imported.get("recipe_yield")
            results.append(result)
        payload = {"costing_version": "P0.20-1.1", "retailer_id": retailer_id,
                   "store_id": store_id, "recipe_count": len(results), "recipe_results": results}
        if write_files:
            write(root / f"data/pilots/{slug}_recipe_costs.json", payload)
        by_retailer[retailer_id] = results
        all_results.extend(results)
    ingredient_costs = [c for r in all_results for c in r["ingredient_costs"]]
    blockers = Counter(c["ingredient_cost_status"] for c in ingredient_costs
                       if c["ingredient_cost_status"] not in {"COSTED", "OPTIONAL_EXCLUDED", "PANTRY_CHECK", "PANTRY_STATE_UNKNOWN"})
    selected = Counter(c["selected_product_id"] for c in ingredient_costs if c["selected_product_id"])
    statuses = Counter(r["status"] for r in all_results)
    summary = {
        "summary_version": "P0.20-1.1", "recipe_count": 10, "retailer_count": 2,
        "retailer_recipe_result_count": len(all_results),
        "complete_result_count": statuses["COMPLETE"], "partial_result_count": statuses["PARTIAL"],
        "blocked_result_count": statuses["BLOCKED"],
        "costed_ingredient_count": sum(c["ingredient_cost_status"] == "COSTED" for c in ingredient_costs),
        "blocked_ingredient_count": sum(c["ingredient_cost_status"] not in {"COSTED", "OPTIONAL_EXCLUDED", "PANTRY_CHECK", "PANTRY_STATE_UNKNOWN"} and not c["optional"] for c in ingredient_costs),
        "automatic_pantry_check_count": sum(c["ingredient_cost_status"] == "PANTRY_CHECK" for c in ingredient_costs),
        "conditional_pantry_check_count": sum(c["ingredient_cost_status"] == "PANTRY_STATE_UNKNOWN" for c in ingredient_costs),
        "age_restricted_ingredient_count": sum(bool(c["age_restricted"]) for c in ingredient_costs),
        "optional_ingredient_count": sum(bool(c["optional"]) for c in ingredient_costs),
        "consumed_cost_available_count": sum(r["consumed_cost"] is not None for r in all_results),
        "purchase_cost_available_count": sum(r["purchase_cost"] is not None for r in all_results),
        "recipe_results_by_retailer": {key: len(value) for key, value in by_retailer.items()},
        "blocker_frequency": dict(sorted(blockers.items())),
        "selected_product_frequency": dict(sorted(selected.items())),
        "assumptions": [
            "normalized_quantity_min is the required quantity; ranges are not expanded or averaged.",
            "Partial totals are sums of safely costed lines only and are not complete recipe prices.",
            "A strict '<number> serving(s)' yield is treated as a safe serving count.",
            "Optional lines are evaluated separately and excluded from base totals.",
            "Pantry-check lines remain visible with null cost and are excluded from base totals while pantry state is unknown.",
            "Red wine remains a normal-purchase blocker because no compliant pilot product price is available.",
        ],
    }
    if write_files:
        write(root / "data/pilots/recipe_cost_summary.json", summary)
    return summary


if __name__ == "__main__":
    generate()
