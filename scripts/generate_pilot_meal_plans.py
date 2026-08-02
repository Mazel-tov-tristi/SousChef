"""Generate the three deterministic P0.22 pilot meal plans."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import ortools

from meal_plan_optimizer import PlanRequest, RecipeCandidate, SolverSettings, solve_meal_plan

ROOT = Path(__file__).resolve().parents[1]
PILOTS = ROOT / "data" / "pilots"
RULES_PATH = ROOT / "data" / "reference" / "optimizer_rules.json"
REQUESTS_PATH = PILOTS / "optimizer_plan_requests.json"
PLANS_PATH = PILOTS / "pilot_meal_plans.json"
SUMMARY_PATH = PILOTS / "pilot_meal_plan_summary.json"


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_candidates(retailer_id: str) -> list[RecipeCandidate]:
    filename = "super_c_recipe_costs.json" if retailer_id == "RETAILER_SUPER_C" else "maxi_recipe_costs.json"
    source = json.loads((PILOTS / filename).read_text(encoding="utf-8"))
    categories = {}
    for path in sorted((PILOTS / "imported_recipes").glob("RICARDO_*.json")):
        recipe = json.loads(path.read_text(encoding="utf-8"))
        categories[recipe["recipe_id"]] = recipe.get("recipe_category")
    candidates = []
    for row in sorted(source["recipe_results"], key=lambda item: item["recipe_id"]):
        candidates.append(RecipeCandidate(
            recipe_id=row["recipe_id"], recipe_name=row["recipe_name"],
            retailer_id=row["retailer_id"], store_id=row["store_id"],
            known_purchase_cost_cents=int(round(float(row["purchase_cost"] or "0") * 100)),
            blocked_ingredient_count=row["blocked_ingredient_count"],
            required_ingredient_count=row["required_ingredient_count"],
            costed_ingredient_count=row["costed_ingredient_count"], category=categories[row["recipe_id"]],
        ))
    return candidates


def generate() -> tuple[dict[str, object], dict[str, object]]:
    rules = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    request_document = json.loads(REQUESTS_PATH.read_text(encoding="utf-8"))
    requests = [PlanRequest.from_dict(row) for row in request_document["requests"]]
    retailer_id = requests[0].retailer_id
    candidates = load_candidates(retailer_id)
    settings = SolverSettings(
        random_seed=rules["solver"]["random_seed"], num_search_workers=rules["solver"]["num_search_workers"],
        balanced_optimization_cost_weight=rules["balanced"]["optimization_cost_weight"],
        balanced_blocked_ingredient_weight=rules["balanced"]["blocked_ingredient_weight"],
        balanced_category_concentration_weight=rules["balanced"]["category_concentration_weight"],
        normalized_cost_scale=rules["balanced"]["normalized_cost_scale"],
    )
    plans = [solve_meal_plan(request, candidates, settings) for request in requests]
    plan_document = {"plan_version": "P0.22-1.0", "candidate_recipe_count": len(candidates), "plans": plans}
    frequency = Counter(recipe_id for plan in plans for recipe_id in plan["selected_recipe_ids"])
    summary = {
        "summary_version": "P0.22-1.0", "solver_name": "OR-Tools CP-SAT",
        "solver_version": ortools.__version__, "candidate_recipe_count": len(candidates),
        "plan_request_count": len(requests),
        "optimal_plan_count": sum(p["status"] == "OPTIMAL" for p in plans),
        "feasible_plan_count": sum(p["status"] == "FEASIBLE" for p in plans),
        "infeasible_plan_count": sum(p["status"] == "INFEASIBLE" for p in plans),
        "selected_retailer_id": retailer_id,
        "uncertainty_penalty_policy": rules["uncertainty_penalty"],
        "plans": [{k: plan[k] for k in ("plan_id", "objective_mode", "status", "selected_recipe_ids", "known_purchase_cost", "uncertainty_penalty", "optimization_cost", "blocked_ingredient_count", "objective_value")} for plan in plans],
        "recipe_selection_frequency": dict(sorted(frequency.items())),
        "objective_comparison": {plan["plan_id"]: {"formula": plan.get("objective_formula"), "objective_value": plan["objective_value"]} for plan in plans},
        "warnings": ["Optimization costs include explicit uncertainty penalties and are not checkout totals."],
        "assumptions": [
            "Super C is used because 9 of 10 recipes have usable known purchase cost, versus 8 of 10 at Maxi.",
            "A recipe with no known purchase cost retains a known component of 0.00 but receives a penalty for every blocked required line; its optimization cost is never zero.",
            "Recipe category is copied only from imported recipe_category metadata.",
        ],
    }
    write_json(PLANS_PATH, plan_document)
    write_json(SUMMARY_PATH, summary)
    return plan_document, summary


if __name__ == "__main__":
    plans, summary = generate()
    print(f"Generated {len(plans['plans'])} plans with OR-Tools {summary['solver_version']}.")
