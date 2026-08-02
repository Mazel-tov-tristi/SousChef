from __future__ import annotations

import hashlib
import json
import sys
from types import SimpleNamespace
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from audit_pilot_recipe_costs import SOURCE_PATHS, audit, source_files
from calculate_pilot_recipe_costs import generate
from recipe_costing import calculate_costs, cost_ingredient, cost_recipe, money, units_compatible


def policy(value, restricted=False):
    return {"I": SimpleNamespace(purchasing_policy=value, age_restricted=restricted)}


def line(**changes):
    value = {"recipe_id": "R", "line_index": 0, "original_text": "ingredient", "normalized_quantity_min": "12", "canonical_unit": "unit", "optional": False, "status": "PARSED", "warnings": []}
    value.update(changes)
    return value


def product(product_id="P1", **changes):
    value = {"canonical_id": "I", "pilot_product_id": product_id, "retailer_id": "RET", "store_id": "STORE", "price_observation_id": f"PRICE_{product_id}", "current_price": "8.00", "normalized_package_quantity": "12", "normalized_package_unit": "unit", "package_costing_status": "READY", "eligible_for_costing": True}
    value.update(changes)
    return value


@pytest.mark.parametrize(("required", "package", "price", "expected"), [
    ("300", "454", "8.00", (1, "5.29", "8.00")),
    ("300", "500", "4.00", (1, "2.40", "4.00")),
    ("6", "12", "4.20", (1, "2.10", "4.20")),
])
def test_exact_consumed_cost_by_dimension(required, package, price, expected):
    packages, consumed, purchase = calculate_costs(required, package, price)
    assert (packages, money(consumed), money(purchase)) == expected


def test_whole_package_purchase_cost(): assert money(calculate_costs("1", "12", "4.17")[2]) == "4.17"
def test_multiple_packages_required(): assert calculate_costs("13", "12", "4.17")[0] == 2
def test_exact_package_boundary(): assert calculate_costs("24", "12", "4.17")[0] == 2
def test_decimal_arithmetic(): assert money(calculate_costs("0.1", "0.3", "0.3")[1]) == "0.10"
def test_half_up_rounding(): assert money(Decimal("1.005")) == "1.01"


@pytest.mark.parametrize(("a", "b"), [("gram", "g"), ("millilitre", "ml"), ("unit", "unit")])
def test_compatible_units(a, b): assert units_compatible(a, b)


@pytest.mark.parametrize(("a", "b"), [("gram", "ml"), ("unit", "g")])
def test_incompatible_units(a, b): assert not units_compatible(a, b)


def test_missing_quantity_blocked(): assert cost_ingredient(line(normalized_quantity_min=None), "I", [product()], "RET", "STORE")["ingredient_cost_status"] == "MISSING_QUANTITY"
def test_missing_price_blocked(): assert cost_ingredient(line(), "I", [product(current_price=None, package_costing_status="MISSING_PRICE")], "RET", "STORE")["ingredient_cost_status"] == "MISSING_PRICE"
def test_variable_weight_blocked(): assert cost_ingredient(line(), "I", [product(normalized_package_quantity=None, normalized_package_unit=None, package_costing_status="VARIABLE_WEIGHT")], "RET", "STORE")["ingredient_cost_status"] == "VARIABLE_WEIGHT"


@pytest.mark.parametrize(("value", "status"), [("AUTOMATIC_PANTRY_CHECK", "PANTRY_CHECK"), ("CONDITIONAL_PANTRY_CHECK", "PANTRY_STATE_UNKNOWN")])
def test_pantry_cost_null_excluded_and_not_blocked(value, status):
    result = cost_recipe("R", [line()], {("R", 0): "I"}, [product()], "RET", "STORE", policy_by_id=policy(value))
    item = result["ingredient_costs"][0]
    assert item["ingredient_cost_status"] == status
    assert item["consumed_cost"] is item["purchase_cost"] is None
    assert item["pantry_check_required"] and not item["included_in_base_cost"]
    assert result["blocked_ingredient_count"] == 0 and result["status"] == "COMPLETE"


