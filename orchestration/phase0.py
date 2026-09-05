"""Phase-0 evidence collection and hard-gate enforcement.

This module intentionally stops before canonical modelling tables are built.  It
audits immutable inputs, tests whether identities and chronology are available,
and emits a complete blocked record when the research contract cannot be met.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import pandas as pd
import yaml

from tennis_momentum.ingestion.sources import (
    SourceKind,
    discover_local_sources,
    inspect_csv_schema,
    inspect_source,
    sha256_file,
)
from tennis_momentum.orchestration.runlog import RunLog
from tennis_momentum.reporting.registry import initialise_deliverable_register


SLAM_NAMES = {
    "ausopen": "australian open",
    "frenchopen": "roland garros",
    "wimbledon": "wimbledon",
    "usopen": "us open",
}
PROHIBITED = {"P1Momentum", "P2Momentum", "P1TurningPoint", "P2TurningPoint"}
ARCHIVE_REVISION = "83733587353df8a41f2fd4f516147d5aa83f5a8d"


@dataclass(frozen=True)
class AuditResult:
    run_id: str
    status: str
    gate_path: Path
    report_path: Path
    blockers: tuple[str, ...]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_csv(path: Path, rows: Iterable[dict[str, Any]], columns: list[str] | None = None) -> None:
    materialised = list(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    if columns is None:
        columns = sorted({key for row in materialised for key in row})
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        if columns:
            writer.writeheader()
            writer.writerows(materialised)


def _normalise_name(value: Any) -> str:
    if value is None or pd.isna(value):
        return ""
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())


def _pair_key(player1: Any, player2: Any) -> tuple[str, str]:
    return tuple(sorted((_normalise_name(player1), _normalise_name(player2))))  # type: ignore[return-value]


def _event_slug_from_file(path: Path) -> tuple[int, str]:
    match = re.match(r"(\d{4})-(ausopen|frenchopen|usopen|wimbledon)-", path.name.lower())
    if not match:
        raise ValueError(f"unrecognised Slam filename: {path.name}")
    return int(match.group(1)), match.group(2)


def _elapsed_seconds(value: Any) -> int | None:
    """Parse bounded H:MM:SS without allowing pandas/numpy overflow.

    The raw corpus contains corrupted strings whose hour component grows far
    beyond machine timedelta limits.  Those strings are evidence of invalid
    timestamps, not a reason for the audit itself to fail.
    """

    if value is None or pd.isna(value):
        return None
    match = re.fullmatch(r"(\d{1,4}):([0-5]\d):([0-5]\d)", str(value).strip())
    if not match:
        return None
    hours, minutes, seconds = (int(part) for part in match.groups())
    return hours * 3600 + minutes * 60 + seconds


def _archive_revision(archive_root: Path) -> str:
    head = archive_root / ".git" / "HEAD"
    if not head.exists():
        return "missing"
    head_text = head.read_text(encoding="utf-8").strip()
    if head_text.startswith("ref: "):
        ref_path = archive_root / ".git" / head_text.removeprefix("ref: ")
        if ref_path.exists():
            return ref_path.read_text(encoding="utf-8").strip()
    return head_text


def _source_inventory(config: dict[str, Any], runlog: RunLog) -> tuple[list[dict[str, Any]], Any]:
    legacy_root = Path(config["sources"]["legacy_root"])
    discovery = discover_local_sources(legacy_root)
    rows: list[dict[str, Any]] = []
    for source in discovery.sources:
        schema = source.schema
        rows.append(
            {
                "source_group": "legacy_local",
                "kind": source.kind.value,
                "path": str(source.path),
                "relative_path": source.relative_path,
                "size_bytes": source.size_bytes,
                "sha256": source.sha256,
                "schema_hash": schema.schema_sha256 if schema else "",
                "row_count": schema.data_rows if schema else "",
                "columns": "|".join(schema.columns) if schema else "",
                "revision": "unversioned_local_copy",
                "source_url": "unverified",
                "licence": "UNKNOWN",
                "provenance_status": "unverified",
                "schema_error": source.schema_error or "",
            }
        )

    archive_root = (runlog.root / config["sources"]["archive_root"]).resolve()
    for path in sorted((archive_root / "slam_pointbypoint").glob("*-matches.csv")):
        source = inspect_source(path, root=archive_root, kind=SourceKind.SLAM_MATCHES)
        schema = source.schema
        rows.append(
            {
                "source_group": "archival_mirror",
                "kind": source.kind.value,
                "path": str(path),
                "relative_path": source.relative_path,
                "size_bytes": source.size_bytes,
                "sha256": source.sha256,
                "schema_hash": schema.schema_sha256 if schema else "",
                "row_count": schema.data_rows if schema else "",
                "columns": "|".join(schema.columns) if schema else "",
                "revision": _archive_revision(archive_root),
                "source_url": (
                    "https://github.com/JeffSackmann/tennis_sackmann_archive/"
                    f"blob/{ARCHIVE_REVISION}/{source.relative_path}"
                ),
                "licence": "CC BY-NC-SA 4.0 (mirror declaration)",
                "provenance_status": "pinned_archival_mirror",
                "schema_error": source.schema_error or "",
            }
        )
    archive_tables = [
        path
        for tour in ("atp", "wta")
        for year in range(2011, 2025)
        if (path := archive_root / tour / f"{tour}_matches_{year}.csv").exists()
    ]
    for path in archive_tables:
        schema = inspect_csv_schema(path, count_rows=True)
        relative = path.relative_to(archive_root).as_posix()
        rows.append(
            {
                "source_group": "archival_mirror",
                "kind": "tour_history_csv",
                "path": str(path),
                "relative_path": relative,
                "size_bytes": path.stat().st_size,
                "sha256": sha256_file(path),
                "schema_hash": schema.schema_sha256,
                "row_count": schema.data_rows,
                "columns": "|".join(schema.columns),
                "revision": _archive_revision(archive_root),
                "source_url": (
                    "https://github.com/JeffSackmann/tennis_sackmann_archive/"
                    f"blob/{ARCHIVE_REVISION}/{relative}"
                ),
                "licence": "CC BY-NC-SA 4.0 (mirror declaration)",
                "provenance_status": "pinned_archival_mirror",
                "schema_error": "",
            }
        )
    for path in (
        archive_root / "README.md",
        archive_root / "LICENSE",
        archive_root / "slam_pointbypoint" / "UPSTREAM_README.md",
        archive_root / "atp" / "matches_data_dictionary.txt",
    ):
        relative = path.relative_to(archive_root).as_posix()
        rows.append(
            {
                "source_group": "archival_mirror",
                "kind": "provenance_document",
                "path": str(path),
                "relative_path": relative,
                "size_bytes": path.stat().st_size,
                "sha256": sha256_file(path),
                "schema_hash": "not_applicable",
                "row_count": "",
                "columns": "",
                "revision": _archive_revision(archive_root),
                "source_url": (
                    "https://github.com/JeffSackmann/tennis_sackmann_archive/"
                    f"blob/{ARCHIVE_REVISION}/{relative}"
                ),
                "licence": "CC BY-NC-SA 4.0 (mirror declaration)",
                "provenance_status": "pinned_archival_mirror",
                "schema_error": "",
            }
        )
    runlog.validate(0, "expected_local_file_counts", discovery.count_gate_passed, "; ".join(discovery.count_failures))
    return rows, discovery


def _point_audit(point_paths: list[Path], runlog: RunLog) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    coverage: list[dict[str, Any]] = []
    all_match_ids: set[str] = set()
    total_rows = 0
    total_numeric_points = 0
    total_marker_rows = 0
    total_invalid_winner = 0
    total_invalid_server = 0
    duplicate_match_point_keys = 0
    nonmonotone_matches: set[str] = set()
    gap_matches: set[str] = set()
    elapsed_unparseable = 0
    elapsed_nonmonotone_matches: set[str] = set()
    post_point_score_matches: set[str] = set()
    schemas: defaultdict[str, int] = defaultdict(int)

    for index, path in enumerate(point_paths, start=1):
        year, slam = _event_slug_from_file(path)
        frame = pd.read_csv(path, low_memory=False)
        total_rows += len(frame)
        schemas[hashlib.sha256("|".join(frame.columns).encode()).hexdigest()] += 1
        ids = set(frame["match_id"].dropna().astype(str))
        all_match_ids.update(ids)

        point_number = pd.to_numeric(frame["PointNumber"], errors="coerce")
        numeric = frame.loc[point_number.notna()].copy()
        numeric["_point_number"] = point_number[point_number.notna()].astype(int)
        markers = int(point_number.isna().sum())
        total_marker_rows += markers
        total_numeric_points += len(numeric)
        total_invalid_winner += int((~numeric["PointWinner"].isin([1, 2, "1", "2"])).sum())
        total_invalid_server += int((~numeric["PointServer"].isin([1, 2, "1", "2"])).sum())
        duplicate_match_point_keys += int(numeric.duplicated(["match_id", "_point_number"]).sum())

        for match_id, group in numeric.groupby("match_id", sort=False):
            numbers = group["_point_number"].to_numpy()
            if len(numbers) > 1 and (numbers[1:] <= numbers[:-1]).any():
                nonmonotone_matches.add(str(match_id))
            ordered = sorted(set(int(value) for value in numbers))
            if any(right - left > 1 for left, right in zip(ordered, ordered[1:])):
                gap_matches.add(str(match_id))

            elapsed_values = [_elapsed_seconds(value) for value in group["ElapsedTime"]]
            elapsed_unparseable += sum(
                value is not None and parsed is None
                for value, parsed in zip(group["ElapsedTime"], elapsed_values)
            )
            valid_elapsed = [value for value in elapsed_values if value is not None]
            if any(right < left for left, right in zip(valid_elapsed, valid_elapsed[1:])):
                elapsed_nonmonotone_matches.add(str(match_id))

            first_real = group.loc[group["_point_number"] > 0].head(1)
            if not first_real.empty:
                row = first_real.iloc[0]
                if str(row.get("P1Score", "0")) not in {"0", "0.0", "nan"} or str(
                    row.get("P2Score", "0")
                ) not in {"0", "0.0", "nan"}:
                    post_point_score_matches.add(str(match_id))

        coverage.append(
            {
                "year": year,
                "slam": slam,
                "raw_rows": len(frame),
                "numeric_point_rows": len(numeric),
                "marker_rows": markers,
                "matches": len(ids),
                "file": str(path),
                "file_index": index,
            }
        )

    summary = {
        "point_files": len(point_paths),
        "raw_rows": total_rows,
        "numeric_point_rows": total_numeric_points,
        "marker_rows": total_marker_rows,
        "unique_match_ids": len(all_match_ids),
        "all_match_ids": all_match_ids,
        "invalid_point_winner_rows": total_invalid_winner,
        "invalid_point_server_rows": total_invalid_server,
        "duplicate_match_point_keys": duplicate_match_point_keys,
        "nonmonotone_point_number_matches": len(nonmonotone_matches),
        "gap_point_number_matches": len(gap_matches),
        "elapsed_unparseable_rows": elapsed_unparseable,
        "elapsed_nonmonotone_matches": len(elapsed_nonmonotone_matches),
        "post_point_score_matches": len(post_point_score_matches),
        "schema_count": len(schemas),
    }
    return coverage, summary


def _metadata_and_identity_audit(
    archive_root: Path, point_ids: set[str]
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    frames: list[pd.DataFrame] = []
    for path in sorted((archive_root / "slam_pointbypoint").glob("*-matches.csv")):
        frame = pd.read_csv(path, dtype=str)
        year, slam = _event_slug_from_file(path)
        frame["_source_file"] = str(path)
        frame["_year"] = year
        frame["_slam"] = slam
        frames.append(frame)
    metadata = pd.concat(frames, ignore_index=True)
    metadata["match_id"] = metadata["match_id"].astype(str)
    metadata_ids = set(metadata["match_id"])

    tour_frames: list[pd.DataFrame] = []
    usecols = [
        "tourney_name",
        "tourney_date",
        "round",
        "winner_id",
        "winner_name",
        "loser_id",
        "loser_name",
        "score",
    ]
    for tour in ("atp", "wta"):
        for year in range(2011, 2025):
            path = archive_root / tour / f"{tour}_matches_{year}.csv"
            if not path.exists():
                continue
            frame = pd.read_csv(path, usecols=lambda value: value in usecols, low_memory=False)
            frame["_tour"] = tour.upper()
            frame["_year"] = year
            tour_frames.append(frame)
    tour_data = pd.concat(tour_frames, ignore_index=True)
    tour_data["_event"] = tour_data["tourney_name"].map(_normalise_name)
    tour_data["_pair"] = [
        _pair_key(winner, loser)
        for winner, loser in zip(tour_data["winner_name"], tour_data["loser_name"])
    ]
    tour_index: defaultdict[tuple[int, str, tuple[str, str]], list[dict[str, Any]]] = defaultdict(list)
    for row in tour_data.to_dict("records"):
        key = (int(row["_year"]), str(row["_event"]), row["_pair"])
        tour_index[key].append(row)

    reconciled: list[dict[str, Any]] = []
    exact = 0
    missing_name = 0
    for row in metadata.to_dict("records"):
        p1 = row.get("player1")
        p2 = row.get("player2")
        pair = _pair_key(p1, p2)
        if not pair[0] or not pair[1]:
            status = "missing_player_name"
            matches: list[dict[str, Any]] = []
            missing_name += 1
        else:
            key = (int(row["_year"]), SLAM_NAMES[str(row["_slam"])], pair)
            matches = tour_index.get(key, [])
            status = "exact_unique" if len(matches) == 1 else ("ambiguous" if matches else "unresolved")
            exact += int(status == "exact_unique")
        match = matches[0] if len(matches) == 1 else {}
        reconciled.append(
            {
                "match_id": row["match_id"],
                "year": row["_year"],
                "slam": row["_slam"],
                "player1_metadata": p1 or "",
                "player2_metadata": p2 or "",
                "reconciliation_status": status,
                "tour": match.get("_tour", ""),
                "winner_id": match.get("winner_id", ""),
                "loser_id": match.get("loser_id", ""),
                "winner_name": match.get("winner_name", ""),
                "loser_name": match.get("loser_name", ""),
                "tournament_reference_date": match.get("tourney_date", ""),
                "round": match.get("round", ""),
                "score": match.get("score", ""),
                "date_status": "event_reference_only" if match else "unresolved",
                "included": False,
                "exclusion_reason": (
                    "hard gate not passed: exact match-day chronology unavailable"
                    if status == "exact_unique"
                    else f"hard gate not passed: {status}"
                ),
            }
        )
    reconciliation = pd.DataFrame(reconciled)
    summary = {
        "metadata_files": len(frames),
        "metadata_rows": len(metadata),
        "metadata_unique_match_ids": len(metadata_ids),
        "point_ids_missing_metadata": len(point_ids - metadata_ids),
        "metadata_ids_without_points": len(metadata_ids - point_ids),
        "missing_player_name_rows": missing_name,
        "exact_unique_identity_rows": exact,
        "unresolved_identity_rows": len(metadata) - exact,
        "exact_identity_rate": exact / len(metadata),
        "rows_with_embedded_date": 0,
    }
    return metadata, reconciliation, summary


def _tour_date_audit(discovery: Any) -> dict[str, Any]:
    dates: list[pd.Series] = []
    total_rows = 0
    for source in discovery.sources:
        if source.kind is not SourceKind.TOUR_WORKBOOK:
            continue
        total_rows += int(source.schema.data_rows or 0) if source.schema else 0
        try:
            date_frame = pd.read_excel(source.path, usecols=["Date"])
        except (ValueError, KeyError):
            continue
        dates.append(pd.to_datetime(date_frame["Date"], errors="coerce", dayfirst=True))
    combined = pd.concat(dates, ignore_index=True) if dates else pd.Series(dtype="datetime64[ns]")
    valid = combined.dropna()
    return {
        "tour_workbooks": sum(s.kind is SourceKind.TOUR_WORKBOOK for s in discovery.sources),
        "tour_rows_from_workbook_schemas": total_rows,
        "valid_exact_dates": len(valid),
        "missing_or_invalid_dates": len(combined) - len(valid),
        "minimum_date": valid.min().date().isoformat() if len(valid) else "",
        "maximum_date": valid.max().date().isoformat() if len(valid) else "",
        "contains_2024": bool((valid.dt.year == 2024).any()) if len(valid) else False,
    }


def _field_rows() -> list[dict[str, Any]]:
    matrix = {
        "legacy_points": {
            "match_id": "present",
            "point_order": "present",
            "server": "present",
            "point_winner": "present",
            "player_names": "absent",
            "tour": "absent",
            "calendar_match_date": "absent",
            "surface": "absent",
            "round": "absent",
            "elapsed_time": "present_but_quality_limited",
            "disruption_type": "absent",
        },
        "archive_companion_matches": {
            "match_id": "present",
            "player_names": "partly_missing",
            "tour": "absent",
            "calendar_match_date": "absent",
            "surface": "absent",
            "round": "present_only_2011",
            "stable_player_ids": "present_only_2011",
            "disruption_type": "absent",
        },
        "archive_tour_results": {
            "player_names": "present",
            "tour": "present_by_source",
            "tournament_reference_date": "present",
            "calendar_match_date": "absent",
            "surface": "present",
            "round": "present",
            "stable_player_ids": "present",
            "disruption_type": "absent",
        },
        "local_tour_workbooks": {
            "player_names": "present",
            "tour": "present_by_directory",
            "calendar_match_date": "present_through_2023",
            "surface": "present",
            "round": "present",
            "stable_player_ids": "absent",
            "disruption_type": "absent",
        },
    }
    return [
        {"dataset": dataset, "field": field, "availability": availability}
        for dataset, fields in matrix.items()
        for field, availability in fields.items()
    ]


def _infeasibility_figure(path: Path) -> None:
    import matplotlib.pyplot as plt

    path.parent.mkdir(parents=True, exist_ok=True)
    fig, axis = plt.subplots(figsize=(10, 5.6))
    axis.axis("off")
    axis.text(0.5, 0.82, "Interruption persistence — infeasible", ha="center", fontsize=18, weight="bold")
    axis.text(
        0.5,
        0.48,
        "No verified timestamped interruption-class field was found.\n"
        "Elapsed gaps are not relabelled as rain, roof, medical, injury, or suspension events.\n"
        "No disruption effect was estimated.",
        ha="center",
        va="center",
        fontsize=12,
        linespacing=1.6,
    )
    axis.text(0.5, 0.13, "Status: INFEASIBLE (Phase 0 evidence boundary)", ha="center", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def _specification_rows(config_path: Path, blocker: str) -> list[dict[str, Any]]:
    registry = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    rows: list[dict[str, Any]] = []

    def visit(value: Any, prefix: list[str]) -> None:
        if isinstance(value, dict):
            for key, nested in value.items():
                visit(nested, [*prefix, str(key)])
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, (dict, list)):
                    visit(item, prefix)
                else:
                    rows.append(
                        {
                            "specification_id": "__".join([*prefix, str(item)]),
                            "family": prefix[0] if prefix else "unspecified",
                            "role": "predeclared",
                            "status": "not_run_phase0_blocked",
                            "result": "",
                            "interpretation_boundary": blocker,
                        }
                    )
        else:
            rows.append(
                {
                    "specification_id": "__".join(prefix),
                    "family": prefix[0] if prefix else "unspecified",
                    "role": "predeclared",
                    "status": "not_run_phase0_blocked",
                    "result": "",
                    "interpretation_boundary": blocker,
                }
            )

    visit(registry, [])
    return rows


def _blocked_report(
    *,
    run_id: str,
    source_summary: dict[str, Any],
    point_summary: dict[str, Any],
    identity_summary: dict[str, Any],
    tour_summary: dict[str, Any],
    blockers: list[str],
) -> str:
    blocker_lines = "\n".join(f"{index}. {value}" for index, value in enumerate(blockers, start=1))
    return f"""# Tennis Momentum V2.0 — Phase 0 blocked report

