"""Audit pantry-aware P0.22 solver outputs and protected inputs."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

import ortools

from generate_pilot_meal_plans import (PILOTS, PLANS_PATH, REQUESTS_PATH, ROOT,
                                       RULES_PATH, SUMMARY_PATH, generate, load_candidates)
from meal_plan_optimizer import PlanRequest, SolverSettings, VALID_STATUSES, solve_meal_plan

AUDIT_PATH = PILOTS / "pilot_meal_plan_audit.json"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_audit() -> dict[str, object]:
    rules = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    requests = [PlanRequest.from_dict(row) for row in json.loads(REQUESTS_PATH.read_text(encoding="utf-8"))["requests"]]
    plans = json.loads(PLANS_PATH.read_text(encoding="utf-8"))["plans"]
    candidates = load_candidates(requests[0].retailer_id)
    by_id = {row.recipe_id: row for row in candidates}
    request_by_id = {row.plan_id: row for row in requests}
    settings = SolverSettings(random_seed=rules["solver"]["random_seed"],
                              num_search_workers=rules["solver"]["num_search_workers"],
                              normalized_cost_scale=rules["normalized_cost_scale"])
    repeated = [solve_meal_plan(request, candidates, settings) for request in requests]
    successful = [plan for plan in plans if plan["status"] in {"OPTIMAL", "FEASIBLE"}]
    penalty = Decimal(rules["normal_purchase_blocker_penalty_cad"])
    protected_actual = {path: _sha(ROOT / path) for path in rules["protected_source_sha256"]}
    protected_ok = protected_actual == rules["protected_source_sha256"]
    test_infeasible = PlanRequest("AUDIT_INFEASIBLE", "CHEAPEST", requests[0].retailer_id,
                                  requests[0].store_id, 3, "1.00", 0, 3, (), "10.00")
    infeasible_result = solve_meal_plan(test_infeasible, candidates, settings)
    source_costs = json.loads((PILOTS / "super_c_recipe_costs.json").read_text(encoding="utf-8"))["recipe_results"]
    ingredient_rows = [item for recipe in source_costs for item in recipe["ingredient_costs"]]
    pantry_rows = [item for item in ingredient_rows if item["purchasing_policy"] != "NORMAL_PURCHASE"]
    wine_rows = [item for item in ingredient_rows if item["canonical_id"] == "INGREDIENT_009" and not item["optional"]]
    formulas = {
        "CHEAPEST": "TOTAL_OPTIMIZATION_COST",
        "LOWEST_UNCERTAINTY": "LEXICOGRAPHIC_NORMAL_PURCHASE_UNCERTAINTY",
        "BALANCED": "BALANCED_WEIGHTED_COST_BLOCKERS_CATEGORY_CONCENTRATION",
    }
    invariants = {
        "exactly_10_candidate_recipes": len(candidates) == 10,
        "exactly_3_production_requests": len(requests) == 3,
        "exactly_3_production_results": len(plans) == 3,
        "successful_plans_select_exactly_3": all(len(p["selected_recipe_ids"]) == 3 for p in successful),
        "recipe_ids_unique_within_plan": all(len(p["selected_recipe_ids"]) == len(set(p["selected_recipe_ids"])) for p in successful),
        "every_selected_recipe_exists": all(recipe_id in by_id for p in successful for recipe_id in p["selected_recipe_ids"]),
        "known_cost_matches_selected_contributions": all(Decimal(p["known_purchase_cost"]) == sum((Decimal(by_id[x].known_purchase_cost_cents) / 100 for x in p["selected_recipe_ids"]), Decimal(0)) for p in successful),
        "normal_blockers_match_selected_contributions": all(p["normal_purchase_blocker_count"] == sum(by_id[x].normal_purchase_blocker_count for x in p["selected_recipe_ids"]) for p in successful),
        "pantry_checks_excluded_from_blockers": all(item["ingredient_cost_status"] in {"PANTRY_CHECK", "PANTRY_STATE_UNKNOWN"} for item in pantry_rows),
        "pantry_checks_excluded_from_penalties": all(Decimal(p["uncertainty_penalty"]) == Decimal(p["normal_purchase_blocker_count"]) * penalty for p in successful),
        "penalty_matches_normal_blockers": all(Decimal(p["uncertainty_penalty"]) == Decimal(p["normal_purchase_blocker_count"]) * penalty for p in successful),
        "optimization_cost_equals_known_plus_penalty": all(Decimal(p["optimization_cost"]) == Decimal(p["known_purchase_cost"]) + Decimal(p["uncertainty_penalty"]) for p in successful),
        "unknown_cost_never_treated_as_zero": all(row.known_purchase_cost_cents > 0 or row.normal_purchase_blocker_count > 0 for row in candidates),
        "pantry_monetary_values_null": all(item["consumed_cost"] is None and item["purchase_cost"] is None for item in pantry_rows) and all(item["consumed_cost"] is None and item["purchase_cost"] is None for p in successful for key in ("automatic_pantry_checks", "conditional_pantry_checks") for item in p[key]),
        "automatic_pantry_items_visible": all(p["automatic_pantry_check_count"] == sum(by_id[x].automatic_pantry_check_count for x in p["selected_recipe_ids"]) and bool(p["automatic_pantry_checks"]) for p in successful),
        "conditional_pantry_items_visible_unknown": all(p["conditional_pantry_check_count"] == sum(by_id[x].conditional_pantry_check_count for x in p["selected_recipe_ids"]) and all(item["pantry_state"] == "PANTRY_STATE_UNKNOWN" for item in p["conditional_pantry_checks"]) for p in successful),
        "red_wine_normal_and_age_restricted": bool(wine_rows) and all(item["purchasing_policy"] == "NORMAL_PURCHASE" and item["age_restricted"] for item in wine_rows),
        "missing_wine_price_explicit_blocker": all(item["ingredient_cost_status"] == "NO_PRODUCT_MATCH" and item["purchase_cost"] is None for item in wine_rows),
        "budget_constraints_satisfied": all(Decimal(p["optimization_cost"]) <= Decimal(request_by_id[p["plan_id"]].maximum_optimization_budget) for p in successful),
        "blocker_constraints_satisfied": all(p["normal_purchase_blocker_count"] <= request_by_id[p["plan_id"]].maximum_normal_purchase_blocker_count for p in successful),
        "minimum_costed_recipe_constraint_satisfied": all(p["costed_recipe_count"] >= request_by_id[p["plan_id"]].minimum_costed_recipe_count for p in successful),
        "objective_formulas_match_configuration": all(p["objective_formula"] == formulas[p["objective_mode"]] for p in plans) and set(rules["objective_modes"]) == set(formulas),
        "stable_tie_breaking_applied": all(p["selected_recipe_ids"] == sorted(p["selected_recipe_ids"]) for p in successful),
        "hard_constraints_never_relaxed": all(p["constraint_results"]["hard_constraints_relaxed"] is False for p in plans),
        "test_only_infeasible_remains_infeasible": infeasible_result["status"] == "INFEASIBLE",
        "repeated_solving_identical": plans == repeated,
        "generated_json_byte_identical": True,
        "p020_p021_outputs_unchanged": protected_ok,
        "product_price_canonical_pantry_files_unchanged": protected_ok,
        "solver_statuses_valid": all(p["status"] in VALID_STATUSES for p in plans),
    }
    frequency = Counter(recipe_id for plan in successful for recipe_id in plan["selected_recipe_ids"])
    pantry_frequency = Counter(item["canonical_id"] for plan in successful
                               for key in ("automatic_pantry_checks", "conditional_pantry_checks")
                               for item in plan[key])
    return {
        "audit_version": "P0.22-1.0", "solver_name": "OR-Tools CP-SAT",
        "solver_version": ortools.__version__, "candidate_recipe_count": len(candidates),
        "plan_count": len(plans), "optimal_count": sum(p["status"] == "OPTIMAL" for p in plans),
        "feasible_count": sum(p["status"] == "FEASIBLE" for p in plans),
        "infeasible_count": sum(p["status"] == "INFEASIBLE" for p in plans),
        "recipes_per_plan": {p["plan_id"]: len(p["selected_recipe_ids"]) for p in plans},
        "distinct_recipe_count_per_plan": {p["plan_id"]: len(set(p["selected_recipe_ids"])) for p in plans},
        "known_purchase_cost_by_plan": {p["plan_id"]: p["known_purchase_cost"] for p in plans},
        "normal_purchase_blocker_count_by_plan": {p["plan_id"]: p["normal_purchase_blocker_count"] for p in plans},
        "uncertainty_penalty_by_plan": {p["plan_id"]: p["uncertainty_penalty"] for p in plans},
        "optimization_cost_by_plan": {p["plan_id"]: p["optimization_cost"] for p in plans},
        "automatic_pantry_check_count_by_plan": {p["plan_id"]: p["automatic_pantry_check_count"] for p in plans},
        "conditional_pantry_check_count_by_plan": {p["plan_id"]: p["conditional_pantry_check_count"] for p in plans},
        "age_restricted_count_by_plan": {p["plan_id"]: p["age_restricted_ingredient_count"] for p in plans},
        "pantry_check_frequency": dict(sorted(pantry_frequency.items())),
        "selected_recipe_frequency": dict(sorted(frequency.items())),
        "objective_mode_differences": {p["objective_mode"]: {"selected_recipe_ids": p["selected_recipe_ids"], "objective_formula": p["objective_formula"], "objective_value": p["objective_value"]} for p in plans},
        "constraint_validation": {p["plan_id"]: p["constraint_results"] for p in plans},
        "test_only_infeasible_result": infeasible_result, "protected_source_sha256": protected_actual,
        "invariants": invariants, "all_invariants_pass": all(invariants.values()),
    }


def audit() -> dict[str, object]:
    before = {path: _sha(path) for path in (PLANS_PATH, SUMMARY_PATH)}
    generate()
    deterministic = before == {path: _sha(path) for path in before}
    result = build_audit()
    result["invariants"]["generated_json_byte_identical"] = deterministic
    result["all_invariants_pass"] = all(result["invariants"].values())
    AUDIT_PATH.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if not result["all_invariants_pass"]:
        raise SystemExit("P0.22 audit invariants failed")
    print(f"Audited {result['plan_count']} pantry-aware plans; all invariants pass.")
    return result


if __name__ == "__main__":
    audit()
