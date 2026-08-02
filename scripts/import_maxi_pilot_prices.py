"""Generate the committed P0.17 Maxi point-in-time price snapshot offline."""

from __future__ import annotations

import json
from pathlib import Path

from maxi_price_models import ROOT, calculate_unit_price, normalize_package, validate_maxi_prices, validate_maxi_products

OBSERVED_AT = "2026-08-01T12:00:00-04:00"
STORE_ID = "STORE_MAXI_001"
RETAILER_ID = "RETAILER_MAXI"

# Manually transcribed from visibly rendered official Maxi result/category pages.
# name, brand, canonical id, quantity, unit, current, regular, promo wording, source
SOURCE_ROWS = (
    ("Huile d’olive extra-vierge", "Gallo", "INGREDIENT_001", "1", "l", "8.99", "13.99", "5,00 $ DE RABAIS", "https://www.maxi.ca/fr/search?search-bar=huile+d%27olive"),
    ("Bulbes d’ail", "Rooster", "INGREDIENT_002", "90", "g", "1.00", None, None, "https://www.maxi.ca/fr/search?search-bar=ail"),
    ("Naturellement imparfaits poivrons doux mélangés, sac de 2,5 lbs", "Sans Nom", "INGREDIENT_003", "1.113", "kg", "7.99", None, None, "https://www.maxi.ca/fr/search?search-bar=poivron"),
    ("Poudre de cari", "Sans Nom", "INGREDIENT_004", "125", "g", "2.50", None, None, "https://www.maxi.ca/fr/fr/alimentation/garde-manger/pices-et-assaisonnements/c/28188"),
    ("Oignons jaunes, sac de 3 lb", "Délices du Marché", "INGREDIENT_005", "1.36", "kg", "3.49", None, None, "https://www.maxi.ca/fr/alimentation/fruits-et-l-gumes/l-gumes-frais/pommes-de-terre-et-oignons/oignons/c/34509"),
    ("Pâte de tomate pure", "Sans Nom", "INGREDIENT_006", "156", "ml", "1.29", None, None, "https://www.maxi.ca/fr/search?search-bar=tomate+pastene"),
    ("Fécule de maïs pure à 100%", "Sans Nom", "INGREDIENT_007", "454", "g", "3.79", None, None, "https://www.maxi.ca/fr/search?search-bar=f%C3%A9cule+de+mais"),
    ("Feuilles de laurier", "Suraj", "INGREDIENT_008", "25", "g", "1.50", None, None, "https://www.maxi.ca/fr/search?search-bar=herbs"),
    ("Huile végétale pure à 100 %", "Sans Nom", "INGREDIENT_010", "3", "l", "9.00", None, None, "https://www.maxi.ca/fr/clpplp/food/pantry/oils-vinegar/vegetable-oils/c/29906"),
    ("Garam Masala", "Suraj", "INGREDIENT_011", "400", "g", "4.99", None, None, "https://www.maxi.ca/en/food/pantry/spices-seasonings/international-spices-seasonings/c/58494"),
    ("Beurre non salé", "Sans Nom", "INGREDIENT_012", "454", "g", "6.18", None, None, "https://www.maxi.ca/fr/food/dairy-eggs/butter-spreads/butter/c/29776"),
    ("Sucre granulé", "Lantic", "INGREDIENT_013", "2", "kg", "2.99", None, None, "https://www.maxi.ca/fr/search?search-bar=Sucre+2+kg"),
    ("Carottes, sac de 3 lb", "Délices du Marché", "INGREDIENT_014", "1.362", "kg", "3.99", None, None, "https://www.maxi.ca/fr/alimentation/fruits-et-l-gumes/l-gumes-frais/carottes-radis-et-l-gumes-racines/carottes/c/34511"),
    ("Coriandre", None, "INGREDIENT_015", "1", "unit", "1.79", None, None, "https://www.maxi.ca/fr/search?search-bar=cilantro"),
    ("Farine tout usage", "Sans Nom", "INGREDIENT_016", "2.5", "kg", "4.00", None, None, "https://www.maxi.ca/fr/search?search-bar=farine"),
    ("Bouillon de poulet", "Sans Nom", "INGREDIENT_017", "900", "ml", "1.69", None, None, "https://www.maxi.ca/fr/search?search-bar=bouillon+de+poulet"),
    ("Lot de 12 œufs de calibre gros", "Sans Nom", "INGREDIENT_018", "12", "unit", "4.17", None, None, "https://www.maxi.ca/fr/search?search-bar=oeufs"),
    ("Courgette", None, "INGREDIENT_019", None, None, "0.93", "1.54", "0,61 $ DE RABAIS", "https://www.maxi.ca/fr/fr/alimentation/fruits-et-l-gumes/l-gumes-frais/aubergines-et-courgettes/courgettes/c/34507"),
    ("Poitrines de poulet extra-maigres désossées sans peau Menu bleu", "PC Menu Bleu", "INGREDIENT_020", "0.42", "kg", "9.00", None, None, "https://www.maxi.ca/fr/fr/alimentation/viande/poulet-et-dinde/poitrines-de-poulet/c/29768"),
    ("Œufs, calibre gros", "Sans Nom", "INGREDIENT_018", "30", "unit", "10.19", None, None, "https://www.maxi.ca/fr/search?search-bar=oeufs"),
)


