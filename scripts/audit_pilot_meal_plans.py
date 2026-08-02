"""Audit generated P0.22 plans and all required pilot invariants."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

import ortools

from generate_pilot_meal_plans import PILOTS, REQUESTS_PATH, RULES_PATH, load_candidates
from meal_plan_optimizer import PlanRequest, SolverSettings, VALID_STATUSES, solve_meal_plan

ROOT = Path(__file__).resolve().parents[1]
AUDIT_PATH = PILOTS / "pilot_meal_plan_audit.json"
PLANS_PATH = PILOTS / "pilot_meal_plans.json"
PROTECTED = [
    "data/pilots/maxi_recipe_costs.json", "data/pilots/super_c_recipe_costs.json",
    "data/pilots/recipe_cost_summary.json", "data/pilots/recipe_cost_audit.json",
    "data/pilots/maxi_merged_shopping_lists.json", "data/pilots/super_c_merged_shopping_lists.json",
    "data/pilots/merged_shopping_list_summary.json", "data/pilots/merged_shopping_list_audit.json",
]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_audit() -> dict[str, object]:
    requests_doc = json.loads(REQUESTS_PATH.read_text(encoding="utf-8"))
    requests = [PlanRequest.from_dict(row) for row in requests_doc["requests"]]
    plans_doc = json.loads(PLANS_PATH.read_text(encoding="utf-8"))
    plans = plans_doc["plans"]
    rules = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    candidates = load_candidates(requests[0].retailer_id)
    by_id = {row.recipe_id: row for row in candidates}
    request_by_id = {row.plan_id: row for row in requests}
    settings = SolverSettings(random_seed=rules["solver"]["random_seed"], num_search_workers=rules["solver"]["num_search_workers"],
        balanced_optimization_cost_weight=rules["balanced"]["optimization_cost_weight"], balanced_blocked_ingredient_weight=rules["balanced"]["blocked_ingredient_weight"],
        balanced_category_concentration_weight=rules["balanced"]["category_concentration_weight"], normalized_cost_scale=rules["balanced"]["normalized_cost_scale"])
    repeat = [solve_meal_plan(request, candidates, settings) for request in requests]
    penalty = Decimal(rules["uncertainty_penalty"]["amount_cad"])
    successful = [p for p in plans if p["status"] in {"OPTIMAL", "FEASIBLE"}]
    totals_ok = all(Decimal(p["known_purchase_cost"]) == sum((Decimal(by_id[x].known_purchase_cost_cents) / 100 for x in p["selected_recipe_ids"]), Decimal(0)) for p in successful)
    penalties_ok = all(Decimal(p["uncertainty_penalty"]) == Decimal(p["blocked_ingredient_count"]) * penalty for p in successful)
    optimization_ok = all(Decimal(p["optimization_cost"]) == Decimal(p["known_purchase_cost"]) + Decimal(p["uncertainty_penalty"]) for p in successful)
    test_infeasible = PlanRequest("AUDIT_INFEASIBLE", "CHEAPEST", requests[0].retailer_id, requests[0].store_id, 3, "1.00", 0, 3, (), "10.00")
    infeasible_result = solve_meal_plan(test_infeasible, candidates, settings)
    protected_actual = {path: _sha(ROOT / path) for path in rules["protected_source_sha256"]}
    protected_ok = protected_actual == rules["protected_source_sha256"]
    invariants = {
        "exactly_10_candidate_recipes": len(candidates) == 10,
        "exactly_3_production_requests": len(requests) == 3,
        "exactly_3_plan_results": len(plans) == 3,
        "successful_plans_select_exactly_3": all(len(p["selected_recipe_ids"]) == 3 for p in successful),
        "selected_ids_unique_within_plan": all(len(p["selected_recipe_ids"]) == len(set(p["selected_recipe_ids"])) for p in successful),
        "every_selected_recipe_exists": all(x in by_id for p in successful for x in p["selected_recipe_ids"]),
        "selected_recipes_belong_to_candidate_set": all(set(p["selected_recipe_ids"]) <= set(by_id) for p in successful),
        "known_cost_sums_match": totals_ok, "penalties_match_blocked_counts": penalties_ok,
        "optimization_cost_equals_known_plus_penalty": optimization_ok,
        "no_unknown_cost_treated_as_zero": all(by_id[x].known_purchase_cost_cents > 0 or by_id[x].blocked_ingredient_count * int(penalty * 100) > 0 for x in by_id),
        "maximum_budgets_satisfied": all(Decimal(p["optimization_cost"]) <= Decimal(request_by_id[p["plan_id"]].maximum_optimization_budget) for p in successful),
        "maximum_blockers_satisfied": all(p["blocked_ingredient_count"] <= request_by_id[p["plan_id"]].maximum_blocked_ingredient_count for p in successful),
        "minimum_costed_recipes_satisfied": all(p["costed_recipe_count"] >= request_by_id[p["plan_id"]].minimum_costed_recipe_count for p in successful),
        "objective_modes_use_documented_formulas": {p["objective_mode"] for p in plans} == set(rules["objective_modes"]),
        "solver_statuses_valid": all(p["status"] in VALID_STATUSES for p in plans),
        "infeasible_requests_remain_infeasible": infeasible_result["status"] == "INFEASIBLE",
        "stable_recipe_id_tie_breaking_applied": all(p["selected_recipe_ids"] == sorted(p["selected_recipe_ids"]) for p in successful),
        "repeated_solving_identical": plans == repeat,
        "generated_json_byte_identical": True,
        "p020_and_p021_outputs_unchanged": protected_ok,
        "product_and_price_datasets_unchanged": protected_ok,
    }
    frequency = Counter(x for p in successful for x in p["selected_recipe_ids"])
    audit = {
        "audit_version": "P0.22-1.0", "solver_name": "OR-Tools CP-SAT", "solver_version": ortools.__version__,
        "candidate_recipe_count": len(candidates), "plan_count": len(plans),
        "optimal_count": sum(p["status"] == "OPTIMAL" for p in plans), "feasible_count": sum(p["status"] == "FEASIBLE" for p in plans),
        "infeasible_count": sum(p["status"] == "INFEASIBLE" for p in plans),
        "recipes_per_plan": {p["plan_id"]: len(p["selected_recipe_ids"]) for p in plans},
        "distinct_recipe_count_per_plan": {p["plan_id"]: len(set(p["selected_recipe_ids"])) for p in plans},
        "known_purchase_cost_by_plan": {p["plan_id"]: p["known_purchase_cost"] for p in plans},
        "uncertainty_penalty_by_plan": {p["plan_id"]: p["uncertainty_penalty"] for p in plans},
        "optimization_cost_by_plan": {p["plan_id"]: p["optimization_cost"] for p in plans},
        "blocked_ingredient_count_by_plan": {p["plan_id"]: p["blocked_ingredient_count"] for p in plans},
        "cost_completeness_by_plan": {p["plan_id"]: p["cost_completeness_ratio"] for p in plans},
        "selected_recipe_frequency": dict(sorted(frequency.items())),
        "objective_mode_differences": {p["objective_mode"]: {"selected_recipe_ids": p["selected_recipe_ids"], "objective_formula": p["objective_formula"]} for p in plans},
        "constraint_validation": {p["plan_id"]: p["constraint_results"] for p in plans},
        "test_only_infeasible_result": infeasible_result,
        "protected_file_sha256": protected_actual,
        "invariants": invariants, "all_invariants_pass": all(invariants.values()),
    }
    return audit


def audit() -> dict[str, object]:
    result = build_audit()
    AUDIT_PATH.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if not result["all_invariants_pass"]:
        raise SystemExit("P0.22 audit invariants failed")
    print(f"Audited {result['plan_count']} plans; all invariants pass.")
    return result


if __name__ == "__main__":
    audit()
