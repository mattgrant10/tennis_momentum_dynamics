"""Leakage-safe source discovery and acquisition primitives.

The functions exported here deliberately stop at provenance and schema evidence.
They do not interpret player identities, infer dates, or transform source data.
"""

from .acquisition import (
    AcquisitionError,
    AcquisitionResult,
    PinnedGitHubFile,
    acquire_pinned_file,
    build_slam_companion_specs,
)
from .sources import (
    EXPECTED_PBP_FILES,
    EXPECTED_TOUR_FILES,
    DiscoveryReport,
    SchemaEvidence,
    SchemaInspectionUnavailable,
    SourceEvidence,
    SourceKind,
    discover_local_sources,
    inspect_csv_schema,
    inspect_source,
    schema_fingerprint,
    sha256_file,
)

__all__ = [
    "AcquisitionError",
    "AcquisitionResult",
    "DiscoveryReport",
    "EXPECTED_PBP_FILES",
    "EXPECTED_TOUR_FILES",
    "PinnedGitHubFile",
    "SchemaEvidence",
    "SchemaInspectionUnavailable",
    "SourceEvidence",
    "SourceKind",
    "acquire_pinned_file",
    "build_slam_companion_specs",
    "discover_local_sources",
    "inspect_csv_schema",
    "inspect_source",
    "schema_fingerprint",
    "sha256_file",
]
