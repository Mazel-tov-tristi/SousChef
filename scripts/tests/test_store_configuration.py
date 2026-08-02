import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

from store_configuration import (
    PILOT_STORE_PATH,
    POSTAL_CODE_PATTERN,
    load_pilot_store,
    load_retailers,
    validate_store,
)


@pytest.fixture(scope="module")
def retailers():
    return load_retailers()


@pytest.fixture(scope="module")
def stores(retailers):
    return load_pilot_store(retailers=retailers)


def _write_payload(tmp_path, name, payload):
    path = tmp_path / name
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_maxi_retailer_exists_with_stable_id(retailers):
    maxi = [retailer for retailer in retailers if retailer.retailer_name == "Maxi"]
    assert len(maxi) == 1
    assert maxi[0].retailer_id == "RETAILER_MAXI"


def test_exactly_one_maxi_pilot_store_with_stable_id(stores):
    assert len(stores) == 1
    assert stores[0].retailer_id == "RETAILER_MAXI"
    assert stores[0].store_id == "STORE_MAXI_001"


def test_store_locale_and_retailer_reference(retailers, stores):
    store = stores[0]
    assert store.retailer_id in {retailer.retailer_id for retailer in retailers}
    assert store.address.province == "QC"
    assert store.address.country == "CA"
    assert store.currency == "CAD"
    assert store.language == "fr-CA"
    assert store.timezone == "America/Montreal"


def test_store_address_is_complete_and_postal_code_is_valid(stores):
    address = stores[0].address
    assert all((address.street, address.city, address.province, address.postal_code, address.country))
    assert POSTAL_CODE_PATTERN.fullmatch(address.postal_code)


def test_store_is_enabled_and_marked_as_pilot(stores):
    assert stores[0].enabled is True
    assert stores[0].pilot is True


def test_duplicate_retailer_ids_fail(tmp_path):
    retailer = {
        "retailer_id": "RETAILER_MAXI", "retailer_name": "Maxi", "country": "CA",
        "default_currency": "CAD", "default_language": "fr-CA",
        "website_domain": "maxi.ca", "enabled": True,
    }
    path = _write_payload(tmp_path, "retailers.json", {"retailers": [retailer, retailer]})
    with pytest.raises(ValueError, match="duplicate retailer IDs"):
        load_retailers(path)


def test_duplicate_store_ids_fail(tmp_path):
    payload = json.loads(PILOT_STORE_PATH.read_text(encoding="utf-8"))
    payload["stores"].append(payload["stores"][0])
    path = _write_payload(tmp_path, "stores.json", payload)
    with pytest.raises(ValueError, match="duplicate store IDs"):
        load_pilot_store(path)


def test_unknown_retailer_reference_fails(stores):
    store = replace(stores[0], retailer_id="RETAILER_UNKNOWN")
    with pytest.raises(ValueError, match="unknown retailer reference"):
        validate_store(store, load_retailers())


@pytest.mark.parametrize(
    "field, value, message",
    [("postal_code", "12345", "postal code"), ("province", "XX", "province")],
)
def test_invalid_address_values_fail(retailers, stores, field, value, message):
    address = replace(stores[0].address, **{field: value})
    with pytest.raises(ValueError, match=message):
        validate_store(replace(stores[0], address=address), retailers)


def test_repeated_loading_is_deterministic():
    assert load_retailers() == load_retailers()
    assert load_pilot_store() == load_pilot_store()
