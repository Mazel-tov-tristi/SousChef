"""Import structured metadata for the Phase 0 Ricardo recipe pilot."""

from __future__ import annotations

import argparse
import csv
import json
import socket
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CSV_PATH = PROJECT_ROOT / "data" / "pilots" / "ricardo_pilot_recipes.csv"
DEFAULT_SAMPLE_PATH = PROJECT_ROOT / "data" / "pilots" / "ricardo_recipe_sample.json"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "pilots" / "imported_recipes"
DEFAULT_SUMMARY_PATH = PROJECT_ROOT / "data" / "pilots" / "ricardo_import_summary.json"

USER_AGENT = "SousChef-Ricardo-Pilot-Importer/0.1 (+Phase-0 research)"
REQUEST_TIMEOUT_SECONDS = 20.0
MAX_RETRIES = 2
REQUEST_DELAY_SECONDS = 1.0
RETRY_DELAY_SECONDS = 0.5

OUTPUT_FIELDS = (
    "recipe_id",
    "source",
    "source_url",
    "retrieved_at",
    "name",
    "description",
    "recipe_yield",
    "prep_time",
    "cook_time",
    "total_time",
    "recipe_category",
    "recipe_cuisine",
    "keywords",
    "ingredients",
    "aggregate_rating",
    "rating_count",
    "author",
    "date_published",
    "date_modified",
)
REQUIRED_FIELDS = ("recipe_id", "source", "source_url", "retrieved_at", "name")


class ImportFailure(Exception):
    """A recoverable failure for one recipe in the pilot batch."""


class JsonLdParser(HTMLParser):
    """Collect JSON-LD script contents without parsing unrelated page markup."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[str] = []
        self._parts: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {name.lower(): value for name, value in attrs}
        if (
            tag.lower() == "script"
            and (attributes.get("type") or "").lower() == "application/ld+json"
        ):
            self._parts = []

    def handle_data(self, data: str) -> None:
        if self._parts is not None:
            self._parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._parts is not None:
            self.blocks.append("".join(self._parts))
            self._parts = None


def utc_timestamp() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def nonempty_or_none(value: Any) -> Any:
    if value is None or value == "" or value == [] or value == {}:
        return None
    return value


def find_recipe_objects(value: Any) -> list[dict[str, Any]]:
    """Recursively find Schema.org Recipe objects in any JSON-LD shape."""
    recipes: list[dict[str, Any]] = []
    if isinstance(value, dict):
        object_type = value.get("@type")
        if object_type == "Recipe" or (
            isinstance(object_type, list) and "Recipe" in object_type
        ):
            recipes.append(value)
        for child in value.values():
            recipes.extend(find_recipe_objects(child))
    elif isinstance(value, list):
        for child in value:
            recipes.extend(find_recipe_objects(child))
    return recipes


def extract_recipe_from_html(html: str) -> dict[str, Any]:
    parser = JsonLdParser()
    parser.feed(html)

    recipes: list[dict[str, Any]] = []
    for block in parser.blocks:
        try:
            value = json.loads(block)
        except (json.JSONDecodeError, TypeError):
            continue
        recipes.extend(find_recipe_objects(value))

    if not recipes:
        raise ImportFailure("no valid JSON-LD Recipe object found")
    return recipes[0]


def extract_author(value: Any) -> str | None:
    if isinstance(value, str):
        return value or None
    if isinstance(value, dict):
        name = value.get("name")
        return name if isinstance(name, str) and name else None
    if isinstance(value, list):
        names = [name for item in value if (name := extract_author(item))]
        return ", ".join(names) if names else None
    return None


def extract_rating(recipe: dict[str, Any]) -> tuple[Any, Any]:
    rating = recipe.get("aggregateRating")
    if not isinstance(rating, dict):
        return None, None
    return nonempty_or_none(rating.get("ratingValue")), nonempty_or_none(
        rating.get("ratingCount")
    )


def build_output(
    recipe: dict[str, Any],
    pilot_row: dict[str, str],
    retrieved_at: str,
) -> dict[str, Any]:
    ingredients = recipe.get("recipeIngredient")
    if not isinstance(ingredients, list) or not ingredients:
        raise ImportFailure("recipeIngredient must be a nonempty array")
    if any(not isinstance(line, str) or not line for line in ingredients):
        raise ImportFailure("every recipeIngredient must be a nonempty string")

    rating, rating_count = extract_rating(recipe)
    output: dict[str, Any] = {
        "recipe_id": nonempty_or_none(pilot_row.get("recipe_id")),
        "source": nonempty_or_none(pilot_row.get("source")),
        "source_url": nonempty_or_none(pilot_row.get("url")),
        "retrieved_at": nonempty_or_none(retrieved_at),
        "name": nonempty_or_none(recipe.get("name")),
        "description": nonempty_or_none(recipe.get("description")),
        "recipe_yield": nonempty_or_none(recipe.get("recipeYield")),
        "prep_time": nonempty_or_none(recipe.get("prepTime")),
        "cook_time": nonempty_or_none(recipe.get("cookTime")),
        "total_time": nonempty_or_none(recipe.get("totalTime")),
        "recipe_category": nonempty_or_none(recipe.get("recipeCategory")),
        "recipe_cuisine": nonempty_or_none(recipe.get("recipeCuisine")),
        "keywords": nonempty_or_none(recipe.get("keywords")),
        "ingredients": ingredients.copy(),
        "aggregate_rating": rating,
        "rating_count": rating_count,
        "author": extract_author(recipe.get("author")),
        "date_published": nonempty_or_none(recipe.get("datePublished")),
        "date_modified": nonempty_or_none(recipe.get("dateModified")),
    }

    missing = [field for field in REQUIRED_FIELDS if output[field] is None]
    if missing:
        raise ImportFailure(f"missing required field(s): {', '.join(missing)}")
    return output


def fetch_html(
    url: str,
    *,
    timeout: float = REQUEST_TIMEOUT_SECONDS,
    max_retries: int = MAX_RETRIES,
    sleep: Callable[[float], None] = time.sleep,
) -> str:
    """Fetch one HTML page with bounded retries for transient transport errors."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    attempts = max_retries + 1
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                charset = response.headers.get_content_charset() or "utf-8"
                return response.read().decode(charset, errors="replace")
        except (TimeoutError, socket.timeout, urllib.error.URLError) as exc:
            if attempt == attempts - 1:
                raise ImportFailure(f"network request failed after {attempts} attempts: {exc}") from exc
            sleep(RETRY_DELAY_SECONDS)
    raise AssertionError("unreachable")


