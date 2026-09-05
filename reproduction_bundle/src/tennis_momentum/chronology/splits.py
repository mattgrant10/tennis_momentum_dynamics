"""Conservative chronology checks and locked-test selection.

The selector intentionally reads metadata fields only.  Outcome, score, odds,
momentum, and performance columns have no route into candidate selection.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Iterable, Mapping, Sequence

from tennis_momentum.identity import (
    CanonicalMatchIdentity,
    IdentityResolutionError,
    canonicalize_match_identity,
)


@dataclass(frozen=True, slots=True)
class ChronologyIssue:
    code: str
    severity: str
    detail: str
    match_id: str | None = None
    field: str | None = None

    def to_dict(self) -> dict[str, str | None]:
        return {
            "code": self.code,
            "severity": self.severity,
            "detail": self.detail,
            "match_id": self.match_id,
            "field": self.field,
        }


class ChronologyValidationError(ValueError):
    def __init__(self, issues: Sequence[ChronologyIssue]):
        self.issues = tuple(issues)
        super().__init__(
            "; ".join(
                f"{issue.code}"
                + (f"[{issue.match_id}]" if issue.match_id else "")
                + f": {issue.detail}"
                for issue in self.issues
            )
            or "chronology validation failed"
        )


@dataclass(frozen=True, slots=True)
class ChronologyAudit:
    ordered_match_ids: tuple[str, ...]
    issues: tuple[ChronologyIssue, ...]

    @property
    def errors(self) -> tuple[ChronologyIssue, ...]:
        return tuple(issue for issue in self.issues if issue.severity == "error")

    @property
    def passed(self) -> bool:
        return not self.errors

    def raise_for_errors(self) -> None:
        if self.errors:
            raise ChronologyValidationError(self.errors)

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "ordered_match_ids": list(self.ordered_match_ids),
            "issues": [issue.to_dict() for issue in self.issues],
        }


@dataclass(frozen=True, slots=True)
class _ChronologyRow:
    identity: CanonicalMatchIdentity
    chronology_utc: datetime | None
    chronology_sequence: int | None

    @property
    def match_id(self) -> str:
        return self.identity.match_id

    @property
    def order_key(self) -> tuple[date, datetime, int, str]:
        # Match ID breaks ties only between independent matches.  Shared-player
        # ties are rejected before this key is consumed.
        timestamp = self.chronology_utc or datetime.combine(
            self.identity.match_date, datetime.min.time(), tzinfo=timezone.utc
        )
        sequence = self.chronology_sequence if self.chronology_sequence is not None else -1
        return (self.identity.match_date, timestamp, sequence, self.match_id)


def _parse_utc(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    elif isinstance(value, datetime):
        parsed = value
    else:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def _chronology_row(
    record: Mapping[str, Any], row_index: int
) -> tuple[_ChronologyRow | None, list[ChronologyIssue]]:
    issues: list[ChronologyIssue] = []
    try:
        identity = canonicalize_match_identity(record, row_index=row_index)
    except IdentityResolutionError as error:
        return None, [
            ChronologyIssue(
                code="INVALID_IDENTITY_METADATA",
                severity="error",
                detail=str(error),
                match_id=record.get("match_id") if isinstance(record.get("match_id"), str) else None,
            )
        ]

    raw_timestamp = record.get("chronology_utc")
    timestamp = _parse_utc(raw_timestamp)
    if raw_timestamp is not None and timestamp is None:
        issues.append(
            ChronologyIssue(
                code="INVALID_CHRONOLOGY_TIMESTAMP",
                severity="error",
                detail="chronology_utc must be an ISO-8601 timezone-aware timestamp",
                match_id=identity.match_id,
                field="chronology_utc",
            )
        )
    if timestamp is not None and timestamp.date() != identity.match_date:
        issues.append(
            ChronologyIssue(
                code="DATE_TIMESTAMP_CONFLICT",
                severity="error",
                detail="chronology_utc calendar date conflicts with match_date",
                match_id=identity.match_id,
                field="chronology_utc",
            )
        )

    raw_sequence = record.get("chronology_sequence")
    if raw_sequence is None:
        sequence = None
    elif type(raw_sequence) is int and raw_sequence >= 0:
        sequence = raw_sequence
        if record.get("chronology_sequence_verified") is not True:
            issues.append(
                ChronologyIssue(
                    code="UNVERIFIED_CHRONOLOGY_SEQUENCE",
                    severity="error",
                    detail="chronology_sequence may break a tie only when explicitly source-verified",
                    match_id=identity.match_id,
                    field="chronology_sequence",
                )
            )
    else:
        sequence = None
        issues.append(
            ChronologyIssue(
                code="INVALID_CHRONOLOGY_SEQUENCE",
                severity="error",
                detail="chronology_sequence must be a non-negative integer",
                match_id=identity.match_id,
                field="chronology_sequence",
            )
        )

    return _ChronologyRow(identity, timestamp, sequence), issues


def audit_chronology(
    records: Iterable[Mapping[str, Any]], *, require_source_order: bool = False
) -> ChronologyAudit:
    """Validate dates and reject unresolved same-player same-day ordering.

    Exact timestamps are not required for independent matches.  When the same
    player appears more than once on a date, each affected match must have a
    distinct UTC timestamp or a distinct, explicitly verified source sequence.
    Match-ID ordering is never used as a proxy for a player's chronology.
    """

    rows: list[_ChronologyRow] = []
    issues: list[ChronologyIssue] = []
    seen_ids: set[str] = set()
    source_ids: list[str] = []
    for row_index, record in enumerate(records):
        row, row_issues = _chronology_row(record, row_index)
        issues.extend(row_issues)
        if row is None:
            continue
        source_ids.append(row.match_id)
        if row.match_id in seen_ids:
            issues.append(
                ChronologyIssue(
                    code="DUPLICATE_MATCH_ID",
                    severity="error",
                    detail="chronology contains duplicate canonical match_id rows",
                    match_id=row.match_id,
                    field="match_id",
                )
            )
            continue
        seen_ids.add(row.match_id)
        rows.append(row)

    player_dates: dict[tuple[str, date], list[_ChronologyRow]] = defaultdict(list)
    for row in rows:
        player_dates[(row.identity.player1_id, row.identity.match_date)].append(row)
        player_dates[(row.identity.player2_id, row.identity.match_date)].append(row)
    for (player_id, match_date), tied_rows in sorted(player_dates.items()):
        if len(tied_rows) < 2:
            continue
        timestamps = [row.chronology_utc for row in tied_rows]
        sequences = [row.chronology_sequence for row in tied_rows]
        timestamp_resolves = all(value is not None for value in timestamps) and len(set(timestamps)) == len(timestamps)
        sequence_resolves = all(value is not None for value in sequences) and len(set(sequences)) == len(sequences)
        if not timestamp_resolves and not sequence_resolves:
            issues.append(
                ChronologyIssue(
                    code="AMBIGUOUS_PLAYER_CHRONOLOGY",
                    severity="error",
                    detail=(
                        f"player {player_id} has {len(tied_rows)} matches on {match_date.isoformat()} "
                        "without distinct verified timestamps or sequences"
                    ),
                    match_id=",".join(sorted(row.match_id for row in tied_rows)),
                    field="chronology_utc",
                )
            )
        elif timestamp_resolves and sequence_resolves:
            timestamp_order = [
                row.match_id
                for row in sorted(tied_rows, key=lambda item: item.chronology_utc)
            ]
            sequence_order = [
                row.match_id
                for row in sorted(tied_rows, key=lambda item: item.chronology_sequence)
            ]
            if timestamp_order != sequence_order:
                issues.append(
                    ChronologyIssue(
                        code="CONFLICTING_CHRONOLOGY_EVIDENCE",
                        severity="error",
                        detail=f"verified timestamp and sequence order conflict for player {player_id}",
                        match_id=",".join(sorted(row.match_id for row in tied_rows)),
                    )
                )
        elif timestamp_resolves and any(value is not None for value in sequences):
            issues.append(
                ChronologyIssue(
                    code="MIXED_CHRONOLOGY_EVIDENCE",
                    severity="error",
                    detail=f"partial sequence metadata cannot be mixed with timestamps for player {player_id}",
                    match_id=",".join(sorted(row.match_id for row in tied_rows)),
                )
            )
        elif sequence_resolves and any(value is not None for value in timestamps):
            issues.append(
                ChronologyIssue(
                    code="MIXED_CHRONOLOGY_EVIDENCE",
                    severity="error",
                    detail=f"partial timestamp metadata cannot be mixed with sequences for player {player_id}",
                    match_id=",".join(sorted(row.match_id for row in tied_rows)),
                )
            )

    ordered_rows = sorted(rows, key=lambda row: row.order_key)
    ordered_ids = tuple(row.match_id for row in ordered_rows)
    if require_source_order and tuple(source_ids) != ordered_ids:
        issues.append(
            ChronologyIssue(
                code="SOURCE_ORDER_NOT_CHRONOLOGICAL",
                severity="error",
                detail="input rows are not in validated chronological order",
            )
        )
    return ChronologyAudit(ordered_ids, tuple(issues))


def require_valid_chronology(
    records: Iterable[Mapping[str, Any]], *, require_source_order: bool = False
) -> tuple[str, ...]:
    audit = audit_chronology(records, require_source_order=require_source_order)
    audit.raise_for_errors()
    return audit.ordered_match_ids


@dataclass(frozen=True, slots=True)
class SplitSelectionPolicy:
    """Metadata-only eligibility rule fixed before outcomes are inspected."""

    test_event_count: int = 2
    validation_year_count: int = 2
    min_prior_seasons_per_tour: int = 2
    min_prior_matches_per_tour: int = 1

    def __post_init__(self) -> None:
        for field in (
            "test_event_count",
            "validation_year_count",
            "min_prior_seasons_per_tour",
            "min_prior_matches_per_tour",
        ):
            if getattr(self, field) < 1:
                raise ValueError(f"{field} must be at least one")


class SplitSelectionError(ValueError):
    """Raised when no year satisfies the prespecified metadata gate."""

    def __init__(self, candidate_rejections: Mapping[int, Sequence[str]]):
        self.candidate_rejections = {
            int(year): tuple(reasons) for year, reasons in candidate_rejections.items()
        }
        details = "; ".join(
            f"{year}: {', '.join(reasons)}"
            for year, reasons in sorted(self.candidate_rejections.items(), reverse=True)
        )
        super().__init__(f"no qualifying locked-test year ({details})")


@dataclass(frozen=True, slots=True)
class LockedSplitSelection:
    selected_year: int
    test_event_ids: tuple[str, ...]
    validation_event_ids: tuple[str, ...]
    development_match_ids: tuple[str, ...]
    validation_match_ids: tuple[str, ...]
    test_match_ids: tuple[str, ...]
    embargoed_match_ids: tuple[str, ...]
    selection_hash: str
    candidate_rejections: Mapping[int, tuple[str, ...]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "selected_year": self.selected_year,
            "test_event_ids": list(self.test_event_ids),
            "validation_event_ids": list(self.validation_event_ids),
            "development_match_ids": list(self.development_match_ids),
            "validation_match_ids": list(self.validation_match_ids),
            "test_match_ids": list(self.test_match_ids),
            "embargoed_match_ids": list(self.embargoed_match_ids),
            "selection_hash": self.selection_hash,
            "candidate_rejections": {
                str(year): list(reasons)
                for year, reasons in sorted(self.candidate_rejections.items(), reverse=True)
            },
        }


@dataclass(frozen=True, slots=True)
class _SplitRow:
    identity: CanonicalMatchIdentity
    event_id: str
    event_name: str
    is_grand_slam: bool
    event_complete: bool
    metadata_validated: bool
    analysis_eligible: bool


def _strict_split_text(record: Mapping[str, Any], field: str, match_id: str) -> str:
    value = record.get(field)
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"{match_id}: {field} must be an exact non-empty canonical string")
    return value


def _strict_split_bool(record: Mapping[str, Any], field: str, match_id: str) -> bool:
    value = record.get(field)
    if type(value) is not bool:
        raise ValueError(f"{match_id}: {field} must be a boolean metadata field")
    return value


def _split_row(record: Mapping[str, Any], row_index: int) -> _SplitRow:
    identity = canonicalize_match_identity(record, row_index=row_index)
    return _SplitRow(
        identity=identity,
        event_id=_strict_split_text(record, "event_id", identity.match_id),
        event_name=_strict_split_text(record, "event_name", identity.match_id),
        is_grand_slam=_strict_split_bool(record, "is_grand_slam", identity.match_id),
        event_complete=_strict_split_bool(record, "event_complete", identity.match_id),
        metadata_validated=_strict_split_bool(record, "metadata_validated", identity.match_id),
        analysis_eligible=_strict_split_bool(record, "analysis_eligible", identity.match_id),
    )


def _event_groups(rows: Sequence[_SplitRow]) -> dict[tuple[int, str], tuple[_SplitRow, ...]]:
    grouped: dict[tuple[int, str], list[_SplitRow]] = defaultdict(list)
    for row in rows:
        grouped[(row.identity.match_date.year, row.event_id)].append(row)
    result: dict[tuple[int, str], tuple[_SplitRow, ...]] = {}
    for key, event_rows in grouped.items():
        names = {row.event_name for row in event_rows}
        slam_flags = {row.is_grand_slam for row in event_rows}
        if len(names) != 1 or len(slam_flags) != 1:
            raise ValueError(f"event {key[1]} has inconsistent metadata within year {key[0]}")
        result[key] = tuple(event_rows)
    return result


def _event_qualifies(event_rows: Sequence[_SplitRow]) -> bool:
    return bool(event_rows) and all(
        row.is_grand_slam
        and row.event_complete
        and row.metadata_validated
        and row.analysis_eligible
        for row in event_rows
    )


def _selection_hash(payload: Mapping[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def select_locked_test_block(
    records: Iterable[Mapping[str, Any]],
    *,
    policy: SplitSelectionPolicy | None = None,
) -> LockedSplitSelection:
    """Choose the latest qualifying test year using metadata only.

    Within a qualifying year the chronologically latest complete Slam events
    are selected.  The corresponding event names in each immediately preceding
    validation year must also be complete.  A candidate with inadequate prior
    tour history or validation coverage is rejected and the rule falls back to
    the next-earlier year.
    """

    policy = policy or SplitSelectionPolicy()
    source_records = tuple(records)
    require_valid_chronology(source_records)
    rows = tuple(_split_row(record, index) for index, record in enumerate(source_records))
    if not rows:
        raise SplitSelectionError({})
    match_ids = [row.identity.match_id for row in rows]
    if len(set(match_ids)) != len(match_ids):
        raise ValueError("split metadata contains duplicate match_id values")

    events = _event_groups(rows)
    candidate_years = sorted(
        {year for (year, _), event_rows in events.items() if _event_qualifies(event_rows)},
        reverse=True,
    )
    rejections: dict[int, tuple[str, ...]] = {}

    for year in candidate_years:
        reasons: list[str] = []
        complete_events = [
            (event_id, event_rows)
            for (event_year, event_id), event_rows in events.items()
            if event_year == year and _event_qualifies(event_rows)
        ]
        complete_events.sort(
            key=lambda item: (
                max(row.identity.match_date for row in item[1]),
                item[0],
            )
        )
        if len(complete_events) < policy.test_event_count:
            reasons.append(
                f"only {len(complete_events)} complete validated Slam events; need {policy.test_event_count}"
            )
            rejections[year] = tuple(reasons)
            continue
        selected_events = complete_events[-policy.test_event_count :]
        selected_names = tuple(next(iter({row.event_name for row in event_rows})) for _, event_rows in selected_events)

        validation_event_keys: list[tuple[int, str]] = []
        for prior_year in range(year - policy.validation_year_count, year):
            for event_name in selected_names:
                matches = [
                    key
                    for key, event_rows in events.items()
                    if key[0] == prior_year
                    and _event_qualifies(event_rows)
                    and next(iter({row.event_name for row in event_rows})) == event_name
                ]
                if len(matches) != 1:
                    reasons.append(
                        f"{prior_year} has {len(matches)} complete events named {event_name!r}; need exactly one"
                    )
                else:
                    validation_event_keys.append(matches[0])

        test_rows = tuple(row for _, event_rows in selected_events for row in event_rows)
        test_start = min(row.identity.match_date for row in test_rows)
        represented_tours = {row.identity.tour for row in test_rows}
        for tour in sorted(represented_tours):
            prior_rows = [
                row
                for row in rows
                if row.identity.tour == tour and row.identity.match_date < test_start
            ]
            prior_seasons = {row.identity.match_date.year for row in prior_rows}
            if len(prior_rows) < policy.min_prior_matches_per_tour:
                reasons.append(
                    f"{tour} has {len(prior_rows)} prior matches; need {policy.min_prior_matches_per_tour}"
                )
            if len(prior_seasons) < policy.min_prior_seasons_per_tour:
                reasons.append(
                    f"{tour} has {len(prior_seasons)} prior seasons; need {policy.min_prior_seasons_per_tour}"
                )

        if reasons:
            rejections[year] = tuple(reasons)
            continue

        validation_key_set = set(validation_event_keys)
        validation_rows = tuple(
            row for key in validation_event_keys for row in events[key]
        )
        test_ids = tuple(sorted(row.identity.match_id for row in test_rows))
        validation_ids = tuple(sorted(row.identity.match_id for row in validation_rows))
        locked_ids = set(test_ids).union(validation_ids)
        development_ids = tuple(
            sorted(
                row.identity.match_id
                for row in rows
                if row.identity.match_date < test_start
                and row.identity.match_id not in locked_ids
            )
        )
        embargoed_ids = tuple(
            sorted(
                row.identity.match_id
                for row in rows
                if row.identity.match_date >= test_start
                and row.identity.match_id not in set(test_ids)
            )
        )
        test_event_ids = tuple(event_id for event_id, _ in selected_events)
        validation_event_ids = tuple(
            event_id for _, event_id in sorted(validation_key_set)
        )
        hash_payload = {
            "policy": {
                "test_event_count": policy.test_event_count,
                "validation_year_count": policy.validation_year_count,
                "min_prior_seasons_per_tour": policy.min_prior_seasons_per_tour,
                "min_prior_matches_per_tour": policy.min_prior_matches_per_tour,
            },
            "selected_year": year,
            "test_event_ids": test_event_ids,
            "validation_event_ids": validation_event_ids,
            "development_match_ids": development_ids,
            "validation_match_ids": validation_ids,
            "test_match_ids": test_ids,
            "embargoed_match_ids": embargoed_ids,
        }
        return LockedSplitSelection(
            selected_year=year,
            test_event_ids=test_event_ids,
            validation_event_ids=validation_event_ids,
            development_match_ids=development_ids,
            validation_match_ids=validation_ids,
            test_match_ids=test_ids,
            embargoed_match_ids=embargoed_ids,
            selection_hash=_selection_hash(hash_payload),
            candidate_rejections=dict(rejections),
        )

    raise SplitSelectionError(rejections)