def test_pantry_quantity_preserved_and_quantity_free_visible():
    known = cost_ingredient(line(normalized_quantity_min="12"), "I", [], "RET", "STORE", policy("AUTOMATIC_PANTRY_CHECK"))
    unknown = cost_ingredient(line(normalized_quantity_min=None), "I", [], "RET", "STORE", policy("AUTOMATIC_PANTRY_CHECK"))
    assert known["required_quantity"] == "12"
    assert unknown["ingredient_cost_status"] == "PANTRY_CHECK" and unknown["required_quantity"] is None
    assert "pantry_quantity_unknown" in unknown["warnings"]


def test_red_wine_normal_restricted_missing_product_blocker():
    result = cost_ingredient(line(), "I", [], "RET", "STORE", policy("NORMAL_PURCHASE", True))
    assert result["purchasing_policy"] == "NORMAL_PURCHASE" and result["age_restricted"]
    assert result["ingredient_cost_status"] == "NO_PRODUCT_MATCH" and result["purchase_cost"] is None


def test_optional_excluded_and_stored_separately():
    result = cost_recipe("R", [line(optional=True)], {("R", 0): "I"}, [product()], "RET", "STORE", Decimal(2))
    assert result["consumed_cost"] is None and result["optional_consumed_cost"] == "8.00"
    assert result["ingredient_costs"][0]["ingredient_cost_status"] == "OPTIONAL_EXCLUDED"


def test_no_canonical_match_visible(): assert cost_ingredient(line(), None, [], "RET", "STORE")["ingredient_cost_status"] == "NO_CANONICAL_MATCH"
def test_no_product_match_visible(): assert cost_ingredient(line(), "I", [], "RET", "STORE")["ingredient_cost_status"] == "NO_PRODUCT_MATCH"
def test_ambiguous_source_not_guessed(): assert cost_ingredient(line(status="AMBIGUOUS"), "I", [product()], "RET", "STORE")["ingredient_cost_status"] == "AMBIGUOUS_SOURCE"


def test_lowest_required_purchase_cost_selected():
    result = cost_ingredient(line(normalized_quantity_min="20"), "I", [product("P2", current_price="7", normalized_package_quantity="10"), product("P1", current_price="8", normalized_package_quantity="20")], "RET", "STORE")
    assert result["selected_product_id"] == "P1"


def test_consumed_cost_secondary_tie_breaker():
    result = cost_ingredient(line(normalized_quantity_min="10"), "I", [product("P2", current_price="8", normalized_package_quantity="12"), product("P1", current_price="8", normalized_package_quantity="20")], "RET", "STORE")
    assert result["selected_product_id"] == "P1"


def test_product_id_final_tie_breaker():
    assert cost_ingredient(line(), "I", [product("P2"), product("P1")], "RET", "STORE")["selected_product_id"] == "P1"


def test_twelve_eggs_versus_thirty_eggs():
    result = cost_ingredient(line(normalized_quantity_min="13"), "I", [product("12", current_price="4.17", normalized_package_quantity="12"), product("30", current_price="10.19", normalized_package_quantity="30")], "RET", "STORE")
    assert result["selected_product_id"] == "12" and result["purchase_cost"] == "8.34"


def test_multiple_products_all_documented(): assert len(cost_ingredient(line(), "I", [product("P2"), product("P1")], "RET", "STORE")["candidate_products"]) == 2
def test_retailer_separation(): assert cost_ingredient(line(), "I", [product()], "RET", "STORE")["retailer_id"] == "RET"
def test_wrong_retailer_rejected(): assert cost_ingredient(line(), "I", [product(retailer_id="OTHER")], "RET", "STORE")["ingredient_cost_status"] == "NO_PRODUCT_MATCH"
def test_canonical_mismatch_rejected(): assert cost_ingredient(line(), "I", [product(canonical_id="OTHER")], "RET", "STORE")["ingredient_cost_status"] == "NO_PRODUCT_MATCH"


