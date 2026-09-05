"""Typed, serialisable contracts used at research gates."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal


class GateStatus(StrEnum):
    PASS = "pass"
    BLOCKED = "blocked"
    NULL = "null"
    INFEASIBLE = "infeasible"
    NOT_RUN = "not_run"


@dataclass(frozen=True, slots=True)
class SourceRecord:
    source_id: str
    path: str
    source_url: str
    revision: str
    licence: str
    sha256: str
    schema_hash: str
    row_count: int
    grain: str
    retrieved_at_utc: str
    status: Literal["verified", "unverified", "missing"]
    notes: str = ""


@dataclass(frozen=True, slots=True)
class DataContract:
    dataset_id: str
    grain: str
    primary_key: tuple[str, ...]
    identity_fields: tuple[str, ...]
    chronology_fields: tuple[str, ...]
    required_fields: tuple[str, ...]
    prohibited_predictors: tuple[str, ...] = ()
    scope_note: str = ""


@dataclass(frozen=True, slots=True)
class FeatureSpec:
    feature_id: str
    family: str
    inputs: tuple[str, ...]
    lag: int
    historical_timestamp: str
    eligibility: str
    missingness_tier: int
    predeclared_role: Literal["primary", "challenger", "negative_control", "descriptive"]
    leakage_test: str


@dataclass(frozen=True, slots=True)
class ModelSpec:
    model_id: str
    phase: int
    target: str
    features: tuple[str, ...]
    estimator: str
    tuning_scope: str
    calibration: str
    comparator: str


@dataclass(frozen=True, slots=True)
class SplitLock:
    split_id: str
    development_keys: tuple[str, ...]
    validation_keys: tuple[str, ...]
    locked_test_keys: tuple[str, ...]
    selection_rule: str
    metadata_hash: str
    created_at_utc: str


@dataclass(frozen=True, slots=True)
class GateResult:
    phase: int
    status: GateStatus
    checks_passed: tuple[str, ...] = ()
    blockers: tuple[str, ...] = ()
    evidence_paths: tuple[str, ...] = ()
    next_action: str = ""


@dataclass(frozen=True, slots=True)
class ArtifactRecord:
    artifact_id: str
    phase: int
    producer: str
    path: str
    artifact_type: str
    sha256: str
    status: Literal["planned", "produced", "validated", "infeasible"]
    required: bool = True
    rows_or_size: str = ""
    evidence_path: str = ""


@dataclass(frozen=True, slots=True)
class AgentHandoff:
    task_id: str
    claim: str
    inputs: tuple[str, ...]
    commands: tuple[str, ...]
    artifacts: tuple[str, ...]
    checks: tuple[str, ...]
    uncertainties: tuple[str, ...]
    blockers: tuple[str, ...]
    next_step: str


@dataclass(frozen=True, slots=True)
class EvidenceConclusion:
    family: Literal["null", "rapid_learning", "temporary_state", "form", "trend", "regime"]
    claim: str
    estimand: str
    evidence_paths: tuple[str, ...]
    uncertainty: str
    causal_boundary: str = "Predictive association only; no causal or psychological claim."


def to_dict(value: Any) -> dict[str, Any]:
    """Return a JSON-ready dictionary for a dataclass contract."""

    return asdict(value)


def ensure_relative_artifact_path(path: str) -> str:
    """Reject broad or absolute artifact paths from persisted manifests."""

    candidate = Path(path)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ValueError(f"Artifact path must be repository-relative: {path}")
    return candidate.as_posix()
