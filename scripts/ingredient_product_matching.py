"""Deterministic canonical-ingredient to pilot-product matching."""

from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterable, Literal

ROOT = Path(__file__).resolve().parents[1]
MATCH_STATUSES = {"MATCHED", "NO_MATCH", "AMBIGUOUS", "REJECTED", "INVALID"}
MATCH_TYPES = {"EXACT_CANONICAL_REFERENCE", "EXPLICIT_RULE", "MANUAL_PILOT_OVERRIDE", "NONE"}
PACKAGE_COSTING_STATUSES = {
    "READY", "VARIABLE_WEIGHT", "MISSING_PACKAGE_QUANTITY", "UNSUPPORTED_UNIT", "MISSING_PRICE"
}
SUPPORTED_COSTING_UNITS = {"g", "ml", "unit"}
VALID_RETAILER_STORES = {
    "RETAILER_MAXI": "STORE_MAXI_001",
    "RETAILER_SUPER_C": "STORE_SUPER_C_001",
}
RESTRICTED_TERMS = ("wine", "vin rouge", "beer", "bière", "alcohol", "alcool", "tobacco", "tabac", "nicotine")

MatchStatus = Literal["MATCHED", "NO_MATCH", "AMBIGUOUS", "REJECTED", "INVALID"]
MatchType = Literal["EXACT_CANONICAL_REFERENCE", "EXPLICIT_RULE", "MANUAL_PILOT_OVERRIDE", "NONE"]


