"""Detailed followable logging for the unsafe demo, isolated from research execution."""

from __future__ import annotations

import json
from contextlib import contextmanager
from time import perf_counter

import pandas as pd
import yaml
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeElapsedColumn,
    TimeRemainingColumn,
)
from rich.table import Column, Table

from tennis_momentum.orchestration.runlog import RunLog, StageState, sha256_file, utc_now

WARNING = "UNSAFE DEMO — INVALID FOR SCIENTIFIC INFERENCE"


def write_table(path, frame):
    frame = frame.copy()
    if frame.empty:
        frame = pd.DataFrame(
            [{"record_type": "no_records"}], columns=[*frame.columns, "record_type"]
        )
    frame["warning"] = WARNING
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)


class DemoLog(RunLog):
    """Two live progress rows, structured events, previews and persistent stage narratives."""

    def __init__(self, root, run_id, mode, command, seed):
        self.started_clock = perf_counter()
        self.active_phase = 0
        self.active_stage = "initialization"
        self.unit = ""
        self.completed = 0
        self.total = 0
        self.unit_clock = perf_counter()
        self.display = None
        defaults = {
            "level": "INFO" if mode == "prod" else "DEBUG",
            "show_progress": mode != "test",
            "emit_previews": mode != "prod",
        }
        config = root / "configs/logging.yaml"
        settings = yaml.safe_load(config.read_text()) if config.exists() else {}
        self.settings = {**defaults, **settings.get("modes", {}).get(mode, {})}
        # Test execution never animates, even if a config is accidentally mis-set.
        self.settings["show_progress"] = bool(self.settings["show_progress"] and mode != "test")
        super().__init__(root, run_id, mode, command, seed)
        self.manifest.update(
            warning=WARNING,
            logging_settings=self.settings,
            logging_config_sha256=sha256_file(config) if config.exists() else None,
        )
        self.human_lines.insert(0, WARNING)
        self.console_path = self.logs_dir / "console.log"
        self.console_path.write_text(WARNING + "\n", encoding="utf-8")
        self.console.print(WARNING, style="bold red", markup=False)
        self.display = Progress(
            SpinnerColumn(),
            TextColumn(
                "{task.description}", table_column=Column(max_width=32, overflow="ellipsis")
            ),
            BarColumn(),
            MofNCompleteColumn(),
            TimeElapsedColumn(),
            TimeRemainingColumn(),
            TextColumn("warnings={task.fields[warnings]}"),
            console=self.console,
            transient=False,
            disable=not self.settings["show_progress"],
        )
        self.overall_task = self.display.add_task("Unsafe demo stages", total=3, warnings=0)
        self.current_task = self.display.add_task("Waiting for real work", total=None, warnings=0)
        self.display.start()
        self.emit("RUN_START", phase=0, message=f"mode={mode}; seed={seed}; run={run_id}")

    def _write_manifest(self):
        (self.manifests_dir / "run_manifest.json").write_text(
            json.dumps(self.manifest, indent=2, sort_keys=True, ensure_ascii=False),
            encoding="utf-8",
        )

    @staticmethod
    def _write_csv(path, rows):
        write_table(path, pd.DataFrame(rows))

    def emit(self, event, *, phase, severity="INFO", message, display=True, **detail):
        elapsed = perf_counter() - self.started_clock
        unit_elapsed = perf_counter() - self.unit_clock
        eta = (
            unit_elapsed * (self.total - self.completed) / self.completed
            if self.completed
            else None
        )
        row = {
            "run_id": self.run_id,
            "timestamp_utc": utc_now(),
            "event": event,
            "phase": phase,
            "stage": self.active_stage,
            "severity": severity,
            "message": message,
            "unit": self.unit,
            "completed": self.completed,
            "total": self.total,
            "elapsed_seconds": elapsed,
            "eta_seconds": eta,
            "warning_count": len(self.warnings),
            "warning": WARNING,
            **detail,
        }
        with self.events_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True, default=str) + "\n")
        eta_text = "unknown" if eta is None else f"{eta:.2f}s"
        line = (
            f"{row['timestamp_utc']} | {severity:7} | demo.stage.{phase} | {event} | "
            f"{message} | {self.completed}/{self.total} {self.unit} | "
            f"elapsed={elapsed:.2f}s ETA={eta_text} warnings={len(self.warnings)}"
        )
        with self.console_path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
        if self.display is not None:
            for task in (self.overall_task, self.current_task):
                self.display.update(task, warnings=len(self.warnings))
        if display and (severity != "DEBUG" or self.settings["level"] == "DEBUG"):
            if self.display is not None:
                self.display.refresh()
            self.console.print(line, markup=False, highlight=False)
        self.console.file.flush()

    def iter_units(self, items, label, *, describe=str, console_every=1):
        """Advance only after each actual unit finishes; errors never count as completed."""
        items = list(items)
        self.unit, self.completed, self.total = label, 0, len(items)
        self.unit_clock = perf_counter()
        self.display.reset(
            self.current_task, description=label, total=len(items), warnings=len(self.warnings)
        )
        self.emit("UNITS_START", phase=self.active_phase, message=label)
        for index, item in enumerate(items):
            name = describe(item)
            started = perf_counter()
            show = index % console_every == 0 or index == len(items) - 1
            self.display.update(self.current_task, description=f"{label}: {name}")
            self.emit(
                "UNIT_START", phase=self.active_phase, severity="DEBUG", message=name, display=show
            )
            try:
                yield item
            except Exception:
                self.emit("UNIT_FAILED", phase=self.active_phase, severity="ERROR", message=name)
                raise
            self.completed = index + 1
            self.display.update(self.current_task, completed=self.completed)
            self.emit(
                "UNIT_COMPLETE",
                phase=self.active_phase,
                severity="DEBUG",
                message=name,
                display=show,
                unit_elapsed_seconds=perf_counter() - started,
            )
        self.emit(
            "UNITS_COMPLETE",
            phase=self.active_phase,
            message=f"{label}: {self.completed}/{self.total} completed",
        )

    def call(self, label, function, *args, **kwargs):
        result = None
        for _ in self.iter_units([label], "operations"):
            result = function(*args, **kwargs)
        return result

    @contextmanager
    def stage(self, phase, name):
        self.active_phase, self.active_stage = phase, name
        self.unit, self.completed, self.total = "", 0, 0
        state = StageState(phase, name, utc_now(), perf_counter())
        self.stage_rows.append(
            {
                "phase": phase,
                "name": name,
                "started_at_utc": state.started_at_utc,
                "completed_at_utc": "",
                "status": "running",
                "elapsed_seconds": 0.0,
            }
        )
        row = self.stage_rows[-1]
        self.emit("PHASE_START", phase=phase, message=name)
        self.flush_tables()
        try:
            yield state
        except Exception as exc:
            row.update(
                status="error",
                completed_at_utc=utc_now(),
                elapsed_seconds=perf_counter() - state.start_clock,
            )
            self.errors.append({"phase": phase, "stage": name, "error": repr(exc)})
            self.emit("PHASE_BLOCKED", phase=phase, severity="ERROR", message=str(exc))
            self.note(
                name,
                "Stage failed",
                str(exc),
                "Demonstration incomplete",
                "Correct the reported input or computation error, then use a new run ID",
                blocker=str(exc),
            )
            raise
        else:
            row.update(
                status="complete",
                completed_at_utc=utc_now(),
                elapsed_seconds=perf_counter() - state.start_clock,
            )
            self.display.advance(self.overall_task)
            self.emit(
                "PHASE_COMPLETE",
                phase=phase,
                message=f"{name}; stage_elapsed={row['elapsed_seconds']:.3f}s",
            )
            self.note(
                name,
                "Stage completed",
                f"elapsed={row['elapsed_seconds']:.3f}s; warnings={len(self.warnings)}",
                "Mechanical execution evidence only; scientific gate remains blocked",
                "Seal artifact hashes and review the report"
                if phase == 2
                else "Continue to the next demonstration stage",
            )
        finally:
            self.flush_tables()

    def validate(self, phase, check, passed, evidence=""):
        super().validate(phase, check, passed, evidence)
        self.emit(
            "GATE_RESULT",
            phase=phase,
            severity="INFO" if passed else "WARNING",
            message=f"{check}: {'PASS' if passed else 'WARN'}; {evidence}",
            check=check,
            passed=bool(passed),
            evidence=evidence,
            scientific_gate_passed=False,
        )
        self.flush_tables()

    def note(
        self,
        heading,
        observation,
        evidence,
        implication,
        next_action,
        blocker="None for demo; scientific gate remains blocked",
    ):
        self.human_lines.extend(
            [
                f"## {heading}",
                "",
                f"- Observation: {observation}",
                f"- Evidence: {evidence}",
                f"- Implication: {implication}",
                f"- Blocker: {blocker}",
                f"- Next action: {next_action}",
                "",
            ]
        )
        self.emit(
            "EVIDENCE",
            phase=self.active_phase,
            message=f"{heading}: {evidence}",
            observation=observation,
            evidence=evidence,
            implication=implication,
            blocker=blocker,
            next_action=next_action,
        )
        self.flush_tables()

    def preview(self, name, frame, columns=None):
        columns = list(columns or frame.columns)[:8]
        sample = frame.loc[:, columns].head(3)
        self.emit(
            "TABLE_SCHEMA",
            phase=self.active_phase,
            severity="DEBUG",
            message=f"{name}: rows={len(frame):,}; columns={len(frame.columns)}",
            rows=len(frame),
            columns=list(frame.columns),
        )
        if not self.settings["emit_previews"]:
            return
        table = Table(title=f"{name}: preview {len(sample)}/{len(frame):,} rows", caption=WARNING)
        for column in columns:
            table.add_column(str(column), overflow="fold")
        for values in sample.itertuples(index=False, name=None):
            table.add_row(*(str(value)[:100] for value in values))
        self.console.print(table)
        records = json.loads(sample.to_json(orient="records"))
        self.emit(
            "TABLE_PREVIEW",
            phase=self.active_phase,
            severity="DEBUG",
            message=name,
            preview=records,
            preview_rows=len(sample),
            total_rows=len(frame),
        )
        with self.console_path.open("a", encoding="utf-8") as handle:
            handle.write(sample.to_string(index=False) + "\n")

    def finish(self, status, *, gate_status=""):
        self.flush_tables()
        self.manifest.update(status=status, gate_status=gate_status, completed_at_utc=utc_now())
        self._write_manifest()
        self.emit(
            "RUN_COMPLETE", phase=self.active_phase, message=f"status={status}; gate={gate_status}"
        )
        self.display.stop()
        self.console.file.flush()
