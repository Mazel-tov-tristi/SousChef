import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
ROOT = SCRIPTS.parent
sys.path.insert(0, str(SCRIPTS))

from audit_canonical_ingredient_coverage import generate_coverage
from canonical_ingredients import (
    DICTIONARY_PATH,
    VALID_CATEGORIES,
    load_canonical_ingredients,
    match_canonical_ingredient,
    normalize_ingredient_text,
    validate_canonical_ingredients,
)
from map_pilot_canonical_ingredients import generate_mappings, map_record


@pytest.fixture(scope="module")
def ingredients():
    return load_canonical_ingredients()


def test_dictionary_shape_and_uniqueness(ingredients):
    assert len(ingredients) == 20
    assert len({i.canonical_id for i in ingredients}) == 20
    assert len({i.canonical_name_en for i in ingredients}) == 20
    assert len({i.canonical_name_fr for i in ingredients}) == 20
    assert all(i.category in VALID_CATEGORIES for i in ingredients)


def test_normalization_is_deterministic():
    assert normalize_ingredient_text("  HUILE   D’OLIVE ") == "huile d'olive"
    assert normalize_ingredient_text("cafe\u0301") == normalize_ingredient_text("café")
    assert normalize_ingredient_text("  Garlic  ") == normalize_ingredient_text("  Garlic  ")


@pytest.mark.parametrize("value, canonical_id", [
    ("olive oil", "INGREDIENT_001"), ("huile d'olive", "INGREDIENT_001"),
    ("garlic", "INGREDIENT_002"), ("ail", "INGREDIENT_002"),
    ("onion", "INGREDIENT_005"), ("oignon", "INGREDIENT_005"),
    ("egg", "INGREDIENT_018"), ("œuf", "INGREDIENT_018"),
])
def test_exact_alias_matching_english_and_french(value, canonical_id):
    assert match_canonical_ingredient(value).canonical_id == canonical_id


@pytest.mark.parametrize("value", [" OLIVE OIL ", "  huile   d’olive  ", "HUILE DʼOLIVE", "HuIlE D'OlIvE"])
def test_case_whitespace_unicode_and_apostrophe_matching(value):
    assert match_canonical_ingredient(value).status == "MATCHED"


@pytest.mark.parametrize("value", ["egg", "eggs"])
def test_explicit_singular_and_plural_aliases(value):
    assert match_canonical_ingredient(value).canonical_id == "INGREDIENT_018"


@pytest.mark.parametrize("value", [
    "olive oil dressing", "oliv oil", "garlic powder", "green onion", "tomato", "rice vinegar",
])
def test_no_substring_or_fuzzy_matching(value):
    assert match_canonical_ingredient(value).status == "NO_MATCH"


def test_excluded_unknown_and_empty_inputs():
    assert match_canonical_ingredient("garlic powder").status == "NO_MATCH"
    assert match_canonical_ingredient("dragon fruit").status == "NO_MATCH"
    assert match_canonical_ingredient("").status == "INVALID"


def test_alias_collision_detection(ingredients):
    changed = list(ingredients)
    changed[1] = replace(changed[1], aliases=changed[1].aliases + ("olive oil",))
    with pytest.raises(ValueError, match="alias collision"):
        validate_canonical_ingredients(tuple(changed))


def test_important_distinctions():
    assert match_canonical_ingredient("olive oil").canonical_id != match_canonical_ingredient("vegetable oil").canonical_id
    assert match_canonical_ingredient("green onion").status == "NO_MATCH"
    assert match_canonical_ingredient("garlic powder").status == "NO_MATCH"
    assert match_canonical_ingredient("tomato").status == "NO_MATCH"
    assert match_canonical_ingredient("tomato paste").status == "MATCHED"


def test_mapping_preserves_identifiers_and_all_records():
    payload = generate_mappings()
    assert payload["record_count"] == 134
    records = payload["records"]
    assert len({(r["recipe_id"], r["line_index"]) for r in records}) == 134
    assert len({r["recipe_id"] for r in records}) == 10


def test_coverage_invariants():
    report = generate_coverage(generate_mappings())
    assert report["matched_line_count"] + report["unmatched_line_count"] + report["ambiguous_line_count"] + report["invalid_line_count"] == report["eligible_line_count"]
    assert all(report["invariants"].values())


def test_deterministic_matching_and_json_generation():
    assert match_canonical_ingredient("garlic") == match_canonical_ingredient("garlic")
    first = json.dumps(generate_mappings(), ensure_ascii=False, indent=2) + "\n"
    second = json.dumps(generate_mappings(), ensure_ascii=False, indent=2) + "\n"
    assert first.encode() == second.encode()


def test_batch_continues_after_invalid_record():
    rows = [
        {"recipe_id":"R","line_index":0,"original_text":"","ingredient_text":"","status":"INVALID"},
        {"recipe_id":"R","line_index":1,"original_text":"1 egg","ingredient_text":"egg","status":"PARSED"},
    ]
    mapped = [map_record(row) for row in rows]
    assert mapped[0]["match_status"] == "INVALID"
    assert mapped[1]["match_status"] == "MATCHED"


def test_dictionary_file_order_matches_ids(ingredients):
    assert [i.canonical_id for i in ingredients] == [f"INGREDIENT_{n:03d}" for n in range(1, 21)]
    assert DICTIONARY_PATH.exists()
