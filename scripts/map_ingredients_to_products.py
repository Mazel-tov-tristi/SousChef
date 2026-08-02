"""Generate deterministic P0.19 retailer ingredient-product mappings."""

from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

from ingredient_product_matching import ROOT, canonical_index, evaluate_dataset, load_json, render_json

DATASETS = (
    ("RETAILER_MAXI", ROOT / "data/products/maxi_pilot_products.json", ROOT / "data/prices/maxi_pilot_prices.json", ROOT / "data/pilots/maxi_ingredient_product_mappings.json"),
    ("RETAILER_SUPER_C", ROOT / "data/products/super_c_pilot_products.json", ROOT / "data/prices/super_c_pilot_prices.json", ROOT / "data/pilots/super_c_ingredient_product_mappings.json"),
)
SUMMARY_PATH = ROOT / "data/pilots/ingredient_product_mapping_summary.json"


def generate_outputs() -> dict[Path, dict[str, object]]:
    canonicals = canonical_index()
    all_mappings: list[dict[str, object]] = []
    outputs: dict[Path, dict[str, object]] = {}
    product_counts: dict[str, int] = {}
    for retailer_id, product_path, price_path, output_path in DATASETS:
        products = load_json(product_path)["products"]
        prices = load_json(price_path)["price_observations"]
        product_counts[retailer_id] = len(products)  # type: ignore[arg-type]
        evaluations = evaluate_dataset(canonicals, products, prices, retailer_id)  # type: ignore[arg-type]
        product_by_id = {row["pilot_product_id"]: row for row in products}  # type: ignore[union-attr]
        price_by_product = {row["pilot_product_id"]: row for row in prices}  # type: ignore[union-attr]
        mappings = []
        for match in evaluations:
            product = product_by_id[match["pilot_product_id"]]
            price = price_by_product.get(match["pilot_product_id"], {})
            canonical = canonicals.get(str(match["canonical_id"]), {})
            mapping = {
                "canonical_id": match["canonical_id"],
                "canonical_name_en": canonical.get("canonical_name_en"),
                "canonical_name_fr": canonical.get("canonical_name_fr"),
                "canonical_category": canonical.get("category"),
                "pilot_product_id": match["pilot_product_id"],
                "retailer_product_name": product.get("retailer_product_name"),
                "brand": product.get("brand"),
                "retailer_id": match["retailer_id"],
                "store_id": match["store_id"],
                "price_observation_id": price.get("price_observation_id"),
                "current_price": price.get("current_price"),
                "currency": price.get("currency"),
                "normalized_package_quantity": product.get("normalized_package_quantity"),
                "normalized_package_unit": product.get("normalized_package_unit"),
                "unit_price": price.get("unit_price"),
                "unit_price_basis": price.get("unit_price_basis"),
                "match_status": match["status"],
                "match_type": match["match_type"],
                "match_confidence": match["confidence"],
                "eligible_for_costing": match["eligible_for_costing"],
                "package_costing_status": match["package_costing_status"],
                "package_costing_reason": match["package_costing_reason"],
                "warnings": match["warnings"],
            }
            mappings.append(mapping)
        mappings.sort(key=lambda row: (str(row["canonical_id"]), str(row["retailer_id"]), str(row["pilot_product_id"])))
        all_mappings.extend(mappings)
        outputs[output_path] = {
            "mapping_version": "P0.19-1.0",
            "retailer_id": retailer_id,
            "product_count": len(products),  # type: ignore[arg-type]
            "mapping_count": len(mappings),
            "mappings": mappings,
        }
    counts = Counter(str(row["canonical_id"]) for row in all_mappings)
    coverage = {
        retailer_id: sorted({str(row["canonical_id"]) for row in all_mappings if row["retailer_id"] == retailer_id and row["match_status"] == "MATCHED"})
        for retailer_id, *_ in DATASETS
    }
    assignments: dict[str, set[str]] = defaultdict(set)
    for row in all_mappings:
        assignments[str(row["pilot_product_id"])].add(str(row["canonical_id"]))
    mapped_ids = {str(row["canonical_id"]) for row in all_mappings if row["match_status"] == "MATCHED"}
    outputs[SUMMARY_PATH] = {
        "summary_version": "P0.19-1.0",
        "canonical_ingredient_count": len(canonicals),
        "retailer_count": len(DATASETS),
        "total_product_count": sum(product_counts.values()),
        "total_mapping_count": len(all_mappings),
        "matched_mapping_count": sum(row["match_status"] == "MATCHED" for row in all_mappings),
        "rejected_mapping_count": sum(row["match_status"] == "REJECTED" for row in all_mappings),
        "costing_ready_mapping_count": sum(bool(row["eligible_for_costing"]) for row in all_mappings),
        "variable_weight_mapping_count": sum(row["package_costing_status"] == "VARIABLE_WEIGHT" for row in all_mappings),
        "missing_price_mapping_count": sum(row["package_costing_status"] == "MISSING_PRICE" for row in all_mappings),
        "canonical_coverage_by_retailer": {key: {"count": len(value), "canonical_ids": value} for key, value in coverage.items()},
        "products_per_canonical_ingredient": [{"canonical_id": cid, "product_count": counts.get(cid, 0)} for cid in sorted(canonicals)],
        "unmapped_canonical_ingredients": [{"canonical_id": cid, "canonical_name_en": canonicals[cid]["canonical_name_en"]} for cid in sorted(set(canonicals) - mapped_ids)],
        "duplicate_product_assignments": [{"pilot_product_id": pid, "canonical_ids": sorted(ids)} for pid, ids in sorted(assignments.items()) if len(ids) > 1],
        "warnings": ["Variable-weight products remain matched but are not eligible for deterministic package costing."],
        "invariants": {
            "all_products_evaluated_once": len(all_mappings) == sum(product_counts.values()) == 40,
            "no_product_assigned_multiple_times": all(len(ids) == 1 for ids in assignments.values()),
            "red_wine_unmapped": counts.get("INGREDIENT_009", 0) == 0,
            "deterministic_ordering": all(
                payload["mappings"] == sorted(payload["mappings"], key=lambda row: (str(row["canonical_id"]), str(row["retailer_id"]), str(row["pilot_product_id"])))
                for path, payload in outputs.items() if path != SUMMARY_PATH
            ),
        },
    }
    return outputs


def write_outputs() -> None:
    for path, payload in generate_outputs().items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(render_json(payload))


if __name__ == "__main__":
    write_outputs()
    print("Generated 40 deterministic ingredient-product evaluations.")
