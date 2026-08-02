from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
import json
import logging
import socket
from typing import Any
import urllib.request

from pydantic import ValidationError
import pytest

from app.acquisition import (
    AcquisitionRequest,
    AcquisitionResult,
    AcquisitionSourceType,
    AcquisitionStatus,
    AdapterRegistry,
    BoundedHttpPolicy,
    ExecutionMode,
    RecipePayload,
    enforce_acquisition_policy,
)
from app.acquisition.policy import AcquisitionCacheMode
from app.structured_logging import (
    StructuredJsonFormatter,
    acquisition_request_log_context,
    acquisition_result_log_context,
    redact_log_context,
    structured_log_event,
)


NOW = datetime(2026, 8, 2, 12, tzinfo=UTC)


def fixture_request(**updates: Any) -> AcquisitionRequest:
    values: dict[str, Any] = {
        "source_type": AcquisitionSourceType.RECIPE,
        "source_name": "example",
        "source_url": "https://example.com/recipes/1",
        "execution_mode": ExecutionMode.FIXTURE,
        "fixture_path": "scripts/tests/fixtures/acquisition/recipes/example.html",
    }
    values.update(updates)
    return AcquisitionRequest(**values)


def live_request() -> AcquisitionRequest:
    return fixture_request(execution_mode=ExecutionMode.LIVE, fixture_path=None)


def test_default_http_policy_is_bounded_and_deterministic() -> None:
    policy = BoundedHttpPolicy()
    assert policy.live_network_acquisition_approved is False
    assert policy.timeout_seconds == Decimal("5.0")
    assert policy.max_retries == 1
    assert policy.minimum_interval_seconds == Decimal("2")
    assert policy.retry_delay_seconds(1) == Decimal("0.25")
    assert policy.retry_delay_seconds(2) is None
    assert policy.should_retry_status(429)
    assert not policy.should_retry_status(404)


def test_http_policy_rejects_unbounded_or_unsafe_contracts() -> None:
    with pytest.raises(ValidationError):
        BoundedHttpPolicy(timeout_seconds=Decimal("60"))
    with pytest.raises(ValidationError):
        BoundedHttpPolicy(max_retries=10)
    with pytest.raises(ValidationError):
        BoundedHttpPolicy(rate_limit_per_minute=0)
    with pytest.raises(ValidationError):
        BoundedHttpPolicy(allowed_methods=("POST",))
    with pytest.raises(ValidationError):
        BoundedHttpPolicy(retry_http_statuses=(404,))


def test_cache_policy_requires_explicit_ttl_only_when_enabled() -> None:
    disabled = BoundedHttpPolicy(cache_mode=AcquisitionCacheMode.DISABLED)
    enabled = BoundedHttpPolicy(
        cache_mode=AcquisitionCacheMode.READ_ONLY,
        cache_ttl_seconds=300,
    )
    assert disabled.cache_ttl_seconds is None
    assert enabled.cache_ttl_seconds == 300
    with pytest.raises(ValidationError):
        BoundedHttpPolicy(cache_mode=AcquisitionCacheMode.READ_WRITE)
    with pytest.raises(ValidationError):
        BoundedHttpPolicy(
            cache_mode=AcquisitionCacheMode.DISABLED,
            cache_ttl_seconds=300,
        )


def test_unapproved_live_policy_returns_controlled_denial_without_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def deny(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("network access attempted")

    monkeypatch.setattr(urllib.request, "urlopen", deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    result = enforce_acquisition_policy(live_request())
    assert result is not None
    assert result.status is AcquisitionStatus.BLOCKED_BY_SOURCE
    assert result.errors[0].code == "SOURCE_BLOCKED"
    assert result.errors[0].details == {
        "network_policy": "LIVE_NETWORK_ACQUISITION_NOT_APPROVED",
        "retryable_when_approved": False,
    }


def test_fixture_mode_is_allowed_by_shared_policy() -> None:
    assert enforce_acquisition_policy(fixture_request()) is None


@pytest.mark.anyio
async def test_registry_blocks_unapproved_live_before_adapter_execution() -> None:
    class UnexpectedLiveAdapter:
        source_name = "example"
        adapter_version = "1"
        supported_source_types = frozenset({AcquisitionSourceType.RECIPE})

        async def acquire(self, request: AcquisitionRequest) -> AcquisitionResult:
            raise AssertionError("adapter should not receive unapproved live request")

    result = await AdapterRegistry([UnexpectedLiveAdapter()]).acquire(live_request())
    assert result.status is AcquisitionStatus.BLOCKED_BY_SOURCE
    assert result.payload is None


def test_redaction_omits_secrets_cookies_and_body_payloads() -> None:
    context = {
        "authorization": "Bearer abc",
        "headers": {"Cookie": "session=abc", "accept": "application/json"},
        "raw_body": "<html>secret</html>",
        "safe": ["ok", {"token": "abc", "store": "maxi"}],
        "note": "Authorization: Bearer abc",
    }
    assert redact_log_context(context) == {
        "headers": {"accept": "application/json"},
        "safe": ["ok", {"store": "maxi"}],
        "note": "[REDACTED]",
    }


def test_structured_log_event_has_stable_machine_readable_fields() -> None:
    event = structured_log_event(
        event="acquisition.request.denied",
        component="acquisition",
        level="WARNING",
        timestamp=NOW,
        context={"request_id": "abc", "cookie": "secret"},
    )
    assert event == {
        "schema_version": 1,
        "level": "WARNING",
        "event": "acquisition.request.denied",
        "component": "acquisition",
        "context": {"request_id": "abc"},
        "timestamp": NOW,
    }


def test_json_formatter_emits_canonical_json_without_sensitive_context() -> None:
    formatter = StructuredJsonFormatter()
    record = logging.LogRecord(
        name="souschef.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="fallback.event",
        args=(),
        exc_info=None,
    )
    record.created = NOW.timestamp()
    record.event = "application.started"
    record.component = "api"
    record.context = {"api_version": "1", "set-cookie": "session=abc"}
    payload = json.loads(formatter.format(record))
    assert payload == {
        "schema_version": 1,
        "level": "INFO",
        "event": "application.started",
        "component": "api",
        "context": {"api_version": "1"},
        "timestamp": "2026-08-02T12:00:00Z",
    }


def test_acquisition_log_context_excludes_payload_bodies() -> None:
    request = fixture_request()
    result = AcquisitionResult(
        request_id=request.request_id or "",
        source_type=request.source_type,
        source_name=request.source_name,
        source_url=request.source_url,
        execution_mode=request.execution_mode,
        status=AcquisitionStatus.SUCCESS,
        payload=RecipePayload(
            title="Fixture Soup",
            recipe_ingredients=("1 cup carrots",),
        ),
        content_hash="a" * 64,
        provenance={
            "source_name": "example",
            "source_url": request.source_url,
            "source_type": "RECIPE",
            "adapter_name": "example_recipe",
            "adapter_version": "1",
            "content_hash": "a" * 64,
            "fixture_or_snapshot_reference": request.fixture_path,
        },
    )
    request_context = acquisition_request_log_context(request)
    result_context = acquisition_result_log_context(result)
    assert request_context["fixture_path"] == request.fixture_path
    assert result_context["status"] == "SUCCESS"
    assert result_context["warning_count"] == 0
    assert "payload" not in result_context
    assert "recipe_ingredients" not in json.dumps(result_context)
