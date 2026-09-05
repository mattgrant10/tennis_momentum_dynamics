"""Read-only discovery, hashing, and schema inspection for Phase 0.

All paths are resolved before use and no source file is opened for writing.  The
module intentionally avoids pandas so the hard Phase-0 provenance gate can run
before the project's analytical dependency stack is available.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import zipfile
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Iterable, Sequence
from xml.etree import ElementTree


EXPECTED_TOUR_FILES = 41
EXPECTED_PBP_FILES = 49
_YEAR_EVENT_RE = re.compile(
    r"^(?P<year>\d{4})-(?P<event>ausopen|frenchopen|usopen|wimbledon)-points\.csv$",
    re.IGNORECASE,
)


class SourceKind(str, Enum):
    """The only local source classes accepted by the V2 Phase-0 audit."""

    TOUR_WORKBOOK = "tour_workbook"
    SLAM_POINTS = "slam_points"
    SLAM_MATCHES = "slam_matches"


class SchemaInspectionUnavailable(RuntimeError):
    """Raised when a format requires an unavailable optional reader."""


@dataclass(frozen=True)
class SchemaEvidence:
    """Minimal, deterministic evidence about a table schema."""

    format: str
    columns: tuple[str, ...]
    schema_sha256: str
    data_rows: int | None = None
    sheet_name: str | None = None


@dataclass(frozen=True)
class SourceEvidence:
    """Immutable evidence recorded for one discovered local source."""

    path: Path
    relative_path: str
    kind: SourceKind
    size_bytes: int
    sha256: str
    schema: SchemaEvidence | None
    schema_error: str | None


@dataclass(frozen=True)
class DiscoveryReport:
    """Inventory plus explicit cardinality-gate results."""

    root: Path
    sources: tuple[SourceEvidence, ...]
    expected_tour_files: int = EXPECTED_TOUR_FILES
    expected_pbp_files: int = EXPECTED_PBP_FILES

    @property
    def tour_count(self) -> int:
        return sum(source.kind is SourceKind.TOUR_WORKBOOK for source in self.sources)

    @property
    def pbp_count(self) -> int:
        return sum(source.kind is SourceKind.SLAM_POINTS for source in self.sources)

    @property
    def companion_count(self) -> int:
        return sum(source.kind is SourceKind.SLAM_MATCHES for source in self.sources)

    @property
    def count_gate_passed(self) -> bool:
        return (
            self.tour_count == self.expected_tour_files
            and self.pbp_count == self.expected_pbp_files
        )

    @property
    def count_failures(self) -> tuple[str, ...]:
        failures: list[str] = []
        if self.tour_count != self.expected_tour_files:
            failures.append(
                f"tour_workbook_count={self.tour_count}; expected={self.expected_tour_files}"
            )
        if self.pbp_count != self.expected_pbp_files:
            failures.append(
                f"slam_points_count={self.pbp_count}; expected={self.expected_pbp_files}"
            )
        return tuple(failures)


def sha256_file(path: str | Path, *, chunk_size: int = 1024 * 1024) -> str:
    """Return the SHA-256 of a regular file without loading it into memory."""

    file_path = Path(path).resolve(strict=True)
    if not file_path.is_file():
        raise ValueError(f"not a regular file: {file_path}")
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")

    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def schema_fingerprint(format_name: str, columns: Sequence[str]) -> str:
    """Hash a canonical representation of format and ordered column names."""

    payload = json.dumps(
        {"columns": list(columns), "format": format_name.lower()},
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def inspect_csv_schema(
    path: str | Path,
    *,
    count_rows: bool = False,
    encoding: str = "utf-8-sig",
) -> SchemaEvidence:
    """Inspect a CSV header and optionally count logical data records."""

    file_path = Path(path).resolve(strict=True)
    with file_path.open("r", encoding=encoding, newline="") as handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration as error:
            raise ValueError(f"CSV is empty: {file_path}") from error
        columns = tuple(column.strip() for column in header)
        if not columns or not any(columns):
            raise ValueError(f"CSV has an empty header: {file_path}")
        if len(columns) != len(set(columns)):
            duplicates = sorted({name for name in columns if columns.count(name) > 1})
            raise ValueError(f"CSV has duplicate columns {duplicates}: {file_path}")
        data_rows = sum(1 for _ in reader) if count_rows else None

    return SchemaEvidence(
        format="csv",
        columns=columns,
        schema_sha256=schema_fingerprint("csv", columns),
        data_rows=data_rows,
    )


def _xlsx_shared_strings(archive: zipfile.ZipFile) -> list[str]:
    try:
        content = archive.read("xl/sharedStrings.xml")
    except KeyError:
        return []
    root = ElementTree.fromstring(content)
    namespace = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    return [
        "".join(node.text or "" for node in item.iter(f"{namespace}t"))
        for item in root.iter(f"{namespace}si")
    ]


def _xlsx_first_sheet_path(archive: zipfile.ZipFile) -> tuple[str, str | None]:
    namespace = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    relationships = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
    first_sheet = workbook.find(f".//{namespace}sheet")
    if first_sheet is None:
        raise ValueError("XLSX workbook contains no sheets")
    relationship_id = first_sheet.attrib[f"{relationships}id"]
    sheet_name = first_sheet.attrib.get("name")

    package_relationships = "{http://schemas.openxmlformats.org/package/2006/relationships}"
    rels = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    target = None
    for relation in rels.iter(f"{package_relationships}Relationship"):
        if relation.attrib.get("Id") == relationship_id:
            target = relation.attrib.get("Target")
            break
    if target is None:
        raise ValueError(f"XLSX sheet relationship is unresolved: {relationship_id}")
    if target.startswith("/"):
        archive_path = target.lstrip("/")
    else:
        archive_path = str(Path("xl") / target)
    # Relationship targets can contain "../"; Pure archive normalization is safe.
    parts: list[str] = []
    for part in Path(archive_path).parts:
        if part == "..":
            if parts:
                parts.pop()
        elif part not in ("", "."):
            parts.append(part)
    return "/".join(parts), sheet_name


def _xlsx_cell_text(cell: ElementTree.Element, shared: Sequence[str]) -> str:
    namespace = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    cell_type = cell.attrib.get("t")
    if cell_type == "inlineStr":
        return "".join(node.text or "" for node in cell.iter(f"{namespace}t"))
    value = cell.find(f"{namespace}v")
    if value is None or value.text is None:
        return ""
    if cell_type == "s":
        index = int(value.text)
        if index >= len(shared):
            raise ValueError(f"XLSX shared-string index out of range: {index}")
        return shared[index]
    return value.text


def _xlsx_column_index(cell: ElementTree.Element, fallback: int) -> int:
    reference = cell.attrib.get("r", "")
    letters = "".join(character for character in reference if character.isalpha()).upper()
    if not letters:
        return fallback
    index = 0
    for character in letters:
        index = index * 26 + (ord(character) - ord("A") + 1)
    return index - 1


def _xlsx_row_values(
    row: ElementTree.Element, shared: Sequence[str], namespace: str
) -> tuple[str, ...]:
    indexed: dict[int, str] = {}
    fallback = 0
    for cell in row.findall(f"{namespace}c"):
        index = _xlsx_column_index(cell, fallback)
        indexed[index] = _xlsx_cell_text(cell, shared).strip()
        fallback = index + 1
    if not indexed:
        return ()
    return tuple(indexed.get(index, "") for index in range(max(indexed) + 1))


def _inspect_xlsx_schema(path: Path) -> SchemaEvidence:
    namespace = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with zipfile.ZipFile(path) as archive:
        shared = _xlsx_shared_strings(archive)
        sheet_path, sheet_name = _xlsx_first_sheet_path(archive)
        sheet = ElementTree.fromstring(archive.read(sheet_path))
        rows = sheet.findall(f".//{namespace}row")
        populated_rows = [
            values
            for row in rows
            if any(values := _xlsx_row_values(row, shared, namespace))
        ]
        first_values = populated_rows[0] if populated_rows else None
        if first_values is None:
            raise ValueError(f"XLSX first sheet contains no populated row: {path}")
        data_rows = max(0, len(populated_rows) - 1)
    return SchemaEvidence(
        format="xlsx",
        columns=first_values,
        schema_sha256=schema_fingerprint("xlsx", first_values),
        data_rows=data_rows,
        sheet_name=sheet_name,
    )


def _inspect_xls_schema(path: Path) -> SchemaEvidence:
    try:
        import xlrd  # type: ignore[import-not-found]
    except ImportError as error:
        raise SchemaInspectionUnavailable(
            "legacy .xls schema inspection requires the optional 'xlrd' dependency"
        ) from error
    try:
        workbook = xlrd.open_workbook(path, on_demand=True)
    except Exception as error:
        # xlrd exposes format-specific exception types from internal modules.
        # Convert those into the public evidence-preserving failure contract.
        raise ValueError(f"cannot inspect XLS workbook {path}: {error}") from error
    try:
        sheet = workbook.sheet_by_index(0)
        if sheet.nrows == 0:
            raise ValueError(f"XLS first sheet contains no populated row: {path}")
        columns = tuple(str(sheet.cell_value(0, index)).strip() for index in range(sheet.ncols))
        return SchemaEvidence(
            format="xls",
            columns=columns,
            schema_sha256=schema_fingerprint("xls", columns),
            data_rows=max(0, sheet.nrows - 1),
            sheet_name=sheet.name,
        )
    finally:
        workbook.release_resources()


def inspect_source(path: str | Path, *, root: str | Path, kind: SourceKind) -> SourceEvidence:
    """Hash and inspect one source while preserving inspection failures as evidence."""

    source = Path(path).resolve(strict=True)
    source_root = Path(root).resolve(strict=True)
    try:
        relative_path = source.relative_to(source_root).as_posix()
    except ValueError as error:
        raise ValueError(f"source is outside declared root: {source}") from error

    schema: SchemaEvidence | None = None
    schema_error: str | None = None
    try:
        if source.suffix.lower() == ".csv":
            schema = inspect_csv_schema(source)
        elif source.suffix.lower() == ".xlsx":
            schema = _inspect_xlsx_schema(source)
        elif source.suffix.lower() == ".xls":
            schema = _inspect_xls_schema(source)
        else:
            raise SchemaInspectionUnavailable(f"unsupported table format: {source.suffix}")
    except (SchemaInspectionUnavailable, ValueError, KeyError, zipfile.BadZipFile) as error:
        schema_error = f"{type(error).__name__}: {error}"

    return SourceEvidence(
        path=source,
        relative_path=relative_path,
        kind=kind,
        size_bytes=source.stat().st_size,
        sha256=sha256_file(source),
        schema=schema,
        schema_error=schema_error,
    )


def _classified_paths(root: Path) -> Iterable[tuple[Path, SourceKind]]:
    tour_root = root / "Tour"
    pbp_root = root / "PBP"
    if tour_root.is_dir():
        for path in sorted(tour_root.rglob("*")):
            if path.is_file() and path.suffix.lower() in {".xls", ".xlsx"}:
                yield path, SourceKind.TOUR_WORKBOOK
    if pbp_root.is_dir():
        for path in sorted(pbp_root.rglob("*.csv")):
            lower_name = path.name.lower()
            if _YEAR_EVENT_RE.fullmatch(lower_name):
                yield path, SourceKind.SLAM_POINTS
            elif lower_name.endswith("-matches.csv"):
                yield path, SourceKind.SLAM_MATCHES


def discover_local_sources(
    collated_root: str | Path,
    *,
    expected_tour_files: int = EXPECTED_TOUR_FILES,
    expected_pbp_files: int = EXPECTED_PBP_FILES,
) -> DiscoveryReport:
    """Discover and fingerprint the explicitly supported local corpus.

    ``collated_root`` must be the directory containing ``Tour`` and ``PBP``.
    Unrelated CSVs and spreadsheets are ignored by construction.
    """

    root = Path(collated_root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"collated root is not a directory: {root}")
    sources = tuple(
        inspect_source(path, root=root, kind=kind)
        for path, kind in _classified_paths(root)
    )
    return DiscoveryReport(
        root=root,
        sources=sources,
        expected_tour_files=expected_tour_files,
        expected_pbp_files=expected_pbp_files,
    )
