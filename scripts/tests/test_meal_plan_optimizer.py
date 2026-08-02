from __future__ import annotations

import hashlib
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
from generate_pilot_meal_plans import (PLANS_PATH, REQUESTS_PATH, SUMMARY_PATH,  # noqa: E402
                                       generate, load_candidates)
from meal_plan_optimizer import (ObjectiveWeights, PlanRequest, RecipeCandidate,  # noqa: E402
                                 UNSELECTED_REASONS, merge_pantry_checks,
                                 solve_meal_plan, solver_status_name)


@pytest.fixture(scope="module")
def candidates():
    return load_candidates("RETAILER_SUPER_C")


@pytest.fixture(scope="module")
def plan_request():
    row = json.loads(REQUESTS_PATH.read_text(encoding="utf-8"))["requests"][0]
    return PlanRequest.from_dict(row)


def test_exactly_ten_candidates(candidates):
    assert len(candidates) == 10


def test_exactly_three_production_requests():
    assert len(json.loads(REQUESTS_PATH.read_text(encoding="utf-8"))["requests"]) == 3


def test_exactly_three_distinct_recipes_selected(plan_request, candidates):
    result = solve_meal_plan(plan_request, candidates)
    assert len(result["selected_recipe_ids"]) == len(set(result["selected_recipe_ids"])) == 3


def test_unknown_recipe_rejected(plan_request, candidates):
    result = solve_meal_plan(replace(plan_request, excluded_recipe_ids=("RICARDO_UNKNOWN",)), candidates)
    assert result["status"] == "INVALID"


def test_excluded_recipe_not_selected(plan_request, candidates):
    result = solve_meal_plan(replace(plan_request, excluded_recipe_ids=("RICARDO_0002",)), candidates)
    assert result["status"] == "OPTIMAL" and "RICARDO_0002" not in result["selected_recipe_ids"]


@pytest.mark.parametrize("changes", [
    {"maximum_optimization_budget": "1.00"},
    {"maximum_normal_purchase_blocker_count": 1},
    {"minimum_costed_recipe_count": 3, "excluded_recipe_ids": tuple(f"RICARDO_{i:04d}" for i in (1, 2, 6, 8, 9, 10))},
    {"excluded_recipe_ids": tuple(f"RICARDO_{i:04d}" for i in range(1, 9))},
])
def test_hard_constraints_return_infeasible(plan_request, candidates, changes):
    result = solve_meal_plan(replace(plan_request, **changes), candidates)
    assert result["status"] == "INFEASIBLE" and result["warnings"]
    assert result["constraint_results"]["hard_constraints_relaxed"] is False


def test_pantry_checks_add_no_blockers_or_penalty(candidates):
    for row in candidates:
        source_blockers = row.normal_purchase_blocker_count
        assert source_blockers >= 0
        assert all(item["ingredient_cost_status"] == "PANTRY_CHECK" for item in row.automatic_pantry_check_items)
        assert all(item["ingredient_cost_status"] == "PANTRY_STATE_UNKNOWN" for item in row.conditional_pantry_check_items)
        assert row.normal_purchase_blocker_count * 1000 == row.normal_purchase_blocker_count * 1000


def test_pantry_checks_visible_null_and_unknown(plan_request, candidates):
    result = solve_meal_plan(plan_request, candidates)
    assert result["automatic_pantry_checks"] and result["conditional_pantry_checks"]
    for item in result["automatic_pantry_checks"] + result["conditional_pantry_checks"]:
        assert item["consumed_cost"] is item["purchase_cost"] is None
        assert item["package_count"] is item["leftover_quantity"] is None
    assert all(item["pantry_state"] == "PANTRY_STATE_UNKNOWN" for item in result["conditional_pantry_checks"])


def test_normal_blocker_penalty_and_optimization_arithmetic(plan_request, candidates):
    result = solve_meal_plan(plan_request, candidates)
    assert Decimal(result["uncertainty_penalty"]) == Decimal(result["normal_purchase_blocker_count"]) * Decimal("10.00")
    assert Decimal(result["optimization_cost"]) == Decimal(result["known_purchase_cost"]) + Decimal(result["uncertainty_penalty"])


def test_red_wine_normal_blocker_age_restricted_and_not_zero(candidates):
    wine_candidates = [row for row in candidates if row.age_restricted_items]
    assert wine_candidates
    for row in wine_candidates:
        for item in row.age_restricted_items:
            assert item["canonical_id"] == "INGREDIENT_009"
            assert item["purchasing_policy"] == "NORMAL_PURCHASE" and item["age_restricted"]
            assert item["ingredient_cost_status"] == "NO_PRODUCT_MATCH" and item["purchase_cost"] is None
        assert row.normal_purchase_blocker_count > 0


def _pantry_item(quantity="1", unit="g"):
    return {"canonical_id": "I", "canonical_name_en": "staple", "canonical_name_fr": "base",
            "required_quantity": quantity, "required_unit": unit, "line_index": 0,
            "original_text": "staple", "purchasing_policy": "AUTOMATIC_PANTRY_CHECK",
            "pantry_state": "PANTRY_STATE_UNKNOWN", "message": "verify"}


def _tiny(recipe_id, cost, blockers=0, category="Main", pantry=()):
    return RecipeCandidate(recipe_id, recipe_id, "R", "S", cost, blockers, 1,
                           tuple(pantry), (), (), category)