def _canonical_map() -> dict[str, dict[str, object]]:
    payload = json.loads((ROOT / "data/reference/canonical_ingredients.json").read_text(encoding="utf-8"))
    return {item["canonical_id"]: item for item in payload["ingredients"]}


def generate_payloads() -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    canonical = _canonical_map()
    selected: list[dict[str, object]] = []
    products: list[dict[str, object]] = []
    prices: list[dict[str, object]] = []
    for number, (name, brand, canonical_id, quantity, unit, current, regular, promotion, url) in enumerate(SOURCE_ROWS, 1):
        product_id = f"MAXI_PRODUCT_{number:03d}"
        normalized = normalize_package(quantity, unit)
        unit_result = calculate_unit_price(current, quantity, unit)
        package_description = f"{quantity} {unit}" if quantity is not None else "Prix approximatif pour un article vendu au poids; quantité d'emballage non fixe"
        selected.append({
            "pilot_product_id": product_id, "canonical_id": canonical_id,
            "canonical_name_en": canonical[canonical_id]["canonical_name_en"],
            "retailer_product_name": name, "brand": brand, "source_url": url,
            "selection_reason": "Exact or conservative canonical grocery identity with a visible public price and package information where fixed.",
        })
        products.append({
            "pilot_product_id": product_id, "retailer_product_id": None,
            "retailer_id": RETAILER_ID, "store_id": STORE_ID, "canonical_id": canonical_id,
            "retailer_product_name": name, "brand": brand, "package_quantity": quantity,
            "package_unit": unit, "package_description": package_description, "source_url": url,
            "image_url": None, "active": True,
            "normalized_package_quantity": normalized[0] if normalized else None,
            "normalized_package_unit": normalized[1] if normalized else None,
            "notes": "No reliable retailer product ID was visible on the public result page." + (" Unit price omitted because the item is sold at variable weight and the displayed current price is approximate." if quantity is None else ""),
        })
        prices.append({
            "price_observation_id": f"MAXI_PRICE_{number:03d}", "pilot_product_id": product_id,
            "retailer_id": RETAILER_ID, "store_id": STORE_ID, "currency": "CAD",
            "regular_price": regular, "current_price": current, "promotion_active": promotion is not None,
            "promotion_description": promotion, "member_price": None, "observed_at": OBSERVED_AT,
            "valid_from": None, "valid_until": None, "source_url": url,
            "source_type": "OFFICIAL_MAXI_PUBLIC_WEB", "collection_method": "MANUAL_PUBLIC_WEB",
            "confidence": "HIGH" if quantity is not None else "MEDIUM",
            "normalized_package_quantity": normalized[0] if normalized else None,
            "normalized_package_unit": normalized[1] if normalized else None,
            "unit_price": unit_result[0] if unit_result else None,
            "unit_price_basis": unit_result[1] if unit_result else None,
            "notes": "Point-in-time public price; not permanent or guaranteed." + (" Displayed price was approximate; no fixed package quantity was inferred." if quantity is None else ""),
        })
    covered_ids = sorted({row[2] for row in SOURCE_ROWS})
    selection = {
        "selection_version": "P0.17-1.0", "store_id": STORE_ID, "retailer_id": RETAILER_ID,
        "selected_at": OBSERVED_AT,
        "selection_method": "Manual review of visibly rendered official Maxi public search and category results; maximize canonical coverage while requiring a positive visible price and excluding restricted products.",
        "selected_product_count": len(selected),
        "canonical_ingredients_covered": [{"canonical_id": cid, "canonical_name_en": canonical[cid]["canonical_name_en"]} for cid in covered_ids],
        "excluded_canonical_ingredients": [{"canonical_id": "INGREDIENT_009", "canonical_name_en": "red wine", "reason": "Excluded because alcohol is age-restricted and prohibited for this pilot."}],
        "selected_products": selected,
        "assumptions": [
            "Official Maxi public search/category prices were associated with the configured pilot store for this manual pilot, but inventory availability was not asserted.",
            "Search/category URLs are retained when no stable public product URL or retailer product ID was visibly exposed.",
            "The approximate courgette observation is retained without package normalization or unit price; no weight was inferred.",
            "All observations are point-in-time and may change.",
        ],
    }
    return selection, {"dataset_version": "P0.17-1.0", "generated_at": OBSERVED_AT, "products": products}, {"dataset_version": "P0.17-1.0", "observed_at": OBSERVED_AT, "price_observations": prices}


def render(payload: dict[str, object]) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def write_outputs() -> None:
    selection, products, prices = generate_payloads()
    product_report = validate_maxi_products(products["products"])
    price_report = validate_maxi_prices(prices["price_observations"], {p["pilot_product_id"] for p in products["products"]})
    product_report.raise_for_errors()
    price_report.raise_for_errors()
    outputs = {
        ROOT / "data/pilots/maxi_product_selection.json": selection,
        ROOT / "data/products/maxi_pilot_products.json": products,
        ROOT / "data/prices/maxi_pilot_prices.json": prices,
    }
    for path, payload in outputs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(render(payload))


if __name__ == "__main__":
    write_outputs()
    print("Generated exactly 20 Maxi products and 20 point-in-time price observations.")
