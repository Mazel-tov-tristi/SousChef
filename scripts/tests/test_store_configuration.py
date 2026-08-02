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
    SUPER_C_PILOT_STORE_PATH,
    load_all_pilot_stores,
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


@pytest.fixture(scope="module")
def super_c_stores(retailers):
    return load_pilot_store(SUPER_C_PILOT_STORE_PATH, retailers)


@pytest.fixture(scope="module")
def all_stores(retailers):
    return load_all_pilot_stores(retailers=retailers)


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


def test_super_c_retailer_exists_with_stable_identity_and_domain(retailers):
    super_c = [retailer for retailer in retailers if retailer.retailer_id == "RETAILER_SUPER_C"]
    assert len(super_c) == 1
    assert super_c[0].retailer_name == "Super C"
    assert super_c[0].website_domain == "superc.ca"


def test_exactly_one_super_c_pilot_store_with_stable_id(super_c_stores):
    assert len(super_c_stores) == 1
    assert super_c_stores[0].store_id == "STORE_SUPER_C_001"
    assert super_c_stores[0].retailer_id == "RETAILER_SUPER_C"


def test_super_c_store_locale_address_and_state(retailers, super_c_stores):
    store = super_c_stores[0]
    assert store.retailer_id in {retailer.retailer_id for retailer in retailers}
    assert store.address.province == "QC"
    assert store.address.country == "CA"
    assert store.currency == "CAD"
    assert store.language == "fr-CA"
    assert store.timezone == "America/Montreal"
    assert POSTAL_CODE_PATTERN.fullmatch(store.address.postal_code)
    assert all((store.address.street, store.address.city, store.address.postal_code))
    assert store.enabled is True
    assert store.pilot is True
    assert store.external_store_id is None


def test_duplicate_ids_across_pilot_files_fail(tmp_path):
    duplicate = json.loads(PILOT_STORE_PATH.read_text(encoding="utf-8"))
    path = _write_payload(tmp_path, "duplicate.json", duplicate)
    with pytest.raises(ValueError, match="duplicate store IDs across pilot files"):
        load_all_pilot_stores((PILOT_STORE_PATH, path))


def test_super_c_unknown_retailer_reference_fails(super_c_stores):
    store = replace(super_c_stores[0], retailer_id="RETAILER_UNKNOWN")
    with pytest.raises(ValueError, match="unknown retailer reference"):
        validate_store(store, load_retailers())


def test_super_c_invalid_address_fails(retailers, super_c_stores):
    address = replace(super_c_stores[0].address, postal_code="INVALID")
    with pytest.raises(ValueError, match="postal code"):
        validate_store(replace(super_c_stores[0], address=address), retailers)


def test_two_pilot_stores_validate_together_and_maxi_remains_valid(all_stores):
    assert len(all_stores) == 2
    assert [store.store_id for store in all_stores] == ["STORE_MAXI_001", "STORE_SUPER_C_001"]
    assert len({store.store_id for store in all_stores}) == 2
    assert len({store.retailer_id for store in all_stores}) == 2
    assert all(store.enabled and store.pilot for store in all_stores)
    assert all(store.external_store_id is None for store in all_stores)


def test_all_store_loading_and_ordering_are_deterministic():
    assert load_all_pilot_stores() == load_all_pilot_stores()
    ids = tuple(store.store_id for store in load_all_pilot_stores())
    assert ids == tuple(sorted(ids))
