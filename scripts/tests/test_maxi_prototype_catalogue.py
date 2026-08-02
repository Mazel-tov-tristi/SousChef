from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from build_maxi_prototype_catalogue import build_audit, build_catalogue, money_cents, render, write_outputs


def load(relative: str) -> dict[str, object]:
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def test_money_values_are_projected_to_integer_cents():
    assert money_cents("8.99") == 899
    assert money_cents(None) is None
    with pytest.raises(ValueError, match="exact cents"):
        money_cents("1.001")


def test_catalogue_reuses_the_twenty_committed_maxi_products_and_prices():
    catalogue = build_catalogue()
    products = catalogue["catalogue_products"]
    source_product_ids = {row["pilot_product_id"] for row in load("data/products/maxi_pilot_products.json")["products"]}
    source_price_ids = {row["price_observation_id"] for row in load("data/prices/maxi_pilot_prices.json")["price_observations"]}
    assert len(products) == catalogue["product_count"] == 20
    assert {row["pilot_product_id"] for row in products} == source_product_ids
    assert {row["price_observation_id"] for row in products} == source_price_ids


def test_every_catalogue_row_has_cents_package_context_and_provenance():
    for row in build_catalogue()["catalogue_products"]:
        assert isinstance(row["current_price_cents"], int) and row["current_price_cents"] > 0
        assert row["currency"] == "CAD"
        assert row["package_description"]
        assert row["observed_at"] == "2026-08-01T12:00:00-04:00"
        assert row["source_url"].startswith("https://www.maxi.ca/")
        assert row["source_type"] == "OFFICIAL_MAXI_PUBLIC_WEB"
        assert row["collection_method"] == "MANUAL_PUBLIC_WEB"


def test_variable_weight_product_remains_matched_but_not_costing_ready():
    variable_rows = [row for row in build_catalogue()["catalogue_products"] if row["variable_weight"]]
    assert len(variable_rows) == 1
    assert variable_rows[0]["canonical_id"] == "INGREDIENT_019"
    assert variable_rows[0]["eligible_for_costing"] is False
    assert variable_rows[0]["package_costing_status"] == "VARIABLE_WEIGHT"
    assert variable_rows[0]["normalized_package_quantity"] is None


def test_prototype_recipe_subset_is_deterministic_and_explicitly_blocked():
    subset = build_catalogue()["prototype_recipe_subset_selection"]["recipes"]
    assert [row["recipe_id"] for row in subset] == ["RICARDO_0009"]
    assert subset[0]["recipe_status"] == "PARTIAL"
    assert subset[0]["purchase_cost_cents"] == 417
    assert len(subset[0]["explicit_blockers"]) == subset[0]["blocked_ingredient_count"] == 6


def test_full_recipe_assessment_proves_maxi_has_no_complete_recipe_costs():
    assessment = build_catalogue()["full_maxi_recipe_assessment"]
    assert assessment["recipe_count"] == 10
    assert assessment["complete_recipe_count"] == 0
    assert assessment["partial_recipe_count"] == 1
    assert assessment["purchasable_normal_purchase_line_count"] == 1
    assert assessment["blocker_frequency"]["NO_CANONICAL_MATCH"] == 73


def test_maxi_alone_is_not_credible_for_pt3_skip():
    decision = build_catalogue()["maxi_alone_credibility"]
    assert decision["credible_for_pt3_skip"] is False
    assert decision["criteria"] == {
        "has_complete_recipe_cost": False,
        "prototype_subset_has_no_normal_purchase_blockers": False,
        "has_multiple_purchasable_normal_purchase_lines": False,
    }


def test_audit_invariants_pass():
    audit = build_audit()
    assert audit["all_invariants_pass"] is True
    assert all(audit["invariants"].values())
    assert audit["prototype_subset_recipe_ids"] == ["RICARDO_0009"]


def test_generation_is_byte_deterministic():
    first = render(build_catalogue())
    second = render(build_catalogue())
    assert first == second


def test_written_outputs_match_generated_payloads():
    write_outputs()
    assert (ROOT / "data/pilots/maxi_prototype_catalogue.json").read_bytes() == render(build_catalogue())
    assert (ROOT / "data/pilots/maxi_prototype_catalogue_audit.json").read_bytes() == render(build_audit())


def test_pt2_outputs_do_not_reference_super_c_scope():
    text = json.dumps(build_catalogue(), ensure_ascii=False) + json.dumps(build_audit(), ensure_ascii=False)
    assert "SUPER_C" not in text
