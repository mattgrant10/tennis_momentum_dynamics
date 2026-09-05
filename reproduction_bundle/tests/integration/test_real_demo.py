"""Opt-in real-data acceptance tests, independent of machine-specific reference paths."""

import json
import os
from pathlib import Path

import pandas as pd
import pytest
from PIL import Image
from typer.testing import CliRunner

from tennis_momentum import cli
from tennis_momentum.orchestration import demo

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(
    os.environ.get("TENNIS_DEMO_REAL_DATA") != "1",
    reason="Set TENNIS_DEMO_REAL_DATA=1 after source acquisition",
)


def test_real_run_all_artifacts_and_production_boundary(tmp_path, monkeypatch):
    monkeypatch.setenv("MPLCONFIGDIR", str(tmp_path / "matplotlib"))
    (tmp_path / "configs").mkdir()
    for name in ["demo_sources.json", "demo_aliases_v1.csv", "logging.yaml"]:
        (tmp_path / "configs" / name).write_bytes((ROOT / "configs" / name).read_bytes())
    sources = json.loads((ROOT / "configs/demo_sources.json").read_text())
    for source in sources["sources"]:
        path = tmp_path / source["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.symlink_to(ROOT / source["path"])
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    result = CliRunner().invoke(
        cli.app,
        [
            "unsafe-demo",
            "--allow-known-leakage",
            "--mode",
            "test",
            "--run-id",
            "unsafe-demo-integration",
        ],
    )
    assert result.exit_code == 0, result.output
    run = tmp_path / "runs/unsafe-demo-integration"
    manifest = json.loads((run / "manifests/run_manifest.json").read_text())
    for key, value in {
        "data_gate_bypassed": True,
        "known_leakage_permitted": True,
        "scientific_claims_permitted": False,
        "synthetic_data_used": False,
        "status": "complete_demo",
        "gate_status": "bypassed_demo",
        "split_lock_created": False,
        "confirmation_bundle_created": False,
    }.items():
        assert manifest[key] == value
    crosswalk = pd.read_csv(run / "tables/demo_crosswalk.csv")
    assert len(crosswalk) == 505
    assert crosswalk.reconciliation_status.eq("demo_reconciled").all()
    assert crosswalk.candidate_count.eq(1).all()
    assert crosswalk.retirement.sum() == 20
    assert crosswalk.scientific_eligibility.eq(False).all()
    flow = pd.read_csv(run / "tables/demo_data_flow.csv")
    assert flow.raw_rows.sum() == 93444
    assert flow.valid_points.sum() == 92427
    assert flow.excluded_rows.sum() == 1017
    assert (flow.raw_rows == flow.valid_points + flow.excluded_rows).all()
    assert not (tmp_path / "data/locks").exists()
    assert not list(run.rglob("*lock*"))
    assert not list(run.rglob("*confirm*"))
    assert not list(run.rglob("phase0_gate.json"))
    expected = [
        "logs/events.jsonl",
        "logs/stage_status.csv",
        "logs/warnings.csv",
        "logs/errors.csv",
        "logs/validation_summary.csv",
        "logs/human_progress.md",
        "tables/demo_crosswalk.csv",
        "tables/demo_data_flow.csv",
        "tables/demo_metrics.csv",
        "tables/demo_calibration.csv",
        "tables/demo_predictions.parquet",
        "tables/known_leakage_register.csv",
        "manifests/run_manifest.json",
        "manifests/artifact_manifest.csv",
    ]
    assert all((run / p).exists() for p in expected)
    assert demo.verify_artifacts(tmp_path, run) >= len(expected)
    events = [json.loads(line) for line in (run / "logs/events.jsonl").read_text().splitlines()]
    assert len([e for e in events if e["event"] == "SOURCE_VERIFIED"]) == 10
    assert len([e for e in events if e["event"] == "FILE_LOADED"]) == 6
    assert len([e for e in events if e["event"] == "MODEL_METRICS"]) == 4
    assert (
        len([e for e in events if e["event"] == "UNIT_COMPLETE" and e["unit"] == "matches"]) == 505
    )
    assert any(e["event"] == "TABLE_PREVIEW" for e in events)
    assert all("warning_count" in e and "eta_seconds" in e for e in events)
    human = (run / "logs/human_progress.md").read_text()
    assert human.count("- Blocker:") >= 7
    assert "log_loss=" in (run / "logs/console.log").read_text()
    for path in [*run.rglob("*"), *(tmp_path / "outputs/unsafe_demo").rglob("*")]:
        if not path.is_file():
            continue
        if path.suffix == ".parquet":
            assert pd.read_parquet(path).warning.eq(demo.WARNING).all()
        elif path.suffix == ".png":
            with Image.open(path) as image:
                assert image.info["Description"] == demo.WARNING
        else:
            assert demo.WARNING in path.read_text(), path
    calibration = pd.read_csv(run / "tables/demo_calibration.csv")
    assert len(calibration) == 40
    assert calibration.groupby("model")["count"].sum().eq(44783).all()
    # Run the real models again: numerical results must agree exactly under the same environment.
    metadata, history, raw = demo.load_data(tmp_path)
    _, aliases = demo.load_aliases(tmp_path)
    xwalk = demo.reconcile(metadata, history, set(raw.match_id), aliases)
    points, _ = demo.clean_points(raw)
    points = demo.features(
        points.merge(
            xwalk[["match_id", "retirement", "reconciliation_status"]],
            on="match_id",
            validate="many_to_one",
        )
    )
    metrics, _, predictions, _ = demo.fit_models(points)
    exported = pd.read_csv(run / "tables/demo_metrics.csv", float_precision="round_trip").drop(
        columns="warning"
    )
    pd.testing.assert_frame_equal(metrics, exported, check_exact=True)
    pd.testing.assert_frame_equal(
        predictions, pd.read_parquet(run / "tables/demo_predictions.parquet"), check_exact=True
    )
    # A completed demo can never serve as a passed production gate.
    for command in [
        ["run", "--to-phase", "6"],
        ["freeze", "--run-id", run.name],
        ["confirm", "--freeze-id", run.name],
    ]:
        result = CliRunner().invoke(cli.app, command)
        assert result.exit_code == 2, result.output
    assert not (tmp_path / "data/locks").exists()
    assert (
        CliRunner()
        .invoke(cli.app, ["unsafe-demo", "--allow-known-leakage", "--run-id", run.name])
        .exit_code
        == 2
    )