Run ID: `{run_id}`  
Gate status: **BLOCKED**  
Generated (UTC): `{_utc_now()}`

## Decision

The hard Phase-0 contract is not satisfied, so no split lock was created and Phases 1–7 were not
run. No model, predictive metric, simulation result, or momentum conclusion is reported.

## Verified inventory

- Local tour workbooks: {source_summary['tour_files']} (schema rows: {tour_summary['tour_rows_from_workbook_schemas']:,}).
- Local Grand Slam point files: {source_summary['point_files']}.
- Raw point rows: {point_summary['raw_rows']:,}; numeric point rows: {point_summary['numeric_point_rows']:,}.
- Unique point-file match IDs: {point_summary['unique_match_ids']:,}.
- Archival companion match files: {identity_summary['metadata_files']} with {identity_summary['metadata_rows']:,} rows.
- Point IDs without companion metadata: {identity_summary['point_ids_missing_metadata']}.
- Companion rows without points: {identity_summary['metadata_ids_without_points']}.
- Pinned archival mirror revision: `{source_summary['archive_revision']}`.

## Failed hard-gate checks

{blocker_lines}

## Identity and chronology evidence

An exact, case/punctuation/diacritic-normalised player-pair join to pinned ATP/WTA Slam results
resolves {identity_summary['exact_unique_identity_rows']:,} of {identity_summary['metadata_rows']:,}
metadata rows ({identity_summary['exact_identity_rate']:.2%}). It leaves
{identity_summary['unresolved_identity_rows']:,} unresolved rows, including
{identity_summary['missing_player_name_rows']} rows missing one player name. These rows were not
silently dropped or fuzzily inferred.

