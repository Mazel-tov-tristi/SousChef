from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from build_prototype_retailer_comparison import build_audit, build_comparison, money_cents, render, write_outputs


def load(relative: str) -> dict[str, object]:
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def test_money_projection_requires_exact_integer_cents():
    assert money_cents("34.12") == 3412
    assert money_cents(None) is None


def test_pt2_credibility_gate_selects_minimum_super_c_comparison():
    comparison = build_comparison()
    assert comparison["decision"] == "BUILD_MINIMUM_SUPER_C_COMPARISON"
    assert comparison["decision_rationale"]["pt2_maxi_alone_credible_for_skip"] is False
    assert comparison["prototype_scope_decision"]["retailers_in_minimum_offline_comparison"] == [
        "RETAILER_MAXI",
        "RETAILER_SUPER_C",
    ]


def test_comparison_reuses_committed_super_c_price_pilot_without_live_acquisition():
    comparison = build_comparison()
    coverage = comparison["retailer_product_price_coverage"]
    assert comparison["network_policy"] == "LIVE_NETWORK_ACQUISITION_NOT_APPROVED_FIXTURE_ONLY"
    assert coverage["maxi_product_count"] == 20
    assert coverage["super_c_product_count"] == 20
    assert coverage["super_c_price_observation_count"] == 20
    assert coverage["shared_canonical_ingredient_count"] == 19
    assert coverage["maxi_only_canonical_ingredients"] == []
    assert coverage["super_c_only_canonical_ingredients"] == []


def test_super_c_adds_known_recipe_cost_coverage_but_not_complete_costs():
    costs = build_comparison()["recipe_cost_coverage"]
    assert costs["maxi"]["recipes_with_costed_lines_count"] == 1
    assert costs["super_c"]["recipes_with_costed_lines_count"] == 6
    assert costs["maxi"]["costed_normal_purchase_line_count"] == 1
    assert costs["super_c"]["costed_normal_purchase_line_count"] == 6
    assert costs["complete_recipe_count_across_retailers"] == 0


def test_missing_data_and_blockers_remain_visible():
    costs = build_comparison()["recipe_cost_coverage"]
    assert costs["maxi"]["normal_purchase_blocker_count"] == 98
    assert costs["super_c"]["normal_purchase_blocker_count"] == 93
    assert "NO_CANONICAL_MATCH" in costs["maxi"]["blocker_frequency"]
    assert "NO_CANONICAL_MATCH" in costs["super_c"]["blocker_frequency"]


def test_pt3_declares_no_winner_and_changes_no_application_behavior():
    scope = build_comparison()["prototype_scope_decision"]
    assert scope["winner_declared"] is False
    assert scope["application_behavior_changed"] is False
    assert scope["broader_retailer_comparison_scope"] == "POST_PROTOTYPE"
    assert scope["fresh_live_evidence_required"] is False


def test_audit_invariants_pass():
    audit = build_audit()
    assert audit["all_invariants_pass"] is True
    assert all(audit["invariants"].values())
    assert audit["decision"] == "BUILD_MINIMUM_SUPER_C_COMPARISON"


def test_generation_is_byte_deterministic():
    assert render(build_comparison()) == render(build_comparison())
    assert render(build_audit()) == render(build_audit())


def test_written_outputs_match_generated_payloads():
    write_outputs()
    assert (ROOT / "data/pilots/prototype_retailer_comparison.json").read_bytes() == render(build_comparison())
    assert (ROOT / "data/pilots/prototype_retailer_comparison_audit.json").read_bytes() == render(build_audit())


def test_pt3_references_pt2_and_p0_evidence_without_refreshing_sources():
    comparison = build_comparison()
    pt2 = load("data/pilots/maxi_prototype_catalogue_audit.json")
    p0 = load("data/pilots/retailer_price_dataset_compatibility.json")
    assert comparison["decision_rationale"]["pt2_credibility_decision"] == pt2["credibility_decision"]
    assert comparison["retailer_product_price_coverage"]["direct_comparison_pair_count"] == p0["direct_comparison_pair_count"]
