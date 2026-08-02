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

from audit_maxi_pilot_prices import PROTECTED_SHA256, _sha256, generate_audit
from import_maxi_pilot_prices import generate_payloads, render
from maxi_price_models import (
    calculate_unit_price,
    load_maxi_prices,
    load_maxi_products,
    normalize_package,
    parse_decimal,
    validate_maxi_prices,
    validate_maxi_products,
)


@pytest.fixture(scope="module")
def products():
    return load_maxi_products()


@pytest.fixture(scope="module")
def prices():
    return load_maxi_prices()


def test_exactly_20_products_and_prices(products, prices):
    assert len(products) == len(prices) == 20


def test_exactly_20_products(products):
    assert len(products) == 20


def test_exactly_20_prices(prices):
    assert len(prices) == 20


def test_stable_and_unique_product_ids(products):
    ids = [row["pilot_product_id"] for row in products]
    assert ids == [f"MAXI_PRODUCT_{n:03d}" for n in range(1, 21)]
    assert len(ids) == len(set(ids))


def test_stable_and_unique_price_ids(prices):
    ids = [row["price_observation_id"] for row in prices]
    assert ids == [f"MAXI_PRICE_{n:03d}" for n in range(1, 21)]
    assert len(ids) == len(set(ids))


def test_product_references_and_identity(products):
    canonical = {row["canonical_id"] for row in json.loads((ROOT / "data/reference/canonical_ingredients.json").read_text(encoding="utf-8"))["ingredients"]}
    assert all(row["canonical_id"] in canonical for row in products)
    assert all(row["store_id"] == "STORE_MAXI_001" and row["retailer_id"] == "RETAILER_MAXI" for row in products)


def test_price_references_and_identity(products, prices):
    product_ids = {row["pilot_product_id"] for row in products}
    assert all(row["pilot_product_id"] in product_ids for row in prices)
    assert all(row["store_id"] == "STORE_MAXI_001" and row["retailer_id"] == "RETAILER_MAXI" for row in prices)
    assert all(row["currency"] == "CAD" and Decimal(row["current_price"]) > 0 for row in prices)


def test_store_id_is_maxi_pilot(products, prices):
    assert {row["store_id"] for row in (*products, *prices)} == {"STORE_MAXI_001"}


def test_retailer_id_is_maxi(products, prices):
    assert {row["retailer_id"] for row in (*products, *prices)} == {"RETAILER_MAXI"}


def test_currency_is_cad(prices):
    assert {row["currency"] for row in prices} == {"CAD"}


def test_current_prices_are_positive(prices):
    assert all(Decimal(row["current_price"]) > 0 for row in prices)


def test_decimal_monetary_parsing():
    assert parse_decimal("4.17", "price") == Decimal("4.17")
    with pytest.raises(ValueError, match="decimal string"):
        parse_decimal(4.17, "price")


@pytest.mark.parametrize("quantity,unit,expected", [("1", "kg", ("1000", "g")), ("1", "l", ("1000", "ml")), ("12", "unit", ("12", "unit"))])
def test_package_normalization(quantity, unit, expected):
    assert normalize_package(quantity, unit) == expected


@pytest.mark.parametrize("price,quantity,unit,expected", [
    ("5.00", "500", "g", ("1.0000", "price per 100 g")),
    ("5.00", "1000", "ml", ("0.5000", "price per 100 ml")),
    ("6.00", "12", "unit", ("0.5000", "price per unit")),
])
def test_unit_price_calculations(price, quantity, unit, expected):
    assert calculate_unit_price(price, quantity, unit) == expected


def test_unsafe_package_conversion_returns_null():
    assert normalize_package(None, None) is None
    assert calculate_unit_price("0.93", None, None) is None


def test_promotions_and_member_prices_remain_separate(prices):
    promoted = [row for row in prices if row["promotion_active"]]
    assert promoted and all(row["regular_price"] != row["current_price"] for row in promoted)
    assert all(row["member_price"] is None for row in prices)


def test_promotion_remains_separate_from_regular_price(prices):
    assert all(row["regular_price"] is not None for row in prices if row["promotion_active"])


def test_member_price_remains_separate(prices):
    assert all(row["member_price"] is None for row in prices)


def test_missing_optional_retailer_id_is_accepted(products):
    assert all(row["retailer_product_id"] is None for row in products)
    assert not validate_maxi_products(products).errors


def test_missing_source_url_fails(products):
    changed = copy.deepcopy(products[0]); changed["source_url"] = None
    assert any("source URL" in error for error in validate_maxi_products((changed,)).errors)


def test_missing_price_source_url_fails(products, prices):
    changed = copy.deepcopy(prices[0]); changed["source_url"] = None
    report = validate_maxi_prices((changed,), {row["pilot_product_id"] for row in products})
    assert any("source URL" in error for error in report.errors)


def test_duplicate_product_id_fails(products):
    assert any("duplicate product ID" in error for error in validate_maxi_products((products[0], products[0])).errors)


def test_duplicate_observation_id_fails(products, prices):
    report = validate_maxi_prices((prices[0], prices[0]), {row["pilot_product_id"] for row in products})
    assert any("duplicate observation ID" in error for error in report.errors)


def test_unknown_product_reference_fails(prices):
    changed = copy.deepcopy(prices[0]); changed["pilot_product_id"] = "UNKNOWN"
    assert any("unknown product" in error for error in validate_maxi_prices((changed,), set()).errors)


def test_unknown_canonical_id_fails(products):
    changed = copy.deepcopy(products[0]); changed["canonical_id"] = "UNKNOWN"
    assert any("unknown canonical" in error for error in validate_maxi_products((changed,)).errors)


def test_restricted_product_validation_fails(products):
    changed = copy.deepcopy(products[0]); changed["retailer_product_name"] = "Red wine 750 ml"
    assert any("restricted product" in error for error in validate_maxi_products((changed,)).errors)


def test_deterministic_loading_and_generation():
    assert load_maxi_products() == load_maxi_products()
    assert load_maxi_prices() == load_maxi_prices()
    first = tuple(render(payload) for payload in generate_payloads())
    second = tuple(render(payload) for payload in generate_payloads())
    assert first == second


def test_audit_invariants_pass():
    audit = generate_audit()
    assert len(audit["invariants"]) == 20
    assert all(audit["invariants"].values())


def test_protected_super_c_and_canonical_files_unchanged():
    assert all(_sha256(ROOT / path) == digest for path, digest in PROTECTED_SHA256.items())


def test_super_c_files_remain_unchanged():
    paths = [path for path in PROTECTED_SHA256 if "super_c" in path]
    assert all(_sha256(ROOT / path) == PROTECTED_SHA256[path] for path in paths)


def test_canonical_files_remain_unchanged():
    paths = [path for path in PROTECTED_SHA256 if "canonical_ingredient" in path]
    assert all(_sha256(ROOT / path) == PROTECTED_SHA256[path] for path in paths)


def test_batch_validation_reports_all_errors_and_keeps_valid(products):
    missing_source = copy.deepcopy(products[0]); missing_source["source_url"] = None
    unknown = copy.deepcopy(products[1]); unknown["canonical_id"] = "UNKNOWN"
    report = validate_maxi_products((missing_source, products[2], unknown))
    assert len(report.errors) == 2
    assert report.valid_records == (products[2],)
