"""Build the PT5 deterministic offline acquisition bundle."""

from __future__ import annotations

import argparse
import asyncio
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import socket
import sys
from typing import Any
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.acquisition import (  # noqa: E402
    AcquisitionRequest,
    AcquisitionResult,
    AcquisitionSourceType,
    AcquisitionStatus,
    AdapterRegistry,
    Currency,
    ExecutionMode,
    PriceObservationPayload,
    ProductPayload,
    Provenance,
    RicardoRecipeAdapter,
    StorePayload,
    canonical_payload_hash,
    json_structure_hash,
    raw_content_hash,
)
from app.acquisition.policy import DEFAULT_ACQUISITION_POLICY  # noqa: E402
from scripts.audit_ricardo_acquisition import build_request  # noqa: E402
from scripts.audit_ricardo_acquisition_fixtures import (  # noqa: E402
    FIXTURE_ROOT_REFERENCE,
    MANIFEST_PATH,
    load_manifest,
    sha256,
    validate_manifest,
)
from scripts.build_maxi_prototype_catalogue import money_cents  # noqa: E402


OUTPUT_VERSION = "PT5-1.0"
NETWORK_POLICY = "LIVE_NETWORK_ACQUISITION_NOT_APPROVED_FIXTURE_ONLY"
LIVE_DENIED_POLICY = "LIVE_NETWORK_ACQUISITION_NOT_APPROVED"
PROJECTOR_NAME = "committed_retailer_fixture_projector"
RECORDS_PATH = ROOT / "data/pilots/offline_acquisition_records.json"
AUDIT_PATH = ROOT / "data/pilots/offline_acquisition_audit.json"
DOC_PATH = ROOT / "docs/offline_acquisition_pipeline.md"


@dataclass(frozen=True)
class RetailerSource:
    source_name: str
    retailer_id: str
    homepage_url: str
    store_path: Path
    products_path: Path
    prices_path: Path
    mappings_path: Path