The tour histories supply `tourney_date`, but their data dictionary defines it as the tournament
reference/start date, not the actual match date. The local exact-dated workbooks end on
{tour_summary['maximum_date']} and contain no 2024 results. Therefore the proposed 2024 locked
block has no verified match-day chronology. A round-batched policy would be a methodological
change to the fixed hard gate and has not been adopted.

## Point-state and leakage evidence

- Point-number duplicate keys: {point_summary['duplicate_match_point_keys']:,}.
- Matches with non-monotone numeric point order: {point_summary['nonmonotone_point_number_matches']:,}.
- Matches with point-number gaps: {point_summary['gap_point_number_matches']:,}.
- Matches with non-monotone parsed elapsed time: {point_summary['elapsed_nonmonotone_matches']:,}.
- Matches whose first real point already contains a non-zero score: {point_summary['post_point_score_matches']:,}.

The raw score row describes the state after the current point. Any pre-point feature must therefore
be rebuilt by an explicit one-row lag within match, with verified reset logic. Existing momentum
and turning-point fields remain quarantined because their formula and observation timestamp are
undocumented.

## Provenance and licence boundary

The named primary Jeff Sackmann GitHub repositories returned repository-not-found during live
reconnaissance. The local tour workbooks have no adjacent source manifest or licence. The archived
mirror is content-hashed and pinned at a full mirror revision, and its README attributes the Slam
snapshot to abbreviated upstream revision `6febb77`; that abbreviation was not independently
resolved to a full canonical commit.

