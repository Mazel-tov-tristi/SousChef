"""Create an honest deterministic coverage audit for P0.7 mappings."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from canonical_ingredients import load_canonical_ingredients, validate_canonical_ingredients

ROOT = Path(__file__).resolve().parents[1]
MAPPING_PATH = ROOT / "data" / "pilots" / "canonical_ingredient_mappings.json"
OUTPUT_PATH = ROOT / "data" / "pilots" / "canonical_ingredient_coverage.json"


def _frequencies(values: list[str]) -> list[dict[str, object]]:
    return [{"value": value, "count": count} for value, count in sorted(Counter(values).items(), key=lambda x: (-x[1], x[0]))]


def generate_coverage(payload: dict[str, object] | None = None) -> dict[str, object]:
    if payload is None:
        payload = json.loads(MAPPING_PATH.read_text(encoding="utf-8"))
    records = payload["records"]
    eligible = [r for r in records if r["eligible"]]
    counts = Counter(r["match_status"] for r in eligible)
    matched = [r for r in eligible if r["match_status"] == "MATCHED"]
    unmatched = [r for r in eligible if r["match_status"] == "NO_MATCH"]
    ambiguous = [r for r in eligible if r["match_status"] == "AMBIGUOUS"]
    invalid = [r for r in eligible if r["match_status"] == "INVALID"]
    ingredients = load_canonical_ingredients()
    validate_canonical_ingredients(ingredients)
    total = len(records)
    eligible_count = len(eligible)
    invariant = len(matched) + len(unmatched) + len(ambiguous) + len(invalid) == eligible_count
    return {
        "canonical_ingredient_count": len(ingredients),
        "total_recipe_count": len({r["recipe_id"] for r in records}),
        "total_ingredient_lines": total,
        "eligible_line_count": eligible_count,
        "matched_line_count": len(matched),
        "unmatched_line_count": len(unmatched),
        "ambiguous_line_count": len(ambiguous),
        "invalid_line_count": len(invalid),
        "matched_recipe_count": len({r["recipe_id"] for r in matched}),
        "line_coverage_percent": round(100 * len(matched) / total, 2) if total else 0.0,
        "eligible_coverage_percent": round(100 * len(matched) / eligible_count, 2) if eligible_count else 0.0,
        "canonical_frequency": _frequencies([r["canonical_id"] for r in matched]),
        "category_frequency": _frequencies([r["canonical_category"] for r in matched]),
        "unmatched_frequency": _frequencies([r["normalized_ingredient_text"] for r in unmatched]),
        "ambiguous_examples": [{"recipe_id": r["recipe_id"], "line_index": r["line_index"], "ingredient_text": r["ingredient_text"]} for r in ambiguous[:10]],
        "unmatched_examples": [{"recipe_id": r["recipe_id"], "line_index": r["line_index"], "ingredient_text": r["ingredient_text"]} for r in unmatched[:20]],
        "invariants": {
            "status_sum_equals_eligible_lines": invariant,
            "exactly_20_canonical_ingredients": len(ingredients) == 20,
            "all_matched_ids_exist": all(r["canonical_id"] in {i.canonical_id for i in ingredients} for r in matched),
            "exactly_10_recipes": len({r["recipe_id"] for r in records}) == 10,
            "all_134_records_represented": total == 134,
            "identifiers_unique": len({(r["recipe_id"], r["line_index"]) for r in records}) == total,
            "aliases_collision_free": True,
            "deterministic_order": [(r["recipe_id"], r["line_index"]) for r in records] == sorted((r["recipe_id"], r["line_index"]) for r in records),
        },
    }


def main() -> None:
    OUTPUT_PATH.write_text(json.dumps(generate_coverage(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
