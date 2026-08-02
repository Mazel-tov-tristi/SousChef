"""Typed, offline validation and exact price calculations for the Maxi pilot."""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Iterable
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
PRODUCTS_PATH = ROOT / "data" / "products" / "maxi_pilot_products.json"
PRICES_PATH = ROOT / "data" / "prices" / "maxi_pilot_prices.json"
CANONICAL_PATH = ROOT / "data" / "reference" / "canonical_ingredients.json"
STORE_ID = "STORE_MAXI_001"
RETAILER_ID = "RETAILER_MAXI"
SUPPORTED_UNITS = {"g", "kg", "ml", "l", "unit"}
RESTRICTED_TERMS = {"wine", "vin rouge", "beer", "bière", "alcool", "nicotine", "tobacco", "tabac"}


@dataclass(frozen=True)
class ValidationReport:
    valid_records: tuple[dict[str, object], ...]
    errors: tuple[str, ...]

    def raise_for_errors(self) -> None:
        if self.errors:
            raise ValueError("; ".join(self.errors))


def parse_decimal(value: object, field: str) -> Decimal:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a decimal string")
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f"{field} must be a decimal string") from exc
    if not parsed.is_finite():
        raise ValueError(f"{field} must be finite")
    return parsed


def normalize_package(quantity: object, unit: object) -> tuple[str, str] | None:
    if quantity is None or unit is None:
        return None
    if not isinstance(quantity, str) or unit not in SUPPORTED_UNITS:
        return None
    try:
        amount = Decimal(quantity)
    except InvalidOperation:
        return None
    if not amount.is_finite() or amount <= 0:
        return None
    factors = {"kg": (Decimal("1000"), "g"), "l": (Decimal("1000"), "ml")}
    factor, base_unit = factors.get(str(unit), (Decimal("1"), str(unit)))
    return (format(amount * factor, "f"), base_unit)


def calculate_unit_price(
    current_price: object, package_quantity: object, package_unit: object
) -> tuple[str, str] | None:
    normalized = normalize_package(package_quantity, package_unit)
    if normalized is None:
        return None
    price = parse_decimal(current_price, "current_price")
    quantity_text, base_unit = normalized
    quantity = Decimal(quantity_text)
    basis_amount = Decimal("1") if base_unit == "unit" else Decimal("100")
    value = (price * basis_amount / quantity).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    basis = "price per unit" if base_unit == "unit" else f"price per 100 {base_unit}"
    return (format(value, ".4f"), basis)


def _public_maxi_url(value: object) -> bool:
    if not isinstance(value, str) or not value:
        return False
    parsed = urlparse(value)
    return parsed.scheme == "https" and parsed.hostname in {"maxi.ca", "www.maxi.ca"}


def _canonical_ids() -> set[str]:
    payload = json.loads(CANONICAL_PATH.read_text(encoding="utf-8"))
    return {item["canonical_id"] for item in payload["ingredients"]}


def validate_maxi_products(records: Iterable[dict[str, object]]) -> ValidationReport:
    rows = tuple(records)
    canonical_ids = _canonical_ids()
    errors: list[str] = []
    valid: list[dict[str, object]] = []
    seen: set[object] = set()
    for index, row in enumerate(rows, 1):
        row_errors: list[str] = []
        prefix = f"product[{index}]"
        product_id = row.get("pilot_product_id")
        if product_id in seen:
            row_errors.append(f"{prefix}: duplicate product ID {product_id}")
        seen.add(product_id)
        if row.get("canonical_id") not in canonical_ids:
            row_errors.append(f"{prefix}: unknown canonical ID")
        if row.get("store_id") != STORE_ID or row.get("retailer_id") != RETAILER_ID:
            row_errors.append(f"{prefix}: invalid store or retailer")
        if not _public_maxi_url(row.get("source_url")):
            row_errors.append(f"{prefix}: missing required public Maxi source URL")
        combined = f"{row.get('retailer_product_name', '')} {row.get('notes', '')}".casefold()
        if any(term in combined for term in RESTRICTED_TERMS):
            row_errors.append(f"{prefix}: restricted product")
        retailer_product_id = row.get("retailer_product_id")
        if retailer_product_id is not None and not isinstance(retailer_product_id, str):
            row_errors.append(f"{prefix}: retailer_product_id must be text or null")
        if row.get("image_url") is not None and not _public_maxi_url(row.get("image_url")):
            row_errors.append(f"{prefix}: image_url must be an official URL or null")
        if row.get("package_unit") not in SUPPORTED_UNITS | {None}:
            row_errors.append(f"{prefix}: unsupported package unit")
        normalized = normalize_package(row.get("package_quantity"), row.get("package_unit"))
        expected = (row.get("normalized_package_quantity"), row.get("normalized_package_unit"))
        if normalized != expected and not (normalized is None and expected == (None, None)):
            row_errors.append(f"{prefix}: inconsistent package normalization")
        if row_errors:
            errors.extend(row_errors)
        else:
            valid.append(row)
    return ValidationReport(tuple(valid), tuple(errors))


def validate_maxi_prices(
    records: Iterable[dict[str, object]], product_ids: set[str] | None = None
) -> ValidationReport:
    rows = tuple(records)
    known = product_ids if product_ids is not None else {p["pilot_product_id"] for p in load_maxi_products()}
    errors: list[str] = []
    valid: list[dict[str, object]] = []
    seen: set[object] = set()
    for index, row in enumerate(rows, 1):
        row_errors: list[str] = []
        prefix = f"price[{index}]"
        observation_id = row.get("price_observation_id")
        if observation_id in seen:
            row_errors.append(f"{prefix}: duplicate observation ID {observation_id}")
        seen.add(observation_id)
        if row.get("pilot_product_id") not in known:
            row_errors.append(f"{prefix}: unknown product reference")
        if row.get("store_id") != STORE_ID or row.get("retailer_id") != RETAILER_ID:
            row_errors.append(f"{prefix}: invalid store or retailer")
        if row.get("currency") != "CAD":
            row_errors.append(f"{prefix}: currency must be CAD")
        try:
            if parse_decimal(row.get("current_price"), "current_price") <= 0:
                row_errors.append(f"{prefix}: current price must be positive")
            for field in ("regular_price", "member_price", "unit_price"):
                if row.get(field) is not None:
                    parse_decimal(row[field], field)
        except ValueError as exc:
            row_errors.append(f"{prefix}: {exc}")
        if not _public_maxi_url(row.get("source_url")):
            row_errors.append(f"{prefix}: missing required public Maxi source URL")
        if not isinstance(row.get("observed_at"), str) or "T" not in str(row.get("observed_at")) or not str(row.get("observed_at")).endswith(("Z", "-04:00", "-05:00")):
            row_errors.append(f"{prefix}: observed_at must be ISO 8601 with timezone")
        if row.get("promotion_active") is False and row.get("promotion_description") is not None:
            row_errors.append(f"{prefix}: promotion wording without active promotion")
        if row_errors:
            errors.extend(row_errors)
        else:
            valid.append(row)
    return ValidationReport(tuple(valid), tuple(errors))


def load_maxi_products(path: Path = PRODUCTS_PATH) -> tuple[dict[str, object], ...]:
    rows = tuple(json.loads(path.read_text(encoding="utf-8"))["products"])
    report = validate_maxi_products(rows)
    report.raise_for_errors()
    return rows


def load_maxi_prices(path: Path = PRICES_PATH) -> tuple[dict[str, object], ...]:
    rows = tuple(json.loads(path.read_text(encoding="utf-8"))["price_observations"])
    report = validate_maxi_prices(rows)
    report.raise_for_errors()
    return rows
