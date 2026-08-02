from __future__ import annotations

import copy
import json
import sys
from decimal import Decimal
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
ROOT = SCRIPTS.parent
sys.path.insert(0, str(SCRIPTS))

from audit_super_c_pilot_prices import MAXI_SHA256, _sha256, generate_audit, generate_compatibility
from import_super_c_pilot_prices import generate_payloads, load_super_c_prices, load_super_c_products, render, validate_super_c_prices, validate_super_c_products
from maxi_price_models import calculate_unit_price, normalize_package, parse_decimal


@pytest.fixture(scope="module")
def products(): return load_super_c_products()


@pytest.fixture(scope="module")
def prices(): return load_super_c_prices()


def test_exactly_20_super_c_products(products): assert len(products) == 20
def test_exactly_20_super_c_prices(prices): assert len(prices) == 20


def test_stable_super_c_product_ids(products): assert [row["pilot_product_id"] for row in products] == [f"SUPER_C_PRODUCT_{n:03d}" for n in range(1, 21)]
def test_stable_super_c_price_ids(prices): assert [row["price_observation_id"] for row in prices] == [f"SUPER_C_PRICE_{n:03d}" for n in range(1, 21)]
def test_unique_product_ids(products): assert len({row["pilot_product_id"] for row in products}) == 20
def test_unique_observation_ids(prices): assert len({row["price_observation_id"] for row in prices}) == 20


def test_valid_canonical_references(products):
    known = {row["canonical_id"] for row in json.loads((ROOT / "data/reference/canonical_ingredients.json").read_text(encoding="utf-8"))["ingredients"]}
    assert all(row["canonical_id"] in known for row in products)


def test_valid_product_references(products, prices): assert all(row["pilot_product_id"] in {p["pilot_product_id"] for p in products} for row in prices)
def test_correct_super_c_store_id(products, prices): assert {row["store_id"] for row in (*products, *prices)} == {"STORE_SUPER_C_001"}
def test_correct_super_c_retailer_id(products, prices): assert {row["retailer_id"] for row in (*products, *prices)} == {"RETAILER_SUPER_C"}
def test_cad_currency(prices): assert {row["currency"] for row in prices} == {"CAD"}
def test_positive_current_prices(prices): assert all(Decimal(row["current_price"]) > 0 for row in prices)


def test_decimal_monetary_parsing():
    assert parse_decimal("3.19", "price") == Decimal("3.19")
    with pytest.raises(ValueError): parse_decimal(3.19, "price")


@pytest.mark.parametrize("quantity,unit,expected", [("1", "kg", ("1000", "g")), ("1", "l", ("1000", "ml")), ("12", "unit", ("12", "unit"))])
def test_package_normalization(quantity, unit, expected): assert normalize_package(quantity, unit) == expected


@pytest.mark.parametrize("price,quantity,unit,expected", [("5", "500", "g", ("1.0000", "price per 100 g")), ("5", "1000", "ml", ("0.5000", "price per 100 ml")), ("6", "12", "unit", ("0.5000", "price per unit"))])
def test_unit_price_calculation(price, quantity, unit, expected): assert calculate_unit_price(price, quantity, unit) == expected


def test_variable_weight_product_handling(products, prices):
    variable = [(p, r) for p, r in zip(products, prices, strict=True) if p["package_quantity"] is None]
    assert len(variable) == 3 and all(p["normalized_package_quantity"] is None and r["unit_price"] is None for p, r in variable)


def test_promotion_separation(prices):
    promoted = [row for row in prices if row["promotion_active"]]
    assert len(promoted) == 1 and promoted[0]["promotion_description"] and promoted[0]["regular_price"] is None


def test_member_price_separation(prices): assert all(row["member_price"] is None for row in prices)
def test_null_retailer_product_id_accepted(products): assert any(row["retailer_product_id"] is None for row in products) and not validate_super_c_products(products)[1]


