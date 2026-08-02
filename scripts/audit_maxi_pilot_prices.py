"""Audit the committed P0.17 Maxi snapshot without network access."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from import_maxi_pilot_prices import generate_payloads, render
from maxi_price_models import CANONICAL_PATH, ROOT, calculate_unit_price, load_maxi_prices, load_maxi_products

AUDIT_PATH = ROOT / "data/pilots/maxi_price_audit.json"
PROTECTED_SHA256 = {
    "data/pilots/super_c_pilot_store.json": "165dc10f55d36e6785786576d9c438655bdfbb17ad0bf97ee519a2ff87e700f6",
    "docs/super_c_pilot_configuration.md": "f071479051fac492cfe71c16d19d2398e1709534000ecd05dbec2224345a9485",
    "data/reference/canonical_ingredients.json": "bee4b22a7f853ad2045f36b609eb572b5af0fa9396c4c99741d1b74701ba81cd",
    "data/pilots/canonical_ingredient_selection.json": "0e11df13cad91219fd1eaedf9b091e9e2375e74567a196b88e3e2c8eef639f0c",
    "data/pilots/canonical_ingredient_mappings.json": "c243281d4c26452344e5cd2b76a4d42bd77d8a9cfe2ff2e2719c67a86bfe3467",
    "data/pilots/canonical_ingredient_coverage.json": "0b82a3ace43c2cf744b69b8cfdae79aaffc37fb44b5f8787386323157fd3d787",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate_audit() -> dict[str, object]:
    products, prices = load_maxi_products(), load_maxi_prices()
    canonical_payload = json.loads(CANONICAL_PATH.read_text(encoding="utf-8"))
    canonical = {item["canonical_id"]: item for item in canonical_payload["ingredients"]}
    selection, generated_products, generated_prices = generate_payloads()
    product_ids = [str(row["pilot_product_id"]) for row in products]
    observation_ids = [str(row["price_observation_id"]) for row in prices]
    covered_ids = sorted({str(row["canonical_id"]) for row in products})
    categories = Counter(str(canonical[str(row["canonical_id"])]["category"]) for row in products)
    units = Counter(str(row["package_unit"]) if row["package_unit"] is not None else "null" for row in products)
    optional_fields = ("retailer_product_id", "image_url", "regular_price", "promotion_description", "member_price", "valid_from", "valid_until", "unit_price")
    missing = Counter()
    for field in optional_fields:
        source = products if field in {"retailer_product_id", "image_url"} else prices
        missing[field] = sum(row.get(field) is None for row in source)
    unit_consistent = all(
        calculate_unit_price(price["current_price"], product["package_quantity"], product["package_unit"])
        == ((price["unit_price"], price["unit_price_basis"]) if price["unit_price"] is not None else None)
        for product, price in zip(products, prices, strict=True)
    )
    protected_ok = all(_sha256(ROOT / path) == digest for path, digest in PROTECTED_SHA256.items())
    deterministic = (
        render(generated_products) == (ROOT / "data/products/maxi_pilot_products.json").read_bytes()
        and render(generated_prices) == (ROOT / "data/prices/maxi_pilot_prices.json").read_bytes()
        and render(selection) == (ROOT / "data/pilots/maxi_product_selection.json").read_bytes()
    )
    invariants = {
        "exactly_20_selected_products": selection["selected_product_count"] == 20,
        "exactly_20_product_records": len(products) == 20,
        "exactly_20_price_observations": len(prices) == 20,
        "unique_pilot_product_ids": len(product_ids) == len(set(product_ids)),
        "unique_price_observation_ids": len(observation_ids) == len(set(observation_ids)),
        "every_price_references_product": all(row["pilot_product_id"] in set(product_ids) for row in prices),
        "every_product_references_canonical": all(row["canonical_id"] in canonical for row in products),
        "all_store_references_correct": all(row["store_id"] == "STORE_MAXI_001" for row in (*products, *prices)),
        "all_retailer_references_correct": all(row["retailer_id"] == "RETAILER_MAXI" for row in (*products, *prices)),
        "all_currencies_cad": all(row["currency"] == "CAD" for row in prices),
        "all_current_prices_positive": all(__import__("decimal").Decimal(str(row["current_price"])) > 0 for row in prices),
        "no_age_restricted_product": "INGREDIENT_009" not in covered_ids,
        "no_downloaded_images": all(row["image_url"] is None for row in products) and not any((ROOT / "data").rglob("*.jpg")) and not any((ROOT / "data").rglob("*.png")),
        "all_public_source_urls": all(str(row["source_url"]).startswith("https://www.maxi.ca/") for row in (*products, *prices)),
        "package_normalization_consistent": all((row["normalized_package_quantity"] is None) == (row["normalized_package_unit"] is None) for row in products),
        "unit_price_calculations_consistent": unit_consistent,
        "output_ordering_deterministic": product_ids == [f"MAXI_PRODUCT_{n:03d}" for n in range(1, 21)] and observation_ids == [f"MAXI_PRICE_{n:03d}" for n in range(1, 21)],
        "repeated_generation_byte_identical": deterministic,
        "super_c_files_unchanged": protected_ok,
        "canonical_ingredient_files_unchanged": protected_ok,
    }
    return {
        "audit_version": "P0.17-1.0", "observed_at": prices[0]["observed_at"],
        "point_in_time_notice": "Prices are point-in-time public observations and are not permanent or guaranteed.",
        "store_id": "STORE_MAXI_001", "retailer_id": "RETAILER_MAXI",
        "product_count": len(products), "price_observation_count": len(prices),
        "canonical_ingredient_count": len(covered_ids),
        "canonical_ingredients_covered": [{"canonical_id": cid, "canonical_name_en": canonical[cid]["canonical_name_en"]} for cid in covered_ids],
        "category_frequency": dict(sorted(categories.items())), "package_unit_frequency": dict(sorted(units.items())),
        "promotion_count": sum(bool(row["promotion_active"]) for row in prices),
        "regular_price_available_count": sum(row["regular_price"] is not None for row in prices),
        "unit_price_available_count": sum(row["unit_price"] is not None for row in prices),
        "missing_retailer_product_id_count": sum(row["retailer_product_id"] is None for row in products),
        "missing_optional_field_frequency": dict(missing),
        "confidence_frequency": dict(sorted(Counter(str(row["confidence"]) for row in prices).items())),
        "excluded_items": [{"canonical_id": "INGREDIENT_009", "canonical_name_en": "red wine", "reason": "Age-restricted alcohol is prohibited from this pilot."}],
        "invariants": invariants,
    }


def write_audit() -> None:
    audit = generate_audit()
    failed = [name for name, passed in audit["invariants"].items() if not passed]
    if failed:
        raise ValueError(f"audit invariants failed: {', '.join(failed)}")
    AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    AUDIT_PATH.write_bytes(render(audit))


if __name__ == "__main__":
    write_audit()
    print("Maxi pilot audit passed all 20 invariants.")