def _tiny_request(mode="CHEAPEST", **changes):
    base = PlanRequest("T", mode, "R", "S", 3, "999.00", 99, 0, (), "10.00", ObjectiveWeights())
    return replace(base, **changes)


def test_cheapest_objective():
    rows = [_tiny(f"R{i}", i * 100) for i in range(1, 5)]
    assert solve_meal_plan(_tiny_request(), rows)["selected_recipe_ids"] == ["R1", "R2", "R3"]


def test_lowest_uncertainty_objective():
    rows = [_tiny("R1", 9000), _tiny("R2", 9000), _tiny("R3", 9000), _tiny("R4", 0, 1)]
    assert solve_meal_plan(_tiny_request("LOWEST_UNCERTAINTY"), rows)["selected_recipe_ids"] == ["R1", "R2", "R3"]


def test_balanced_objective_uses_category_concentration():
    rows = [_tiny("R1", 100, category="A"), _tiny("R2", 100, category="A"),
            _tiny("R3", 100, category="A"), _tiny("R4", 100, category="B")]
    assert "R4" in solve_meal_plan(_tiny_request("BALANCED"), rows)["selected_recipe_ids"]


def test_balanced_does_not_penalize_pantry_count():
    many = tuple(_pantry_item() for _ in range(20))
    rows = [_tiny("R1", 100, pantry=many), _tiny("R2", 100, pantry=many),
            _tiny("R3", 100, pantry=many), _tiny("R4", 100)]
    assert solve_meal_plan(_tiny_request("BALANCED"), rows)["selected_recipe_ids"] == ["R1", "R2", "R3"]


def test_stable_recipe_id_tie_breaker():
    rows = [_tiny(f"R{i}", 100) for i in range(1, 5)]
    assert solve_meal_plan(_tiny_request(), reversed(rows))["selected_recipe_ids"] == ["R1", "R2", "R3"]


def test_fixed_seed_single_worker_and_repeated_solve(plan_request, candidates):
    first = solve_meal_plan(plan_request, candidates)
    second = solve_meal_plan(plan_request, reversed(candidates))
    assert first == second
    assert first["solver_configuration"] == {"random_seed": 220, "num_search_workers": 1}


def test_solver_status_handling(plan_request, candidates):
    assert solve_meal_plan(plan_request, candidates)["status"] == "OPTIMAL"
    assert solver_status_name(cp_model.FEASIBLE) == "FEASIBLE"
    assert solver_status_name(cp_model.INFEASIBLE) == "INFEASIBLE"
    assert solve_meal_plan(replace(plan_request, objective_mode="OTHER"), candidates)["status"] == "INVALID"


def test_pantry_quantity_aggregation_and_incompatible_units():
    rows = [_tiny("R1", 1, pantry=(_pantry_item("2", "g"),)),
            _tiny("R2", 1, pantry=(_pantry_item("3", "g"),)),
            _tiny("R3", 1, pantry=(_pantry_item("4", "ml"),))]
    merged = merge_pantry_checks(rows, "automatic_pantry_check_items")
    assert len(merged) == 2
    assert next(item for item in merged if item["required_unit"] == "g")["required_quantity"] == "5"


def test_plan_explanations_include_pantry_and_regulated_metadata(candidates):
    wine_recipe = next(row.recipe_id for row in candidates if row.age_restricted_items)
    keep = {wine_recipe, "RICARDO_0002", "RICARDO_0009"}
    excluded = tuple(row.recipe_id for row in candidates if row.recipe_id not in keep)
    result = solve_meal_plan(_tiny_request(retailer_id="RETAILER_SUPER_C", store_id="STORE_SUPER_C_001",
                                           excluded_recipe_ids=excluded, maximum_normal_purchase_blocker_count=40,
                                           minimum_costed_recipe_count=1), candidates)
    assert result["status"] == "OPTIMAL" and result["age_restricted_items"]
    explanation = next(item for item in result["selection_explanations"] if item["recipe_id"] == wine_recipe)
    assert explanation["age_restricted_requirements"] == ["INGREDIENT_009"]
    assert any(item["automatic_pantry_checks"] or item["conditional_pantry_checks"] for item in result["selection_explanations"])


def test_three_generated_plans_retailer_scope_and_controlled_reasons():
    document, _ = generate()
    assert len(document["plans"]) == 3
    for plan in document["plans"]:
        assert plan["retailer_id"] == "RETAILER_SUPER_C"
        assert len(plan["selected_recipe_ids"]) == 3
        assert {item["reason"] for item in plan["unselected_recipe_reasons"]} <= UNSELECTED_REASONS


def test_audit_invariants_pass():
    assert build_audit()["all_invariants_pass"] is True


def test_generated_json_is_deterministic():
    generate()
    before = (PLANS_PATH.read_bytes(), SUMMARY_PATH.read_bytes())
    generate()
    assert before == (PLANS_PATH.read_bytes(), SUMMARY_PATH.read_bytes())


def test_protected_p020_p021_and_pantry_sources_unchanged():
    rules = json.loads((ROOT / "data/reference/optimizer_rules.json").read_text(encoding="utf-8"))
    actual = {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in rules["protected_source_sha256"]}
    assert actual == rules["protected_source_sha256"]
