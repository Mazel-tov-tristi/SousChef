"""Build the PT3 offline retailer comparison scope decision."""

from __future__ import annotations

import json
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPARISON_PATH = ROOT / "data/pilots/prototype_retailer_comparison.json"
AUDIT_PATH = ROOT / "data/pilots/prototype_retailer_comparison_audit.json"
PROTOTYPE_SCOPE_PATH = ROOT / "docs/prototype_scope.md"

NON_BLOCKING_STATUSES = {"COSTED", "OPTIONAL_EXCLUDED", "PANTRY_CHECK", "PANTRY_STATE_UNKNOWN"}


def load(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def render(payload: dict[str, object]) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def money_cents(value: object) -> int | None:
    if value is None:
        return None
    try:
        cents = Decimal(str(value)) * Decimal("100")
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"invalid money value: {value!r}") from exc
    if cents != cents.to_integral_value():
        raise ValueError(f"money value is not exact cents: {value!r}")
    return int(cents)


def _is_required_costed(row: dict[str, object]) -> bool:
    return row["ingredient_cost_status"] == "COSTED" and not row["optional"]


def _is_required_blocker(row: dict[str, object]) -> bool:
    return not row["optional"] and row["ingredient_cost_status"] not in NON_BLOCKING_STATUSES


def _retailer_assessment(retailer_id: str, costs_path: Path) -> dict[str, object]:
    payload = load(costs_path)
    results = payload["recipe_results"]  # type: ignore[index]
    recipes_with_costed_lines: list[dict[str, object]] = []
    blocker_frequency: Counter[str] = Counter()
    costed_line_count = 0
    normal_blocker_count = 0

    for result in results:  # type: ignore[assignment]
        ingredient_costs = result["ingredient_costs"]
        recipe_costed = sum(_is_required_costed(row) for row in ingredient_costs)
        recipe_blockers = sum(_is_required_blocker(row) for row in ingredient_costs)
        costed_line_count += recipe_costed
        normal_blocker_count += recipe_blockers
        blocker_frequency.update(str(row["ingredient_cost_status"]) for row in ingredient_costs if _is_required_blocker(row))
        if recipe_costed:
            recipes_with_costed_lines.append({
                "recipe_id": result["recipe_id"],
                "status": result["status"],
                "costed_normal_purchase_line_count": recipe_costed,
                "normal_purchase_blocker_count": recipe_blockers,
                "purchase_cost_cents": money_cents(result["purchase_cost"]),
            })

    return {
        "retailer_id": retailer_id,
        "recipe_count": len(results),  # type: ignore[arg-type]
        "complete_recipe_count": sum(result["status"] == "COMPLETE" for result in results),  # type: ignore[index]
        "partial_recipe_count": sum(result["status"] == "PARTIAL" for result in results),  # type: ignore[index]
        "blocked_recipe_count": sum(result["status"] == "BLOCKED" for result in results),  # type: ignore[index]
        "recipes_with_costed_lines_count": len(recipes_with_costed_lines),
        "costed_normal_purchase_line_count": costed_line_count,
        "normal_purchase_blocker_count": normal_blocker_count,
        "purchase_cost_total_cents": sum(
            money_cents(result["purchase_cost"]) or 0
            for result in results  # type: ignore[assignment]
        ),
        "recipes_with_costed_lines": recipes_with_costed_lines,
        "blocker_frequency": dict(sorted(blocker_frequency.items())),
    }


def build_comparison() -> dict[str, object]:
    maxi_audit = load(ROOT / "data/pilots/maxi_prototype_catalogue_audit.json")
    super_c_audit = load(ROOT / "data/pilots/super_c_price_audit.json")
    compatibility = load(ROOT / "data/pilots/retailer_price_dataset_compatibility.json")
    recipe_cost_audit = load(ROOT / "data/pilots/recipe_cost_audit.json")
    maxi_assessment = _retailer_assessment("RETAILER_MAXI", ROOT / "data/pilots/maxi_recipe_costs.json")
    super_c_assessment = _retailer_assessment("RETAILER_SUPER_C", ROOT / "data/pilots/super_c_recipe_costs.json")

    maxi_skip_credible = bool(maxi_audit["maxi_alone_credible_for_pt3_skip"])
    comparison_needed = not maxi_skip_credible
    decision = "BUILD_MINIMUM_SUPER_C_COMPARISON" if comparison_needed else "SKIPPED_POST_PROTOTYPE"

    return {
        "comparison_version": "PT3-1.0",
        "network_policy": "LIVE_NETWORK_ACQUISITION_NOT_APPROVED_FIXTURE_ONLY",
        "decision": decision,
        "decision_rationale": {
            "pt2_maxi_alone_credible_for_skip": maxi_skip_credible,
            "pt2_credibility_decision": maxi_audit["credibility_decision"],
            "measurable_reason": (
                "PT2 found zero complete Maxi recipe costs, one recipe with any costed normal-purchase line, "
                "and explicit blockers in the prototype subset; PT3 therefore keeps a fixture-backed Super C comparison."
            ),
        },
        "retailer_product_price_coverage": {
            "maxi_product_count": compatibility["maxi_product_count"],
            "super_c_product_count": compatibility["super_c_product_count"],
            "shared_canonical_ingredient_count": len(compatibility["shared_canonical_ingredients"]),  # type: ignore[arg-type]
            "maxi_only_canonical_ingredients": compatibility["maxi_only_canonical_ingredients"],
            "super_c_only_canonical_ingredients": compatibility["super_c_only_canonical_ingredients"],
            "direct_comparison_pair_count": compatibility["direct_comparison_pair_count"],
            "similar_comparison_pair_count": compatibility["similar_comparison_pair_count"],
            "non_comparable_pair_count": compatibility["non_comparable_pair_count"],
            "super_c_price_observation_count": super_c_audit["price_observation_count"],
            "comparison_warnings": compatibility["comparison_warnings"],
        },
        "recipe_cost_coverage": {
            "maxi": maxi_assessment,
            "super_c": super_c_assessment,
            "complete_recipe_count_across_retailers": recipe_cost_audit["complete_count"],
            "partial_recipe_count_across_retailers": recipe_cost_audit["partial_count"],
            "diagnostic_totals_warning": recipe_cost_audit["diagnostic_totals_warning"],
        },
        "prototype_scope_decision": {
            "retailers_in_minimum_offline_comparison": ["RETAILER_MAXI", "RETAILER_SUPER_C"] if comparison_needed else ["RETAILER_MAXI"],
            "application_behavior_changed": False,
            "broader_retailer_comparison_scope": "POST_PROTOTYPE",
            "winner_declared": False,
            "fresh_live_evidence_required": False,
        },
    }