def test_missing_product_source_url_rejected(products):
    changed = copy.deepcopy(products[0]); changed["source_url"] = None
    assert any("source URL" in error for error in validate_super_c_products((changed,))[1])


def test_missing_price_source_url_rejected(products, prices):
    changed = copy.deepcopy(prices[0]); changed["source_url"] = None
    assert any("source URL" in error for error in validate_super_c_prices((changed,), {p["pilot_product_id"] for p in products})[1])


def test_duplicate_product_id_rejected(products): assert any("duplicate product" in error for error in validate_super_c_products((products[0], products[0]))[1])
def test_duplicate_price_id_rejected(products, prices): assert any("duplicate observation" in error for error in validate_super_c_prices((prices[0], prices[0]), {p["pilot_product_id"] for p in products})[1])


def test_unknown_canonical_id_rejected(products):
    changed = copy.deepcopy(products[0]); changed["canonical_id"] = "UNKNOWN"
    assert any("unknown canonical" in error for error in validate_super_c_products((changed,))[1])


def test_unknown_product_reference_rejected(prices):
    changed = copy.deepcopy(prices[0]); changed["pilot_product_id"] = "UNKNOWN"
    assert any("unknown product" in error for error in validate_super_c_prices((changed,), set())[1])


def test_restricted_product_rejected(products):
    changed = copy.deepcopy(products[0]); changed["retailer_product_name"] = "Red wine"
    assert any("restricted" in error for error in validate_super_c_products((changed,))[1])


def test_deterministic_loading(): assert load_super_c_products() == load_super_c_products() and load_super_c_prices() == load_super_c_prices()
def test_deterministic_generation(): assert tuple(render(p) for p in generate_payloads()) == tuple(render(p) for p in generate_payloads())


def test_super_c_audit_invariants():
    audit = generate_audit(); assert len(audit["invariants"]) == 20 and all(audit["invariants"].values())


def test_maxi_files_remain_unchanged(): assert all(_sha256(ROOT / path) == digest for path, digest in MAXI_SHA256.items())
def test_shared_schema_compatibility(): assert generate_compatibility()["schema_compatibility"]["compatible"]
def test_shared_currency_compatibility(): assert generate_compatibility()["currency_compatibility"] == {"compatible": True, "currency": "CAD"}
def test_shared_unit_basis_compatibility(): assert generate_compatibility()["unit_basis_compatibility"]["compatible"]


def test_comparison_pairing_preserves_both_product_ids():
    selection = generate_payloads()[0]
    assert all(row["pilot_product_id"] and row["maxi_comparison_product_id"] for row in selection["selected_products"])


def test_non_equivalent_packages_not_labeled_exact():
    selection, super_payload, _ = generate_payloads(); maxi = {row["pilot_product_id"]: row for row in json.loads((ROOT / "data/products/maxi_pilot_products.json").read_text(encoding="utf-8"))["products"]}; super_products = {row["pilot_product_id"]: row for row in super_payload["products"]}
    for pair in selection["selected_products"]:
        if pair["comparability"] == "EXACT_TYPE":
            left, right = super_products[pair["pilot_product_id"]], maxi[pair["maxi_comparison_product_id"]]
            assert (left["normalized_package_quantity"], left["normalized_package_unit"]) == (right["normalized_package_quantity"], right["normalized_package_unit"])


def test_batch_validation_preserves_valid_records(products):
    missing = copy.deepcopy(products[0]); missing["source_url"] = None
    unknown = copy.deepcopy(products[1]); unknown["canonical_id"] = "UNKNOWN"
    valid, errors = validate_super_c_products((missing, products[2], unknown))
    assert valid == (products[2],) and len(errors) == 2


def test_comparison_classification_counts():
    report = generate_compatibility()
    assert (report["direct_comparison_pair_count"], report["similar_comparison_pair_count"], report["non_comparable_pair_count"]) == (5, 14, 1)


def test_compatibility_report_declares_no_winner(): assert generate_compatibility()["invariants"]["no_retailer_winner_declared"]
