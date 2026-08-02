"""Typed, deterministic loading and validation for pilot store configuration."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RETAILERS_PATH = ROOT / "data" / "reference" / "stores.json"
PILOT_STORE_PATH = ROOT / "data" / "pilots" / "maxi_pilot_store.json"
SUPER_C_PILOT_STORE_PATH = ROOT / "data" / "pilots" / "super_c_pilot_store.json"
PILOT_STORE_PATHS = (PILOT_STORE_PATH, SUPER_C_PILOT_STORE_PATH)

VALID_COUNTRY_CODES = {"CA"}
VALID_CANADIAN_PROVINCES = {
    "AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT"
}
VALID_CURRENCIES = {"CAD"}
VALID_TIMEZONES = {"America/Montreal"}
POSTAL_CODE_PATTERN = re.compile(r"^[ABCEGHJ-NPRSTVXY]\d[ABCEGHJ-NPRSTVWXYZ] \d[ABCEGHJ-NPRSTVWXYZ]\d$")
LANGUAGE_TAG_PATTERN = re.compile(r"^[a-z]{2,3}-[A-Z]{2}$")


@dataclass(frozen=True)
class Retailer:
    retailer_id: str
    retailer_name: str
    country: str
    default_currency: str
    default_language: str
    website_domain: str
    enabled: bool


@dataclass(frozen=True)
class Address:
    street: str
    city: str
    province: str
    postal_code: str
    country: str


@dataclass(frozen=True)
class Store:
    store_id: str
    retailer_id: str
    retailer_name: str
    store_name: str
    address: Address
    timezone: str
    currency: str
    language: str
    enabled: bool
    pilot: bool
    data_source: str
    external_store_id: str | None
    notes: tuple[str, ...]


def _required_text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be nonempty text")
    return value


def _retailer_from_dict(item: dict[str, object]) -> Retailer:
    return Retailer(
        retailer_id=_required_text(item.get("retailer_id"), "retailer_id"),
        retailer_name=_required_text(item.get("retailer_name"), "retailer_name"),
        country=_required_text(item.get("country"), "country"),
        default_currency=_required_text(item.get("default_currency"), "default_currency"),
        default_language=_required_text(item.get("default_language"), "default_language"),
        website_domain=_required_text(item.get("website_domain"), "website_domain"),
        enabled=item.get("enabled") is True,
    )


def _store_from_dict(item: dict[str, object]) -> Store:
    address_data = item.get("address")
    if not isinstance(address_data, dict):
        raise ValueError("address must be an object")
    address = Address(
        street=_required_text(address_data.get("street"), "address.street"),
        city=_required_text(address_data.get("city"), "address.city"),
        province=_required_text(address_data.get("province"), "address.province"),
        postal_code=_required_text(address_data.get("postal_code"), "address.postal_code"),
        country=_required_text(address_data.get("country"), "address.country"),
    )
    notes = item.get("notes")
    if not isinstance(notes, list) or any(not isinstance(note, str) for note in notes):
        raise ValueError("notes must be a list of strings")
    external_store_id = item.get("external_store_id")
    if external_store_id is not None and not isinstance(external_store_id, str):
        raise ValueError("external_store_id must be text or null")
    return Store(
        store_id=_required_text(item.get("store_id"), "store_id"),
        retailer_id=_required_text(item.get("retailer_id"), "retailer_id"),
        retailer_name=_required_text(item.get("retailer_name"), "retailer_name"),
        store_name=_required_text(item.get("store_name"), "store_name"),
        address=address,
        timezone=_required_text(item.get("timezone"), "timezone"),
        currency=_required_text(item.get("currency"), "currency"),
        language=_required_text(item.get("language"), "language"),
        enabled=item.get("enabled") is True,
        pilot=item.get("pilot") is True,
        data_source=_required_text(item.get("data_source"), "data_source"),
        external_store_id=external_store_id,
        notes=tuple(notes),
    )


def validate_retailer(retailer: Retailer) -> None:
    if retailer.country not in VALID_COUNTRY_CODES:
        raise ValueError(f"invalid ISO country code: {retailer.country}")
    if retailer.default_currency not in VALID_CURRENCIES:
        raise ValueError(f"invalid currency: {retailer.default_currency}")
    if not LANGUAGE_TAG_PATTERN.fullmatch(retailer.default_language):
        raise ValueError(f"invalid language tag: {retailer.default_language}")
    if not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", retailer.website_domain):
        raise ValueError(f"invalid website domain: {retailer.website_domain}")


def validate_store(store: Store, retailers: tuple[Retailer, ...]) -> None:
    retailer_by_id = {retailer.retailer_id: retailer for retailer in retailers}
    if store.retailer_id not in retailer_by_id:
        raise ValueError(f"unknown retailer reference: {store.retailer_id}")
    retailer = retailer_by_id[store.retailer_id]
    if store.retailer_name != retailer.retailer_name:
        raise ValueError("store retailer_name does not match retailer reference")
    if store.address.country not in VALID_COUNTRY_CODES:
        raise ValueError(f"invalid ISO country code: {store.address.country}")
    if store.address.country != retailer.country:
        raise ValueError("store country does not match retailer country")
    if store.address.province not in VALID_CANADIAN_PROVINCES:
        raise ValueError(f"invalid Canadian province code: {store.address.province}")
    if not POSTAL_CODE_PATTERN.fullmatch(store.address.postal_code):
        raise ValueError(f"invalid Canadian postal code: {store.address.postal_code}")
    if store.currency not in VALID_CURRENCIES:
        raise ValueError(f"invalid currency: {store.currency}")
    if not LANGUAGE_TAG_PATTERN.fullmatch(store.language):
        raise ValueError(f"invalid language tag: {store.language}")
    if store.timezone not in VALID_TIMEZONES:
        raise ValueError(f"invalid timezone: {store.timezone}")
    if not store.enabled:
        raise ValueError("pilot store must be enabled")
    if not store.pilot:
        raise ValueError("pilot store must be marked as pilot")


def load_retailers(path: Path = RETAILERS_PATH) -> tuple[Retailer, ...]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    retailers = tuple(_retailer_from_dict(item) for item in payload["retailers"])
    ids = tuple(retailer.retailer_id for retailer in retailers)
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate retailer IDs")
    if ids != tuple(sorted(ids)):
        raise ValueError("retailer ordering must be deterministic")
    for retailer in retailers:
        validate_retailer(retailer)
    return retailers


def load_pilot_store(
    path: Path = PILOT_STORE_PATH, retailers: tuple[Retailer, ...] | None = None
) -> tuple[Store, ...]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    stores = tuple(_store_from_dict(item) for item in payload["stores"])
    ids = tuple(store.store_id for store in stores)
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate store IDs")
    if ids != tuple(sorted(ids)):
        raise ValueError("store ordering must be deterministic")
    known_retailers = retailers if retailers is not None else load_retailers()
    for store in stores:
        validate_store(store, known_retailers)
    return stores


def validate_all_pilot_stores(
    stores: tuple[Store, ...], retailers: tuple[Retailer, ...]
) -> None:
    ids = tuple(store.store_id for store in stores)
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate store IDs across pilot files")
    if ids != tuple(sorted(ids)):
        raise ValueError("store ordering must be deterministic")
    if len(stores) != 2:
        raise ValueError("exactly two pilot stores are required")
    expected_retailers = ("RETAILER_MAXI", "RETAILER_SUPER_C")
    if tuple(store.retailer_id for store in stores) != expected_retailers:
        raise ValueError("exactly one Maxi and one Super C pilot store are required")
    for store in stores:
        validate_store(store, retailers)
        if store.currency != "CAD" or store.language != "fr-CA":
            raise ValueError("pilot stores must use CAD and fr-CA")
        if store.timezone != "America/Montreal" or store.address.province != "QC":
            raise ValueError("pilot stores must use the Quebec pilot locale")
        if store.external_store_id is not None:
            raise ValueError("pilot external store IDs must remain null")


def load_all_pilot_stores(
    paths: tuple[Path, ...] = PILOT_STORE_PATHS,
    retailers: tuple[Retailer, ...] | None = None,
) -> tuple[Store, ...]:
    known_retailers = retailers if retailers is not None else load_retailers()
    stores = tuple(
        store
        for path in paths
        for store in load_pilot_store(path=path, retailers=known_retailers)
    )
    validate_all_pilot_stores(stores, known_retailers)
    return stores
