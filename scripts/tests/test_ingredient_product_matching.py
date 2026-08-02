from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from audit_ingredient_product_mappings import build_audit
from ingredient_product_matching import canonical_index, evaluate_dataset, evaluate_product, match_reference, package_costing
from map_ingredients_to_products import generate_outputs


def load(relative):
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def data():
    return {
        "c": canonical_index(),
        "mp": load("data/products/maxi_pilot_products.json")["products"],
        "mx": load("data/prices/maxi_pilot_prices.json")["price_observations"],
        "sp": load("data/products/super_c_pilot_products.json")["products"],
        "sx": load("data/prices/super_c_pilot_prices.json")["price_observations"],
    }


def test_valid_canonical_product_reference_matches(data):
    r = match_reference("INGREDIENT_001", "MAXI_PRODUCT_001", data["c"], data["mp"], data["mx"])
    assert (r["status"], r["match_type"], r["confidence"]) == ("MATCHED", "EXACT_CANONICAL_REFERENCE", 1.0)


def test_unknown_canonical_reference_fails(data):
    assert match_reference("UNKNOWN", "MAXI_PRODUCT_001", data["c"], data["mp"], data["mx"])["status"] == "INVALID"


def test_unknown_product_fails(data):
    assert match_reference("INGREDIENT_001", "UNKNOWN", data["c"], data["mp"], data["mx"])["status"] == "INVALID"


def test_unknown_price_observation_fails(data):
    r = match_reference("INGREDIENT_001", "MAXI_PRODUCT_001", data["c"], data["mp"], data["mx"], price_observation_id="UNKNOWN")
    assert r["status"] == "INVALID" and "unknown_price_observation_id" in r["rejection_reasons"]


@pytest.mark.parametrize(("prefix", "retailer", "store"), [("m", "RETAILER_MAXI", "STORE_MAXI_001"), ("s", "RETAILER_SUPER_C", "STORE_SUPER_C_001")])
def test_correct_retailer_and_store_references(data, prefix, retailer, store):
    r = match_reference("INGREDIENT_001", ("MAXI" if prefix == "m" else "SUPER_C") + "_PRODUCT_001", data["c"], data[prefix + "p"], data[prefix + "x"], retailer_id=retailer)
    assert r["retailer_id"] == retailer and r["store_id"] == store and not r["rejection_reasons"]


@pytest.mark.parametrize(("price", "reason"), [({"current_price": "0", "currency": "CAD"}, "price_not_positive"), ({"current_price": "1", "currency": "USD"}, "price_currency_not_cad")])
def test_positive_cad_price_required(data, price, reason):
    p = data["mp"][0]; price.update(pilot_product_id=p["pilot_product_id"], retailer_id=p["retailer_id"], store_id=p["store_id"])
    r = evaluate_product(data["c"][p["canonical_id"]], p, price)
    assert not r["eligible_for_costing"] and reason in r["rejection_reasons"]


def test_inactive_product_rejected(data):
    p = {**data["mp"][0], "active": False}
    assert evaluate_product(data["c"][p["canonical_id"]], p, data["mx"][0])["status"] == "REJECTED"


def test_restricted_product_rejected(data):
    p = {**data["mp"][0], "retailer_product_name": "Red wine"}
    assert evaluate_product(data["c"][p["canonical_id"]], p, data["mx"][0])["status"] == "REJECTED"


def test_variable_weight_product_remains_matched_and_not_ready(data):
    r = match_reference("INGREDIENT_019", "MAXI_PRODUCT_018", data["c"], data["mp"], data["mx"])
    assert r["status"] == "MATCHED" and not r["eligible_for_costing"] and r["package_costing_status"] == "VARIABLE_WEIGHT"


@pytest.mark.parametrize(("quantity", "unit"), [("100", "g"), ("100", "ml"), ("2", "unit")])
def test_mass_volume_and_count_packages_are_ready(quantity, unit):
    assert package_costing({"normalized_package_quantity": quantity, "normalized_package_unit": unit}, {"current_price": "1", "currency": "CAD"})[0] == "READY"


@pytest.mark.parametrize(("product", "price", "status"), [
    ({"normalized_package_quantity": None, "normalized_package_unit": "g"}, {"current_price": "1", "currency": "CAD"}, "MISSING_PACKAGE_QUANTITY"),
    ({"normalized_package_quantity": "1", "normalized_package_unit": "kg"}, {"current_price": "1", "currency": "CAD"}, "UNSUPPORTED_UNIT"),
    ({"normalized_package_quantity": "1", "normalized_package_unit": "unit"}, None, "MISSING_PRICE"),
])
def test_package_blockers(product, price, status):
    assert package_costing(product, price)[0] == status


def test_one_product_cannot_map_twice(data):
    rows = evaluate_dataset(data["c"], [data["mp"][0], copy.deepcopy(data["mp"][0])], data["mx"], "RETAILER_MAXI")
    assert all(r["status"] == "AMBIGUOUS" for r in rows)


def test_one_canonical_can_have_multiple_products_and_eggs_stay_separate(data):
    rows = evaluate_dataset(data["c"], data["mp"], data["mx"], "RETAILER_MAXI")
    assert len({r["pilot_product_id"] for r in rows if r["canonical_id"] == "INGREDIENT_018"}) == 2


def test_red_wine_has_no_mapping_and_all_40_products_are_represented():
    a = build_audit()
    assert a["total_mapping_count"] == 40 and a["unmapped_canonical_ingredients"] == [{"canonical_id": "INGREDIENT_009", "canonical_name_en": "red wine"}]


def test_all_20_canonical_ingredients_are_represented_in_audit():
    assert build_audit()["canonical_ingredient_count"] == 20


@pytest.mark.parametrize("field", ["canonical_coverage_maxi", "canonical_coverage_super_c", "shared_canonical_coverage"])
def test_retailer_and_shared_coverage_is_correct(field):
    assert build_audit()[field]["count"] == 19


def test_match_ordering_and_json_generation_are_deterministic():
    first, second = generate_outputs(), generate_outputs()
    assert first == second
    for output in first.values():
        rows = output.get("mappings", [])
        assert rows == sorted(rows, key=lambda r: (r["canonical_id"], r["retailer_id"], r["pilot_product_id"]))


def test_mapping_summary_invariant_passes():
    summary = generate_outputs()[ROOT / "data/pilots/ingredient_product_mapping_summary.json"]
    assert all(summary["invariants"].values())


def test_audit_invariant_passes():
    a = build_audit(); assert a["all_invariants_pass"] and all(a["invariants"].values())


@pytest.mark.parametrize("relative", [
    "data/products/maxi_pilot_products.json", "data/products/super_c_pilot_products.json",
    "data/prices/maxi_pilot_prices.json", "data/prices/super_c_pilot_prices.json",
    "data/reference/canonical_ingredients.json", "data/pilots/canonical_ingredient_selection.json",
])
def test_source_datasets_remain_unchanged(relative):
    head = subprocess.run([r"C:\Program Files\Git\cmd\git.exe", "show", f"HEAD:{relative}"], cwd=ROOT, check=True, capture_output=True).stdout
    assert hashlib.sha256((ROOT / relative).read_bytes()).digest() == hashlib.sha256(head).digest()


def test_batch_processing_continues_after_an_invalid_record(data):
    bad = {**data["mp"][0], "canonical_id": "UNKNOWN", "pilot_product_id": "BAD"}
    rows = evaluate_dataset(data["c"], [bad, data["mp"][1]], data["mx"], "RETAILER_MAXI")
    assert [r["status"] for r in rows] == ["INVALID", "MATCHED"]
