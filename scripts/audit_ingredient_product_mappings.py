"""Audit the committed P0.19 ingredient-product mappings."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

from ingredient_product_matching import ROOT, VALID_RETAILER_STORES, canonical_index, load_json, render_json
from map_ingredients_to_products import DATASETS, SUMMARY_PATH, generate_outputs

AUDIT_PATH = ROOT / "data/pilots/ingredient_product_mapping_audit.json"
SOURCE_PATHS = (
    ROOT / "data/products/maxi_pilot_products.json",
    ROOT / "data/products/super_c_pilot_products.json",
    ROOT / "data/prices/maxi_pilot_prices.json",
    ROOT / "data/prices/super_c_pilot_prices.json",
    ROOT / "data/reference/canonical_ingredients.json",
    ROOT / "data/pilots/canonical_ingredient_selection.json",
)


def _git_bytes(path: Path) -> bytes | None:
    relative = path.relative_to(ROOT).as_posix()
    git = shutil.which("git") or r"C:\Program Files\Git\cmd\git.exe"
    completed = subprocess.run([git, "show", f"HEAD:{relative}"], cwd=ROOT, capture_output=True)
    return completed.stdout if completed.returncode == 0 else None


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_audit() -> dict[str, object]:
    canonicals = canonical_index()
    products_by_retailer = {}
    prices_by_retailer = {}
    mappings = []
    for retailer_id, product_path, price_path, mapping_path in DATASETS:
        products_by_retailer[retailer_id] = load_json(product_path)["products"]
        prices_by_retailer[retailer_id] = load_json(price_path)["price_observations"]
        mappings.extend(load_json(mapping_path)["mappings"])  # type: ignore[arg-type]
    products = [row for rows in products_by_retailer.values() for row in rows]  # type: ignore[union-attr]
    prices = [row for rows in prices_by_retailer.values() for row in rows]  # type: ignore[union-attr]
    product_ids = [str(row["pilot_product_id"]) for row in products]
    mapping_product_ids = [str(row["pilot_product_id"]) for row in mappings]
    price_ids = {str(row["price_observation_id"]) for row in prices}
    mapped_canonical = {str(row["canonical_id"]) for row in mappings if row["match_status"] == "MATCHED"}
    coverage = {
        retailer_id: {str(row["canonical_id"]) for row in mappings if row["retailer_id"] == retailer_id and row["match_status"] == "MATCHED"}
        for retailer_id in VALID_RETAILER_STORES
    }
    assignments: dict[str, set[str]] = defaultdict(set)
    for row in mappings:
        assignments[str(row["pilot_product_id"])].add(str(row["canonical_id"]))
    product_candidates = [{"pilot_product_id": pid, "canonical_ids": sorted(ids)} for pid, ids in sorted(assignments.items()) if len(ids) > 1]
    blockers = [{"pilot_product_id": row["pilot_product_id"], "canonical_id": row["canonical_id"], "package_costing_status": row["package_costing_status"], "reason": row["package_costing_reason"]} for row in mappings if not row["eligible_for_costing"]]
    expected_bytes = {path: render_json(payload) for path, payload in generate_outputs().items()}
    source_checks = [{"path": path.relative_to(ROOT).as_posix(), "sha256": _sha(path.read_bytes()), "unchanged_from_head": (_git_bytes(path) == path.read_bytes())} for path in SOURCE_PATHS]
    retailer_ordered = all(
        rows == sorted(rows, key=lambda row: (str(row["canonical_id"]), str(row["retailer_id"]), str(row["pilot_product_id"])))
        for retailer_id in VALID_RETAILER_STORES
        for rows in [[row for row in mappings if row["retailer_id"] == retailer_id]]
    )
    invariant_values = {
        "exactly_20_canonical_ingredients": len(canonicals) == 20,
        "exactly_20_maxi_products": len(products_by_retailer["RETAILER_MAXI"]) == 20,  # type: ignore[arg-type]
        "exactly_20_super_c_products": len(products_by_retailer["RETAILER_SUPER_C"]) == 20,  # type: ignore[arg-type]
        "exactly_40_total_products_represented": len(products) == len(set(product_ids)) == 40,
        "every_product_evaluated_exactly_once": Counter(mapping_product_ids) == Counter(product_ids),
        "no_product_assigned_to_multiple_canonical_ingredients": not product_candidates,
        "every_canonical_reference_exists": all(row["canonical_id"] in canonicals for row in mappings),
        "every_price_reference_exists": all(row["price_observation_id"] in price_ids for row in mappings),
        "all_currencies_are_cad": all(row["currency"] == "CAD" for row in mappings),
        "all_matched_products_reference_valid_stores": all(row["store_id"] == VALID_RETAILER_STORES.get(str(row["retailer_id"])) for row in mappings if row["match_status"] == "MATCHED"),
        "restricted_products_absent": all(row["match_status"] != "REJECTED" for row in mappings),
        "red_wine_remains_unmapped": "INGREDIENT_009" not in mapped_canonical,
        "duplicate_egg_products_remain_separate": sum(row["canonical_id"] == "INGREDIENT_018" for row in mappings) == 4 and len({row["pilot_product_id"] for row in mappings if row["canonical_id"] == "INGREDIENT_018"}) == 4,
        "variable_weight_products_explicit": all(row["package_costing_status"] == "VARIABLE_WEIGHT" for row in mappings if row["normalized_package_quantity"] is None),
        "no_variable_weight_total_invented": all(row["normalized_package_quantity"] is None and row["normalized_package_unit"] is None for row in mappings if row["package_costing_status"] == "VARIABLE_WEIGHT"),
        "costing_ready_mappings_have_positive_prices": all(float(row["current_price"]) > 0 for row in mappings if row["eligible_for_costing"]),
        "costing_ready_mappings_have_usable_package_quantities": all(row["normalized_package_unit"] in {"g", "ml", "unit"} and float(row["normalized_package_quantity"]) > 0 for row in mappings if row["eligible_for_costing"]),
        "deterministic_ordering": retailer_ordered,
        "byte_identical_regeneration": all(path.exists() and path.read_bytes() == data for path, data in expected_bytes.items()),
        "price_and_product_source_datasets_unchanged": all(item["unchanged_from_head"] for item in source_checks[:4]),
    }
    return {
        "audit_version": "P0.19-1.0",
        "canonical_ingredient_count": len(canonicals),
        "maxi_product_count": len(products_by_retailer["RETAILER_MAXI"]),  # type: ignore[arg-type]
        "super_c_product_count": len(products_by_retailer["RETAILER_SUPER_C"]),  # type: ignore[arg-type]
        "total_product_count": len(products),
        "total_mapping_count": len(mappings),
        "matched_count": sum(row["match_status"] == "MATCHED" for row in mappings),
        "rejected_count": sum(row["match_status"] == "REJECTED" for row in mappings),
        "costing_ready_count": sum(bool(row["eligible_for_costing"]) for row in mappings),
        "variable_weight_count": sum(row["package_costing_status"] == "VARIABLE_WEIGHT" for row in mappings),
        "missing_package_quantity_count": sum(row["package_costing_status"] == "MISSING_PACKAGE_QUANTITY" for row in mappings),
        "missing_price_count": sum(row["package_costing_status"] == "MISSING_PRICE" for row in mappings),
        "canonical_coverage_maxi": {"count": len(coverage["RETAILER_MAXI"]), "canonical_ids": sorted(coverage["RETAILER_MAXI"])},
        "canonical_coverage_super_c": {"count": len(coverage["RETAILER_SUPER_C"]), "canonical_ids": sorted(coverage["RETAILER_SUPER_C"])},
        "shared_canonical_coverage": {"count": len(coverage["RETAILER_MAXI"] & coverage["RETAILER_SUPER_C"]), "canonical_ids": sorted(coverage["RETAILER_MAXI"] & coverage["RETAILER_SUPER_C"])},
        "products_with_multiple_candidate_ingredients": product_candidates,
        "products_assigned_multiple_times": [pid for pid, count in sorted(Counter(mapping_product_ids).items()) if count > 1],
        "unmapped_canonical_ingredients": [{"canonical_id": cid, "canonical_name_en": canonicals[cid]["canonical_name_en"]} for cid in sorted(set(canonicals) - mapped_canonical)],
        "costing_blockers": blockers,
        "source_dataset_checks": source_checks,
        "invariants": invariant_values,
        "all_invariants_pass": all(invariant_values.values()),
    }


def write_audit() -> None:
    audit = build_audit()
    AUDIT_PATH.write_bytes(render_json(audit))
    if not audit["all_invariants_pass"]:
        failed = [key for key, value in audit["invariants"].items() if not value]  # type: ignore[union-attr]
        raise ValueError(f"mapping audit failed: {failed}")


if __name__ == "__main__":
    write_audit()
    print("Ingredient-product mapping audit passed all invariants.")
