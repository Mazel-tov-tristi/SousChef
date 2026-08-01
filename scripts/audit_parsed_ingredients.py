"""Validate and summarize parsed Ricardo pilot ingredients."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from ingredient_parser import OPTIONAL_EXPRESSIONS, PREPARATION_EXPRESSIONS


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PARSED_DIR = PROJECT_ROOT / "data" / "pilots" / "parsed_ingredients"
IMPORTED_DIR = PROJECT_ROOT / "data" / "pilots" / "imported_recipes"
AUDIT_PATH = PROJECT_ROOT / "data" / "pilots" / "ingredient_parsing_audit.json"
VALID_STATUSES = {"PARSED", "PARTIAL", "AMBIGUOUS", "UNSUPPORTED", "INVALID"}


def audit_parsed_ingredients(
    parsed_dir: Path = PARSED_DIR, imported_dir: Path = IMPORTED_DIR
) -> dict[str, Any]:
    parsed_files = sorted(parsed_dir.glob("*.json"))
    status_counts: Counter[str] = Counter()
    confidence_counts: Counter[str] = Counter()
    preparation_counts: Counter[str] = Counter()
    optional_counts: Counter[str] = Counter()
    unsupported_examples: list[dict[str, Any]] = []
    ambiguous_examples: list[dict[str, Any]] = []
    all_records: list[dict[str, Any]] = []
    source_lines_preserved = True
    line_identifiers_preserved = True

    for parsed_file in parsed_files:
        parsed_recipe = json.loads(parsed_file.read_text(encoding="utf-8"))
        imported_path = imported_dir / parsed_file.name
        if not imported_path.exists():
            source_lines_preserved = False
            continue
        imported_recipe = json.loads(imported_path.read_text(encoding="utf-8"))
        records = parsed_recipe.get("ingredients", [])
        source_lines = imported_recipe.get("ingredients", [])
        if len(records) != len(source_lines):
            source_lines_preserved = False

        for line_index, record in enumerate(records):
            all_records.append(record)
            status_counts[record.get("status")] += 1
            confidence_counts[record.get("confidence")] += 1
            original_text = record.get("original_text")
            if line_index >= len(source_lines) or original_text != source_lines[line_index]:
                source_lines_preserved = False
            if (
                record.get("recipe_id") != imported_recipe.get("recipe_id")
                or record.get("line_index") != line_index
            ):
                line_identifiers_preserved = False

            preparation = (record.get("preparation_text") or "").casefold()
            for expression in PREPARATION_EXPRESSIONS:
                if expression in preparation:
                    preparation_counts[expression] += 1
            source_lower = (original_text or "").casefold()
            for expression in OPTIONAL_EXPRESSIONS:
                if expression in source_lower:
                    optional_counts[expression] += 1

            example = {
                "recipe_id": record.get("recipe_id"),
                "line_index": record.get("line_index"),
                "original_text": original_text,
                "warnings": record.get("warnings", []),
            }
            if record.get("status") == "UNSUPPORTED" and len(unsupported_examples) < 10:
                unsupported_examples.append(example)
            if record.get("status") == "AMBIGUOUS" and len(ambiguous_examples) < 10:
                ambiguous_examples.append(example)

    total_lines = len(all_records)
    status_total = sum(status_counts[status] for status in VALID_STATUSES)
    invariants = {
        "status_sum_matches_total": status_total == total_lines,
        "exactly_10_recipes": len(parsed_files) == 10,
        "exactly_134_lines": total_lines == 134,
        "original_text_present": all(
            isinstance(record.get("original_text"), str) and bool(record["original_text"])
            for record in all_records
        ),
        "valid_statuses": all(record.get("status") in VALID_STATUSES for record in all_records),
        "count_units_canonical": all(
            record.get("canonical_unit") == "unit"
            for record in all_records
            if record.get("unit_category") == "COUNT"
        ),
        "mass_units_canonical": all(
            record.get("canonical_unit") == "gram"
            for record in all_records
            if record.get("unit_category") == "MASS"
        ),
        "volume_units_canonical": all(
            record.get("canonical_unit") == "millilitre"
            for record in all_records
            if record.get("unit_category") == "VOLUME"
        ),
        "source_lines_preserved": source_lines_preserved,
        "line_identifiers_preserved": line_identifiers_preserved,
    }
    invariants["all_passed"] = all(invariants.values())

    return {
        "total_recipes": len(parsed_files),
        "total_lines": total_lines,
        "parsed_count": status_counts["PARSED"],
        "partial_count": status_counts["PARTIAL"],
        "ambiguous_count": status_counts["AMBIGUOUS"],
        "unsupported_count": status_counts["UNSUPPORTED"],
        "invalid_count": status_counts["INVALID"],
        "high_confidence_count": confidence_counts["HIGH"],
        "medium_confidence_count": confidence_counts["MEDIUM"],
        "low_confidence_count": confidence_counts["LOW"],
        "preparation_expressions_found": dict(sorted(preparation_counts.items())),
        "optional_expressions_found": dict(sorted(optional_counts.items())),
        "unsupported_examples": unsupported_examples,
        "ambiguous_examples": ambiguous_examples,
        "invariants": invariants,
    }


def main() -> int:
    audit = audit_parsed_ingredients()
    AUDIT_PATH.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(json.dumps(audit, ensure_ascii=True, indent=2))
    return 0 if audit["invariants"]["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
