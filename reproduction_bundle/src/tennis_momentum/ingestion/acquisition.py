"""Safe acquisition of immutable, commit-pinned upstream metadata files."""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import BinaryIO, Callable, Iterable, Iterator
from urllib.parse import quote
from urllib.request import urlopen

from .sources import SourceEvidence, SourceKind, inspect_source, sha256_file


_FULL_GIT_SHA = re.compile(r"^[0-9a-f]{40}$")
_SAFE_REPOSITORY_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
_PBP_BASENAME = re.compile(
    r"^(?P<prefix>\d{4}-(?:ausopen|frenchopen|usopen|wimbledon))-points\.csv$",
    re.IGNORECASE,
)


class AcquisitionError(RuntimeError):
    """Acquisition cannot preserve or verify the requested source."""


@dataclass(frozen=True)
class PinnedGitHubFile:
    """One raw GitHub file identified by an immutable full commit SHA."""

    owner: str
    repository: str
    revision: str
    repo_path: str
    expected_sha256: str | None = None

    def __post_init__(self) -> None:
        if self.owner in {".", ".."} or not _SAFE_REPOSITORY_NAME.fullmatch(self.owner):
            raise ValueError(f"unsafe GitHub owner: {self.owner!r}")
        if self.repository in {".", ".."} or not _SAFE_REPOSITORY_NAME.fullmatch(
            self.repository
        ):
            raise ValueError(f"unsafe GitHub repository: {self.repository!r}")
        if not _FULL_GIT_SHA.fullmatch(self.revision):
            raise ValueError("revision must be a lowercase, full 40-character Git commit SHA")
        path = PurePosixPath(self.repo_path)
        if path.is_absolute() or not path.parts or any(part in {"", ".", ".."} for part in path.parts):
            raise ValueError(f"unsafe repository path: {self.repo_path!r}")
        if self.expected_sha256 is not None and not re.fullmatch(
            r"[0-9a-f]{64}", self.expected_sha256
        ):
            raise ValueError("expected_sha256 must be a lowercase 64-character SHA-256")

    @property
    def url(self) -> str:
        return (
            "https://raw.githubusercontent.com/"
            f"{self.owner}/{self.repository}/{self.revision}/"
            f"{quote(self.repo_path, safe='/')}"
        )

    @property
    def storage_path(self) -> PurePosixPath:
        return PurePosixPath(self.owner, self.repository, self.revision, self.repo_path)


@dataclass(frozen=True)
class AcquisitionResult:
    specification: PinnedGitHubFile
    destination: Path
    status: str
    sha256: str
    size_bytes: int
    content_hash_verified: bool
    source: SourceEvidence


def _default_open(url: str, timeout: float) -> BinaryIO:
    return urlopen(url, timeout=timeout)  # noqa: S310 - host is fixed by PinnedGitHubFile


def _chunks(stream: BinaryIO, chunk_size: int) -> Iterator[bytes]:
    while chunk := stream.read(chunk_size):
        yield chunk


def _destination(root: Path, relative: PurePosixPath) -> Path:
    candidate = root.joinpath(*relative.parts).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as error:
        raise AcquisitionError(f"destination escapes acquisition root: {candidate}") from error
    return candidate


