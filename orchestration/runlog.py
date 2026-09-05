"""Human-followable and machine-readable run logging."""

from __future__ import annotations

import csv
import hashlib
import importlib.metadata
import json
import platform
import subprocess
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any, Iterator

from rich.console import Console
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeElapsedColumn,
    TimeRemainingColumn,
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _git_state(root: Path) -> dict[str, str]:
    try:
        revision = subprocess.check_output(
            ["git", "-C", str(root), "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL
        ).strip()
        dirty = subprocess.check_output(
            ["git", "-C", str(root), "status", "--porcelain"], text=True
        ).strip()
        return {"revision": revision, "dirty": str(bool(dirty)).lower()}
    except (OSError, subprocess.CalledProcessError):
        return {"revision": "unversioned", "dirty": "unknown"}


def _versions() -> dict[str, str]:
    packages = ["numpy", "pandas", "pyarrow", "scikit-learn", "statsmodels", "rich", "typer"]
    versions: dict[str, str] = {"python": platform.python_version()}
    for package in packages:
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = "not-installed"
    return versions


@dataclass(slots=True)
class StageState:
    phase: int
    name: str
    started_at_utc: str
    start_clock: float
    status: str = "running"
    terminal_message: str = ""


class RunLog:
    """Persist a complete audit trail while keeping console progress visible."""

    def __init__(self, root: Path, run_id: str, mode: str, command: str, seed: int) -> None:
        self.root = root.resolve()
        self.run_id = run_id
        self.mode = mode
        self.command = command
        self.seed = seed
        self.run_dir = self.root / "runs" / run_id
        self.logs_dir = self.run_dir / "logs"
        self.manifests_dir = self.run_dir / "manifests"
        for directory in (self.logs_dir, self.manifests_dir, self.run_dir / "tables", self.run_dir / "figures", self.run_dir / "checkpoints", self.run_dir / "models"):
            directory.mkdir(parents=True, exist_ok=True)
        self.console = Console()
        self.events_path = self.logs_dir / "events.jsonl"
        self.stage_rows: list[dict[str, Any]] = []
        self.warnings: list[dict[str, Any]] = []
        self.errors: list[dict[str, Any]] = []
        self.validation_rows: list[dict[str, Any]] = []
        self.human_lines = [f"# Run {run_id}", "", f"Started: {utc_now()}", ""]
        self.manifest: dict[str, Any] = {
            "run_id": run_id,
            "mode": mode,
            "command": command,
            "seed": seed,
            "started_at_utc": utc_now(),
            "status": "running",
            "git": _git_state(self.root),
            "environment": _versions(),
        }
        self._write_manifest()

    def _write_manifest(self) -> None:
        path = self.manifests_dir / "run_manifest.json"
        path.write_text(json.dumps(self.manifest, indent=2, sort_keys=True), encoding="utf-8")

    def emit(self, event: str, *, phase: int, severity: str = "INFO", message: str, **detail: Any) -> None:
        row = {
            "run_id": self.run_id,
            "timestamp_utc": utc_now(),
            "event": event,
            "phase": phase,
            "severity": severity,
            "message": message,
            **detail,
        }
        with self.events_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, sort_keys=True, default=str) + "\n")
        style = {"INFO": "green", "WARNING": "yellow", "ERROR": "bold red"}.get(severity, "white")
        self.console.print(f"[{row['timestamp_utc']}] [PHASE {phase}] {event} | {message}", style=style)

    @contextmanager
    def stage(self, phase: int, name: str) -> Iterator[StageState]:
        state = StageState(phase, name, utc_now(), perf_counter())
        self.emit("PHASE_START", phase=phase, message=name)
        try:
            yield state
        except Exception as exc:
            elapsed = perf_counter() - state.start_clock
            row = {"phase": phase, "name": name, "status": "error", "elapsed_seconds": elapsed}
            self.stage_rows.append(row)
            self.errors.append({**row, "error": repr(exc)})
            self.emit("PHASE_BLOCKED", phase=phase, severity="ERROR", message=str(exc), elapsed_seconds=elapsed)
            self.flush_tables()
            raise
        else:
            elapsed = perf_counter() - state.start_clock
            if state.status == "blocked":
                self.stage_rows.append(
                    {"phase": phase, "name": name, "status": "blocked", "elapsed_seconds": elapsed}
                )
                self.emit(
                    "PHASE_BLOCKED",
                    phase=phase,
                    severity="ERROR",
                    message=state.terminal_message or name,
                    elapsed_seconds=elapsed,
                )
            else:
                self.stage_rows.append(
                    {"phase": phase, "name": name, "status": "complete", "elapsed_seconds": elapsed}
                )
                self.emit("PHASE_COMPLETE", phase=phase, message=name, elapsed_seconds=elapsed)

    def progress(self, description: str, total: int | None = None) -> Progress:
        progress = Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            MofNCompleteColumn(),
            TimeElapsedColumn(),
            TimeRemainingColumn(),
            console=self.console,
            transient=False,
            disable=self.mode == "test",
        )
        progress.add_task(description, total=total)
        return progress

    def validate(self, phase: int, check: str, passed: bool, evidence: str = "") -> None:
        row = {"phase": phase, "check": check, "passed": passed, "evidence": evidence}
        self.validation_rows.append(row)
        if not passed:
            self.warnings.append({"phase": phase, "check": check, "evidence": evidence})

    def human_update(self, heading: str, observation: str, evidence: str, implication: str, next_action: str) -> None:
        self.human_lines.extend(
            [
                f"## {heading}",
                "",
                f"- Observation: {observation}",
                f"- Evidence: {evidence}",
                f"- Research implication: {implication}",
                f"- Next action: {next_action}",
                "",
            ]
        )

    @staticmethod
    def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
        if not rows:
            path.write_text("", encoding="utf-8")
            return
        columns = sorted({key for row in rows for key in row})
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)

    def flush_tables(self) -> None:
        self._write_csv(self.logs_dir / "stage_status.csv", self.stage_rows)
        self._write_csv(self.logs_dir / "warnings.csv", self.warnings)
        self._write_csv(self.logs_dir / "errors.csv", self.errors)
        self._write_csv(self.logs_dir / "validation_summary.csv", self.validation_rows)
        (self.logs_dir / "human_progress.md").write_text("\n".join(self.human_lines), encoding="utf-8")

    def finish(self, status: str, *, gate_status: str = "") -> None:
        self.flush_tables()
        self.manifest.update(
            {"status": status, "gate_status": gate_status, "completed_at_utc": utc_now()}
        )
        self._write_manifest()
        self.emit("RUN_COMPLETE", phase=0, message=f"status={status}; gate={gate_status}")