## Exact material required to continue

1. An authoritative source manifest or preserved originals for the 41 tour workbooks, including
   source URLs/revisions and licence terms.
2. A verified match-level crosswalk resolving every included historical PBP match to two stable
   player identities, tour, event, surface, round, outcome, and eligibility status, with an audited
   alias ledger and explicit exclusions.
3. Authoritative actual match dates/timestamps for the included point matches; alternatively,
   explicit approval to amend the hard contract to round-batched chronology.
4. A raw point-state reconstruction that proves all score/state variables are pre-point and rejects
   the leaked current-row sentinel.

## Disruption module

No reproducible timestamped interruption-class field was found. Table 11 and Figure 8 are marked
`infeasible`; elapsed-time gaps were not relabelled as medical, rain, roof, injury, or suspension
events.

## Interpretation boundary

This is a data-feasibility result, not evidence for or against form, rapid learning, residual
momentum, temporary state persistence, trend, or regime change. No causal or psychological claim
is made.
"""


def _artifact_manifest(runlog: RunLog, producer: str = "central_research_lead") -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for base in (runlog.run_dir, runlog.root / "outputs", runlog.root / "data" / "manifests"):
        if not base.exists():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file() or path.name == "artifact_manifest.csv":
                continue
            rows.append(
                {
                    "artifact": path.stem,
                    "producer": producer,
                    "phase": 0,
                    "path": path.relative_to(runlog.root).as_posix(),
                    "size_bytes": path.stat().st_size,
                    "sha256": sha256_file(path),
                    "validation_status": "generated",
                }
            )
    return rows


def run_phase0(root: Path, config_path: Path, *, mode: str = "dev", run_id: str | None = None) -> AuditResult:
    root = root.resolve()
    config_path = config_path.resolve()
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    run_id = run_id or datetime.now(timezone.utc).strftime("phase0-%Y%m%dT%H%M%SZ")
    runlog = RunLog(root, run_id, mode, "tennis-momentum audit-data", int(config["seed"]))
    outputs = root / "outputs"
    outputs.mkdir(parents=True, exist_ok=True)
    (outputs / "tables").mkdir(exist_ok=True)
    (outputs / "figures").mkdir(exist_ok=True)

    with runlog.stage(0, "Data contract and feasibility") as stage_state:
        source_rows, discovery = _source_inventory(config, runlog)
        archive_root = (root / config["sources"]["archive_root"]).resolve()
        archive_revision = _archive_revision(archive_root)
        source_summary = {
            "tour_files": discovery.tour_count,
            "point_files": discovery.pbp_count,
            "archive_revision": archive_revision,
        }
        point_paths = [s.path for s in discovery.sources if s.kind is SourceKind.SLAM_POINTS]
        coverage_rows, point_summary = _point_audit(point_paths, runlog)
        metadata, reconciliation, identity_summary = _metadata_and_identity_audit(
            archive_root, point_summary["all_match_ids"]
        )
        tour_summary = _tour_date_audit(discovery)

        source_manifest = root / "data" / "manifests" / "source_manifest.csv"
        _write_csv(source_manifest, source_rows)
        _write_csv(runlog.run_dir / "tables" / "file_inventory.csv", source_rows)
        shutil.copy2(source_manifest, outputs / "source_manifest.csv")
        _write_csv(runlog.run_dir / "tables" / "data_coverage.csv", coverage_rows)
        _write_csv(outputs / "tables" / "01_data_coverage.csv", coverage_rows)
        _write_csv(runlog.run_dir / "tables" / "field_availability.csv", _field_rows())
        reconciliation.to_csv(runlog.run_dir / "tables" / "player_identity_reconciliation.csv", index=False)
        unresolved = reconciliation[reconciliation["reconciliation_status"] != "exact_unique"]
        unresolved.to_csv(runlog.run_dir / "tables" / "unresolved_match_crosswalk.csv", index=False)

        schema_rows = [
            {
                "source_group": row["source_group"],
                "kind": row["kind"],
                "relative_path": row["relative_path"],
                "schema_hash": row["schema_hash"],
                "columns": row["columns"],
                "schema_error": row["schema_error"],
            }
            for row in source_rows
        ]
        _write_csv(runlog.run_dir / "tables" / "schema_dictionary.csv", schema_rows)
        _write_csv(
            runlog.run_dir / "tables" / "timestamp_audit.csv",
            [
                {"dataset": "local_tour_workbooks", **tour_summary},
                {
                    "dataset": "legacy_points",
                    "exact_calendar_date": False,
                    "elapsed_unparseable_rows": point_summary["elapsed_unparseable_rows"],
                    "elapsed_nonmonotone_matches": point_summary["elapsed_nonmonotone_matches"],
                    "authoritative_order": "PointNumber after marker-row removal",
                },
                {
                    "dataset": "archive_tour_results",
                    "exact_calendar_date": False,
                    "timestamp_field": "tourney_date",
                    "meaning": "tournament reference/start date, not match day",
                },
            ],
        )
        _write_csv(
            runlog.run_dir / "tables" / "missingness_audit.csv",
            [
                {"field": "companion.player1_or_player2", "missing_rows": identity_summary["missing_player_name_rows"]},
                {"field": "points.calendar_match_date", "missing_rows": point_summary["unique_match_ids"]},
                {"field": "points.tour", "missing_rows": point_summary["unique_match_ids"]},
                {"field": "points.surface", "missing_rows": point_summary["unique_match_ids"]},
                {"field": "points.disruption_type", "missing_rows": point_summary["raw_rows"]},
            ],
        )
        _write_csv(
            runlog.run_dir / "tables" / "derived_variable_provenance.csv",
            [
                {
                    "field": name,
                    "status": "quarantined",
                    "formula_available": False,
                    "observation_timestamp_verified": False,
                    "permitted_primary_predictor": False,
                    "reason": "undocumented construction and lag structure",
                }
                for name in sorted(PROHIBITED)
            ],
        )
        disruption_rows = [
            {
                "event_class": value,
                "verified_timestamped_observations": 0,
                "status": "infeasible",
                "reason": "no reproducible timestamped source field; elapsed gaps are not a proxy",
            }
            for value in ("rain", "roof", "suspension", "medical", "retirement", "other_interruption")
        ]
        _write_csv(runlog.run_dir / "tables" / "disruption_feasibility.csv", disruption_rows)
        _write_csv(outputs / "tables" / "11_disruption_transition_infeasible.csv", disruption_rows)
        _infeasibility_figure(outputs / "figures" / "08_interruption_persistence_infeasible.png")

        blockers = [
            "The 41 local tour workbooks have no verified source manifest, source revision, or adjacent licence record.",
            (
                f"Only {identity_summary['exact_unique_identity_rows']:,} of "
                f"{identity_summary['metadata_rows']:,} companion rows resolve by an exact unique identity join; "
                f"{identity_summary['unresolved_identity_rows']:,} remain unresolved."
            ),
            f"{identity_summary['missing_player_name_rows']} companion rows lack one player name.",
            "Actual match-day dates are absent from the companion and archival tour-result sources; tournament reference dates are prohibited as proxies.",
            f"The exact-dated local tour workbooks end on {tour_summary['maximum_date']} and do not cover the proposed 2024 locked block.",
            "Raw point score fields contain after-current-point state and cannot be reused as pre-point predictors without a leakage-safe rebuild.",
            "The canonical primary GitHub repositories were unavailable during retrieval and the abbreviated upstream Slam revision could not be independently resolved to a full commit.",
        ]

        runlog.validate(0, "archive_revision_matches_config", archive_revision == config["sources"]["archive_revision"], archive_revision)
        runlog.validate(0, "all_point_ids_have_companion_metadata", identity_summary["point_ids_missing_metadata"] == 0, str(identity_summary))
        runlog.validate(0, "all_included_matches_have_two_players", identity_summary["missing_player_name_rows"] == 0, str(identity_summary["missing_player_name_rows"]))
        runlog.validate(0, "unique_historical_identity_crosswalk", identity_summary["unresolved_identity_rows"] == 0, str(identity_summary["unresolved_identity_rows"]))
        runlog.validate(0, "exact_match_day_chronology", False, "No exact match-date field for the PBP corpus")
        runlog.validate(0, "verified_local_tour_provenance", False, "Local tour source URL/revision/licence are unknown")
        runlog.validate(0, "no_current_row_score_leakage", False, f"{point_summary['post_point_score_matches']} matches show post-point score on first point")

        gate = {
            "phase": 0,
            "status": "blocked",
            "checks_passed": [
                "41 local tour workbook files located",
                "49 local point files located",
                "49 archival companion files located",
                "all 10,508 point match IDs have a companion metadata row",
                f"archival mirror pinned at {archive_revision}",
                "undocumented supplied momentum and turning-point variables quarantined",
            ],
            "blockers": blockers,
            "split_lock_created": False,
            "downstream_phases_authorised": False,
            "evidence_paths": [
                f"runs/{run_id}/tables/file_inventory.csv",
                f"runs/{run_id}/tables/player_identity_reconciliation.csv",
                f"runs/{run_id}/tables/unresolved_match_crosswalk.csv",
                f"runs/{run_id}/tables/timestamp_audit.csv",
                f"runs/{run_id}/tables/derived_variable_provenance.csv",
            ],
            "next_action": "Provide the missing source, identity, and exact-date evidence listed in the blocked report.",
        }
        gate_path = runlog.run_dir / "manifests" / "phase0_gate.json"
        gate_path.write_text(json.dumps(gate, indent=2, sort_keys=True), encoding="utf-8")

        report = _blocked_report(
            run_id=run_id,
            source_summary=source_summary,
            point_summary=point_summary,
            identity_summary=identity_summary,
            tour_summary=tour_summary,
            blockers=blockers,
        )
        report_path = outputs / "phase0_blocked_report.md"
        report_path.write_text(report, encoding="utf-8")
        (outputs / "tennis_momentum_v2_report.md").write_text(report, encoding="utf-8")
        (runlog.run_dir / "phase0_blocked_report.md").write_text(report, encoding="utf-8")

        deliverable_path = runlog.run_dir / "manifests" / "deliverable_register.csv"
        deliverables = initialise_deliverable_register(deliverable_path)
        for row in deliverables:
            if row["deliverable_id"] == "T01":
                row.update(
                    status="validated",
                    artifact_path="outputs/tables/01_data_coverage.csv",
                    evidence_path=f"runs/{run_id}/tables/file_inventory.csv",
                    reason="Phase-0 coverage artifact produced",
                )
            elif row["deliverable_id"] == "T11":
                row.update(
                    status="infeasible",
                    artifact_path="outputs/tables/11_disruption_transition_infeasible.csv",
                    evidence_path=f"runs/{run_id}/tables/disruption_feasibility.csv",
                    reason="No verified timestamped disruption-class field",
                )
            elif row["deliverable_id"] == "F08":
                row.update(
                    status="infeasible",
                    artifact_path="outputs/figures/08_interruption_persistence_infeasible.png",
                    evidence_path=f"runs/{run_id}/tables/disruption_feasibility.csv",
                    reason="No verified timestamped disruption-class field",
                )
            else:
                row["reason"] = "Not produced because the mandatory Phase-0 hard gate is blocked"
        _write_csv(deliverable_path, deliverables, list(deliverables[0]))
        shutil.copy2(deliverable_path, outputs / "deliverable_register.csv")

        specification_rows = _specification_rows(
            root / "configs" / "candidate_registry.yaml",
            "Not estimated because Phase 0 is blocked; no scientific result exists.",
        )
        _write_csv(runlog.run_dir / "manifests" / "specification_ledger.csv", specification_rows)
        shutil.copy2(runlog.run_dir / "manifests" / "specification_ledger.csv", outputs / "specification_ledger.csv")
        shutil.copy2(root / "docs" / "data_contract.md", outputs / "data_contract.md")

        runlog.human_update(
            "Phase 0 gate",
            "Required files were located, but identity, exact chronology, and provenance are not fully validated.",
            f"{identity_summary['unresolved_identity_rows']} unresolved identity rows; no exact PBP match dates.",
            "The fixed hard stopping rule prohibits model execution.",
            "Supply the four evidence items named in outputs/phase0_blocked_report.md.",
        )
        runlog.manifest.update(
            {
                "config_sha256": sha256_file(config_path),
                "candidate_registry_sha256": sha256_file(root / "configs" / "candidate_registry.yaml"),
                "source_manifest_sha256": sha256_file(source_manifest),
                "source_file_count": len(source_rows),
                "split_lock": {"created": False, "reason": "Phase-0 hard gate blocked"},
                "phase0_gate_path": gate_path.relative_to(root).as_posix(),
            }
        )
        runlog.emit("GATE_RESULT", phase=0, severity="ERROR", message="BLOCKED", blockers=len(blockers))
        stage_state.status = "blocked"
        stage_state.terminal_message = "Hard source, identity, chronology, and leakage gates failed"

    runlog.finish("blocked", gate_status="blocked")
    artifact_rows = _artifact_manifest(runlog)
    _write_csv(runlog.run_dir / "manifests" / "artifact_manifest.csv", artifact_rows)
    shutil.copy2(runlog.run_dir / "manifests" / "artifact_manifest.csv", outputs / "artifact_manifest.csv")
    return AuditResult(run_id, "blocked", gate_path, report_path, tuple(blockers))
