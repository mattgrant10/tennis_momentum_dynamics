from __future__ import annotations

import copy

import pytest

from tennis_momentum.chronology import (
    SplitSelectionPolicy,
    audit_chronology,
    require_valid_chronology,
    select_locked_test_block,
)


def metadata(
    match_id: str,
    match_date: str,
    *,
    player1_id: str = "p-1",
    player2_id: str = "p-2",
    tour: str = "ATP",
    event_name: str = "Tour Event",
    event_id: str | None = None,
    slam: bool = False,
    complete: bool = True,
    **overrides: object,
) -> dict[str, object]:
    row: dict[str, object] = {
        "match_id": match_id,
        "player1_id": player1_id,
        "player2_id": player2_id,
        "tour": tour,
        "match_date": match_date,
        "round": "R32",
        "tournament": event_name,
        "surface": "Hard",
        "identity_verified": True,
        "chronology_verified": True,
        "event_id": event_id or f"{match_date[:4]}-{event_name}",
        "event_name": event_name,
        "is_grand_slam": slam,
        "event_complete": complete,
        "metadata_validated": True,
        "analysis_eligible": True,
    }
    row.update(overrides)
    return row


def test_chronology_orders_independent_matches_without_using_input_order() -> None:
    rows = [
        metadata("m-later", "2024-06-02", player1_id="p-3", player2_id="p-4"),
        metadata("m-earlier", "2024-06-01"),
    ]

    assert require_valid_chronology(rows) == ("m-earlier", "m-later")
    assert not audit_chronology(rows, require_source_order=True).passed


def test_same_player_same_day_requires_verified_exact_order() -> None:
    rows = [
        metadata("m-1", "2024-06-01", player1_id="p-shared"),
        metadata("m-2", "2024-06-01", player1_id="p-shared", player2_id="p-3"),
    ]

    audit = audit_chronology(rows)
    assert "AMBIGUOUS_PLAYER_CHRONOLOGY" in {issue.code for issue in audit.errors}

    rows[0].update(chronology_sequence=1, chronology_sequence_verified=True)
    rows[1].update(chronology_sequence=2, chronology_sequence_verified=True)
    assert audit_chronology(rows).passed


def _split_fixture() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    # Broad historical population used only for the prior-history metadata gate.
    rows.extend(
        [
            metadata("tour-2020", "2020-05-01", player1_id="p-10", player2_id="p-11"),
            metadata("tour-2021", "2021-05-01", player1_id="p-12", player2_id="p-13"),
            metadata("tour-2022", "2022-05-01", player1_id="p-14", player2_id="p-15"),
            metadata("tour-2023", "2023-05-01", player1_id="p-16", player2_id="p-17"),
        ]
    )
    for year in (2021, 2022, 2023, 2024):
        rows.append(
            metadata(
                f"wim-{year}",
                f"{year}-07-01",
                player1_id=f"w-{year}-1",
                player2_id=f"w-{year}-2",
                event_name="Wimbledon",
                event_id=f"{year}-wimbledon",
                slam=True,
            )
        )
        rows.append(
            metadata(
                f"uso-{year}",
                f"{year}-08-25",
                player1_id=f"u-{year}-1",
                player2_id=f"u-{year}-2",
                event_name="US Open",
                event_id=f"{year}-us-open",
                slam=True,
            )
        )
    return rows


def test_split_selects_latest_metadata_qualified_year_and_corresponding_events() -> None:
    selection = select_locked_test_block(_split_fixture())

    assert selection.selected_year == 2024
    assert selection.test_event_ids == ("2024-wimbledon", "2024-us-open")
    assert set(selection.test_match_ids) == {"wim-2024", "uso-2024"}
    assert set(selection.validation_event_ids) == {
        "2022-wimbledon",
        "2022-us-open",
        "2023-wimbledon",
        "2023-us-open",
    }


def test_split_falls_back_when_latest_year_lacks_corresponding_validation_event() -> None:
    rows = _split_fixture()
    rows.append(
        metadata(
            "ao-2025",
            "2025-01-10",
            player1_id="ao-a",
            player2_id="ao-b",
            event_name="Australian Open",
            event_id="2025-australian-open",
            slam=True,
        )
    )
    rows.append(
        metadata(
            "rg-2025",
            "2025-05-20",
            player1_id="rg-a",
            player2_id="rg-b",
            event_name="Roland Garros",
            event_id="2025-roland-garros",
            slam=True,
        )
    )

    selection = select_locked_test_block(rows)

    assert selection.selected_year == 2024
    assert 2025 in selection.candidate_rejections
    assert any("Australian Open" in reason for reason in selection.candidate_rejections[2025])


def test_split_is_outcome_blind_and_hash_is_input_order_independent() -> None:
    original = _split_fixture()
    poisoned = copy.deepcopy(original)
    for index, row in enumerate(poisoned):
        row["winner"] = "p-1" if index % 2 else "p-2"
        row["log_loss"] = float(index) * 1000
        row["momentum"] = 999 - index

    first = select_locked_test_block(original)
    second = select_locked_test_block(list(reversed(poisoned)))

    assert first.to_dict() == second.to_dict()


def test_split_policy_requires_explicitly_adequate_history() -> None:
    with pytest.raises(Exception, match="no qualifying locked-test year"):
        select_locked_test_block(
            _split_fixture(),
            policy=SplitSelectionPolicy(min_prior_matches_per_tour=10_000),
        )