def build_audit(comparison: dict[str, object] | None = None) -> dict[str, object]:
    comparison = comparison or build_comparison()
    coverage = comparison["retailer_product_price_coverage"]  # type: ignore[index]
    costs = comparison["recipe_cost_coverage"]  # type: ignore[index]
    maxi = costs["maxi"]
    super_c = costs["super_c"]
    scope = comparison["prototype_scope_decision"]  # type: ignore[index]
    invariants = {
        "pt2_gate_prevents_skip": comparison["decision_rationale"]["pt2_maxi_alone_credible_for_skip"] is False,  # type: ignore[index]
        "decision_builds_minimum_super_c_comparison": comparison["decision"] == "BUILD_MINIMUM_SUPER_C_COMPARISON",
        "fixture_only_no_live_acquisition": comparison["network_policy"] == "LIVE_NETWORK_ACQUISITION_NOT_APPROVED_FIXTURE_ONLY",
        "reuses_p0_super_c_twenty_price_pilot": coverage["super_c_product_count"] == 20 and coverage["super_c_price_observation_count"] == 20,
        "maxi_and_super_c_share_canonical_coverage": (
            coverage["shared_canonical_ingredient_count"] == 19
            and coverage["maxi_only_canonical_ingredients"] == []
            and coverage["super_c_only_canonical_ingredients"] == []
        ),
        "super_c_adds_recipe_cost_coverage": (
            super_c["recipes_with_costed_lines_count"] > maxi["recipes_with_costed_lines_count"]
            and super_c["costed_normal_purchase_line_count"] > maxi["costed_normal_purchase_line_count"]
        ),
        "missing_data_exposed_honestly": (
            costs["complete_recipe_count_across_retailers"] == 0
            and maxi["normal_purchase_blocker_count"] > 0
            and super_c["normal_purchase_blocker_count"] > 0
        ),
        "no_retailer_winner_declared": scope["winner_declared"] is False,
        "no_application_behavior_changed": scope["application_behavior_changed"] is False,
        "broader_comparison_deferred": scope["broader_retailer_comparison_scope"] == "POST_PROTOTYPE",
    }
    return {
        "audit_version": "PT3-1.0",
        "decision": comparison["decision"],
        "retailers_in_minimum_offline_comparison": scope["retailers_in_minimum_offline_comparison"],
        "maxi_recipes_with_costed_lines": maxi["recipes_with_costed_lines_count"],
        "super_c_recipes_with_costed_lines": super_c["recipes_with_costed_lines_count"],
        "maxi_normal_purchase_blockers": maxi["normal_purchase_blocker_count"],
        "super_c_normal_purchase_blockers": super_c["normal_purchase_blocker_count"],
        "invariants": invariants,
        "all_invariants_pass": all(invariants.values()),
    }


def _write_prototype_scope(comparison: dict[str, object], audit: dict[str, object]) -> None:
    existing = PROTOTYPE_SCOPE_PATH.read_text(encoding="utf-8")
    existing = existing.replace(
        "Using committed Ricardo and Maxi evidence, the demo loads a bounded recipe set and retailer catalogue,",
        "Using committed Ricardo, Maxi, and Super C evidence, the demo loads a bounded recipe set and retailer catalogue,",
    )
    section = (
        "\n\n## PT3 retailer comparison decision\n\n"
        "PT3 keeps Super C in the minimum offline comparison because PT2 did not prove Maxi alone credible. "
        f"Maxi has {audit['maxi_recipes_with_costed_lines']} recipe with any costed normal-purchase line and "
        f"{audit['maxi_normal_purchase_blockers']} normal-purchase blockers; Super C has "
        f"{audit['super_c_recipes_with_costed_lines']} recipes with costed lines and "
        f"{audit['super_c_normal_purchase_blockers']} normal-purchase blockers. "
        "Both retailers still have zero complete recipe costs, so PT3 declares no cheaper retailer and makes no application behavior change. "
        "Broader retailer comparison remains POST_PROTOTYPE.\n"
    )
    marker = "\n## PT3 retailer comparison decision\n"
    if marker in existing:
        existing = existing[: existing.index(marker)]
    PROTOTYPE_SCOPE_PATH.write_text(existing.rstrip() + section, encoding="utf-8")


def write_outputs() -> None:
    comparison = build_comparison()
    audit = build_audit(comparison)
    if not audit["all_invariants_pass"]:
        failed = [key for key, value in audit["invariants"].items() if not value]  # type: ignore[union-attr]
        raise ValueError(f"PT3 prototype retailer comparison audit failed: {failed}")
    COMPARISON_PATH.write_bytes(render(comparison))
    AUDIT_PATH.write_bytes(render(audit))
    _write_prototype_scope(comparison, audit)


if __name__ == "__main__":
    write_outputs()
    print("Built PT3 prototype retailer comparison decision and audit.")
