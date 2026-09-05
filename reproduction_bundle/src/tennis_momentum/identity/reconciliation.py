"""Leakage-safe identity reconciliation for Phase 0.

This module deliberately accepts only the canonical field names documented
below.  Source-specific aliases, fuzzy player-name matches, inferred dates, and
composite match keys belong in a separately audited ingestion step; silently
performing those transformations here would turn a data gap into false
certainty.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Iterable, Mapping, Sequence


_ALLOWED_TOURS = frozenset({"ATP", "WTA"})
_ALLOWED_SURFACES = frozenset({"Hard", "Clay", "Grass", "Carpet"})
_PLACEHOLDERS = frozenset(
    {
        "",
        "?",
        "na",
        "n/a",
        "none",
        "null",
        "p1",
        "p2",
        "player1",
        "player2",
        "player_1",
        "player_2",
        "tbd",
        "unknown",
    }
)


@dataclass(frozen=True, slots=True)
class IdentityIssue:
    """One machine-readable audit finding."""

    code: str
    severity: str
    detail: str
    row_index: int | None = None
    match_id: str | None = None
    field: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "detail": self.detail,
            "row_index": self.row_index,
            "match_id": self.match_id,
            "field": self.field,
        }


class IdentityResolutionError(ValueError):
    """Raised when exact, one-to-one identity reconciliation is impossible."""

    def __init__(self, issues: Sequence[IdentityIssue]):
        self.issues = tuple(issues)
        summary = "; ".join(
            f"{issue.code}"
            + (f"[{issue.match_id}]" if issue.match_id is not None else "")
            + f": {issue.detail}"
            for issue in self.issues
        )
        super().__init__(summary or "identity reconciliation failed")


@dataclass(frozen=True, slots=True)
class CanonicalMatchIdentity:
    """Validated canonical identity metadata for one source-native match ID."""

    match_id: str
    player1_id: str
    player2_id: str
    tour: str
    match_date: date
    round: str
    tournament: str
    surface: str

    def to_dict(self) -> dict[str, str]:
        return {
            "match_id": self.match_id,
            "player1_id": self.player1_id,
            "player2_id": self.player2_id,
            "tour": self.tour,
            "match_date": self.match_date.isoformat(),
            "round": self.round,
            "tournament": self.tournament,
            "surface": self.surface,
        }


@dataclass(frozen=True, slots=True)
class IdentityAudit:
    """Complete audit result; warnings never hide hard reconciliation errors."""

    point_match_count: int
    metadata_match_count: int
    resolved: tuple[CanonicalMatchIdentity, ...]
    issues: tuple[IdentityIssue, ...]

    @property
    def errors(self) -> tuple[IdentityIssue, ...]:
        return tuple(issue for issue in self.issues if issue.severity == "error")

    @property
    def warnings(self) -> tuple[IdentityIssue, ...]:
        return tuple(issue for issue in self.issues if issue.severity == "warning")

    @property
    def passed(self) -> bool:
        return not self.errors

    def raise_for_errors(self) -> None:
        if self.errors:
            raise IdentityResolutionError(self.errors)

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "point_match_count": self.point_match_count,
            "metadata_match_count": self.metadata_match_count,
            "resolved_match_count": len(self.resolved),
            "resolved": [row.to_dict() for row in self.resolved],
            "issues": [issue.to_dict() for issue in self.issues],
        }


def _exact_text(
    record: Mapping[str, Any],
    field: str,
    *,
    row_index: int | None,
    reject_placeholders: bool = True,
) -> tuple[str | None, list[IdentityIssue]]:
    value = record.get(field)
    match_id_value = record.get("match_id")
    match_id = match_id_value if isinstance(match_id_value, str) else None
    if not isinstance(value, str):
        return None, [
            IdentityIssue(
                code="MISSING_CANONICAL_FIELD",
                severity="error",
                detail=f"{field} must be a canonical string; no alias or proxy is accepted",
                row_index=row_index,
                match_id=match_id,
                field=field,
            )
        ]
    if value != value.strip() or any(ord(character) < 32 for character in value):
        return None, [
            IdentityIssue(
                code="NON_CANONICAL_TEXT",
                severity="error",
                detail=f"{field} contains surrounding whitespace or control characters",
                row_index=row_index,
                match_id=match_id,
                field=field,
            )
        ]
    if reject_placeholders and value.casefold() in _PLACEHOLDERS:
        return None, [
            IdentityIssue(
                code="PLACEHOLDER_VALUE",
                severity="error",
                detail=f"{field} is a placeholder rather than verified metadata",
                row_index=row_index,
                match_id=match_id,
                field=field,
            )
        ]
    return value, []


def _exact_date(
    record: Mapping[str, Any], *, row_index: int | None
) -> tuple[date | None, list[IdentityIssue]]:
    value = record.get("match_date")
    match_id_value = record.get("match_id")
    match_id = match_id_value if isinstance(match_id_value, str) else None
    if isinstance(value, datetime):
        parsed = None
    elif isinstance(value, date):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = date.fromisoformat(value)
        except ValueError:
            parsed = None
        if parsed is not None and value != parsed.isoformat():
            parsed = None
    else:
        parsed = None
    if parsed is None:
        return None, [
            IdentityIssue(
                code="INVALID_MATCH_DATE",
                severity="error",
                detail="match_date must be an exact ISO calendar date (YYYY-MM-DD), not a year or timestamp proxy",
                row_index=row_index,
                match_id=match_id,
                field="match_date",
            )
        ]
    return parsed, []


def canonicalize_match_identity(
    record: Mapping[str, Any], *, row_index: int | None = None
) -> CanonicalMatchIdentity:
    """Validate one canonical metadata row without coercion or inference.

    ``identity_verified`` and ``chronology_verified`` must literally be
    ``True``.  They are provenance assertions made by Phase-0 ingestion after
    it has verified the source manifest; truthy strings and integers are not
    accepted.
    """

    issues: list[IdentityIssue] = []
    values: dict[str, str] = {}
    for field in (
        "match_id",
        "player1_id",
        "player2_id",
        "tour",
        "round",
        "tournament",
        "surface",
    ):
        value, field_issues = _exact_text(record, field, row_index=row_index)
        issues.extend(field_issues)
        if value is not None:
            values[field] = value

    match_date, date_issues = _exact_date(record, row_index=row_index)
    issues.extend(date_issues)

    match_id = values.get("match_id")
    for field in ("identity_verified", "chronology_verified"):
        if record.get(field) is not True or type(record.get(field)) is not bool:
            issues.append(
                IdentityIssue(
                    code="UNVERIFIED_METADATA",
                    severity="error",
                    detail=f"{field} must be the boolean true after source-level verification",
                    row_index=row_index,
                    match_id=match_id,
                    field=field,
                )
            )

    tour = values.get("tour")
    if tour is not None and tour not in _ALLOWED_TOURS:
        issues.append(
            IdentityIssue(
                code="INVALID_TOUR",
                severity="error",
                detail="tour must be exactly ATP or WTA",
                row_index=row_index,
                match_id=match_id,
                field="tour",
            )
        )

    surface = values.get("surface")
    if surface is not None and surface not in _ALLOWED_SURFACES:
        issues.append(
            IdentityIssue(
                code="INVALID_SURFACE",
                severity="error",
                detail="surface must use the canonical Hard/Clay/Grass/Carpet vocabulary",
                row_index=row_index,
                match_id=match_id,
                field="surface",
            )
        )

    if (
        values.get("player1_id") is not None
        and values.get("player1_id") == values.get("player2_id")
    ):
        issues.append(
            IdentityIssue(
                code="NON_DISTINCT_PLAYERS",
                severity="error",
                detail="a match must resolve to two distinct verified players",
                row_index=row_index,
                match_id=match_id,
                field="player2_id",
            )
        )

    if issues:
        raise IdentityResolutionError(issues)
    assert match_date is not None
    return CanonicalMatchIdentity(match_date=match_date, **values)


def _point_match_id(
    record: Mapping[str, Any], *, row_index: int
) -> tuple[str | None, list[IdentityIssue]]:
    value = record.get("match_id")
    if not isinstance(value, str):
        return None, [
            IdentityIssue(
                code="EXACT_MATCH_ID_REQUIRED",
                severity="error",
                detail="point row lacks canonical match_id; composite or inferred joins are forbidden",
                row_index=row_index,
                field="match_id",
            )
        ]
    if value != value.strip() or value.casefold() in _PLACEHOLDERS:
        return None, [
            IdentityIssue(
                code="INVALID_POINT_MATCH_ID",
                severity="error",
                detail="point-row match_id is blank, placeholder, or non-canonical",
                row_index=row_index,
                match_id=value,
                field="match_id",
            )
        ]
    return value, []


def audit_identity(
    point_records: Iterable[Mapping[str, Any]],
    metadata_records: Iterable[Mapping[str, Any]],
) -> IdentityAudit:
    """Audit an exact many-points-to-one-match metadata reconciliation."""

    issues: list[IdentityIssue] = []
    point_ids: set[str] = set()
    for row_index, record in enumerate(point_records):
        match_id, row_issues = _point_match_id(record, row_index=row_index)
        issues.extend(row_issues)
        if match_id is not None:
            point_ids.add(match_id)

    metadata_by_id: dict[str, CanonicalMatchIdentity] = {}
    duplicate_ids: set[str] = set()
    metadata_count = 0
    for row_index, record in enumerate(metadata_records):
        metadata_count += 1
        try:
            identity = canonicalize_match_identity(record, row_index=row_index)
        except IdentityResolutionError as error:
            issues.extend(error.issues)
            continue
        if identity.match_id in metadata_by_id:
            duplicate_ids.add(identity.match_id)
            issues.append(
                IdentityIssue(
                    code="DUPLICATE_MATCH_METADATA",
                    severity="error",
                    detail="match_id must resolve to exactly one metadata row, even if duplicate rows agree",
                    row_index=row_index,
                    match_id=identity.match_id,
                    field="match_id",
                )
            )
        else:
            metadata_by_id[identity.match_id] = identity

    if not point_ids:
        issues.append(
            IdentityIssue(
                code="EMPTY_POINT_DATA",
                severity="error",
                detail="no valid point match_id values were available for reconciliation",
                field="match_id",
            )
        )
    if metadata_count == 0:
        issues.append(
            IdentityIssue(
                code="EMPTY_MATCH_METADATA",
                severity="error",
                detail="no companion match metadata rows were supplied",
                field="match_id",
            )
        )

    missing_ids = point_ids.difference(metadata_by_id)
    for match_id in sorted(missing_ids):
        issues.append(
            IdentityIssue(
                code="UNRESOLVED_POINT_MATCH",
                severity="error",
                detail="no exact validated metadata row exists for this point match_id",
                match_id=match_id,
                field="match_id",
            )
        )

    unused_ids = set(metadata_by_id).difference(point_ids)
    for match_id in sorted(unused_ids):
        issues.append(
            IdentityIssue(
                code="UNUSED_MATCH_METADATA",
                severity="warning",
                detail="validated metadata row has no point rows in the audited input",
                match_id=match_id,
                field="match_id",
            )
        )

    resolved = tuple(
        metadata_by_id[match_id]
        for match_id in sorted(point_ids)
        if match_id in metadata_by_id and match_id not in duplicate_ids
    )
    return IdentityAudit(
        point_match_count=len(point_ids),
        metadata_match_count=metadata_count,
        resolved=resolved,
        issues=tuple(issues),
    )


def require_reconciled_identity(
    point_records: Iterable[Mapping[str, Any]],
    metadata_records: Iterable[Mapping[str, Any]],
) -> tuple[CanonicalMatchIdentity, ...]:
    """Return reconciled metadata or raise the Phase-0 hard gate."""

    audit = audit_identity(point_records, metadata_records)
    audit.raise_for_errors()
    return audit.resolved
