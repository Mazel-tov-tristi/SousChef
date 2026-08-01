"""Audit unit-like measurements in the ten imported Ricardo pilot recipes."""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

from unit_normalization import UNIT_ALIASES, normalize_unit


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RECIPE_DIR = PROJECT_ROOT / "data" / "pilots" / "imported_recipes"
REPORT_PATH = PROJECT_ROOT / "data" / "pilots" / "unit_normalization_audit.json"

QUANTITY = r"(?:(?:\d+(?:[.,]\d+)?|\d+/\d+)(?:\s+\d+/\d+)?|[\u00bd\u00bc\u00be])"
UNIT_KEYS = sorted(UNIT_ALIASES, key=len, reverse=True)
UNIT_PATTERN = "|".join(
    re.escape(key).replace(r"\ ", r"\s+") for key in UNIT_KEYS
)
SUPPORTED_MEASUREMENT = re.compile(
    rf"(?<![\w/])(?P<quantity>{QUANTITY})\s*(?P<unit>{UNIT_PATTERN})(?!\w)",
    re.IGNORECASE,
)
LEADING_UNSUPPORTED = re.compile(
    rf"^\s*{QUANTITY}\s+(?P<unit>bag|bags|bunch|bunches|can|cans|clove|cloves|"
    r"package|packages|sprig|sprigs|stalk|stalks)\b",
    re.IGNORECASE,
)


def _search_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value).casefold()
    return "".join(
        character for character in normalized if not unicodedata.combining(character)
    ).replace(".", "")


def audit_pilot_units(recipe_dir: Path = RECIPE_DIR) -> dict[str, Any]:
    files = sorted(recipe_dir.glob("*.json"))
    supported_frequency: Counter[str] = Counter()
    unsupported_frequency: Counter[str] = Counter()
    examples: dict[str, list[dict[str, str]]] = {
        "supported": [],
        "unsupported": [],
        "ambiguous": [],
    }
    counts = Counter[str]()

    for path in files:
        recipe = json.loads(path.read_text(encoding="utf-8"))
        for line in recipe["ingredients"]:
            counts["total"] += 1
            searchable = _search_text(line)
            matches = list(SUPPORTED_MEASUREMENT.finditer(searchable))
            if matches:
                classification = "supported"
                for match in matches:
                    unit_text = match.group("unit")
                    definition = normalize_unit(unit_text)
                    assert definition is not None
                    supported_frequency[unit_text.casefold()] += 1
            elif match := LEADING_UNSUPPORTED.match(searchable):
                classification = "unsupported"
                unsupported_frequency[match.group("unit").casefold()] += 1
            else:
                classification = "ambiguous"

            counts[classification] += 1
            if len(examples[classification]) < 10:
                examples[classification].append(
                    {"recipe_file": path.name, "ingredient_line": line}
                )

    return {
        "total_recipe_files": len(files),
        "total_ingredient_lines": counts["total"],
        "supported_measurements": counts["supported"],
        "unsupported_measurements": counts["unsupported"],
        "ambiguous_measurements": counts["ambiguous"],
        "supported_unit_frequency": dict(sorted(supported_frequency.items())),
        "unsupported_unit_frequency": dict(sorted(unsupported_frequency.items())),
        "examples": examples,
    }


def main() -> int:
    report = audit_pilot_units()
    REPORT_PATH.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
