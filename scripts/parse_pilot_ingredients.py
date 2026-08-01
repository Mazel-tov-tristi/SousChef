"""Parse all ten imported Ricardo pilot recipes into deterministic JSON records."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ingredient_parser import ParsedIngredient, parse_ingredient_line


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RECIPE_DIR = PROJECT_ROOT / "data" / "pilots" / "imported_recipes"
OUTPUT_DIR = PROJECT_ROOT / "data" / "pilots" / "parsed_ingredients"
SUMMARY_PATH = PROJECT_ROOT / "data" / "pilots" / "ingredient_parsing_summary.json"

LineParser = Callable[[str, str, int], ParsedIngredient]
STATUS_NAMES = ("PARSED", "PARTIAL", "AMBIGUOUS", "UNSUPPORTED", "INVALID")
CONFIDENCE_NAMES = ("HIGH", "MEDIUM", "LOW")


def _failed_line(recipe_id: str, line_index: int, original_text: str) -> ParsedIngredient:
    return ParsedIngredient(
        recipe_id=recipe_id,
        line_index=line_index,
        original_text=original_text,
        quantity_text=None,
        quantity_min=None,
        quantity_max=None,
        unit_text=None,
        unit_category=None,
        canonical_unit=None,
        normalized_quantity_min=None,
        normalized_quantity_max=None,
        ingredient_text=None,
        preparation_text=None,
        optional=False,
        status="INVALID",
        confidence="LOW",
        warnings=("parser_exception",),
    )


def parse_recipe(
    recipe: dict[str, Any], parse_line: LineParser = parse_ingredient_line
) -> list[ParsedIngredient]:
    recipe_id = recipe["recipe_id"]
    results: list[ParsedIngredient] = []
    for line_index, original_text in enumerate(recipe["ingredients"]):
        try:
            result = parse_line(original_text, recipe_id, line_index)
        except Exception:
            result = _failed_line(recipe_id, line_index, original_text)
        results.append(result)
    return results


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def parse_pilot(
    recipe_dir: Path = RECIPE_DIR,
    output_dir: Path = OUTPUT_DIR,
    summary_path: Path = SUMMARY_PATH,
) -> dict[str, Any]:
    recipe_files = sorted(recipe_dir.glob("*.json"))
    if len(recipe_files) != 10:
        raise ValueError(f"expected exactly 10 recipe files; found {len(recipe_files)}")

    status_counts: Counter[str] = Counter()
    confidence_distribution: Counter[str] = Counter()
    unsupported_frequency: Counter[str] = Counter()
    ambiguous_frequency: Counter[str] = Counter()
    warning_frequency: Counter[str] = Counter()
    recipe_results: list[dict[str, Any]] = []
    retrieved_at_values: list[str] = []
    ingredient_line_count = 0

    for recipe_file in recipe_files:
        recipe = json.loads(recipe_file.read_text(encoding="utf-8"))
        retrieved_at_values.append(recipe["retrieved_at"])
        parsed = parse_recipe(recipe)
        records = [result.to_dict() for result in parsed]
        output_path = output_dir / recipe_file.name
        _write_json(output_path, {"recipe_id": recipe["recipe_id"], "ingredients": records})

        recipe_statuses = Counter(result.status for result in parsed)
        ingredient_line_count += len(parsed)
        status_counts.update(recipe_statuses)
        confidence_distribution.update(result.confidence for result in parsed)
        for result in parsed:
            warning_frequency.update(result.warnings)
            if result.status == "UNSUPPORTED":
                unsupported_frequency.update(
                    warning.removeprefix("unsupported_unit:")
                    for warning in result.warnings
                    if warning.startswith("unsupported_unit:")
                )
            if result.status == "AMBIGUOUS":
                ambiguous_frequency.update(result.warnings)

        recipe_results.append(
            {
                "recipe_id": recipe["recipe_id"],
                "source_file": recipe_file.name,
                "output_file": output_path.name,
                "ingredient_line_count": len(parsed),
                "status_counts": dict(sorted(recipe_statuses.items())),
            }
        )

    summary = {
        "run_timestamp": max(retrieved_at_values),
        "recipe_file_count": len(recipe_files),
        "ingredient_line_count": ingredient_line_count,
        "status_counts": {name: status_counts[name] for name in STATUS_NAMES},
        "confidence_distribution": {
            name: confidence_distribution[name] for name in CONFIDENCE_NAMES
        },
        "unsupported_expression_frequency": dict(sorted(unsupported_frequency.items())),
        "ambiguous_expression_frequency": dict(sorted(ambiguous_frequency.items())),
        "warning_frequency": dict(sorted(warning_frequency.items())),
        "recipe_results": recipe_results,
    }
    _write_json(summary_path, summary)
    return summary


def main() -> int:
    summary = parse_pilot()
    print(json.dumps(summary, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