def read_pilot_rows(csv_path: Path = DEFAULT_CSV_PATH) -> list[dict[str, str]]:
    with csv_path.open(newline="", encoding="utf-8-sig") as csv_file:
        rows = list(csv.DictReader(csv_file))
    if len(rows) != 10:
        raise ValueError(f"pilot dataset must contain exactly 10 recipes; found {len(rows)}")
    return rows


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as output_file:
        json.dump(value, output_file, ensure_ascii=False, indent=2)
        output_file.write("\n")


def field_availability(outputs: Iterable[dict[str, Any]]) -> dict[str, int]:
    materialized = list(outputs)
    return {
        field: sum(item.get(field) is not None for item in materialized)
        for field in OUTPUT_FIELDS
    }


def run_batch(
    rows: list[dict[str, str]],
    load_recipe: Callable[[dict[str, str]], tuple[dict[str, Any], str]],
    *,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    summary_path: Path = DEFAULT_SUMMARY_PATH,
    run_timestamp: str | None = None,
    request_delay: float = REQUEST_DELAY_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    outputs: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    output_dir.mkdir(parents=True, exist_ok=True)

    for index, row in enumerate(rows):
        recipe_id = row.get("recipe_id") or "UNKNOWN"
        output_path = output_dir / f"{recipe_id}.json"
        try:
            recipe, retrieved_at = load_recipe(row)
            output = build_output(recipe, row, retrieved_at)
            write_json(output_path, output)
            outputs.append(output)
        except Exception as exc:  # batch boundary intentionally isolates each recipe
            if output_path.exists():
                output_path.unlink()
            failures.append({"recipe_id": recipe_id, "error": str(exc)})
        if request_delay and index < len(rows) - 1:
            sleep(request_delay)

    summary = {
        "run_timestamp": run_timestamp or utc_timestamp(),
        "total_requested": len(rows),
        "total_successful": len(outputs),
        "total_failed": len(failures),
        "successful_recipe_ids": [item["recipe_id"] for item in outputs],
        "failed_recipes": failures,
        "field_availability": field_availability(outputs),
    }
    write_json(summary_path, summary)
    return summary


def run_live() -> dict[str, Any]:
    rows = read_pilot_rows()

    def load(row: dict[str, str]) -> tuple[dict[str, Any], str]:
        retrieved_at = utc_timestamp()
        return extract_recipe_from_html(fetch_html(row["url"])), retrieved_at

    return run_batch(rows, load)


def run_sample(
    *,
    sample_path: Path = DEFAULT_SAMPLE_PATH,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    summary_path: Path = DEFAULT_SUMMARY_PATH,
) -> dict[str, Any]:
    with sample_path.open(encoding="utf-8") as sample_file:
        sample = json.load(sample_file)
    source_url = sample.get("source_url")
    retrieval_date = sample.get("retrieval_date")
    recipe = sample.get("recipe")
    if not isinstance(recipe, dict):
        raise ImportFailure("offline sample does not contain a Recipe object")
    if not isinstance(source_url, str) or not isinstance(retrieval_date, str):
        raise ImportFailure("offline sample lacks source metadata")

    row = {"recipe_id": "RICARDO_0002", "source": "RICARDO", "url": source_url}
    retrieved_at = f"{retrieval_date}T00:00:00Z"
    return run_batch(
        [row],
        lambda _row: (recipe, retrieved_at),
        output_dir=output_dir,
        summary_path=summary_path,
        run_timestamp=retrieved_at,
        request_delay=0,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sample-only",
        action="store_true",
        help="import only the saved P0.3 sample without network access",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    summary = run_sample() if args.sample_only else run_live()
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["total_failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
