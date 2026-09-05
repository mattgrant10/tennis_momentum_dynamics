from __future__ import annotations

import pytest

from tennis_momentum.identity import (
    IdentityResolutionError,
    audit_identity,
    canonicalize_match_identity,
    require_reconciled_identity,
)


def match_metadata(match_id: str = "slam-2024-001", **overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "match_id": match_id,
        "player1_id": "player-104925",
        "player2_id": "player-207989",
        "tour": "ATP",
        "match_date": "2024-07-01",
        "round": "R128",
        "tournament": "Wimbledon",
        "surface": "Grass",
        "identity_verified": True,
        "chronology_verified": True,
    }
    row.update(overrides)
    return row


def test_exact_match_id_reconciliation_is_many_points_to_one_metadata() -> None:
    points = [
        {"match_id": "slam-2024-001", "point_number": 1},
        {"match_id": "slam-2024-001", "point_number": 2},
    ]
    resolved = require_reconciled_identity(points, [match_metadata()])

    assert len(resolved) == 1
    assert resolved[0].match_id == "slam-2024-001"
    assert resolved[0].player1_id == "player-104925"


def test_reconciliation_never_trims_or_fuzzily_matches_match_ids() -> None:
    audit = audit_identity(
        [{"match_id": "slam-2024-001 "}],
        [match_metadata("slam-2024-001")],
    )

    assert not audit.passed
    assert "INVALID_POINT_MATCH_ID" in {issue.code for issue in audit.errors}
    assert "EMPTY_POINT_DATA" in {issue.code for issue in audit.errors}
    assert {issue.code for issue in audit.warnings} == {"UNUSED_MATCH_METADATA"}


def test_duplicate_metadata_is_ambiguous_even_when_rows_are_identical() -> None:
    row = match_metadata()
    with pytest.raises(IdentityResolutionError) as error:
        require_reconciled_identity([{"match_id": row["match_id"]}], [row, dict(row)])

    assert "DUPLICATE_MATCH_METADATA" in {issue.code for issue in error.value.issues}


@pytest.mark.parametrize(
    ("overrides", "expected_code"),
    [
        ({"player1_id": "P1"}, "PLACEHOLDER_VALUE"),
        ({"player2_id": "player-104925"}, "NON_DISTINCT_PLAYERS"),
        ({"tour": "atp"}, "INVALID_TOUR"),
        ({"match_date": "2024"}, "INVALID_MATCH_DATE"),
        ({"round": "unknown"}, "PLACEHOLDER_VALUE"),
        ({"identity_verified": 1}, "UNVERIFIED_METADATA"),
        ({"chronology_verified": "true"}, "UNVERIFIED_METADATA"),
    ],
)
def test_canonical_metadata_rejects_proxies_and_unverified_values(
    overrides: dict[str, object], expected_code: str
) -> None:
    with pytest.raises(IdentityResolutionError) as error:
        canonicalize_match_identity(match_metadata(**overrides))

    assert expected_code in {issue.code for issue in error.value.issues}


def test_missing_exact_match_id_is_not_reconstructed_from_other_columns() -> None:
    point = {"tournament": "Wimbledon", "player1_id": "player-104925"}
    audit = audit_identity([point], [match_metadata()])

    assert "EXACT_MATCH_ID_REQUIRED" in {issue.code for issue in audit.errors}