def acquire_pinned_file(
    specification: PinnedGitHubFile,
    destination_root: str | Path,
    *,
    opener: Callable[[str, float], BinaryIO] = _default_open,
    timeout: float = 30.0,
    max_bytes: int = 50 * 1024 * 1024,
    chunk_size: int = 1024 * 1024,
) -> AcquisitionResult:
    """Download once into a commit-addressed path; never overwrite differing bytes.

    A caller-provided expected content hash gives independent content verification.
    Without it, commit pinning and the observed SHA-256 are recorded, but
    ``content_hash_verified`` is false so the Phase-0 gate cannot overstate proof.
    """

    if timeout <= 0 or max_bytes <= 0 or chunk_size <= 0:
        raise ValueError("timeout, max_bytes, and chunk_size must be positive")
    root = Path(destination_root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    destination = _destination(root, specification.storage_path)
    destination.parent.mkdir(parents=True, exist_ok=True)

    if destination.exists():
        if not destination.is_file():
            raise AcquisitionError(f"destination exists and is not a file: {destination}")
        observed = sha256_file(destination)
        expected = specification.expected_sha256
        if expected is not None and observed != expected:
            raise AcquisitionError(
                f"existing file hash mismatch; refusing overwrite: {destination}"
            )
        source = inspect_source(
            destination,
            root=root,
            kind=SourceKind.SLAM_MATCHES,
        )
        return AcquisitionResult(
            specification=specification,
            destination=destination,
            status="existing_verified" if expected is not None else "existing_observed",
            sha256=observed,
            size_bytes=destination.stat().st_size,
            content_hash_verified=expected is not None,
            source=source,
        )

    digest = hashlib.sha256()
    bytes_written = 0
    temp_path: Path | None = None
    try:
        with opener(specification.url, timeout) as response:
            with tempfile.NamedTemporaryFile(
                mode="wb", dir=destination.parent, prefix=".partial-", delete=False
            ) as temporary:
                temp_path = Path(temporary.name)
                for chunk in _chunks(response, chunk_size):
                    bytes_written += len(chunk)
                    if bytes_written > max_bytes:
                        raise AcquisitionError(
                            f"download exceeds max_bytes={max_bytes}: {specification.url}"
                        )
                    digest.update(chunk)
                    temporary.write(chunk)
                temporary.flush()
                os.fsync(temporary.fileno())

        observed = digest.hexdigest()
        expected = specification.expected_sha256
        if expected is not None and observed != expected:
            raise AcquisitionError(
                f"download hash mismatch for {specification.repo_path}: "
                f"observed={observed}; expected={expected}"
            )
        try:
            # The temporary file is in the same directory, so a hard link gives
            # us an atomic create-if-absent operation. Unlike os.replace, it can
            # never overwrite a source created by a concurrent process.
            os.link(temp_path, destination)
        except FileExistsError as error:
            raise AcquisitionError(
                f"destination appeared during download; refusing overwrite: {destination}"
            ) from error
        temp_path.unlink()
        temp_path = None
    except AcquisitionError:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
        raise
    except Exception as error:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
        raise AcquisitionError(
            f"failed to acquire {specification.url}: {type(error).__name__}: {error}"
        ) from error

    source = inspect_source(destination, root=root, kind=SourceKind.SLAM_MATCHES)
    return AcquisitionResult(
        specification=specification,
        destination=destination,
        status="downloaded_verified" if specification.expected_sha256 else "downloaded_observed",
        sha256=observed,
        size_bytes=bytes_written,
        content_hash_verified=specification.expected_sha256 is not None,
        source=source,
    )


def build_slam_companion_specs(
    point_files: Iterable[str | Path],
    *,
    revision: str,
    owner: str = "JeffSackmann",
    repository: str = "tennis_slam_pointbypoint",
    expected_hashes: dict[str, str] | None = None,
) -> tuple[PinnedGitHubFile, ...]:
    """Create one root-level ``*-matches.csv`` request per validated point basename."""

    hashes = expected_hashes or {}
    specifications: list[PinnedGitHubFile] = []
    seen: set[str] = set()
    for item in point_files:
        name = Path(item).name.lower()
        match = _PBP_BASENAME.fullmatch(name)
        if match is None:
            raise ValueError(f"unsupported Slam point filename: {Path(item).name}")
        companion = f"{match.group('prefix')}-matches.csv"
        if companion in seen:
            raise ValueError(f"duplicate Slam point basename: {name}")
        seen.add(companion)
        specifications.append(
            PinnedGitHubFile(
                owner=owner,
                repository=repository,
                revision=revision,
                repo_path=companion,
                expected_sha256=hashes.get(companion),
            )
        )
    return tuple(sorted(specifications, key=lambda item: item.repo_path))
