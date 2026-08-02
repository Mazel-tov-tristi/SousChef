"""Generic fixture-only extraction of schema.org Recipe JSON-LD."""

from __future__ import annotations

from dataclasses import dataclass
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from pydantic import ValidationError

from app.acquisition.errors import (
    AcquisitionError,
    AcquisitionErrorCode,
    AcquisitionErrorStage,
)
from app.acquisition.models import (
    AcquisitionResult,
    AcquisitionSourceType,
    AcquisitionStatus,
    ExecutionMode,
    Provenance,
    RecipePayload,
)
from app.acquisition.serialization import (
    canonical_payload_hash,
    json_structure_hash,
    raw_content_hash,
)


ADAPTER_NAME = "generic_recipe_structured_data"
ADAPTER_VERSION = "1"
DEFAULT_SOURCE_URL = "https://example.com/souschef/fixture-recipe"
RECIPE_TYPES = {
    "Recipe",
    "https://schema.org/Recipe",
    "http://schema.org/Recipe",
}


class _JsonLdHTMLParser(HTMLParser):
    """Collect JSON-LD script text and document language evidence."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[str] = []
        self.language: str | None = None
        self._parts: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {name.lower(): value for name, value in attrs}
        if tag.lower() == "html" and self.language is None:
            language = attributes.get("lang")
            if language is not None and language.strip():
                self.language = language.strip()
        if tag.lower() != "script":
            return
        script_type = (attributes.get("type") or "").split(";", 1)[0].strip().lower()
        if script_type == "application/ld+json":
            self._parts = []

    def handle_data(self, data: str) -> None:
        if self._parts is not None:
            self._parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._parts is not None:
            self.blocks.append("".join(self._parts))
            self._parts = None


@dataclass(frozen=True)
class _Candidate:
    recipe: dict[str, Any]
    order: int
    structured_data_type: str
    language: str | None


@dataclass(frozen=True)
class _ParsedInput:
    values: tuple[Any, ...]
    language: str | None
    malformed_blocks: int
    content_type: str
    raw_json_input: bool
    contains_json_ld: bool


def extract_recipe_structured_data(
    source: str | bytes,
    *,
    source_url: str | None = None,
) -> AcquisitionResult:
    """Extract a schema.org Recipe payload from supplied HTML or JSON-LD content."""
    source_text = source.decode("utf-8", errors="replace") if isinstance(source, bytes) else source
    result_source_url = _normalize_url(source_url) or DEFAULT_SOURCE_URL
    request_id = canonical_payload_hash(
        {
            "adapter": ADAPTER_NAME,
            "source_url": result_source_url,
            "source": source_text,
        }
    )
    content_hash = raw_content_hash(source if isinstance(source, bytes) else source_text)

    parsed = _parse_source(source_text)
    warnings: list[str] = []
    if parsed.malformed_blocks:
        warnings.append("malformed JSON-LD block ignored")

    if not parsed.values:
        if not parsed.contains_json_ld:
            return _result(
                request_id=request_id,
                source_url=result_source_url,
                status=AcquisitionStatus.UNSUPPORTED,
                content_type=parsed.content_type,
                content_hash=content_hash,
                warnings=warnings,
                error=_error(
                    AcquisitionErrorCode.STRUCTURED_DATA_NOT_FOUND,
                    AcquisitionErrorStage.STRUCTURED_DATA_DISCOVERY,
                    "supported Recipe structured data was not found",
                ),
            )
        return _result(
            request_id=request_id,
            source_url=result_source_url,
            status=AcquisitionStatus.INVALID_RESPONSE,
            content_type=parsed.content_type,
            content_hash=content_hash,
            warnings=warnings,
            error=_error(
                AcquisitionErrorCode.DECODE_FAILED,
                AcquisitionErrorStage.DECODE,
                "structured data content could not be decoded",
            ),
        )

    candidates = _find_recipe_candidates(parsed.values, parsed.language)
    if not candidates:
        status = (
            AcquisitionStatus.INVALID_RESPONSE
            if parsed.contains_json_ld and parsed.malformed_blocks and not any(parsed.values)
            else AcquisitionStatus.UNSUPPORTED
        )
        return _result(
            request_id=request_id,
            source_url=result_source_url,
            status=status,
            content_type=parsed.content_type,
            content_hash=content_hash,
            warnings=warnings,
            error=_error(
                AcquisitionErrorCode.STRUCTURED_DATA_NOT_FOUND,
                AcquisitionErrorStage.STRUCTURED_DATA_DISCOVERY,
                "supported Recipe structured data was not found",
            ),
        )

    candidate = _select_candidate(candidates, source_url=source_url)
    payload, field_warnings, field_errors = _build_payload(candidate, source_url)
    warnings.extend(field_warnings)

    if payload is None:
        return _result(
            request_id=request_id,
            source_url=result_source_url,
            status=AcquisitionStatus.EXTRACTION_FAILED,
            content_type=parsed.content_type,
            content_hash=content_hash,
            warnings=warnings,
            error=_error(
                AcquisitionErrorCode.EXTRACTION_FAILED,
                AcquisitionErrorStage.EXTRACTION,
                "; ".join(field_errors) or "required Recipe fields could not be extracted",
            ),
        )

    status = AcquisitionStatus.PARTIAL if field_warnings else AcquisitionStatus.SUCCESS
    structure_hash = json_structure_hash(candidate.recipe)
    provenance = Provenance(
        source_name=ADAPTER_NAME,
        source_url=result_source_url,
        source_type=AcquisitionSourceType.RECIPE,
        adapter_name=ADAPTER_NAME,
        adapter_version=ADAPTER_VERSION,
        content_hash=content_hash,
    )
    return _result(
        request_id=request_id,
        source_url=result_source_url,
        status=status,
        content_type=parsed.content_type,
        content_hash=content_hash,
        structure_hash=structure_hash,
        payload=payload,
        warnings=warnings,
        provenance=provenance,
    )


def extract_recipe_structured_data_from_file(
    fixture_path: str | Path,
    *,
    source_url: str | None = None,
) -> AcquisitionResult:
    """Read explicitly supplied local fixture content and extract Recipe JSON-LD."""
    path = Path(fixture_path)
    return extract_recipe_structured_data(path.read_bytes(), source_url=source_url)


def _parse_source(source: str) -> _ParsedInput:
    try:
        return _ParsedInput(
            values=(json.loads(unescape(source)),),
            language=None,
            malformed_blocks=0,
            content_type="application/ld+json",
            raw_json_input=True,
            contains_json_ld=True,
        )
    except json.JSONDecodeError:
        pass

    if "<" not in source or ">" not in source:
        return _ParsedInput(
            values=(),
            language=None,
            malformed_blocks=1,
            content_type="application/ld+json",
            raw_json_input=True,
            contains_json_ld=True,
        )

    parser = _JsonLdHTMLParser()
    parser.feed(source)
    values: list[Any] = []
    malformed_blocks = 0
    for block in parser.blocks:
        try:
            values.append(json.loads(unescape(block)))
        except json.JSONDecodeError:
            malformed_blocks += 1
    return _ParsedInput(
        values=tuple(values),
        language=parser.language,
        malformed_blocks=malformed_blocks,
        content_type="text/html",
        raw_json_input=False,
        contains_json_ld=bool(parser.blocks),
    )


def _find_recipe_candidates(values: tuple[Any, ...], language: str | None) -> list[_Candidate]:
    candidates: list[_Candidate] = []

    def visit(value: Any, inherited_language: str | None) -> None:
        if isinstance(value, dict):
            active_language = _string_or_none(value.get("inLanguage")) or inherited_language
            recipe_type = _recognized_recipe_type(value.get("@type"))
            if recipe_type is not None:
                candidates.append(
                    _Candidate(
                        recipe=value,
                        order=len(candidates),
                        structured_data_type=recipe_type,
                        language=active_language,
                    )
                )
            for child in value.values():
                visit(child, active_language)
        elif isinstance(value, list):
            for child in value:
                visit(child, inherited_language)

    for item in values:
        visit(item, language)
    return candidates


def _recognized_recipe_type(value: Any) -> str | None:
    if isinstance(value, str):
        return value if value in RECIPE_TYPES else None
    if isinstance(value, list):
        for item in value:
            if isinstance(item, str) and item in RECIPE_TYPES:
                return item
    return None


def _select_candidate(candidates: list[_Candidate], *, source_url: str | None) -> _Candidate:
    normalized_source_url = _normalize_url(source_url)

    def score(candidate: _Candidate) -> tuple[int, int, int]:
        canonical_url = _recipe_url(candidate.recipe)
        url_match = int(
            normalized_source_url is not None
            and canonical_url is not None
            and canonical_url == normalized_source_url
        )
        return (url_match, _completeness(candidate.recipe), -candidate.order)

    return max(candidates, key=score)


def _completeness(recipe: dict[str, Any]) -> int:
    ingredients, _, _ = _extract_ingredients(recipe.get("recipeIngredient"))
    fields = (
        _title(recipe),
        ingredients,
        _recipe_url(recipe),
        _string_or_none(recipe.get("@id")),
        _text_value(recipe.get("recipeYield")),
        _text_value(recipe.get("prepTime")),
        _text_value(recipe.get("cookTime")),
        _text_value(recipe.get("recipeCategory")),
        _string_or_none(recipe.get("inLanguage")),
    )
    return sum(1 for field in fields if field)


def _build_payload(
    candidate: _Candidate,
    source_url: str | None,
) -> tuple[RecipePayload | None, list[str], list[str]]:
    recipe = candidate.recipe
    warnings: list[str] = []
    errors: list[str] = []

    title = _title(recipe)
    if title is None:
        errors.append("Recipe title is missing")

    ingredients, ingredient_warnings, ingredient_error = _extract_ingredients(
        recipe.get("recipeIngredient")
    )
    warnings.extend(ingredient_warnings)
    if ingredient_error is not None:
        errors.append(ingredient_error)

    canonical_url = _recipe_url(recipe) or _normalize_url(source_url)
    source_recipe_id = _source_recipe_id(recipe, canonical_url)
    payload_language = _string_or_none(recipe.get("inLanguage")) or candidate.language

    try:
        payload = RecipePayload(
            source_recipe_id=source_recipe_id,
            canonical_url=canonical_url,
            title=title,
            recipe_ingredients=tuple(ingredients) if ingredients else None,
            yield_text=_text_value(recipe.get("recipeYield")),
            prep_time_text=_text_value(recipe.get("prepTime")),
            cook_time_text=_text_value(recipe.get("cookTime")),
            category_text=_text_value(recipe.get("recipeCategory")),
            structured_data_type=candidate.structured_data_type,
            source_language=payload_language,
        )
    except ValidationError:
        errors.append("Recipe URL evidence is invalid")
        payload = None

    if errors:
        return None, warnings, errors
    return payload, warnings, errors


def _title(recipe: dict[str, Any]) -> str | None:
    return _string_or_none(recipe.get("name")) or _string_or_none(recipe.get("headline"))


def _extract_ingredients(value: Any) -> tuple[list[str], list[str], str | None]:
    if not isinstance(value, list):
        return [], [], "recipeIngredient must be a nonempty array"
    ingredients: list[str] = []
    warnings: list[str] = []
    for item in value:
        if not isinstance(item, str):
            warnings.append("non-string recipeIngredient entry ignored")
            continue
        trimmed = item.strip()
        if not trimmed:
            warnings.append("empty recipeIngredient entry ignored")
            continue
        ingredients.append(trimmed)
    if not ingredients:
        return ingredients, warnings, "recipeIngredient must contain at least one string"
    return ingredients, warnings, None


def _source_recipe_id(recipe: dict[str, Any], canonical_url: str | None) -> str:
    explicit_id = _string_or_none(recipe.get("@id"))
    if explicit_id is not None:
        return explicit_id
    if canonical_url is not None:
        return canonical_url
    return f"recipe:{canonical_payload_hash(recipe)[:24]}"


def _recipe_url(recipe: dict[str, Any]) -> str | None:
    return _url_from_value(recipe.get("url")) or _url_from_value(
        recipe.get("mainEntityOfPage")
    )


def _url_from_value(value: Any) -> str | None:
    if isinstance(value, str):
        return _normalize_url(value)
    if isinstance(value, dict):
        return _url_from_value(value.get("@id")) or _url_from_value(value.get("url"))
    return None


def _normalize_url(value: str | None) -> str | None:
    if value is None:
        return None
    trimmed = value.strip()
    if not trimmed:
        return None
    parsed = urlsplit(trimmed)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        return None
    if parsed.username is not None or parsed.password is not None:
        return None
    scheme = parsed.scheme.lower()
    hostname = parsed.hostname.lower()
    port = parsed.port
    if port is None or (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        netloc = hostname
    else:
        netloc = f"{hostname}:{port}"
    return urlunsplit((scheme, netloc, parsed.path or "", parsed.query, ""))


def _text_value(value: Any) -> str | None:
    if isinstance(value, str):
        return _string_or_none(value)
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, list):
        if not value:
            return None
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return None


def _string_or_none(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    trimmed = value.strip()
    return trimmed or None


def _error(
    code: AcquisitionErrorCode,
    stage: AcquisitionErrorStage,
    message: str,
) -> AcquisitionError:
    return AcquisitionError(code=code, stage=stage, message=message, retryable=False)


def _result(
    *,
    request_id: str,
    source_url: str,
    status: AcquisitionStatus,
    content_type: str,
    content_hash: str,
    warnings: list[str],
    error: AcquisitionError | None = None,
    structure_hash: str | None = None,
    payload: RecipePayload | None = None,
    provenance: Provenance | None = None,
) -> AcquisitionResult:
    return AcquisitionResult(
        request_id=request_id,
        source_type=AcquisitionSourceType.RECIPE,
        source_name=ADAPTER_NAME,
        source_url=source_url,
        execution_mode=ExecutionMode.FIXTURE,
        status=status,
        content_type=content_type,
        payload=payload,
        content_hash=content_hash,
        structure_hash=structure_hash,
        warnings=tuple(warnings),
        errors=(error,) if error is not None else (),
        provenance=provenance,
    )