def load_json(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def render_json(payload: dict[str, object]) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def canonical_index(path: Path = ROOT / "data/reference/canonical_ingredients.json") -> dict[str, dict[str, object]]:
    return {row["canonical_id"]: row for row in load_json(path)["ingredients"]}  # type: ignore[index]


def product_index(records: Iterable[dict[str, object]]) -> tuple[dict[str, dict[str, object]], set[str]]:
    index: dict[str, dict[str, object]] = {}
    duplicates: set[str] = set()
    for row in records:
        product_id = str(row.get("pilot_product_id", ""))
        if product_id in index:
            duplicates.add(product_id)
        else:
            index[product_id] = row
    return index, duplicates


def price_index(records: Iterable[dict[str, object]]) -> tuple[dict[str, dict[str, object]], dict[str, dict[str, object]], set[str]]:
    by_id: dict[str, dict[str, object]] = {}
    by_product: dict[str, dict[str, object]] = {}
    duplicate_products: set[str] = set()
    for row in records:
        observation_id = str(row.get("price_observation_id", ""))
        product_id = str(row.get("pilot_product_id", ""))
        by_id.setdefault(observation_id, row)
        if product_id in by_product:
            duplicate_products.add(product_id)
        else:
            by_product[product_id] = row
    return by_id, by_product, duplicate_products


def _positive_decimal(value: object) -> bool:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return False
    return number.is_finite() and number > 0


def _restricted(product: dict[str, object]) -> bool:
    text = f"{product.get('retailer_product_name', '')} {product.get('notes', '')}".casefold()
    return any(term in text for term in RESTRICTED_TERMS)


def _is_variable_weight(product: dict[str, object]) -> bool:
    if product.get("normalized_package_quantity") is not None:
        return False
    text = f"{product.get('package_description', '')} {product.get('notes', '')}".casefold()
    return any(marker in text for marker in ("variable-weight", "vendu au poids", "vendue au poids", "sold at variable weight"))


def package_costing(product: dict[str, object], price: dict[str, object] | None) -> tuple[str, str]:
    """Return deterministic package readiness without inferring a package total."""
    if price is None or not _positive_decimal(price.get("current_price")) or price.get("currency") != "CAD":
        return "MISSING_PRICE", "A current positive CAD price observation is required."
    if _is_variable_weight(product):
        return "VARIABLE_WEIGHT", "The product has no stable package total; no total was inferred."
    quantity = product.get("normalized_package_quantity")
    unit = product.get("normalized_package_unit")
    if quantity is None or not _positive_decimal(quantity):
        return "MISSING_PACKAGE_QUANTITY", "A positive normalized package quantity is required."
    if unit not in SUPPORTED_COSTING_UNITS:
        return "UNSUPPORTED_UNIT", "The normalized package unit must be g, ml, or unit."
    return "READY", "Positive price and usable normalized package quantity are present."


def evaluate_product(
    canonical: dict[str, object] | None,
    product: dict[str, object] | None,
    price: dict[str, object] | None,
    *,
    requested_canonical_id: str | None = None,
    expected_product_id: str | None = None,
    expected_retailer_id: str | None = None,
    duplicate_product_reference: bool = False,
    duplicate_price_reference: bool = False,
) -> dict[str, object]:
    """Evaluate one explicit product reference; names are never used to infer identity."""
    canonical_id = requested_canonical_id or (str(canonical["canonical_id"]) if canonical else None)
    product_id = expected_product_id or (str(product.get("pilot_product_id")) if product else None)
    retailer_id = product.get("retailer_id") if product else None
    store_id = product.get("store_id") if product else None
    result: dict[str, object] = {
        "canonical_id": canonical_id,
        "pilot_product_id": product_id,
        "retailer_id": retailer_id,
        "store_id": store_id,
        "status": "INVALID",
        "match_type": "NONE",
        "confidence": 0.0,
        "eligible_for_costing": False,
        "package_costing_status": "MISSING_PRICE",
        "package_costing_reason": "The match could not be validated.",
        "rejection_reasons": [],
        "warnings": [],
    }
    reasons: list[str] = result["rejection_reasons"]  # type: ignore[assignment]
    warnings: list[str] = result["warnings"]  # type: ignore[assignment]
    if canonical is None:
        reasons.append("unknown_canonical_id")
    if product is None:
        reasons.append("unknown_product_id")
    if reasons:
        return result
    assert product is not None and canonical is not None
    product_canonical_id = product.get("canonical_id")
    if product_canonical_id != canonical_id:
        result["status"] = "NO_MATCH"
        reasons.append("product_canonical_reference_mismatch")
        return result
    result.update(status="MATCHED", match_type="EXACT_CANONICAL_REFERENCE", confidence=1.0)
    if duplicate_product_reference:
        result["status"] = "AMBIGUOUS"
        result["match_type"] = "NONE"
        result["confidence"] = 0.0
        reasons.append("duplicate_product_reference")
    if duplicate_price_reference:
        warnings.append("duplicate_price_observation_for_product")
    expected_store = VALID_RETAILER_STORES.get(str(retailer_id))
    if expected_retailer_id is not None and retailer_id != expected_retailer_id:
        reasons.append("unexpected_retailer_id")
    if expected_store is None:
        reasons.append("unknown_retailer_id")
    elif store_id != expected_store:
        reasons.append("invalid_store_id")
    if not product.get("active"):
        result["status"] = "REJECTED"
        reasons.append("inactive_product")
    if _restricted(product):
        result["status"] = "REJECTED"
        reasons.append("restricted_product")
    if price is not None:
        if price.get("pilot_product_id") != product_id:
            reasons.append("price_product_reference_mismatch")
        if price.get("retailer_id") != retailer_id or price.get("store_id") != store_id:
            reasons.append("price_retailer_or_store_mismatch")
        if price.get("currency") != "CAD":
            reasons.append("price_currency_not_cad")
        if not _positive_decimal(price.get("current_price")):
            reasons.append("price_not_positive")
    else:
        warnings.append("missing_price_observation")
    costing_status, costing_reason = package_costing(product, price)
    result["package_costing_status"] = costing_status
    result["package_costing_reason"] = costing_reason
    identity_valid = result["status"] == "MATCHED" and not reasons
    result["eligible_for_costing"] = identity_valid and costing_status == "READY"
    return result


def evaluate_dataset(
    canonicals: dict[str, dict[str, object]],
    products: Iterable[dict[str, object]],
    prices: Iterable[dict[str, object]],
    retailer_id: str,
) -> list[dict[str, object]]:
    """Evaluate every product once and continue after invalid records."""
    rows = tuple(products)
    _, duplicate_products = product_index(rows)
    _, prices_by_product, duplicate_prices = price_index(prices)
    results = []
    for product in sorted(rows, key=lambda row: str(row.get("pilot_product_id", ""))):
        canonical_id = str(product.get("canonical_id", ""))
        product_id = str(product.get("pilot_product_id", ""))
        results.append(evaluate_product(
            canonicals.get(canonical_id), product, prices_by_product.get(product_id),
            requested_canonical_id=canonical_id, expected_product_id=product_id,
            expected_retailer_id=retailer_id,
            duplicate_product_reference=product_id in duplicate_products,
            duplicate_price_reference=product_id in duplicate_prices,
        ))
    return results


def match_reference(
    canonical_id: str,
    product_id: str,
    canonicals: dict[str, dict[str, object]],
    products: Iterable[dict[str, object]],
    prices: Iterable[dict[str, object]],
    *,
    price_observation_id: str | None = None,
    retailer_id: str | None = None,
) -> dict[str, object]:
    products_by_id, duplicates = product_index(products)
    prices_by_id, prices_by_product, duplicate_prices = price_index(prices)
    product = products_by_id.get(product_id)
    price = prices_by_id.get(price_observation_id) if price_observation_id else prices_by_product.get(product_id)
    result = evaluate_product(
        canonicals.get(canonical_id), product, price,
        requested_canonical_id=canonical_id, expected_product_id=product_id,
        expected_retailer_id=retailer_id,
        duplicate_product_reference=product_id in duplicates,
        duplicate_price_reference=product_id in duplicate_prices,
    )
    if price_observation_id and price is None:
        result["status"] = "INVALID"
        result["match_type"] = "NONE"
        result["confidence"] = 0.0
        result["rejection_reasons"].append("unknown_price_observation_id")  # type: ignore[union-attr]
    return result
