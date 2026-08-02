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

from audit_pilot_shopping_lists import GENERATED_PATHS, SOURCE_PATHS, audit, source_files
from generate_pilot_shopping_lists import generate
from shopping_list import aggregate_requirements, compare_isolated, select_purchase


def line(recipe="R1", index=0, quantity="5", unit="gram", optional=False, **changes):
    value = {"recipe_id": recipe, "line_index": index, "original_text": f"line {index}", "normalized_quantity_min": quantity,
             "canonical_unit": unit, "optional": optional, "status": "PARSED", "warnings": []}
    value.update(changes); return value


def cmap(recipe="R1", index=0, canonical="I", name="ingredient"):
    return {(recipe, index): {"canonical_id": canonical, "canonical_name_en": name}}


def product(pid="P1", quantity="12", unit="g", price="4.00", **changes):
    value = {"canonical_id": "I", "pilot_product_id": pid, "retailer_id": "RET", "store_id": "STORE",
             "price_observation_id": f"PRICE_{pid}", "current_price": price, "normalized_package_quantity": quantity,
             "normalized_package_unit": unit, "package_costing_status": "READY"}
    value.update(changes); return value


def requirement(quantity="5", unit="g", canonical="I"):
    return {"scenario_id": "S", "retailer_id": "RET", "canonical_id": canonical, "canonical_name_en": "ingredient",
            "required_quantity": quantity, "required_unit": unit,
            "source_requirements": [{"recipe_id": "R1", "line_index": 0, "original_text": "line", "canonical_id": canonical, "quantity": quantity, "unit": unit}], "warnings": []}


def policies(value):
    return {"I": SimpleNamespace(purchasing_policy=value, age_restricted=False)}


@pytest.mark.parametrize(("unit", "expected"), [("gram", "g"), ("millilitre", "ml"), ("unit", "unit")])
def test_aggregate_two_compatible_requirements(unit, expected):
    lines = [line(index=0, quantity="2", unit=unit), line(index=1, quantity="3", unit=unit)]
    maps = {**cmap(index=0), **cmap(index=1)}
    rows, _ = aggregate_requirements("S", "RET", lines, maps)
    assert len(rows) == 1 and rows[0]["required_quantity"] == "5" and rows[0]["required_unit"] == expected


@pytest.mark.parametrize(("left", "right"), [("gram", "millilitre"), ("gram", "unit")])
def test_reject_incompatible_aggregation(left, right):
    rows, _ = aggregate_requirements("S", "RET", [line(index=0, unit=left), line(index=1, unit=right)], {**cmap(index=0), **cmap(index=1)})
    assert len(rows) == 2


def test_lineage_ids_indexes_duplicates_and_exact_sum():
    lines = [line("R1", 0, "2"), line("R2", 0, "2")]
    maps = {**cmap("R1", 0), **cmap("R2", 0)}
    rows, _ = aggregate_requirements("S", "RET", lines, maps); sources = rows[0]["source_requirements"]
    assert [s["recipe_id"] for s in sources] == ["R1", "R2"] and [s["line_index"] for s in sources] == [0, 0]
    assert len(sources) == 2 and sum(Decimal(s["quantity"]) for s in sources) == Decimal(rows[0]["required_quantity"])


def test_optional_excluded_and_preserved_separately():
    rows, optional = aggregate_requirements("S", "RET", [line(optional=True)], cmap())
    assert rows == [] and len(optional) == 1 and optional[0]["status"] == "OPTIONAL_EXCLUDED"


def test_unknown_canonical_lines_remain_individual_and_visible():
    rows, _ = aggregate_requirements("S", "RET", [line(index=0), line(index=1)], {})
    assert len(rows) == 2 and all(r["canonical_id"] is None and r["status"] == "BLOCKED" for r in rows)


def test_missing_quantity_visible():
    rows, _ = aggregate_requirements("S", "RET", [line(quantity=None)], cmap())
    assert rows[0]["required_quantity"] is None and select_purchase(rows[0], [product()], "STORE")["purchase_status"] == "MISSING_QUANTITY"


