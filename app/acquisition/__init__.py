"""Side-effect-free contracts for fixture and live acquisition adapters."""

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
    Currency,
    ExecutionMode,
    PriceObservationPayload,
    ProductPayload,
    Provenance,
    RecipePayload,
    SnapshotReference,
    StorePayload,
)
from app.acquisition.policy import (
    DEFAULT_ACQUISITION_POLICY,
    AcquisitionCacheMode,
    BoundedHttpPolicy,
    enforce_acquisition_policy,
)
from app.acquisition.protocols import (
    AcquisitionAdapter,
    AdapterRegistry,
    RecipeSourceAdapter,
    RetailerSourceAdapter,
    SnapshotStore,
)
from app.acquisition.ricardo import RicardoRecipeAdapter
from app.acquisition.recipe_structured_data import (
    extract_recipe_structured_data,
    extract_recipe_structured_data_from_file,
)
from app.acquisition.serialization import (
    canonical_json,
    canonical_payload_hash,
    json_structure_hash,
    raw_content_hash,
)


__all__ = [
    "AcquisitionAdapter",
    "AcquisitionCacheMode",
    "AcquisitionError",
    "AcquisitionErrorCode",
    "AcquisitionErrorStage",
    "AcquisitionRequest",
    "AcquisitionResult",
    "AcquisitionSourceType",
    "AcquisitionStatus",
    "AdapterRegistry",
    "BoundedHttpPolicy",
    "Currency",
    "DEFAULT_ACQUISITION_POLICY",
    "ExecutionMode",
    "PriceObservationPayload",
    "ProductPayload",
    "Provenance",
    "RecipePayload",
    "RecipeSourceAdapter",
    "RetailerSourceAdapter",
    "RicardoRecipeAdapter",
    "SnapshotReference",
    "SnapshotStore",
    "StorePayload",
    "canonical_json",
    "canonical_payload_hash",
    "enforce_acquisition_policy",
    "extract_recipe_structured_data",
    "extract_recipe_structured_data_from_file",
    "json_structure_hash",
    "raw_content_hash",
]
