"""Map all P0.6 pilot records with the deterministic P0.7 dictionary."""

from __future__ import annotations

import json
from pathlib import Path

from canonical_ingredients import load_canonical_ingredients, match_canonical_ingredient

ROOT = Path(__file__).resolve().parents[1]
INPUT_DIR = ROOT / "data" / "pilots" / "parsed_ingredients"
OUTPUT_PATH = ROOT / "data" / "pilots" / "canonical_ingredient_mappings.json"


def is_eligible(record: dict[str, object]) -> tuple[bool, str]:
    text = record.get("ingredient_text")
    if not isinstance(text, str) or not text.strip():
        return False, "empty_ingredient_text"
    if record.get("status") == "INVALID":
        return False, "invalid_parser_status"
    return True, "usable_ingredient_identity"


def map_record(record: dict[str, object]) -> dict[str, object]:
    eligible, reason = is_eligible(record)
    text = record.get("ingredient_text")
    match = match_canonical_ingredient(text if isinstance(text, str) else "") if eligible else None
    ingredients = {item.canonical_id: item for item in load_canonical_ingredients()}
    canonical = ingredients.get(match.canonical_id) if match else None
    return {
        "recipe_id": record.get("recipe_id"),
        "line_index": record.get("line_index"),
        "original_text": record.get("original_text"),
        "ingredient_text": text,
        "parser_status": record.get("status"),
        "eligible": eligible,
        "eligibility_reason": reason,
        "normalized_ingredient_text": match.normalized_text if match else "",
        "canonical_id": match.canonical_id if match else None,
        "canonical_name_en": canonical.canonical_name_en if canonical else None,
        "canonical_name_fr": canonical.canonical_name_fr if canonical else None,
        "canonical_category": canonical.category if canonical else None,
        "match_status": match.status if match else "INVALID",
        "match_type": match.match_type if match else None,
        "match_confidence": match.confidence if match else 0.0,
        "warnings": list(match.warnings) if match else [reason],
    }


def generate_mappings() -> dict[str, object]:
    records: list[dict[str, object]] = []
    for path in sorted(INPUT_DIR.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        records.extend(map_record(record) for record in payload["ingredients"])
    return {"mapping_version": "P0.7-1.0", "record_count": len(records), "records": records}


def main() -> None:
    OUTPUT_PATH.write_text(json.dumps(generate_mappings(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
