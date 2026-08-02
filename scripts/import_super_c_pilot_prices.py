"""Generate the committed P0.18 Super C point-in-time price snapshot offline."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlparse

from maxi_price_models import ROOT, RESTRICTED_TERMS, calculate_unit_price, normalize_package, parse_decimal

OBSERVED_AT = "2026-08-01T14:00:00-04:00"
STORE_ID = "STORE_SUPER_C_001"
RETAILER_ID = "RETAILER_SUPER_C"
PRODUCTS_PATH = ROOT / "data/products/super_c_pilot_products.json"
PRICES_PATH = ROOT / "data/prices/super_c_pilot_prices.json"
SELECTION_PATH = ROOT / "data/pilots/super_c_product_selection.json"

# name, brand, retailer ID, canonical ID, quantity, unit, package text,
# current, regular, promotion, source, Maxi pair, comparability, notes
SOURCE_ROWS = (
    ("Huile d'olive extra vierge", "Aurora", "061659000643", "INGREDIENT_001", "750", "ml", "750 mL", "14.49", None, None, "https://www.superc.ca/allees/garde-manger/huiles-et-vinaigres/huiles-d-olive/huile-d-olive-extra-vierge/p/061659000643", "MAXI_PRODUCT_001", "SIMILAR_TYPE", "Same extra-virgin oil type; different brand and package size."),
    ("Ail", None, "4608", "INGREDIENT_002", None, None, "Vendu au poids; environ 100 g par article", "1.54", None, None, "https://www.superc.ca/allees/fruits-et-legumes/legumes/gingembre-ail-et-echalotes/ail/p/4608", "MAXI_PRODUCT_002", "NOT_DIRECTLY_COMPARABLE", "Fresh garlic identity matches, but Super C is variable-weight and Maxi is a fixed 90 g pack."),
    ("Poivrons doux assortis biologiques", None, "057836920934", "INGREDIENT_003", "2", "unit", "2 un", "5.99", None, None, "https://www.superc.ca/allees/fruits-et-legumes/legumes/poivrons-zucchini-et-aubergines/poivrons-doux-assortis-biologiques/p/057836920934", "MAXI_PRODUCT_003", "SIMILAR_TYPE", "Both are mixed sweet peppers; count pack versus mass bag and organic status differ."),
    ("Poudre de cari", "Selection", "059749888998", "INGREDIENT_004", "100", "g", "100 g", "3.19", None, None, "https://www.superc.ca/allees/garde-manger/fines-herbes-epices-et-sauces/melanges-de-fines-herbes-et-d-epices/poudre-de-cari/p/059749888998", "MAXI_PRODUCT_004", "SIMILAR_TYPE", "Same spice-blend identity; different store brand and package size."),
    ("Oignons jaunes, Vidalia", None, "033383601526", "INGREDIENT_005", "1.36", "kg", "3 lb", "5.99", None, None, "https://www.superc.ca/allees/fruits-et-legumes/legumes/oignons-et-poireaux/oignons-jaunes/p/033383601526", "MAXI_PRODUCT_005", "SIMILAR_TYPE", "Same fixed 3 lb yellow-onion format; Vidalia variety and branding differ."),
    ("Pâte de tomates à faible teneur en sodium", "Selection", "059749875912", "INGREDIENT_006", "156", "ml", "156 mL", "1.25", None, None, "https://www.superc.ca/allees/garde-manger/ingredients-pour-cuisson-et-preparation/farines-et-essentiels-de-cuisson/pate-de-tomates-a-faible-teneur-en-sodium/p/059749875912", "MAXI_PRODUCT_006", "SIMILAR_TYPE", "Same concentrated tomato-paste format and size; sodium variant and brand differ."),
    ("Fécule de maïs", "Selection", "059749887199", "INGREDIENT_007", "454", "g", "454 g", "3.19", None, None, "https://www.superc.ca/allees/garde-manger/ingredients-pour-cuisson-et-preparation/farines-et-essentiels-de-cuisson/fecule-de-mais/p/059749887199", "MAXI_PRODUCT_007", "EXACT_TYPE", "Same plain cornstarch identity, store-brand tier, and 454 g package."),
    ("Feuilles de laurier", "Dion", "620383012096", "INGREDIENT_008", "10", "g", "10 g", "3.79", None, None, "https://www.superc.ca/allees/garde-manger/fines-herbes-epices-et-sauces/epices/feuilles-de-laurier/p/620383012096", "MAXI_PRODUCT_008", "SIMILAR_TYPE", "Same dried herb identity; brand and package size differ."),
    ("Huile végétale, Format économique", "Selection", "059749888806", "INGREDIENT_010", "3", "l", "3 L", "9.49", None, None, "https://www.superc.ca/allees/garde-manger/huiles-et-vinaigres/huiles-vegetales/huile-vegetale/p/059749888806", "MAXI_PRODUCT_009", "EXACT_TYPE", "Same generic vegetable-oil type, store-brand tier, and 3 L package."),
    ("Mélange d'épices garam masala", "Selection", "059749990370", "INGREDIENT_011", "85", "g", "85 g", "3.49", None, None, "https://www.metro.ca/epicerie-en-ligne/allees/garde-manger/fines-herbes-epices-et-sauces/epices/melange-d-epices-garam-masala/p/059749990370", "MAXI_PRODUCT_010", "SIMILAR_TYPE", "Metro-operated public catalog evidence for a Selection product; package and brand differ from Maxi."),
    ("Beurre non salé", "Selection", "059749894777", "INGREDIENT_012", "454", "g", "454 g", "6.19", None, None, "https://www.superc.ca/allees/produits-laitiers-et-oeufs/laits-cremes-et-beurres/beurres-et-margarines/beurre-non-sale/p/059749894777", "MAXI_PRODUCT_011", "EXACT_TYPE", "Same unsalted-butter type, store-brand tier, and 454 g package."),
    ("Sucre granulé spécial fin", "Redpath", "062847210233", "INGREDIENT_013", "2", "kg", "2 kg", "3.29", None, None, "https://www.superc.ca/allees/garde-manger/ingredients-pour-cuisson-et-preparation/sucres-et-edulcorants/sucre-granule-special-fin/p/062847210233", "MAXI_PRODUCT_012", "SIMILAR_TYPE", "Same white granulated sugar identity and size; brand and granulation description differ."),
    ("Carottes", None, "059749860383", "INGREDIENT_014", "1.362", "kg", "3 lb", "3.99", None, None, "https://www.superc.ca/allees/fruits-et-legumes/legumes/pommes-de-terre-carottes-et-celeris/carottes/p/059749860383", "MAXI_PRODUCT_013", "EXACT_TYPE", "Same ordinary carrots and fixed 3 lb package."),
    ("Coriandre", None, "4889", "INGREDIENT_015", "1", "unit", "1 botte", "1.99", None, None, "https://www.superc.ca/allees/fruits-et-legumes/fines-herbes-fraiches/coriandre/p/4889", "MAXI_PRODUCT_014", "SIMILAR_TYPE", "Same fresh herb identity; Super C explicitly describes one bunch."),
    ("Farine tout usage, Format économique", "Selection", "059749892605", "INGREDIENT_016", "10", "kg", "10 kg", "11.99", None, None, "https://www.superc.ca/allees/garde-manger/ingredients-pour-cuisson-et-preparation/farines-et-essentiels-de-cuisson/farine-tout-usage/p/059749892605", "MAXI_PRODUCT_015", "SIMILAR_TYPE", "Same all-purpose flour identity; Super C package is substantially larger."),
    ("Bouillon de poulet prêt à utiliser", "Campbell's", "063211121148", "INGREDIENT_017", "900", "ml", "900 mL", "1.99", None, None, "https://www.superc.ca/allees/garde-manger/fines-herbes-epices-et-sauces/sauces-et-bouillons/bouillon-de-poulet-pret-a-utiliser/p/063211121148", "MAXI_PRODUCT_016", "SIMILAR_TYPE", "Same ready-to-use chicken broth type and size; brand differs."),
    ("Gros œufs", "Selection", None, "INGREDIENT_018", "12", "unit", "12 un", "4.17", None, None, "https://www.superc.ca/allees/produits-laitiers-et-oeufs/oeufs", "MAXI_PRODUCT_017", "EXACT_TYPE", "Same large shell-egg type, store-brand tier, and 12-count package; page did not expose a product ID."),
    ("Courgette", None, None, "INGREDIENT_019", None, None, "Vendue au poids; prix approximatif par article", "1.08", None, "Prix régulier 6,59 $/kg; spécial 4,39 $/kg", "https://www.superc.ca/allees/fruits-et-legumes/legumes/poivrons-zucchini-et-aubergines", "MAXI_PRODUCT_018", "SIMILAR_TYPE", "Both observations are variable-weight zucchini with approximate item prices; no package equivalence is asserted."),
    ("Poitrines de poulet désossées et sans peau", None, "206528", "INGREDIENT_020", None, None, "2 poitrines par barquette; environ 600 g", "11.89", None, None, "https://www.superc.ca/allees/viandes-et-volailles/poulet-et-dinde/poitrines/poitrines-de-poulet-desossees-et-sans-peau/p/206528", "MAXI_PRODUCT_019", "SIMILAR_TYPE", "Same boneless skinless chicken-breast type; Super C package is variable-weight and not normalized."),
    ("Gros œufs", "Selection", None, "INGREDIENT_018", "18", "unit", "18 un", "6.19", None, None, "https://www.superc.ca/allees/produits-laitiers-et-oeufs/oeufs", "MAXI_PRODUCT_020", "SIMILAR_TYPE", "Same large shell-egg type; 18-count versus 30-count package and different store brands."),
)


def _canonical_map() -> dict[str, dict[str, object]]:
    payload = json.loads((ROOT / "data/reference/canonical_ingredients.json").read_text(encoding="utf-8"))
    return {item["canonical_id"]: item for item in payload["ingredients"]}


def _public_source(value: object) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value)
    return parsed.scheme == "https" and parsed.hostname in {"www.superc.ca", "superc.ca", "www.metro.ca", "metro.ca"}


def validate_super_c_products(records: tuple[dict[str, object], ...] | list[dict[str, object]]) -> tuple[tuple[dict[str, object], ...], tuple[str, ...]]:
    canonical_ids = set(_canonical_map())
    seen: set[object] = set(); valid = []; errors = []
    for index, row in enumerate(records, 1):
        row_errors = []
        if row.get("pilot_product_id") in seen: row_errors.append(f"product[{index}]: duplicate product ID")
        seen.add(row.get("pilot_product_id"))
        if row.get("canonical_id") not in canonical_ids: row_errors.append(f"product[{index}]: unknown canonical ID")
        if row.get("store_id") != STORE_ID or row.get("retailer_id") != RETAILER_ID: row_errors.append(f"product[{index}]: invalid store or retailer")
        if not _public_source(row.get("source_url")): row_errors.append(f"product[{index}]: missing required public source URL")
        text = f"{row.get('retailer_product_name', '')} {row.get('notes', '')}".casefold()
        if any(term in text for term in RESTRICTED_TERMS): row_errors.append(f"product[{index}]: restricted product")
        normalized = normalize_package(row.get("package_quantity"), row.get("package_unit"))
        if normalized != (row.get("normalized_package_quantity"), row.get("normalized_package_unit")) and not (normalized is None and row.get("normalized_package_quantity") is None and row.get("normalized_package_unit") is None):
            row_errors.append(f"product[{index}]: inconsistent package normalization")
        if row_errors: errors.extend(row_errors)
        else: valid.append(row)
    return tuple(valid), tuple(errors)


def validate_super_c_prices(records: tuple[dict[str, object], ...] | list[dict[str, object]], product_ids: set[str]) -> tuple[tuple[dict[str, object], ...], tuple[str, ...]]:
    seen: set[object] = set(); valid = []; errors = []
    for index, row in enumerate(records, 1):
        row_errors = []
        if row.get("price_observation_id") in seen: row_errors.append(f"price[{index}]: duplicate observation ID")
        seen.add(row.get("price_observation_id"))
        if row.get("pilot_product_id") not in product_ids: row_errors.append(f"price[{index}]: unknown product reference")
        if row.get("store_id") != STORE_ID or row.get("retailer_id") != RETAILER_ID: row_errors.append(f"price[{index}]: invalid store or retailer")
        if row.get("currency") != "CAD": row_errors.append(f"price[{index}]: currency must be CAD")
        try:
            if parse_decimal(row.get("current_price"), "current_price") <= 0: row_errors.append(f"price[{index}]: current price must be positive")
        except ValueError as exc: row_errors.append(f"price[{index}]: {exc}")
        if not _public_source(row.get("source_url")): row_errors.append(f"price[{index}]: missing required public source URL")
        if row_errors: errors.extend(row_errors)
        else: valid.append(row)
    return tuple(valid), tuple(errors)


def generate_payloads() -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    canonical = _canonical_map(); selected = []; products = []; prices = []
    for n, row in enumerate(SOURCE_ROWS, 1):
        name, brand, retailer_product_id, cid, quantity, unit, package_text, current, regular, promo, url, maxi_id, comparability, comparison_notes = row
        pid = f"SUPER_C_PRODUCT_{n:03d}"; normalized = normalize_package(quantity, unit); unit_result = calculate_unit_price(current, quantity, unit)
        selected.append({"pilot_product_id": pid, "canonical_id": cid, "canonical_name_en": canonical[cid]["canonical_name_en"], "retailer_product_name": name, "brand": brand, "source_url": url, "selection_reason": "Visible positive price on an official public Super C or Metro-operated catalog page with conservative package handling.", "maxi_comparison_product_id": maxi_id, "comparability": comparability, "comparability_notes": comparison_notes})
        products.append({"pilot_product_id": pid, "retailer_product_id": retailer_product_id, "retailer_id": RETAILER_ID, "store_id": STORE_ID, "canonical_id": cid, "retailer_product_name": name, "brand": brand, "package_quantity": quantity, "package_unit": unit, "package_description": package_text, "source_url": url, "image_url": None, "active": True, "notes": ("Variable-weight product; no total package quantity was inferred." if quantity is None else "Public product number retained where visibly shown; no hidden identifier inferred."), "normalized_package_quantity": normalized[0] if normalized else None, "normalized_package_unit": normalized[1] if normalized else None})
        prices.append({"price_observation_id": f"SUPER_C_PRICE_{n:03d}", "pilot_product_id": pid, "retailer_id": RETAILER_ID, "store_id": STORE_ID, "currency": "CAD", "regular_price": regular, "current_price": current, "promotion_active": promo is not None, "promotion_description": promo, "member_price": None, "observed_at": OBSERVED_AT, "valid_from": None, "valid_until": None, "source_url": url, "source_type": "OFFICIAL_SUPER_C_PUBLIC_WEB" if "superc.ca" in url else "OFFICIAL_METRO_OPERATED_PUBLIC_WEB", "collection_method": "MANUAL_PUBLIC_WEB", "confidence": "HIGH" if quantity is not None and "metro.ca" not in url else "MEDIUM", "normalized_package_quantity": normalized[0] if normalized else None, "normalized_package_unit": normalized[1] if normalized else None, "unit_price": unit_result[0] if unit_result else None, "unit_price_basis": unit_result[1] if unit_result else None, "notes": "Point-in-time public price; not permanent or guaranteed." + (" Displayed item price is approximate; weight was not inferred." if quantity is None else "")})
    covered = sorted({row[3] for row in SOURCE_ROWS}); counts = {value: sum(row[12] == value for row in SOURCE_ROWS) for value in ("EXACT_TYPE", "SIMILAR_TYPE", "NOT_DIRECTLY_COMPARABLE")}
    selection = {"selection_version": "P0.18-1.0", "store_id": STORE_ID, "retailer_id": RETAILER_ID, "selected_at": OBSERVED_AT, "selection_method": "Manual review of official public Super C product/category pages, with one Metro-operated Selection catalog page; mirror Maxi canonical coverage without asserting product equivalence.", "selected_product_count": 20, "canonical_ingredients_covered": [{"canonical_id": cid, "canonical_name_en": canonical[cid]["canonical_name_en"]} for cid in covered], "excluded_canonical_ingredients": [{"canonical_id": "INGREDIENT_009", "canonical_name_en": "red wine", "reason": "Age-restricted alcohol is prohibited."}], "selected_products": selected, "maxi_comparability_summary": {"exact_type_count": counts["EXACT_TYPE"], "similar_type_count": counts["SIMILAR_TYPE"], "not_directly_comparable_count": counts["NOT_DIRECTLY_COMPARABLE"], "warning": "Classification describes structural comparison candidates, not automatic equivalence or a price winner."}, "assumptions": ["Public pages were associated with the configured Super C pilot-store collection context without asserting inventory.", "The Metro-operated page for Selection garam masala supports public catalog evidence but is treated with medium confidence.", "Approximate weights for garlic, zucchini, and chicken were preserved only in package descriptions and not normalized.", "Prices are point-in-time observations and may change."]}
    return selection, {"dataset_version": "P0.18-1.0", "generated_at": OBSERVED_AT, "products": products}, {"dataset_version": "P0.18-1.0", "observed_at": OBSERVED_AT, "price_observations": prices}


def render(payload: dict[str, object]) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def write_outputs() -> None:
    selection, products, prices = generate_payloads()
    _, product_errors = validate_super_c_products(products["products"])
    _, price_errors = validate_super_c_prices(prices["price_observations"], {row["pilot_product_id"] for row in products["products"]})
    if product_errors or price_errors: raise ValueError("; ".join((*product_errors, *price_errors)))
    for path, payload in ((SELECTION_PATH, selection), (PRODUCTS_PATH, products), (PRICES_PATH, prices)):
        path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(render(payload))


def load_super_c_products(path: Path = PRODUCTS_PATH) -> tuple[dict[str, object], ...]:
    rows = tuple(json.loads(path.read_text(encoding="utf-8"))["products"]); _, errors = validate_super_c_products(rows)
    if errors: raise ValueError("; ".join(errors))
    return rows


def load_super_c_prices(path: Path = PRICES_PATH) -> tuple[dict[str, object], ...]:
    rows = tuple(json.loads(path.read_text(encoding="utf-8"))["price_observations"]); _, errors = validate_super_c_prices(rows, {row["pilot_product_id"] for row in load_super_c_products()})
    if errors: raise ValueError("; ".join(errors))
    return rows


if __name__ == "__main__":
    write_outputs(); print("Generated exactly 20 Super C products and 20 point-in-time price observations.")
