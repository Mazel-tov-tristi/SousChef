"""Generate the three deterministic pantry-aware P0.22 meal plans."""

from __future__ import annotations

import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

import ortools

from meal_plan_optimizer import PlanRequest, RecipeCandidate, SolverSettings, solve_meal_plan

ROOT = Path(__file__).resolve().parents[1]
PILOTS = ROOT / "data/pilots"
RULES_PATH = ROOT / "data/reference/optimizer_rules.json"
REQUESTS_PATH = PILOTS / "optimizer_plan_requests.json"
PLANS_PATH = PILOTS / "pilot_meal_plans.json"
SUMMARY_PATH = PILOTS / "pilot_meal_plan_summary.json"


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_candidates(retailer_id: str) -> list[RecipeCandidate]:
    slug = "super_c" if retailer_id == "RETAILER_SUPER_C" else "maxi"
    source = json.loads((PILOTS / f"{slug}_recipe_costs.json").read_text(encoding="utf-8"))
    categories = {}
    for path in sorted((PILOTS / "imported_recipes").glob("RICARDO_*.json")):
        recipe = json.loads(path.read_text(encoding="utf-8"))
        categories[recipe["recipe_id"]] = recipe.get("recipe_category")
    candidates = []
    for row in sorted(source["recipe_results"], key=lambda item: item["recipe_id"]):
        normal_required = [item for item in row["ingredient_costs"]
                           if not item["optional"] and item["purchasing_policy"] == "NORMAL_PURCHASE"]
        candidates.append(RecipeCandidate(
            recipe_id=row["recipe_id"], recipe_name=row["recipe_name"],
            retailer_id=row["retailer_id"], store_id=row["store_id"],
            known_purchase_cost_cents=int(Decimal(row["purchase_cost"] or "0") * 100),
            normal_purchase_blocker_count=sum(item["ingredient_cost_status"] != "COSTED" for item in normal_required),
            costed_normal_purchase_count=sum(item["ingredient_cost_status"] == "COSTED" for item in normal_required),
            automatic_pantry_check_items=tuple(row["automatic_pantry_check_items"]),
            conditional_pantry_check_items=tuple(row["conditional_pantry_check_items"]),
            age_restricted_items=tuple(row["age_restricted_items"]),
            recipe_category=categories[row["recipe_id"]],
        ))
    return candidates


def generate() -> tuple[dict[str, object], dict[str, object]]:
    rules = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    request_document = json.loads(REQUESTS_PATH.read_text(encoding="utf-8"))
    requests = [PlanRequest.from_dict(row) for row in request_document["requests"]]
    candidates = load_candidates(requests[0].retailer_id)
    settings = SolverSettings(random_seed=rules["solver"]["random_seed"],
                              num_search_workers=rules["solver"]["num_search_workers"],
                              normalized_cost_scale=rules["normalized_cost_scale"])
    plans = [solve_meal_plan(request, candidates, settings) for request in requests]
    plan_document = {"plan_version": "P0.22-1.0", "candidate_recipe_count": len(candidates), "plans": plans}
    frequency = Counter(recipe_id for plan in plans for recipe_id in plan["selected_recipe_ids"])
    pantry_frequency = Counter(item["canonical_id"] for plan in plans
                               for key in ("automatic_pantry_checks", "conditional_pantry_checks")
                               for item in plan[key])
    summary = {
        "summary_version": "P0.22-1.0", "solver_name": "OR-Tools CP-SAT",
        "solver_version": ortools.__version__, "candidate_recipe_count": len(candidates),
        "plan_request_count": len(requests), "optimal_plan_count": sum(p["status"] == "OPTIMAL" for p in plans),
        "feasible_plan_count": sum(p["status"] == "FEASIBLE" for p in plans),
        "infeasible_plan_count": sum(p["status"] == "INFEASIBLE" for p in plans),
        "selected_retailer_id": requests[0].retailer_id,
        "retailer_selection_method": request_document["retailer_selection_method"],
        "retailer_selection_evidence": request_document["retailer_selection_evidence"],
        "normal_purchase_blocker_penalty_cad": rules["normal_purchase_blocker_penalty_cad"],
        "plans": [{key: plan[key] for key in (
            "plan_id", "objective_mode", "status", "selected_recipe_ids", "known_purchase_cost",
            "normal_purchase_blocker_count", "uncertainty_penalty", "optimization_cost",
            "automatic_pantry_check_count", "conditional_pantry_check_count",
            "age_restricted_ingredient_count", "objective_value") } for plan in plans],
        "recipe_selection_frequency": dict(sorted(frequency.items())),
        "pantry_check_frequency": dict(sorted(pantry_frequency.items())),
        "objective_comparison": {plan["plan_id"]: {"formula": plan.get("objective_formula"),
                                                      "objective_value": plan["objective_value"]} for plan in plans},
        "warnings": ["Optimization costs include uncertainty penalties and are not checkout totals."],
        "assumptions": [
            "Super C is selected using only known normal-purchase coverage and unresolved normal-purchase blockers.",
            "A missing known cost has a 0.00 known component only because no safe amount is known; blockers make optimization cost positive.",
            "Automatic and unknown conditional pantry checks add neither base cost nor uncertainty penalty and remain visible.",
            "Recipe category is copied only from imported recipe_category metadata.",
        ],
    }
    write_json(PLANS_PATH, plan_document)
    write_json(SUMMARY_PATH, summary)
    return plan_document, summary


if __name__ == "__main__":
    plans, summary = generate()
    print(f"Generated {len(plans['plans'])} pantry-aware plans with OR-Tools {summary['solver_version']}.")
