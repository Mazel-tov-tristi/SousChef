"""Narrow adapter and snapshot-store interfaces with an explicit registry."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol, runtime_checkable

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
    SnapshotReference,
)
from app.acquisition.policy import (
    DEFAULT_ACQUISITION_POLICY,
    BoundedHttpPolicy,
    enforce_acquisition_policy,
)


@runtime_checkable
class AcquisitionAdapter(Protocol):
    source_name: str
    adapter_version: str
    supported_source_types: frozenset[AcquisitionSourceType]

    async def acquire(self, request: AcquisitionRequest) -> AcquisitionResult:
        ...


class RecipeSourceAdapter(AcquisitionAdapter, Protocol):
    """Marker contract for adapters producing ``RecipePayload`` results."""


class RetailerSourceAdapter(AcquisitionAdapter, Protocol):
    """Marker contract for adapters producing store, product, or price results."""


@runtime_checkable
class SnapshotStore(Protocol):
    async def save(self, reference: SnapshotReference, content: bytes) -> None:
        ...

    async def load(self, reference: SnapshotReference) -> bytes:
        ...


class AdapterRegistry:
    """Map explicit source-name/source-type pairs to provided adapters."""

    def __init__(
        self,
        adapters: Iterable[AcquisitionAdapter] = (),
        *,
        policy: BoundedHttpPolicy = DEFAULT_ACQUISITION_POLICY,
    ) -> None:
        self._adapters: dict[
            tuple[str, AcquisitionSourceType], AcquisitionAdapter
        ] = {}
        self._policy = policy
        for adapter in adapters:
            self.register(adapter)

    def register(self, adapter: AcquisitionAdapter) -> None:
        for source_type in adapter.supported_source_types:
            key = (adapter.source_name.casefold(), source_type)
            if key in self._adapters:
                raise ValueError("an adapter is already registered for this source and type")
            self._adapters[key] = adapter

    async def acquire(self, request: AcquisitionRequest) -> AcquisitionResult:
        policy_result = enforce_acquisition_policy(request, self._policy)
        if policy_result is not None:
            return policy_result

        adapter = self._adapters.get((request.source_name.casefold(), request.source_type))
        if adapter is not None:
            return await adapter.acquire(request)

        assert request.request_id is not None
        return AcquisitionResult(
            request_id=request.request_id,
            source_type=request.source_type,
            source_name=request.source_name,
            source_url=request.source_url,
            execution_mode=request.execution_mode,
            status=AcquisitionStatus.UNSUPPORTED,
            errors=(
                AcquisitionError(
                    code=AcquisitionErrorCode.INVALID_REQUEST,
                    stage=AcquisitionErrorStage.REQUEST_VALIDATION,
                    message="no adapter supports the requested source and source type",
                    retryable=False,
                ),
            ),
        )