RETAILER_SOURCES = (
    RetailerSource(
        source_name="maxi",
        retailer_id="RETAILER_MAXI",
        homepage_url="https://www.maxi.ca/",
        store_path=ROOT / "data/pilots/maxi_pilot_store.json",
        products_path=ROOT / "data/products/maxi_pilot_products.json",
        prices_path=ROOT / "data/prices/maxi_pilot_prices.json",
        mappings_path=ROOT / "data/pilots/maxi_ingredient_product_mappings.json",
    ),
    RetailerSource(
        source_name="super_c",
        retailer_id="RETAILER_SUPER_C",
        homepage_url="https://www.superc.ca/",
        store_path=ROOT / "data/pilots/super_c_pilot_store.json",
        products_path=ROOT / "data/products/super_c_pilot_products.json",
        prices_path=ROOT / "data/prices/super_c_pilot_prices.json",
        mappings_path=ROOT / "data/pilots/super_c_ingredient_product_mappings.json",
    ),
)


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def render(payload: dict[str, Any]) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def deny_network() -> None:
    def deny(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("network access attempted")

    urllib.request.urlopen = deny  # type: ignore[assignment]
    socket.create_connection = deny  # type: ignore[assignment]


def repository_reference(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def parse_utc(value: str) -> datetime:
    return datetime.fromisoformat(value).astimezone(UTC)


def exact_decimal(value: object) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"invalid decimal value: {value!r}") from exc


def record_hash(value: dict[str, Any]) -> str:
    return canonical_payload_hash(value)


def source_file_hashes() -> dict[str, str]:
    paths = [
        MANIFEST_PATH,
        ROOT / "data/reference/stores.json",
        ROOT / "data/pilots/prototype_retailer_comparison.json",
    ]
    for source in RETAILER_SOURCES:
        paths.extend(
            [
                source.store_path,
                source.products_path,
                source.prices_path,
                source.mappings_path,
            ]
        )
    return {
        repository_reference(path): sha256(path)
        for path in sorted(set(paths), key=repository_reference)
    }


def acquisition_record(
    *,
    record_id: str,
    source_reference: str,
    source_record_hash: str,
    result: AcquisitionResult,
    domain_record: dict[str, Any] | None = None,
    fixture_id: str | None = None,
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "record_id": record_id,
        "source_reference": source_reference,
        "source_record_hash": source_record_hash,
        "source_type": result.source_type.value,
        "source_name": result.source_name,
        "status": result.status.value,
        "result": result.model_dump(mode="json"),
    }
    if fixture_id is not None:
        row["fixture_id"] = fixture_id
    if domain_record is not None:
        row["domain_record"] = domain_record
    return row


async def recipe_acquisition_records() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    registry = AdapterRegistry([RicardoRecipeAdapter()])
    manifest = load_manifest()
    manifest_failures = validate_manifest(manifest)
    if manifest_failures:
        raise ValueError(f"Ricardo manifest failed validation: {manifest_failures}")

    records: list[dict[str, Any]] = []
    recipes: list[dict[str, Any]] = []
    for index, entry in enumerate(manifest["fixtures"], start=1):
        result = await registry.acquire(build_request(entry))
        source_reference = f"{FIXTURE_ROOT_REFERENCE}/{entry['relative_path']}"
        record_id = f"RECIPE_ACQUISITION_{index:03d}"
        records.append(
            acquisition_record(
                record_id=record_id,
                source_reference=source_reference,
                source_record_hash=entry["content_sha256"],
                result=result,
                fixture_id=entry["fixture_id"],
            )
        )
        if result.status in {AcquisitionStatus.SUCCESS, AcquisitionStatus.PARTIAL} and result.payload is not None:
            payload = result.payload
            ingredients = list(payload.recipe_ingredients or ())
            recipes.append(
                {
                    "recipe_record_id": f"RECIPE_{len(recipes) + 1:03d}",
                    "acquisition_record_id": record_id,
                    "source_recipe_id": payload.source_recipe_id,
                    "source_name": result.source_name,
                    "canonical_url": payload.canonical_url,
                    "title": payload.title,
                    "yield_text": payload.yield_text,
                    "prep_time_text": payload.prep_time_text,
                    "cook_time_text": payload.cook_time_text,
                    "category_text": payload.category_text,
                    "source_language": payload.source_language,
                    "recipe_ingredients": [
                        {
                            "recipe_ingredient_record_id": f"RECIPE_{len(recipes) + 1:03d}_INGREDIENT_{line_index + 1:03d}",
                            "line_index": line_index,
                            "original_text": text,
                        }
                        for line_index, text in enumerate(ingredients)
                    ],
                }
            )
    return records, recipes


def store_record(source: RetailerSource, store: dict[str, Any], index: int) -> tuple[dict[str, Any], dict[str, Any]]:
    address = store["address"]
    address_text = ", ".join(
        str(address[key])
        for key in ("street", "city", "province", "postal_code", "country")
    )
    payload = StorePayload(
        external_store_id=store["external_store_id"] or store["store_id"],
        retailer_name=store["retailer_name"],
        store_name=store["store_name"],
        address_text=address_text,
        timezone=store["timezone"],
        canonical_url=None,
    )
    source_reference = repository_reference(source.store_path)
    source_hash = record_hash(store)
    result = AcquisitionResult(
        request_id=canonical_payload_hash(
            {
                "source_type": AcquisitionSourceType.RETAILER_STORE,
                "source_name": source.source_name,
                "source_url": source.homepage_url,
                "execution_mode": ExecutionMode.FIXTURE,
                "fixture_path": source_reference,
                "external_id": store["store_id"],
            }
        ),
        source_type=AcquisitionSourceType.RETAILER_STORE,
        source_name=source.source_name,
        source_url=source.homepage_url,
        execution_mode=ExecutionMode.FIXTURE,
        status=AcquisitionStatus.SUCCESS,
        payload=payload,
        raw_snapshot_reference=source_reference,
        content_hash=source_hash,
        structure_hash=json_structure_hash(store),
        warnings=("store record projected from committed pilot store fixture",),
        provenance=Provenance(
            source_name=source.source_name,
            source_url=source.homepage_url,
            source_type=AcquisitionSourceType.RETAILER_STORE,
            adapter_name=PROJECTOR_NAME,
            adapter_version=OUTPUT_VERSION,
            content_hash=source_hash,
            fixture_or_snapshot_reference=source_reference,
        ),
    )
    domain = {
        "store_record_id": f"STORE_{index:03d}",
        "acquisition_record_id": f"STORE_ACQUISITION_{index:03d}",
        "store_id": store["store_id"],
        "retailer_id": store["retailer_id"],
        "retailer_name": store["retailer_name"],
        "store_name": store["store_name"],
        "address": address,
        "timezone": store["timezone"],
        "currency": store["currency"],
        "language": store["language"],
    }
    return (
        acquisition_record(
            record_id=f"STORE_ACQUISITION_{index:03d}",
            source_reference=source_reference,
            source_record_hash=source_hash,
            result=result,
            domain_record=domain,
        ),
        domain,
    )


def product_record(
    source: RetailerSource,
    product: dict[str, Any],
    mapping: dict[str, Any],
    index: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    variable_weight = not bool(mapping["eligible_for_costing"]) and mapping["package_costing_status"] == "VARIABLE_WEIGHT"
    payload = ProductPayload(
        external_product_id=product["retailer_product_id"] or product["pilot_product_id"],
        external_store_id=product["store_id"],
        name=product["retailer_product_name"],
        brand=product["brand"],
        package_text=product["package_description"],
        canonical_url=product["source_url"],
        image_url=product["image_url"],
        age_restricted=False,
        variable_weight=variable_weight,
    )
    source_reference = repository_reference(source.products_path)
    source_hash = record_hash(product)
    result = AcquisitionResult(
        request_id=canonical_payload_hash(
            {
                "source_type": AcquisitionSourceType.RETAILER_PRODUCT,
                "source_name": source.source_name,
                "source_url": product["source_url"],
                "execution_mode": ExecutionMode.FIXTURE,
                "fixture_path": source_reference,
                "external_id": product["pilot_product_id"],
            }
        ),
        source_type=AcquisitionSourceType.RETAILER_PRODUCT,
        source_name=source.source_name,
        source_url=product["source_url"],
        execution_mode=ExecutionMode.FIXTURE,
        status=AcquisitionStatus.SUCCESS,
        payload=payload,
        raw_snapshot_reference=source_reference,
        content_hash=source_hash,
        structure_hash=json_structure_hash(product),
        warnings=tuple(mapping.get("warnings") or ()),
        provenance=Provenance(
            source_name=source.source_name,
            source_url=product["source_url"],
            source_type=AcquisitionSourceType.RETAILER_PRODUCT,
            adapter_name=PROJECTOR_NAME,
            adapter_version=OUTPUT_VERSION,
            content_hash=source_hash,
            fixture_or_snapshot_reference=source_reference,
        ),
    )
    domain = {
        "product_record_id": f"PRODUCT_{index:03d}",
        "acquisition_record_id": f"PRODUCT_ACQUISITION_{index:03d}",
        "product_id": product["pilot_product_id"],
        "retailer_product_id": product["retailer_product_id"],
        "retailer_id": product["retailer_id"],
        "store_id": product["store_id"],
        "canonical_id": product["canonical_id"],
        "canonical_name_en": mapping["canonical_name_en"],
        "name": product["retailer_product_name"],
        "brand": product["brand"],
        "package_quantity": product["package_quantity"],
        "package_unit": product["package_unit"],
        "package_description": product["package_description"],
        "normalized_package_quantity": product["normalized_package_quantity"],
        "normalized_package_unit": product["normalized_package_unit"],
        "source_url": product["source_url"],
        "eligible_for_costing": mapping["eligible_for_costing"],
        "package_costing_status": mapping["package_costing_status"],
        "package_costing_reason": mapping["package_costing_reason"],
    }
    return (
        acquisition_record(
            record_id=f"PRODUCT_ACQUISITION_{index:03d}",
            source_reference=source_reference,
            source_record_hash=source_hash,
            result=result,
            domain_record=domain,
        ),
        domain,
    )


def price_record(
    source: RetailerSource,
    price: dict[str, Any],
    mapping: dict[str, Any],
    index: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    payload = PriceObservationPayload(
        external_product_id=price["pilot_product_id"],
        external_store_id=price["store_id"],
        amount=exact_decimal(price["current_price"]),
        currency=Currency.CAD,
        unit_price_text=price["unit_price_basis"],
        promotion_text=price["promotion_description"],
        observed_at=parse_utc(price["observed_at"]),
        canonical_url=price["source_url"],
    )
    source_reference = repository_reference(source.prices_path)
    source_hash = record_hash(price)
    warnings = []
    if price["confidence"] != "HIGH":
        warnings.append(f"price confidence is {price['confidence']}")
    if not mapping["eligible_for_costing"]:
        warnings.append(mapping["package_costing_status"])
    result = AcquisitionResult(
        request_id=canonical_payload_hash(
            {
                "source_type": AcquisitionSourceType.RETAILER_PRICE,
                "source_name": source.source_name,
                "source_url": price["source_url"],
                "execution_mode": ExecutionMode.FIXTURE,
                "fixture_path": source_reference,
                "external_id": price["price_observation_id"],
            }
        ),
        source_type=AcquisitionSourceType.RETAILER_PRICE,
        source_name=source.source_name,
        source_url=price["source_url"],
        execution_mode=ExecutionMode.FIXTURE,
        status=AcquisitionStatus.SUCCESS,
        payload=payload,
        raw_snapshot_reference=source_reference,
        content_hash=source_hash,
        structure_hash=json_structure_hash(price),
        warnings=tuple(warnings),
        provenance=Provenance(
            source_name=source.source_name,
            source_url=price["source_url"],
            source_type=AcquisitionSourceType.RETAILER_PRICE,
            adapter_name=PROJECTOR_NAME,
            adapter_version=OUTPUT_VERSION,
            content_hash=source_hash,
            fixture_or_snapshot_reference=source_reference,
        ),
    )
    domain = {
        "price_observation_record_id": f"PRICE_{index:03d}",
        "acquisition_record_id": f"PRICE_ACQUISITION_{index:03d}",
        "price_observation_id": price["price_observation_id"],
        "product_id": price["pilot_product_id"],
        "retailer_id": price["retailer_id"],
        "store_id": price["store_id"],
        "current_price_cents": money_cents(price["current_price"]),
        "regular_price_cents": money_cents(price["regular_price"]),
        "member_price_cents": money_cents(price["member_price"]),
        "currency": price["currency"],
        "promotion_active": price["promotion_active"],
        "promotion_description": price["promotion_description"],
        "observed_at": price["observed_at"],
        "source_url": price["source_url"],
        "source_type": price["source_type"],
        "collection_method": price["collection_method"],
        "confidence": price["confidence"],
        "unit_price": price["unit_price"],
        "unit_price_basis": price["unit_price_basis"],
    }
    return (
        acquisition_record(
            record_id=f"PRICE_ACQUISITION_{index:03d}",
            source_reference=source_reference,
            source_record_hash=source_hash,
            result=result,
            domain_record=domain,
        ),
        domain,
    )


def retailer_acquisition_records() -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    records: list[dict[str, Any]] = []
    stores: list[dict[str, Any]] = []
    products: list[dict[str, Any]] = []
    prices: list[dict[str, Any]] = []

    product_index = 1
    price_index = 1
    for store_index, source in enumerate(RETAILER_SOURCES, start=1):
        store_payload = load(source.store_path)
        product_payload = load(source.products_path)
        price_payload = load(source.prices_path)
        mapping_payload = load(source.mappings_path)

        source_stores = store_payload["stores"]
        if len(source_stores) != 1:
            raise ValueError(f"{repository_reference(source.store_path)} must define one pilot store")
        record, domain = store_record(source, source_stores[0], store_index)
        records.append(record)
        stores.append(domain)

        mappings = {row["pilot_product_id"]: row for row in mapping_payload["mappings"]}
        source_prices = {row["pilot_product_id"]: row for row in price_payload["price_observations"]}
        for product in product_payload["products"]:
            mapping = mappings[product["pilot_product_id"]]
            price = source_prices[product["pilot_product_id"]]
            record, domain = product_record(source, product, mapping, product_index)
            records.append(record)
            products.append(domain)
            product_index += 1
            record, domain = price_record(source, price, mapping, price_index)
            records.append(record)
            prices.append(domain)
            price_index += 1

    return records, {"stores": stores, "products": products, "price_observations": prices}


def blocker_report(records: list[dict[str, Any]], domain_records: dict[str, Any]) -> dict[str, Any]:
    acquisition_blockers = [
        {
            "record_id": row["record_id"],
            "source_name": row["source_name"],
            "source_type": row["source_type"],
            "status": row["status"],
            "errors": [error["code"] for error in row["result"]["errors"]],
        }
        for row in records
        if row["status"] not in {"SUCCESS", "PARTIAL"}
    ]
    costing_blockers = [
        {
            "product_id": row["product_id"],
            "retailer_id": row["retailer_id"],
            "canonical_id": row["canonical_id"],
            "status": row["package_costing_status"],
            "reason": row["package_costing_reason"],
        }
        for row in domain_records["products"]
        if not row["eligible_for_costing"]
    ]
    return {
        "acquisition_blockers": acquisition_blockers,
        "retailer_costing_blockers": costing_blockers,
        "blocker_count": len(acquisition_blockers) + len(costing_blockers),
    }


async def build_pipeline() -> dict[str, Any]:
    deny_network()
    recipe_records, recipes = await recipe_acquisition_records()
    retailer_records, retailer_domains = retailer_acquisition_records()
    records = recipe_records + retailer_records
    domain_records: dict[str, Any] = {
        "retailers": load(ROOT / "data/reference/stores.json")["retailers"],
        "stores": retailer_domains["stores"],
        "recipes": recipes,
        "products": retailer_domains["products"],
        "price_observations": retailer_domains["price_observations"],
    }
    payload: dict[str, Any] = {
        "pipeline_version": OUTPUT_VERSION,
        "network_policy": NETWORK_POLICY,
        "execution_mode": ExecutionMode.FIXTURE.value,
        "source_inputs": source_file_hashes(),
        "output_contract": {
            "consumer": "PT6 minimum persistence",
            "records": [
                "Recipe",
                "RecipeIngredient",
                "Retailer",
                "Store",
                "Product",
                "PriceObservation",
            ],
            "contract_notes": [
                "Recipe rows come from successful or partial Ricardo fixture acquisition results.",
                "Retailer rows come from committed pilot store, product, mapping, and price files.",
                "IngredientProductMatch is intentionally left to PT7; product rows preserve canonical ingredient references for that step.",
            ],
        },
        "summary": {},
        "blockers": {},
        "acquisition_records": records,
        "domain_records": domain_records,
    }
    payload["summary"] = build_summary(payload)
    payload["blockers"] = blocker_report(records, domain_records)
    payload["evidence_hash"] = canonical_payload_hash(
        {key: value for key, value in payload.items() if key != "evidence_hash"}
    )
    return payload


def build_summary(payload: dict[str, Any]) -> dict[str, Any]:
    records = payload["acquisition_records"]
    domain = payload["domain_records"]
    status_counts = Counter(row["status"] for row in records)
    type_counts = Counter(row["source_type"] for row in records)
    return {
        "acquisition_record_count": len(records),
        "status_counts": dict(sorted(status_counts.items())),
        "source_type_counts": dict(sorted(type_counts.items())),
        "recipe_acquisition_fixture_count": sum(row["source_type"] == "RECIPE" for row in records),
        "persistable_recipe_count": len(domain["recipes"]),
        "retailer_count": len(domain["retailers"]),
        "store_count": len(domain["stores"]),
        "product_count": len(domain["products"]),
        "price_observation_count": len(domain["price_observations"]),
        "retailers_included": [row["retailer_id"] for row in domain["retailers"]],
        "live_network_requested": False,
        "writes_source_evidence": False,
    }


def build_audit(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = payload or asyncio.run(build_pipeline())
    records = payload["acquisition_records"]
    domain = payload["domain_records"]
    source_hashes = source_file_hashes()
    record_ids = [row["record_id"] for row in records]
    result_statuses = {row["result"]["status"] for row in records}
    invariants = {
        "fixture_only_no_live_acquisition": payload["network_policy"] == NETWORK_POLICY
        and payload["execution_mode"] == ExecutionMode.FIXTURE.value,
        "live_policy_is_not_approved": DEFAULT_ACQUISITION_POLICY.live_network_acquisition_approved is False,
        "source_hashes_are_stable_inputs": payload["source_inputs"] == source_hashes,
        "records_are_uniquely_identified": len(record_ids) == len(set(record_ids)),
        "all_source_references_are_repository_relative": all(
            "\\" not in row["source_reference"]
            and not row["source_reference"].startswith("/")
            and ".." not in Path(row["source_reference"]).parts
            for row in records
        ),
        "ricardo_manifest_processed_end_to_end": payload["summary"]["recipe_acquisition_fixture_count"] == 12
        and payload["summary"]["persistable_recipe_count"] == 7,
        "both_pt3_retailers_included": payload["summary"]["retailers_included"] == [
            "RETAILER_MAXI",
            "RETAILER_SUPER_C",
        ],
        "retailer_products_and_prices_complete": payload["summary"]["product_count"] == 40
        and payload["summary"]["price_observation_count"] == 40
        and payload["summary"]["store_count"] == 2,
        "non_success_acquisition_records_remain_explicit": {"INVALID_RESPONSE", "EXTRACTION_FAILED", "UNSUPPORTED", "INVALID_SOURCE"}.issubset(result_statuses),
        "blockers_are_reported": payload["blockers"]["blocker_count"] > 0
        and bool(payload["blockers"]["acquisition_blockers"])
        and bool(payload["blockers"]["retailer_costing_blockers"]),
        "integer_cent_prices_for_pt6": all(
            isinstance(row["current_price_cents"], int) and row["current_price_cents"] > 0
            for row in domain["price_observations"]
        ),
        "evidence_hash_matches_payload": payload["evidence_hash"]
        == canonical_payload_hash({key: value for key, value in payload.items() if key != "evidence_hash"}),
    }
    return {
        "audit_version": OUTPUT_VERSION,
        "pipeline_version": payload["pipeline_version"],
        "network_policy": payload["network_policy"],
        "summary": payload["summary"],
        "source_inputs": source_hashes,
        "invariants": invariants,
        "all_invariants_pass": all(invariants.values()),
    }


def write_outputs() -> None:
    payload = asyncio.run(build_pipeline())
    audit = build_audit(payload)
    if not audit["all_invariants_pass"]:
        failed = [key for key, value in audit["invariants"].items() if not value]
        raise ValueError(f"PT5 offline acquisition pipeline audit failed: {failed}")
    RECORDS_PATH.write_bytes(render(payload))
    AUDIT_PATH.write_bytes(render(audit))
    DOC_PATH.write_text(
        "# Offline acquisition pipeline (PT5)\n\n"
        "PT5 composes the existing fixture-only Ricardo adapter with committed Maxi and Super C pilot retailer datasets. "
        "The command performs no public HTTP, fixture refresh, authentication, cookie use, scraping, or source mutation.\n\n"
        f"- Command: `python scripts/build_offline_acquisition_pipeline.py --mode fixture`\n"
        f"- Output: `{repository_reference(RECORDS_PATH)}`\n"
        f"- Audit: `{repository_reference(AUDIT_PATH)}`\n"
        f"- Acquisition records: {audit['summary']['acquisition_record_count']}\n"
        f"- Persistable recipes: {audit['summary']['persistable_recipe_count']}\n"
        f"- Stores/products/prices: {audit['summary']['store_count']}/"
        f"{audit['summary']['product_count']}/{audit['summary']['price_observation_count']}\n"
        f"- Blockers reported: {payload['blockers']['blocker_count']}\n\n"
        "The output contract is intentionally persistence-facing. PT6 can load the normalized `domain_records` section for Recipe, RecipeIngredient, Retailer, Store, Product, and PriceObservation rows, while PT7 remains responsible for durable IngredientProductMatch records.\n",
        encoding="utf-8",
    )


def live_denial() -> dict[str, Any]:
    return {
        "pipeline_version": OUTPUT_VERSION,
        "execution_mode": ExecutionMode.LIVE.value,
        "status": AcquisitionStatus.BLOCKED_BY_SOURCE.value,
        "network_policy": LIVE_DENIED_POLICY,
        "message": "LIVE network acquisition is not approved for PT5",
        "writes_repository_data": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("fixture", "live"), default="fixture")
    parser.add_argument("--check", action="store_true", help="validate deterministic output without writing files")
    args = parser.parse_args(argv)

    deny_network()
    if args.mode == "live":
        print(json.dumps(live_denial(), ensure_ascii=False, sort_keys=True))
        return 2

    if args.check:
        payload = asyncio.run(build_pipeline())
        audit = build_audit(payload)
        print(json.dumps({"summary": audit["summary"], "all_invariants_pass": audit["all_invariants_pass"]}, sort_keys=True))
        return 0 if audit["all_invariants_pass"] else 1

    write_outputs()
    print("Built PT5 offline acquisition records and audit.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