@pytest.mark.parametrize(("value", "status"), [("AUTOMATIC_PANTRY_CHECK", "PANTRY_CHECK"), ("CONDITIONAL_PANTRY_CHECK", "PANTRY_STATE_UNKNOWN")])
def test_pantry_requirements_have_null_cost_and_no_packages(value, status):
    rows, _ = aggregate_requirements("S", "RET", [line()], cmap(), policies(value))
    result = select_purchase(rows[0], [product()], "STORE")
    assert result["purchase_status"] == status and result["purchase_cost"] is None
    assert result["package_count"] is result["leftover_quantity"] is None
    assert result["source_requirements"][0]["quantity"] == "5"


def test_pantry_compatible_quantities_aggregate_and_incompatible_do_not():
    maps = {**cmap(index=0), **cmap(index=1)}
    combined, _ = aggregate_requirements("S", "RET", [line(index=0, quantity="2"), line(index=1, quantity="3")], maps, policies("AUTOMATIC_PANTRY_CHECK"))
    split, _ = aggregate_requirements("S", "RET", [line(index=0, unit="gram"), line(index=1, unit="unit")], maps, policies("AUTOMATIC_PANTRY_CHECK"))
    assert combined[0]["required_quantity"] == "5" and len(combined[0]["source_requirements"]) == 2
    assert len(split) == 2


def test_pantry_items_do_not_affect_known_savings():
    rows, _ = aggregate_requirements("S", "RET", [line()], cmap(), policies("AUTOMATIC_PANTRY_CHECK"))
    pantry = select_purchase(rows[0], [product()], "STORE")
    result = compare_isolated([pantry], {("R1", 0): {"ingredient_cost_status": "PANTRY_CHECK", "purchase_cost": None}})
    assert result["known_purchase_savings"] is None and result["comparison_status"] == "NOT_COMPARABLE"


@pytest.mark.parametrize(("required", "expected_count", "expected_purchased", "expected_leftover", "expected_cost"), [
    ("5", 1, "12", "7", "4.00"), ("13", 2, "24", "11", "8.00"), ("24", 2, "24", "0", "8.00")])
def test_package_calculation(required, expected_count, expected_purchased, expected_leftover, expected_cost):
    result = select_purchase(requirement(required), [product()], "STORE")
    assert (result["package_count"], result["purchased_quantity"], result["leftover_quantity"], result["purchase_cost"]) == (expected_count, expected_purchased, expected_leftover, expected_cost)
    assert Decimal(result["leftover_quantity"]) >= 0


def test_decimal_rounding_half_up():
    result = select_purchase(requirement("1"), [product(quantity="3", price="1.005")], "STORE")
    assert result["package_price"] == "1.01" and result["purchase_cost"] == "1.01"


def test_twelve_versus_thirty_egg_choice_uses_total_cost():
    result = select_purchase(requirement("14", "unit"), [product("12", "12", "unit", "4.17"), product("30", "30", "unit", "10.19")], "STORE")
    assert result["selected_product_id"] == "12" and result["purchase_cost"] == "8.34"


def test_lowest_total_purchase_cost_selection():
    assert select_purchase(requirement("20"), [product("P1", "20", price="8"), product("P2", "10", price="5")], "STORE")["selected_product_id"] == "P1"


def test_leftover_tie_breaker():
    assert select_purchase(requirement("10"), [product("P1", "20", price="8"), product("P2", "12", price="8")], "STORE")["selected_product_id"] == "P2"


def test_product_id_final_tie_breaker_and_rejected_reason():
    result = select_purchase(requirement("10"), [product("P2"), product("P1")], "STORE")
    assert result["selected_product_id"] == "P1"
    assert "higher_deterministic_selection_rank" in next(c for c in result["candidate_products"] if not c["selected"])["rejection_reasons"]


