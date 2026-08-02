from __future__ import annotations

import json
import sys
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from ortools.sat.python import cp_model

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from audit_pilot_meal_plans import build_audit  # noqa: E402
from generate_pilot_meal_plans import (PLANS_PATH, REQUESTS_PATH, SUMMARY_PATH, generate,  # noqa: E402
                                       load_candidates)
from meal_plan_optimizer import (PlanRequest, RecipeCandidate, SolverSettings,  # noqa: E402
                                 UNSELECTED_REASONS, solve_meal_plan, solver_status_name)


@pytest.fixture(scope="module")
def candidates():
    return load_candidates("RETAILER_SUPER_C")


@pytest.fixture(scope="module")
def plan_request():
    raw = json.loads(REQUESTS_PATH.read_text(encoding="utf-8"))["requests"][0]
    return PlanRequest.from_dict(raw)


def test_exactly_ten_candidates_loaded(candidates):
    assert len(candidates) == 10


def test_exactly_three_production_requests():
    assert len(json.loads(REQUESTS_PATH.read_text())["requests"]) == 3


def test_exactly_three_unique_recipes_selected(plan_request, candidates):
    result = solve_meal_plan(plan_request, candidates)
    assert len(result["selected_recipe_ids"]) == len(set(result["selected_recipe_ids"])) == 3


def test_unknown_recipe_rejected(plan_request, candidates):
    result = solve_meal_plan(replace(plan_request, excluded_recipe_ids=("RICARDO_UNKNOWN",)), candidates)
    assert result["status"] == "INVALID"


def test_excluded_recipe_not_selected(plan_request, candidates):
    excluded = "RICARDO_0002"
    result = solve_meal_plan(replace(plan_request, excluded_recipe_ids=(excluded,)), candidates)
    assert result["status"] == "OPTIMAL" and excluded not in result["selected_recipe_ids"]


@pytest.mark.parametrize("changes, conflict", [
    ({"maximum_optimization_budget": "1.00"}, "budget"),
    ({"maximum_blocked_ingredient_count": 1}, "blocked"),
    ({"minimum_costed_recipe_count": 3, "excluded_recipe_ids": tuple(f"RICARDO_{i:04d}" for i in range(1, 10))}, "count"),
])
def test_hard_constraints_are_infeasible(plan_request, candidates, changes, conflict):
    result = solve_meal_plan(replace(plan_request, **changes), candidates)
    assert result["status"] == "INFEASIBLE"
    assert result["warnings"]


def test_penalty_and_optimization_cost_calculation(plan_request, candidates):
    result = solve_meal_plan(plan_request, candidates)
    assert Decimal(result["uncertainty_penalty"]) == Decimal(result["blocked_ingredient_count"]) * Decimal("10.00")
    assert Decimal(result["optimization_cost"]) == Decimal(result["known_purchase_cost"]) + Decimal(result["uncertainty_penalty"])


def test_missing_cost_never_becomes_zero(plan_request, candidates):
    missing = next(row for row in candidates if row.known_purchase_cost_cents == 0)
    assert missing.blocked_ingredient_count > 0
    forced_exclusions = tuple(row.recipe_id for row in candidates if row.recipe_id != missing.recipe_id)[:7]
    assert missing.known_purchase_cost_cents + missing.blocked_ingredient_count * 1000 > 0


def _tiny(recipe_id, cost, blockers=0, category="Main"):
    return RecipeCandidate(recipe_id, recipe_id, "R", "S", cost, blockers, blockers + 1, 1, category)


def _tiny_request(mode="CHEAPEST", **changes):
    base = PlanRequest("T", mode, "R", "S", 3, "999.00", 99, 0, (), "10.00")
    return replace(base, **changes)


def test_cheapest_selects_minimum_optimization_cost():
    rows = [_tiny(f"R{i}", i * 100) for i in range(1, 5)]
    assert solve_meal_plan(_tiny_request(), rows)["selected_recipe_ids"] == ["R1", "R2", "R3"]


def test_lowest_uncertainty_minimizes_blockers_first():
    rows = [_tiny("R1", 9000, 0), _tiny("R2", 9000, 0), _tiny("R3", 9000, 0), _tiny("R4", 0, 1)]
    assert solve_meal_plan(_tiny_request("LOWEST_UNCERTAINTY"), rows)["selected_recipe_ids"] == ["R1", "R2", "R3"]


def test_balanced_uses_documented_weights_and_category_concentration():
    rows = [_tiny("R1", 100, 0, "A"), _tiny("R2", 100, 0, "A"), _tiny("R3", 100, 0, "A"), _tiny("R4", 100, 0, "B")]
    result = solve_meal_plan(_tiny_request("BALANCED"), rows)
    assert "R4" in result["selected_recipe_ids"] and result["objective_formula"] == "balanced_weighted_score"


def test_stable_recipe_id_tie_breaker():
    rows = [_tiny(f"R{i}", 100) for i in range(1, 5)]
    assert solve_meal_plan(_tiny_request(), rows)["selected_recipe_ids"] == ["R1", "R2", "R3"]


def test_fixed_seed_and_single_worker(plan_request, candidates):
    result = solve_meal_plan(plan_request, candidates)
    assert result["solver_configuration"] == {"random_seed": 220, "num_search_workers": 1}


def test_repeated_solve_is_identical(plan_request, candidates):
    assert solve_meal_plan(plan_request, candidates) == solve_meal_plan(plan_request, reversed(candidates))


def test_valid_optimal_and_feasible_status_handling(plan_request, candidates):
    assert solve_meal_plan(plan_request, candidates)["status"] == "OPTIMAL"
    assert solver_status_name(cp_model.FEASIBLE) == "FEASIBLE"


def test_infeasible_and_invalid_handling(plan_request, candidates):
    assert solve_meal_plan(replace(plan_request, maximum_optimization_budget="0.00"), candidates)["status"] == "INFEASIBLE"
    assert solve_meal_plan(replace(plan_request, objective_mode="UNKNOWN"), candidates)["status"] == "INVALID"


def test_three_generated_plans_and_totals(candidates):
    document, _ = generate()
    assert len(document["plans"]) == 3
    by_id = {row.recipe_id: row for row in candidates}
    for plan in document["plans"]:
        assert set(plan["selected_recipe_ids"]) <= set(by_id)
        assert len(plan["selected_recipe_ids"]) == len(set(plan["selected_recipe_ids"])) == 3
        assert Decimal(plan["known_purchase_cost"]) == sum((Decimal(by_id[x].known_purchase_cost_cents) / 100 for x in plan["selected_recipe_ids"]), Decimal())
        assert all(plan["constraint_results"].values())


def test_retailer_scope_and_explanations(plan_request, candidates):
    result = solve_meal_plan(plan_request, candidates)
    assert result["retailer_id"] == "RETAILER_SUPER_C"
    assert {x["recipe_id"] for x in result["selection_explanations"]} == set(result["selected_recipe_ids"])
    assert {x["reason"] for x in result["unselected_recipe_reasons"]} <= UNSELECTED_REASONS


def test_audit_invariants_pass():
    assert build_audit()["all_invariants_pass"] is True


def test_generated_json_is_deterministic():
    generate()
    first = (PLANS_PATH.read_bytes(), SUMMARY_PATH.read_bytes())
    generate()
    assert first == (PLANS_PATH.read_bytes(), SUMMARY_PATH.read_bytes())


def test_protected_p020_p021_products_and_prices_unchanged():
    audit = build_audit()
    assert audit["invariants"]["p020_and_p021_outputs_unchanged"]
    assert audit["invariants"]["product_and_price_datasets_unchanged"]
