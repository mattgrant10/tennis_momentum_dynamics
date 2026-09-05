"""The requested logging modes, live-unit accounting and persisted narratives."""

import json

import pandas as pd
import pytest

from tennis_momentum.orchestration.demo_logging import WARNING, DemoLog


def events(log):
    return [json.loads(line) for line in log.events_path.read_text().splitlines()]


@pytest.mark.parametrize(
    "mode,animated,previews", [("dev", True, True), ("test", False, True), ("prod", True, False)]
)
def test_mode_contract_and_bounded_previews(tmp_path, mode, animated, previews, capsys):
    log = DemoLog(tmp_path, "unsafe-demo-logging", mode, "test", 42)
    assert log.settings["show_progress"] is animated
    assert log.settings["emit_previews"] is previews
    log.preview("Example", pd.DataFrame({f"column{i}": range(10) for i in range(12)}))
    log.finish("complete_demo", gate_status="bypassed_demo")
    recorded = events(log)
    preview = [e for e in recorded if e["event"] == "TABLE_PREVIEW"]
    assert bool(preview) is previews
    if previews:
        assert len(preview[0]["preview"]) == 3
        assert len(preview[0]["preview"][0]) == 8
    console = capsys.readouterr().out
    assert ("TABLE_SCHEMA" in console) is (mode != "prod")
    assert all(e["warning"] == WARNING for e in recorded)
    assert "TABLE_SCHEMA" in (log.logs_dir / "console.log").read_text()  # persisted even in prod


def test_real_unit_counts_stage_timing_validation_and_narrative(tmp_path):
    log = DemoLog(tmp_path, "unsafe-demo-logging", "test", "test", 42)
    with log.stage(0, "Load files"):
        seen = []
        for item in log.iter_units(["a.csv", "b.csv"], "files"):
            seen.append(item)
        log.validate(0, "two_files", len(seen) == 2, "observed=2; expected=2")
        log.note("Loaded files", "Two files read", "2 rows", "Mechanical check", "Prepare features")
    log.finish("complete_demo", gate_status="bypassed_demo")
    recorded = events(log)
    units = [e for e in recorded if e["event"] == "UNIT_COMPLETE"]
    assert [e["completed"] for e in units] == [1, 2]
    assert all(e["total"] == 2 for e in units)
    assert units[-1]["eta_seconds"] == 0
    assert all(e["elapsed_seconds"] >= 0 for e in recorded)
    result = next(e for e in recorded if e["event"] == "GATE_RESULT")
    assert result["passed"] and result["scientific_gate_passed"] is False
    stages = pd.read_csv(log.logs_dir / "stage_status.csv")
    assert stages.iloc[0].status == "complete"
    assert stages.iloc[0].elapsed_seconds > 0
    assert stages.iloc[0].completed_at_utc >= stages.iloc[0].started_at_utc
    human = (log.logs_dir / "human_progress.md").read_text()
    for field in ["Observation:", "Evidence:", "Implication:", "Blocker:", "Next action:"]:
        assert field in human


def test_stage_failure_is_persisted_without_false_completion(tmp_path):
    log = DemoLog(tmp_path, "unsafe-demo-error", "test", "test", 42)
    with pytest.raises(ValueError, match="bad source"), log.stage(0, "Broken file"):
        raise ValueError("bad source")
    log.finish("failed_demo", gate_status="bypassed_demo")
    recorded = events(log)
    assert any(e["event"] == "PHASE_BLOCKED" for e in recorded)
    assert not any(e["event"] == "PHASE_COMPLETE" for e in recorded)
    assert pd.read_csv(log.logs_dir / "stage_status.csv").iloc[0].status == "error"
    assert "bad source" in (log.logs_dir / "errors.csv").read_text()
    assert "- Blocker: bad source" in (log.logs_dir / "human_progress.md").read_text()


def test_settings_are_loaded_from_project_config(tmp_path):
    (tmp_path / "configs").mkdir()
    (tmp_path / "configs/logging.yaml").write_text(
        "modes:\n  dev:\n    show_progress: false\n    emit_previews: false\n    level: INFO\n"
    )
    log = DemoLog(tmp_path, "unsafe-demo-config", "dev", "test", 42)
    assert log.settings["show_progress"] is False
    assert log.settings["emit_previews"] is False
    assert log.manifest["logging_config_sha256"]
    log.finish("complete_demo", gate_status="bypassed_demo")
