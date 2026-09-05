from __future__ import annotations

import json

from tennis_momentum.orchestration.runlog import RunLog


def test_runlog_persists_events_and_manifest(tmp_path) -> None:
    log = RunLog(tmp_path, "test-run", "test", "audit-data", 42)
    with log.stage(0, "contract"):
        log.validate(0, "identity", False, "missing crosswalk")
    log.finish("blocked", gate_status="blocked")
    run_dir = tmp_path / "runs" / "test-run"
    events = [json.loads(line) for line in (run_dir / "logs/events.jsonl").read_text().splitlines()]
    assert [event["event"] for event in events] == [
        "PHASE_START",
        "PHASE_COMPLETE",
        "RUN_COMPLETE",
    ]
    manifest = json.loads((run_dir / "manifests/run_manifest.json").read_text())
    assert manifest["status"] == "blocked"
    assert (run_dir / "logs/validation_summary.csv").exists()


def test_runlog_persists_explicit_blocked_stage(tmp_path) -> None:
    log = RunLog(tmp_path, "blocked-run", "test", "audit-data", 42)
    with log.stage(0, "contract") as stage:
        stage.status = "blocked"
        stage.terminal_message = "missing chronology"
    log.finish("blocked", gate_status="blocked")

    events = [json.loads(line) for line in log.events_path.read_text().splitlines()]
    assert [event["event"] for event in events] == [
        "PHASE_START",
        "PHASE_BLOCKED",
        "RUN_COMPLETE",
    ]
    assert log.stage_rows[0]["status"] == "blocked"
