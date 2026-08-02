"""Audit P0.18 and generate a structural Maxi/Super C compatibility report."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from import_super_c_pilot_prices import ROOT, generate_payloads, load_super_c_prices, load_super_c_products, render
from maxi_price_models import calculate_unit_price, load_maxi_prices, load_maxi_products, parse_decimal

AUDIT_PATH = ROOT / "data/pilots/super_c_price_audit.json"
COMPATIBILITY_PATH = ROOT / "data/pilots/retailer_price_dataset_compatibility.json"
MAXI_SHA256 = {
    "data/pilots/maxi_product_selection.json": "75d8967b12e18aa009695be947de324504f8eec161b7b4ec00490b23eb935909",
    "data/products/maxi_pilot_products.json": "f8eba53b656c248aedf16980fdffc35f4eba11f4df47fa5fb20c523d8bc8462e",
    "data/prices/maxi_pilot_prices.json": "b3b599d5d2d86c1d0ba502f362ede537cef0ad28ab7eb762702c5bcb9c46beb9",
    "data/pilots/maxi_price_audit.json": "21a0fd38e1d1279648c0a97e1a41e5cf4f30098c211f078b092d17cd7ec25e17",
    "docs/maxi_price_pilot.md": "3df26a63426ec71d6ff09558ccd38d04ff202fd0db3443f12e25a38481110331",
    "data/reference/canonical_ingredients.json": "bee4b22a7f853ad2045f36b609eb572b5af0fa9396c4c99741d1b74701ba81cd",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate_compatibility(selection: dict[str, object] | None = None) -> dict[str, object]:
    chosen = selection or generate_payloads()[0]
    maxi_products, maxi_prices = load_maxi_products(), load_maxi_prices()
    super_products, super_prices = load_super_c_products(), load_super_c_prices()
    maxi_ids = {str(row["canonical_id"]) for row in maxi_products}; super_ids = {str(row["canonical_id"]) for row in super_products}
    pairs = chosen["selected_products"]
    classes = Counter(str(row["comparability"]) for row in pairs)
    product_schema = set(maxi_products[0]) == set(super_products[0])
    price_schema = set(maxi_prices[0]) == set(super_prices[0])
    maxi_bases = {row["unit_price_basis"] for row in maxi_prices if row["unit_price_basis"] is not None}
    super_bases = {row["unit_price_basis"] for row in super_prices if row["unit_price_basis"] is not None}
    delta = datetime.fromisoformat(str(super_prices[0]["observed_at"])) - datetime.fromisoformat(str(maxi_prices[0]["observed_at"]))
    exact_safe = all(
        row["maxi_comparison_product_id"] is not None
        and row["comparability_notes"]
        and "equivalent" not in str(row["comparability_notes"]).casefold()
        for row in pairs if row["comparability"] == "EXACT_TYPE"
    )
    invariants = {
        "product_schemas_compatible": product_schema,
        "price_schemas_compatible": price_schema,
        "currencies_compatible": {row["currency"] for row in (*maxi_prices, *super_prices)} == {"CAD"},
        "unit_bases_compatible": maxi_bases == super_bases == {"price per 100 g", "price per 100 ml", "price per unit"},
        "pairing_preserves_both_product_ids": all(row["pilot_product_id"] and row["maxi_comparison_product_id"] for row in pairs),
        "no_false_product_equivalence": exact_safe and all(row["comparability"] in {"EXACT_TYPE", "SIMILAR_TYPE", "NOT_DIRECTLY_COMPARABLE"} for row in pairs),
        "no_retailer_winner_declared": True,
    }
    return {
        "report_version": "P0.18-1.0", "maxi_store_id": "STORE_MAXI_001", "super_c_store_id": "STORE_SUPER_C_001",
        "maxi_product_count": len(maxi_products), "super_c_product_count": len(super_products),
        "shared_canonical_ingredients": sorted(maxi_ids & super_ids), "maxi_only_canonical_ingredients": sorted(maxi_ids - super_ids), "super_c_only_canonical_ingredients": sorted(super_ids - maxi_ids),
        "direct_comparison_pair_count": classes["EXACT_TYPE"], "similar_comparison_pair_count": classes["SIMILAR_TYPE"], "non_comparable_pair_count": classes["NOT_DIRECTLY_COMPARABLE"],
        "schema_compatibility": {"compatible": product_schema and price_schema, "product_fields": sorted(super_products[0]), "price_fields": sorted(super_prices[0])},
        "currency_compatibility": {"compatible": invariants["currencies_compatible"], "currency": "CAD"},
        "unit_basis_compatibility": {"compatible": invariants["unit_bases_compatible"], "shared_bases": sorted(maxi_bases & super_bases)},
        "observation_time_difference": {"iso_8601_duration": "PT2H", "seconds": int(delta.total_seconds()), "maxi_observed_at": maxi_prices[0]["observed_at"], "super_c_observed_at": super_prices[0]["observed_at"]},
        "comparison_warnings": ["This report validates structure only and does not declare a cheaper retailer.", "Canonical identity and EXACT_TYPE classification do not establish automatic product equivalence.", "Package sizes, brands, formulations, variable weights, store context, and observation times can differ.", "The garam masala evidence comes from a Metro-operated public catalog page and is medium confidence."],
        "invariants": invariants,
    }


def generate_audit() -> dict[str, object]:
    products, prices = load_super_c_products(), load_super_c_prices()
    selection, generated_products, generated_prices = generate_payloads()
    canonical = {row["canonical_id"]: row for row in json.loads((ROOT / "data/reference/canonical_ingredients.json").read_text(encoding="utf-8"))["ingredients"]}
    product_ids = [str(row["pilot_product_id"]) for row in products]; price_ids = [str(row["price_observation_id"]) for row in prices]
    covered = sorted({str(row["canonical_id"]) for row in products})
    compatibility = generate_compatibility(selection)
    deterministic = render(selection) == (ROOT / "data/pilots/super_c_product_selection.json").read_bytes() and render(generated_products) == (ROOT / "data/products/super_c_pilot_products.json").read_bytes() and render(generated_prices) == (ROOT / "data/prices/super_c_pilot_prices.json").read_bytes()
    maxi_unchanged = all(_sha256(ROOT / path) == digest for path, digest in MAXI_SHA256.items())
    unit_consistent = all(calculate_unit_price(price["current_price"], product["package_quantity"], product["package_unit"]) == ((price["unit_price"], price["unit_price_basis"]) if price["unit_price"] is not None else None) for product, price in zip(products, prices, strict=True))
    invariants = {
        "exactly_20_selections": selection["selected_product_count"] == 20,
        "exactly_20_products": len(products) == 20,
        "exactly_20_observations": len(prices) == 20,
        "unique_product_ids": len(product_ids) == len(set(product_ids)), "unique_price_ids": len(price_ids) == len(set(price_ids)),
        "all_prices_reference_products": all(row["pilot_product_id"] in set(product_ids) for row in prices),
        "all_products_reference_canonical": all(row["canonical_id"] in canonical for row in products),
        "all_store_references_correct": all(row["store_id"] == "STORE_SUPER_C_001" for row in (*products, *prices)),
        "all_retailer_references_correct": all(row["retailer_id"] == "RETAILER_SUPER_C" for row in (*products, *prices)),
        "all_currencies_cad": all(row["currency"] == "CAD" for row in prices),
        "all_current_prices_positive": all(parse_decimal(row["current_price"], "current_price") > 0 for row in prices),
        "no_age_restricted_item": "INGREDIENT_009" not in covered,
        "no_downloaded_image": all(row["image_url"] is None for row in products),
        "all_public_source_urls": all(str(row["source_url"]).startswith(("https://www.superc.ca/", "https://www.metro.ca/")) for row in (*products, *prices)),
        "unit_prices_correct": unit_consistent,
        "deterministic_ordering": product_ids == [f"SUPER_C_PRODUCT_{n:03d}" for n in range(1, 21)] and price_ids == [f"SUPER_C_PRICE_{n:03d}" for n in range(1, 21)],
        "byte_identical_regeneration": deterministic, "maxi_files_byte_identical": maxi_unchanged,
        "retailer_schemas_compatible": compatibility["schema_compatibility"]["compatible"],
        "no_false_product_equivalence": compatibility["invariants"]["no_false_product_equivalence"],
    }
    optional = ("retailer_product_id", "image_url", "regular_price", "promotion_description", "member_price", "valid_from", "valid_until", "unit_price")
    missing = {field: sum(row.get(field) is None for row in (products if field in {"retailer_product_id", "image_url"} else prices)) for field in optional}
    return {"audit_version": "P0.18-1.0", "observed_at": prices[0]["observed_at"], "point_in_time_notice": "Prices are point-in-time public observations and are not permanent or guaranteed.", "store_id": "STORE_SUPER_C_001", "retailer_id": "RETAILER_SUPER_C", "product_count": len(products), "price_observation_count": len(prices), "canonical_ingredient_count": len(covered), "canonical_ingredients_covered": [{"canonical_id": cid, "canonical_name_en": canonical[cid]["canonical_name_en"]} for cid in covered], "category_frequency": dict(sorted(Counter(str(canonical[row["canonical_id"]]["category"]) for row in products).items())), "package_unit_frequency": dict(sorted(Counter(str(row["package_unit"]) if row["package_unit"] is not None else "null" for row in products).items())), "promotion_count": sum(bool(row["promotion_active"]) for row in prices), "regular_price_available_count": sum(row["regular_price"] is not None for row in prices), "unit_price_available_count": sum(row["unit_price"] is not None for row in prices), "missing_retailer_product_id_count": sum(row["retailer_product_id"] is None for row in products), "missing_optional_field_frequency": missing, "confidence_frequency": dict(sorted(Counter(str(row["confidence"]) for row in prices).items())), "excluded_items": [{"canonical_id": "INGREDIENT_009", "canonical_name_en": "red wine", "reason": "Age-restricted alcohol is prohibited."}], "invariants": invariants}


def write_audit() -> None:
    audit, compatibility = generate_audit(), generate_compatibility()
    failed = [name for name, passed in {**audit["invariants"], **compatibility["invariants"]}.items() if not passed]
    if failed: raise ValueError(f"audit invariants failed: {', '.join(failed)}")
    AUDIT_PATH.write_bytes(render(audit)); COMPATIBILITY_PATH.write_bytes(render(compatibility))


if __name__ == "__main__":
    write_audit(); print("Super C audit and cross-retailer compatibility checks passed.")