def test_variable_weight_matched_but_totals_null():
    result = select_purchase(requirement(), [product(quantity=None, unit=None, package_costing_status="VARIABLE_WEIGHT")], "STORE")
    assert result["purchase_status"] == "VARIABLE_WEIGHT" and result["package_count"] is result["purchase_cost"] is None


def test_missing_product_visible(): assert select_purchase(requirement(), [], "STORE")["purchase_status"] == "NO_PRODUCT"
def test_missing_price_visible(): assert select_purchase(requirement(), [product(price=None, package_costing_status="MISSING_PRICE")], "STORE")["purchase_status"] == "MISSING_PRICE"
def test_blocked_item_not_counted_as_zero(): assert select_purchase(requirement(), [], "STORE")["purchase_cost"] is None


@pytest.mark.parametrize(("isolated", "merged", "expected"), [("8.00", "4.00", "4.00"), ("4.00", "4.00", "0.00"), ("3.00", "4.00", "-1.00")])
def test_isolated_merged_and_savings_arithmetic(isolated, merged, expected):
    p = {**select_purchase(requirement(), [product(price=merged)], "STORE"), "purchase_cost": merged}
    result = compare_isolated([p], {("R1", 0): {"ingredient_cost_status": "COSTED", "purchase_cost": isolated}})
    assert result["isolated_recipe_purchase_cost_sum"] == isolated and result["merged_shopping_purchase_cost"] == merged and result["known_purchase_savings"] == expected


def test_partial_comparison_status():
    good = select_purchase(requirement(), [product()], "STORE")
    bad = {**select_purchase(requirement(canonical=None), [], "STORE"), "source_requirements": [{"recipe_id": "R2", "line_index": 0}]}
    isolated = {("R1", 0): {"ingredient_cost_status": "COSTED", "purchase_cost": "4.00"}, ("R2", 0): {"ingredient_cost_status": "NO_PRODUCT_MATCH", "purchase_cost": None}}
    assert compare_isolated([good, bad], isolated)["comparison_status"] == "PARTIAL"


def test_not_comparable_status():
    assert compare_isolated([select_purchase(requirement(), [], "STORE")], {})["comparison_status"] == "NOT_COMPARABLE"


def test_wrong_retailer_rejected(): assert select_purchase(requirement(), [product(retailer_id="OTHER")], "STORE")["purchase_status"] == "NO_PRODUCT"
def test_canonical_mismatch_rejected(): assert select_purchase(requirement(), [product(canonical_id="OTHER")], "STORE")["purchase_status"] == "NO_PRODUCT"


def test_scenario_definitions_exact_and_valid():
    data = json.loads((ROOT / "data/pilots/shopping_list_scenarios.json").read_text(encoding="utf8")); known = {p.stem for p in (ROOT / "data/pilots/parsed_ingredients").glob("*.json")}
    assert len(data["scenarios"]) == 3
    assert all(len(s["recipe_ids"]) == len(set(s["recipe_ids"])) == 3 and set(s["recipe_ids"]) <= known for s in data["scenarios"])


def test_six_outputs_and_retailer_separation():
    summary = generate(ROOT, write_files=False)
    assert summary["scenario_retailer_result_count"] == 6 and summary["retailer_count"] == 2
    for slug, retailer in (("maxi", "RETAILER_MAXI"), ("super_c", "RETAILER_SUPER_C")):
        data = json.loads((ROOT / f"data/pilots/{slug}_merged_shopping_lists.json").read_text(encoding="utf8"))
        assert all(r["retailer_id"] == retailer for r in data["scenario_results"])


def test_audit_invariants_pass(): assert audit(ROOT, write_files=False)["all_invariants_pass"] is True


def test_deterministic_generation():
    paths = [ROOT / p for p in GENERATED_PATHS]; before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
    generate(ROOT); assert before == [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]


def test_source_files_remain_unchanged():
    paths = source_files(ROOT); before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    generate(ROOT); assert before == {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
