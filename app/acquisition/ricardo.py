"""Fixture-only Ricardo recipe acquisition adapter."""

from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from app.acquisition import recipe_structured_data
from app.acquisition.errors import (
    AcquisitionError,
    AcquisitionErrorCode,
    AcquisitionErrorStage,
)
from app.acquisition.models import (
    AcquisitionRequest,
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


ADAPTER_NAME = "ricardo_recipe"
SUPPORTED_HOSTS = frozenset({"ricardocuisine.com", "www.ricardocuisine.com"})


@dataclass
class _FallbackEvidence:
    canonical_url: str | None = None
    source_recipe_id: str | None = None
    language: str | None = None
    title: str | None = None
    ingredients: list[str] = field(default_factory=list)
    yield_text: str | None = None
    prep_time_text: str | None = None
    cook_time_text: str | None = None
    category_text: str | None = None
    has_recipe_evidence: bool = False


class _RicardoFallbackParser(HTMLParser):
    """Read only reviewed Ricardo fixture markers and ordinary metadata."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.evidence = _FallbackEvidence()
        self._active_field: str | None = None
        self._active_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {name.lower(): value for name, value in attrs}
        if tag.lower() == "html" and self.evidence.language is None:
            self.evidence.language = _text(attributes.get("lang"))

        if tag.lower() == "link":
            rel = (attributes.get("rel") or "").casefold().split()
            if "canonical" in rel and self.evidence.canonical_url is None:
                self.evidence.canonical_url = _normalize_url(attributes.get("href"))
            return

        if tag.lower() == "meta":
            name = (attributes.get("name") or attributes.get("property") or "").casefold()
            content = _text(attributes.get("content"))
            if content is None:
                return
            if name == "ricardo:recipe-id":
                self.evidence.source_recipe_id = content
                self.evidence.has_recipe_evidence = True
            elif name in {"og:title", "ricardo:title"}:
                self.evidence.title = self.evidence.title or content
                self.evidence.has_recipe_evidence = True
            elif name == "ricardo:yield":
                self.evidence.yield_text = content
            elif name == "ricardo:prep-time":
                self.evidence.prep_time_text = content
            elif name == "ricardo:cook-time":
                self.evidence.cook_time_text = content
            elif name == "ricardo:category":
                self.evidence.category_text = content
            return

        field_name = attributes.get("data-ricardo-field")
        if field_name in {
            "title",
            "ingredient",
            "yield",
            "prep-time",
            "cook-time",
            "category",
        }:
            self._active_field = field_name
            self._active_parts = []
            self.evidence.has_recipe_evidence = True

    def handle_data(self, data: str) -> None:
        if self._active_field is not None:
            self._active_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self._active_field is None:
            return
        value = _text("".join(self._active_parts))
        field_name = self._active_field
        self._active_field = None
        self._active_parts = []
        if value is None:
            return
        if field_name == "title":
            self.evidence.title = self.evidence.title or value
        elif field_name == "ingredient":
            self.evidence.ingredients.append(value)
        elif field_name == "yield":
            self.evidence.yield_text = self.evidence.yield_text or value
        elif field_name == "prep-time":
            self.evidence.prep_time_text = self.evidence.prep_time_text or value
        elif field_name == "cook-time":
            self.evidence.cook_time_text = self.evidence.cook_time_text or value
        elif field_name == "category":
            self.evidence.category_text = self.evidence.category_text or value


class RicardoRecipeAdapter:
    """Acquire Ricardo recipe evidence from explicitly supplied local fixtures."""

    source_name = "ricardo"
    adapter_version = "1"
    supported_source_types = frozenset({AcquisitionSourceType.RECIPE})

    async def acquire(self, request: AcquisitionRequest) -> AcquisitionResult:
        request_id = request.request_id or canonical_payload_hash(
            {
                "source_type": request.source_type,
                "source_name": request.source_name,
                "source_url": request.source_url,
                "execution_mode": request.execution_mode,
                "fixture_path": request.fixture_path,
            }
        )

        if request.source_type is not AcquisitionSourceType.RECIPE:
            return self._request_error(
                request,
                request_id,
                AcquisitionStatus.UNSUPPORTED,
                "Ricardo adapter supports recipe acquisition only",
            )
        if request.source_name.casefold() != self.source_name:
            return self._request_error(
                request,
                request_id,
                AcquisitionStatus.INVALID_SOURCE,
                "request source name is not ricardo",
            )
        if not _is_approved_ricardo_recipe_url(request.source_url):
            return self._request_error(
                request,
                request_id,
                AcquisitionStatus.INVALID_SOURCE,
                "source URL is not an approved Ricardo recipe URL",
            )
        if request.execution_mode is ExecutionMode.LIVE:
            return AcquisitionResult(
                request_id=request_id,
                source_type=request.source_type,
                source_name=self.source_name,
                source_url=request.source_url,
                execution_mode=request.execution_mode,
                status=AcquisitionStatus.BLOCKED_BY_SOURCE,
                errors=(
                    _error(
                        AcquisitionErrorCode.SOURCE_BLOCKED,
                        AcquisitionErrorStage.REQUEST_VALIDATION,
                        "LIVE Ricardo acquisition is not approved for P2.3",
                    ),
                ),
            )
        if request.execution_mode is not ExecutionMode.FIXTURE:
            return self._request_error(
                request,
                request_id,
                AcquisitionStatus.UNSUPPORTED,
                "execution mode is not supported",
            )

        fixture_reference, fixture_file = _resolve_fixture(request.fixture_path)
        if fixture_reference is None or fixture_file is None:
            return self._request_error(
                request,
                request_id,
                AcquisitionStatus.INVALID_RESPONSE,
                "fixture path is missing or unsafe",
            )
        if not fixture_file.exists() or not fixture_file.is_file():
            return self._request_error(
                request,
                request_id,
                AcquisitionStatus.NOT_FOUND,
                "fixture file was not found",
            )

        try:
            content = fixture_file.read_bytes()
        except OSError:
            return self._request_error(
                request,
                request_id,
                AcquisitionStatus.INVALID_RESPONSE,
                "fixture file could not be read",
            )

        generic = recipe_structured_data.extract_recipe_structured_data(
            content,
            source_url=request.source_url,
        )
        fallback = _parse_fallback(content)
        content_hash = raw_content_hash(content)

        if generic.payload is not None and generic.status in {
            AcquisitionStatus.SUCCESS,
            AcquisitionStatus.PARTIAL,
        }:
            return self._from_generic(
                request=request,
                request_id=request_id,
                generic=generic,
                fallback=fallback,
                fixture_reference=fixture_reference,
                content_hash=content_hash,
            )

        fallback_result = self._from_fallback(
            request=request,
            request_id=request_id,
            generic=generic,
            fallback=fallback,
            fixture_reference=fixture_reference,
            content=content,
            content_hash=content_hash,
        )
        if fallback_result is not None:
            return fallback_result

        if generic.status is AcquisitionStatus.INVALID_RESPONSE:
            return self._fixture_error(
                request,
                request_id,
                AcquisitionStatus.INVALID_RESPONSE,
                content_hash,
                fixture_reference,
                "fixture structured data could not be decoded",
                AcquisitionErrorCode.DECODE_FAILED,
                AcquisitionErrorStage.DECODE,
            )
        if generic.status is AcquisitionStatus.EXTRACTION_FAILED:
            return self._fixture_error(
                request,
                request_id,
                AcquisitionStatus.EXTRACTION_FAILED,
                content_hash,
                fixture_reference,
                generic.errors[0].message
                if generic.errors
                else "required Recipe fields could not be extracted",
                AcquisitionErrorCode.EXTRACTION_FAILED,
                AcquisitionErrorStage.EXTRACTION,
                warnings=generic.warnings,
            )
        return self._fixture_error(
            request,
            request_id,
            AcquisitionStatus.UNSUPPORTED,
            content_hash,
            fixture_reference,
            "supported Ricardo recipe evidence was not found",
            AcquisitionErrorCode.STRUCTURED_DATA_NOT_FOUND,
            AcquisitionErrorStage.STRUCTURED_DATA_DISCOVERY,
        )

    def _from_generic(
        self,
        *,
        request: AcquisitionRequest,
        request_id: str,
        generic: AcquisitionResult,
        fallback: _FallbackEvidence,
        fixture_reference: str,
        content_hash: str,
    ) -> AcquisitionResult:
        assert isinstance(generic.payload, RecipePayload)
        recipe_url = generic.payload.canonical_url
        if (
            fallback.canonical_url is not None
            and _normalize_url(recipe_url) == _normalize_url(request.source_url)
        ):
            recipe_url = None
        explicit_id = generic.payload.source_recipe_id
        if recipe_url is None and explicit_id == generic.payload.canonical_url:
            explicit_id = None
        canonical_url, warnings = _select_canonical_url(
            recipe_url=recipe_url,
            fallback_url=fallback.canonical_url,
            request_url=request.source_url,
        )
        source_recipe_id = _source_recipe_id(
            explicit_id=explicit_id,
            canonical_url=canonical_url,
            fallback_id=fallback.source_recipe_id,
            content_hash=content_hash,
        )
        payload = generic.payload.model_copy(
            update={
                "source_recipe_id": source_recipe_id,
                "canonical_url": canonical_url,
                "source_language": generic.payload.source_language or fallback.language,
            }
        )
        return self._success_result(
            request=request,
            request_id=request_id,
            status=generic.status,
            content_type=generic.content_type,
            content_hash=content_hash,
            structure_hash=generic.structure_hash,
            payload=payload,
            fixture_reference=fixture_reference,
            warnings=tuple(generic.warnings) + tuple(warnings),
        )

    def _from_fallback(
        self,
        *,
        request: AcquisitionRequest,
        request_id: str,
        generic: AcquisitionResult,
        fallback: _FallbackEvidence,
        fixture_reference: str,
        content: bytes,
        content_hash: str,
    ) -> AcquisitionResult | None:
        if not fallback.has_recipe_evidence:
            return None
        if fallback.title is None:
            return self._fixture_error(
                request,
                request_id,
                AcquisitionStatus.EXTRACTION_FAILED,
                content_hash,
                fixture_reference,
                "Recipe title is missing",
                AcquisitionErrorCode.EXTRACTION_FAILED,
                AcquisitionErrorStage.EXTRACTION,
                warnings=generic.warnings,
            )
        if not fallback.ingredients:
            return self._fixture_error(
                request,
                request_id,
                AcquisitionStatus.EXTRACTION_FAILED,
                content_hash,
                fixture_reference,
                "recipeIngredient must contain at least one string",
                AcquisitionErrorCode.EXTRACTION_FAILED,
                AcquisitionErrorStage.EXTRACTION,
                warnings=generic.warnings,
            )

        canonical_url, warnings = _select_canonical_url(
            recipe_url=None,
            fallback_url=fallback.canonical_url,
            request_url=request.source_url,
        )
        payload = RecipePayload(
            source_recipe_id=_source_recipe_id(
                explicit_id=None,
                canonical_url=canonical_url,
                fallback_id=fallback.source_recipe_id,
                content_hash=content_hash,
            ),
            canonical_url=canonical_url,
            title=fallback.title,
            recipe_ingredients=tuple(fallback.ingredients),
            yield_text=fallback.yield_text,
            prep_time_text=fallback.prep_time_text,
            cook_time_text=fallback.cook_time_text,
            category_text=fallback.category_text,
            structured_data_type=None,
            source_language=fallback.language,
        )
        return self._success_result(
            request=request,
            request_id=request_id,
            status=AcquisitionStatus.SUCCESS,
            content_type="text/html",
            content_hash=content_hash,
            structure_hash=json_structure_hash(
                {
                    "title": fallback.title,
                    "ingredients": fallback.ingredients,
                    "canonical_url": canonical_url,
                }
            ),
            payload=payload,
            fixture_reference=fixture_reference,
            warnings=tuple(generic.warnings) + tuple(warnings),
        )

    def _success_result(
        self,
        *,
        request: AcquisitionRequest,
        request_id: str,
        status: AcquisitionStatus,
        content_type: str | None,
        content_hash: str,
        structure_hash: str | None,
        payload: RecipePayload,
        fixture_reference: str,
        warnings: tuple[str, ...],
    ) -> AcquisitionResult:
        provenance = Provenance(
            source_name=self.source_name,
            source_url=request.source_url,
            source_type=AcquisitionSourceType.RECIPE,
            adapter_name=ADAPTER_NAME,
            adapter_version=self.adapter_version,
            content_hash=content_hash,
            fixture_or_snapshot_reference=fixture_reference,
        )
        return AcquisitionResult(
            request_id=request_id,
            source_type=AcquisitionSourceType.RECIPE,
            source_name=self.source_name,
            source_url=request.source_url,
            execution_mode=request.execution_mode,
            status=status,
            content_type=content_type,
            payload=payload,
            raw_snapshot_reference=fixture_reference,
            content_hash=content_hash,
            structure_hash=structure_hash,
            warnings=warnings,
            provenance=provenance,
        )

    def _fixture_error(
        self,
        request: AcquisitionRequest,
        request_id: str,
        status: AcquisitionStatus,
        content_hash: str,
        fixture_reference: str,
        message: str,
        code: AcquisitionErrorCode,
        stage: AcquisitionErrorStage,
        *,
        warnings: tuple[str, ...] = (),
    ) -> AcquisitionResult:
        return AcquisitionResult(
            request_id=request_id,
            source_type=request.source_type,
            source_name=self.source_name,
            source_url=request.source_url,
            execution_mode=request.execution_mode,
            status=status,
            content_hash=content_hash,
            raw_snapshot_reference=fixture_reference,
            warnings=warnings,
            errors=(_error(code, stage, message),),
            provenance=Provenance(
                source_name=self.source_name,
                source_url=request.source_url,
                source_type=AcquisitionSourceType.RECIPE,
                adapter_name=ADAPTER_NAME,
                adapter_version=self.adapter_version,
                content_hash=content_hash,
                fixture_or_snapshot_reference=fixture_reference,
            ),
        )

    def _request_error(
        self,
        request: AcquisitionRequest,
        request_id: str,
        status: AcquisitionStatus,
        message: str,
    ) -> AcquisitionResult:
        return AcquisitionResult(
            request_id=request_id,
            source_type=request.source_type,
            source_name=request.source_name,
            source_url=request.source_url,
            execution_mode=request.execution_mode,
            status=status,
            errors=(
                _error(
                    AcquisitionErrorCode.INVALID_REQUEST,
                    AcquisitionErrorStage.REQUEST_VALIDATION,
                    message,
                ),
            ),
        )


def _parse_fallback(content: bytes) -> _FallbackEvidence:
    text = content.decode("utf-8", errors="replace")
    parser = _RicardoFallbackParser()
    parser.feed(text)
    return parser.evidence


def _resolve_fixture(value: str | None) -> tuple[str | None, Path | None]:
    if value is None or "\\" in value:
        return None, None
    path = PurePosixPath(value)
    if not value or path.is_absolute() or ".." in path.parts or ":" in path.parts[0]:
        return None, None
    root = Path(__file__).resolve().parents[2]
    fixture_file = (root / Path(*path.parts)).resolve()
    if root.resolve() not in fixture_file.parents:
        return None, None
    return path.as_posix(), fixture_file


def _select_canonical_url(
    *,
    recipe_url: str | None,
    fallback_url: str | None,
    request_url: str,
) -> tuple[str, list[str]]:
    warnings: list[str] = []
    for candidate in (recipe_url, fallback_url, request_url):
        normalized = _normalize_url(candidate)
        if normalized is None:
            continue
        if _is_approved_ricardo_recipe_url(normalized):
            return normalized, warnings
        warnings.append("non-Ricardo canonical URL ignored")
    return request_url, warnings


def _source_recipe_id(
    *,
    explicit_id: str | None,
    canonical_url: str | None,
    fallback_id: str | None,
    content_hash: str,
) -> str:
    for candidate in (explicit_id, fallback_id):
        value = _text(candidate)
        if value is not None and not value.startswith("recipe:"):
            parsed = urlsplit(value)
            if parsed.scheme and not _is_approved_ricardo_recipe_url(value):
                continue
            return value
    if canonical_url is not None:
        return canonical_url
    return f"ricardo:{content_hash[:24]}"


def _is_approved_ricardo_recipe_url(value: str) -> bool:
    normalized = _normalize_url(value)
    if normalized is None:
        return False
    parsed = urlsplit(normalized)
    if parsed.hostname not in SUPPORTED_HOSTS:
        return False
    return parsed.path.startswith(("/en/recipes/", "/fr/recettes/"))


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


def _text(value: Any) -> str | None:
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
