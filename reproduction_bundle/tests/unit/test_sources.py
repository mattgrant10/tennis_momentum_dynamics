from __future__ import annotations

import hashlib
import io
import zipfile
from pathlib import Path

import pytest

from tennis_momentum.ingestion import (
    AcquisitionError,
    PinnedGitHubFile,
    SourceKind,
    acquire_pinned_file,
    build_slam_companion_specs,
    discover_local_sources,
    inspect_csv_schema,
    inspect_source,
    schema_fingerprint,
    sha256_file,
)


PIN = "a" * 40


class Response(io.BytesIO):
    def __enter__(self) -> "Response":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


def test_hash_and_csv_schema_are_deterministic(tmp_path: Path) -> None:
    table = tmp_path / "sample.csv"
    table.write_text("match_id,player1,player2\n1,A,B\n", encoding="utf-8")

    assert sha256_file(table) == hashlib.sha256(table.read_bytes()).hexdigest()
    evidence = inspect_csv_schema(table, count_rows=True)
    assert evidence.columns == ("match_id", "player1", "player2")
    assert evidence.data_rows == 1
    assert evidence.schema_sha256 == schema_fingerprint("csv", evidence.columns)


def test_discovery_classifies_only_supported_sources_and_applies_count_gate(
    tmp_path: Path,
) -> None:
    tour = tmp_path / "Tour" / "atp_mens_tour"
    points = tmp_path / "PBP" / "Wimbledon"
    tour.mkdir(parents=True)
    points.mkdir(parents=True)
    # A legacy workbook can still be hashed when optional xlrd is unavailable.
    (tour / "2023.xls").write_bytes(b"legacy-workbook-placeholder")
    (points / "2024-wimbledon-points.csv").write_text(
        "match_id,PointWinner\n2024-wimbledon-1101,1\n", encoding="utf-8"
    )
    (points / "notes.csv").write_text("ignore,me\n", encoding="utf-8")

    report = discover_local_sources(
        tmp_path, expected_tour_files=1, expected_pbp_files=1
    )

    assert report.count_gate_passed
    assert report.tour_count == 1
    assert report.pbp_count == 1
    assert {item.kind for item in report.sources} == {
        SourceKind.TOUR_WORKBOOK,
        SourceKind.SLAM_POINTS,
    }
    legacy = next(item for item in report.sources if item.kind is SourceKind.TOUR_WORKBOOK)
    assert legacy.sha256
    assert legacy.schema is None
    assert legacy.schema_error is not None


def test_discovery_exposes_count_failure(tmp_path: Path) -> None:
    (tmp_path / "Tour").mkdir()
    (tmp_path / "PBP").mkdir()
    report = discover_local_sources(tmp_path)
    assert not report.count_gate_passed
    assert report.count_failures == (
        "tour_workbook_count=0; expected=41",
        "slam_points_count=0; expected=49",
    )


def test_xlsx_schema_preserves_blank_header_positions(tmp_path: Path) -> None:
    workbook = tmp_path / "2024.xlsx"
    with zipfile.ZipFile(workbook, "w") as archive:
        archive.writestr(
            "xl/workbook.xml",
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Data" sheetId="1" r:id="rId1"/></sheets></workbook>',
        )
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
        )
        archive.writestr(
            "xl/worksheets/sheet1.xml",
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetData><row r="1">'
            '<c r="A1" t="inlineStr"><is><t>Winner</t></is></c>'
            '<c r="C1" t="inlineStr"><is><t>Loser</t></is></c>'
            '</row><row r="2"><c r="A2" t="inlineStr"><is><t>A</t></is></c>'
            '<c r="C2" t="inlineStr"><is><t>B</t></is></c></row></sheetData></worksheet>',
        )

    source = inspect_source(
        workbook, root=tmp_path, kind=SourceKind.TOUR_WORKBOOK
    )
    assert source.schema_error is None
    assert source.schema is not None
    assert source.schema.columns == ("Winner", "", "Loser")
    assert source.schema.data_rows == 1
    assert source.schema.sheet_name == "Data"


def test_pinned_spec_rejects_branches_and_path_traversal() -> None:
    with pytest.raises(ValueError, match="full 40-character"):
        PinnedGitHubFile("JeffSackmann", "repo", "main", "file.csv")
    with pytest.raises(ValueError, match="unsafe repository path"):
        PinnedGitHubFile("JeffSackmann", "repo", PIN, "../file.csv")
    quoted = PinnedGitHubFile("JeffSackmann", "repo", PIN, "folder/a file.csv")
    assert quoted.url.endswith("/folder/a%20file.csv")


def test_companion_specs_are_exact_and_deduplicated() -> None:
    specs = build_slam_companion_specs(
        ["2024-wimbledon-points.csv", "/source/2024-usopen-points.csv"],
        revision=PIN,
    )
    assert [item.repo_path for item in specs] == [
        "2024-usopen-matches.csv",
        "2024-wimbledon-matches.csv",
    ]
    assert all(f"/{PIN}/" in item.url for item in specs)

    with pytest.raises(ValueError, match="duplicate"):
        build_slam_companion_specs(
            ["a/2024-usopen-points.csv", "b/2024-usopen-points.csv"], revision=PIN
        )


def test_acquisition_is_atomic_hash_checked_and_non_overwriting(tmp_path: Path) -> None:
    payload = b"match_id,player1,player2\n1,A,B\n"
    expected = hashlib.sha256(payload).hexdigest()
    spec = PinnedGitHubFile(
        "JeffSackmann",
        "tennis_slam_pointbypoint",
        PIN,
        "2024-wimbledon-matches.csv",
        expected,
    )
    calls: list[tuple[str, float]] = []

    def opener(url: str, timeout: float) -> Response:
        calls.append((url, timeout))
        return Response(payload)

    result = acquire_pinned_file(spec, tmp_path, opener=opener)
    assert result.status == "downloaded_verified"
    assert result.content_hash_verified
    assert result.destination.read_bytes() == payload
    assert result.source.schema is not None
    assert calls == [(spec.url, 30.0)]

    # A second call verifies the immutable local snapshot without touching network.
    existing = acquire_pinned_file(
        spec,
        tmp_path,
        opener=lambda *_: (_ for _ in ()).throw(AssertionError("network called")),
    )
    assert existing.status == "existing_verified"

    result.destination.write_bytes(b"different")
    with pytest.raises(AcquisitionError, match="refusing overwrite"):
        acquire_pinned_file(spec, tmp_path, opener=opener)


def test_failed_download_leaves_no_partial_or_final_file(tmp_path: Path) -> None:
    payload = b"too-large"
    spec = PinnedGitHubFile(
        "JeffSackmann",
        "tennis_slam_pointbypoint",
        PIN,
        "2024-usopen-matches.csv",
    )

    with pytest.raises(AcquisitionError, match="exceeds"):
        acquire_pinned_file(
            spec, tmp_path, opener=lambda *_: Response(payload), max_bytes=3
        )
    assert not list(tmp_path.rglob("2024-usopen-matches.csv"))
    assert not list(tmp_path.rglob(".partial-*"))
