from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from pantry_policy import (AUTOMATIC, CONDITIONAL, NORMAL, classify_purchasing_policy,
                           is_age_restricted, load_canonical_ingredients,
                           load_pantry_policy, validate_pantry_policy)


def test_every_canonical_ingredient_has_exactly_one_policy():
    assert len(validate_pantry_policy()) == len(load_canonical_ingredients()) == 20


@pytest.mark.parametrize("canonical_id", ["INGREDIENT_004", "INGREDIENT_008", "INGREDIENT_011"])
def test_seasoning_category_is_automatic(canonical_id):
    assert classify_purchasing_policy(canonical_id) == AUTOMATIC


@pytest.mark.parametrize("canonical_id", ["INGREDIENT_001", "INGREDIENT_010", "INGREDIENT_007", "INGREDIENT_016", "INGREDIENT_013"])
def test_configured_automatic_items(canonical_id):
    assert classify_purchasing_policy(canonical_id) == AUTOMATIC


@pytest.mark.parametrize("canonical_id", ["INGREDIENT_012", "INGREDIENT_017", "INGREDIENT_006"])
def test_conditional_items(canonical_id):
    assert classify_purchasing_policy(canonical_id) == CONDITIONAL


@pytest.mark.parametrize("canonical_id", ["INGREDIENT_002", "INGREDIENT_015", "INGREDIENT_018", "INGREDIENT_020", "INGREDIENT_009"])
def test_normal_purchase_items(canonical_id):
    assert classify_purchasing_policy(canonical_id) == NORMAL


def test_garlic_cloves_are_garlic_not_spice():
    garlic = next(row for row in load_canonical_ingredients() if row["canonical_id"] == "INGREDIENT_002")
    assert "garlic cloves" in garlic["aliases"] and garlic["category"] == "PRODUCE"
    assert classify_purchasing_policy("INGREDIENT_002") == NORMAL


def test_red_wine_is_normal_and_age_restricted():
    assert classify_purchasing_policy("INGREDIENT_009") == NORMAL
    assert is_age_restricted("INGREDIENT_009") is True


def test_age_restriction_is_independent():
    assert is_age_restricted("INGREDIENT_001") is False


def test_unknown_configured_id_rejected():
    policy = load_pantry_policy()
    policy["normal_purchase"]["canonical_ids"].append("UNKNOWN")
    with pytest.raises(ValueError, match="unknown canonical IDs"):
        validate_pantry_policy(policy)


def test_duplicate_group_rejected():
    policy = load_pantry_policy()
    policy["conditional_pantry_check"]["canonical_ids"].append("INGREDIENT_001")
    with pytest.raises(ValueError, match="multiple purchasing groups"):
        validate_pantry_policy(policy)


def test_deterministic_ordering():
    assert list(validate_pantry_policy()) == sorted(validate_pantry_policy())