@pytest.mark.parametrize(("field", "value"), [("current_price", "0"), ("current_price", "-1"), ("normalized_package_quantity", "0"), ("normalized_package_quantity", "-1")])
def test_positive_product_values_required(field, value):
    assert cost_ingredient(line(), "I", [product(**{field: value})], "RET", "STORE")["ingredient_cost_status"] in {"MISSING_PRICE", "NO_PRODUCT_MATCH"}


def test_recipe_totals_and_complete_status():
    lines = [line(line_index=0), line(line_index=1, normalized_quantity_min="6")]
    result = cost_recipe("R", lines, {("R", 0): "I", ("R", 1): "I"}, [product()], "RET", "STORE")
    assert result["consumed_cost"] == "12.00" and result["purchase_cost"] == "16.00" and result["status"] == "COMPLETE"


def test_partial_recipe_status():
    assert cost_recipe("R", [line(line_index=0), line(line_index=1)], {("R", 0): "I", ("R", 1): None}, [product()], "RET", "STORE")["status"] == "PARTIAL"


def test_blocked_recipe_status(): assert cost_recipe("R", [line()], {("R", 0): None}, [], "RET", "STORE")["status"] == "BLOCKED"
def test_cost_per_serving_when_safe(): assert cost_recipe("R", [line()], {("R", 0): "I"}, [product()], "RET", "STORE", Decimal(4))["consumed_cost_per_serving"] == "2.00"
def test_unknown_serving_yield_null(): assert cost_recipe("R", [line()], {("R", 0): "I"}, [product()], "RET", "STORE")["consumed_cost_per_serving"] is None


def test_all_ten_and_twenty_and_268_generated():
    summary = generate(ROOT, write_files=False)
    assert (summary["recipe_count"], summary["retailer_recipe_result_count"]) == (10, 20)
    assert sum(len(r["ingredient_costs"]) for slug in ("maxi", "super_c") for r in json.loads((ROOT / f"data/pilots/{slug}_recipe_costs.json").read_text(encoding="utf8"))["recipe_results"]) == 268


def test_audit_invariants_pass(): assert audit(ROOT, write_files=False)["all_invariants_pass"] is True


def test_deterministic_json_output():
    paths = [ROOT / "data/pilots/maxi_recipe_costs.json", ROOT / "data/pilots/super_c_recipe_costs.json", ROOT / "data/pilots/recipe_cost_summary.json"]
    before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]; generate(ROOT)
    assert before == [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]


def test_source_files_remain_unchanged_during_generation():
    paths = source_files(ROOT); before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}; generate(ROOT)
    assert before == {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def test_consumed_cost_never_exceeds_purchase_cost():
    _, consumed, purchase = calculate_costs("25", "12", "4.17")
    assert consumed <= purchase


def test_rejected_alternative_documents_reason():
    result = cost_ingredient(line(), "I", [product("P2"), product("P1")], "RET", "STORE")
    rejected = next(c for c in result["candidate_products"] if not c["selected"])
    assert "higher_deterministic_selection_rank" in rejected["rejection_reasons"]


def test_optional_purchase_cost_stored_separately():
    result = cost_recipe("R", [line(optional=True)], {("R", 0): "I"}, [product()], "RET", "STORE")
    assert result["purchase_cost"] is None and result["optional_purchase_cost"] == "8.00"


def test_partial_totals_are_available_but_blockers_remain_explicit():
    result = cost_recipe("R", [line(line_index=0), line(line_index=1)], {("R", 0): "I", ("R", 1): None}, [product()], "RET", "STORE")
    assert result["consumed_cost"] == "8.00" and result["blocked_ingredient_count"] == 1 and result["blockers"]
