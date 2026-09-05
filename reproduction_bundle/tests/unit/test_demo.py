"""Safety boundaries and data mechanics; only test fixtures are synthetic."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from typer.testing import CliRunner

from tennis_momentum import cli
from tennis_momentum.orchestration import demo

ROOT = Path(__file__).resolve().parents[2]


def test_acknowledgement_required_before_any_work(tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    result = CliRunner().invoke(cli.app, ["unsafe-demo"])
    assert result.exit_code == 2
    assert "--allow-known-leakage" in result.output
    assert not (tmp_path / "runs").exists()
    with pytest.raises(ValueError, match="acknowledgement"):
        demo.run_unsafe_demo(tmp_path)
    assert not (tmp_path / "runs").exists()


@pytest.mark.parametrize(
    "command",
    [
        ["run", "--to-phase", "6"],
        ["freeze", "--run-id", "blocked"],
        ["confirm", "--freeze-id", "missing"],
    ],
)
def test_production_commands_remain_blocked(tmp_path, monkeypatch, command):
    path = tmp_path / "runs/blocked/manifests"
    path.mkdir(parents=True)
    (path / "phase0_gate.json").write_text(json.dumps({"status": "blocked"}))
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    result = CliRunner().invoke(cli.app, command)
    assert result.exit_code == 2
    assert "REFUSED" in result.output
    result = CliRunner().invoke(cli.app, command + ["--allow-known-leakage"])
    assert result.exit_code == 2
    assert "No such option" in result.output
    assert not (tmp_path / "data/locks").exists()


@pytest.mark.parametrize(
    "a,b",
    [
        ("Christopher O’Connell", "Christopher Oconnell"),
        ("Soonwoo Kwon", "Soon Woo Kwon"),
        ("Xinyu Wang", "Xin Yu Wang"),
        ("André", "Andre"),
    ],
)
def test_normalization(a, b):
    assert demo.name_key(a) == demo.name_key(b)


def test_all_aliases_are_explicit_and_versioned():
    ledger, aliases = demo.load_aliases(ROOT)
    assert len(ledger) == 4 and ledger.version.eq(1).all()
    for row in ledger.itertuples():
        assert aliases[demo.name_key(row.pbp_name)] == demo.name_key(row.tour_history_name)
        assert demo.pair_key(row.pbp_name, "Opponent", aliases) == demo.pair_key(
            "Opponent", row.tour_history_name, aliases
        )
    assert demo.name_key("Anca Todoni") != demo.name_key("Anca Alexia Todoni")


def metadata_and_history():
    meta = pd.DataFrame([{"match_id": "2024-wimbledon-1", "player1": "Alpha", "player2": "Beta"}])
    history = pd.DataFrame(
        [
            {
                "tourney_name": "Wimbledon",
                "tourney_date": 20240701,
                "winner_name": "Beta",
                "loser_name": "Alpha",
                "winner_id": 2,
                "loser_id": 1,
                "tour": "ATP",
                "surface": "Grass",
                "round": "R128",
                "score": "6-3 RET",
            }
        ]
    )
    return meta, history


def test_reconciliation_reversed_pair_unique_ids_retirement():
    meta, history = metadata_and_history()
    row = demo.reconcile(meta, history, {"2024-wimbledon-1"}, {}).iloc[0]
    assert row.candidate_count == 1
    assert row.p1_id == 1 and row.p2_id == 2
    assert row.retirement and not row.scientific_eligibility
    assert row.reconciliation_status == "demo_reconciled"


def test_ambiguity_missing_metadata_and_year_are_not_silently_resolved():
    meta, history = metadata_and_history()
    frame = demo.reconcile(
        meta, pd.concat([history, history]), {"2024-wimbledon-1", "2024-usopen-9"}, {}
    )
    assert frame.iloc[0].candidate_count == 0  # missing US Open metadata retained
    assert frame.iloc[0].reconciliation_status == "missing_metadata"
    assert frame.iloc[1].candidate_count == 2
    assert frame.iloc[1].reconciliation_status == "unresolved"
    history["tourney_date"] = 20230701
    assert demo.reconcile(meta, history, set(meta.match_id), {}).iloc[0].candidate_count == 0
    duplicate = demo.reconcile(pd.concat([meta, meta]), history, set(meta.match_id), {})
    assert duplicate.iloc[0].reconciliation_status == "duplicate_metadata"


def raw_fixture():
    rows = []
    for event in demo.EVENTS:
        for match in range(3):
            for point in range(1, 31):
                rows.append(
                    {
                        "match_id": f"2024-{event}-{match}",
                        "event": event,
                        "PointNumber": point,
                        "PointWinner": 1 + int((point + match) % 3 == 0),
                        "PointServer": 1 + int(point % 4 < 2),
                        "ElapsedTime": f"0:00:{31 - point:02}",
                        "P1Score": [0, 15, 30, 40, "AD"][point % 5],
                        "P2Score": 15,
                        "P1GamesWon": point // 6,
                        "P2GamesWon": point // 9,
                        "SetNo": 1,
                        "P1Momentum": point / 30,
                        "P2Momentum": 0.5,
                        "P1TurningPoint": point % 2,
                        "P2TurningPoint": 0,
                    }
                )
    return pd.DataFrame(rows)


def test_point_markers_filters_order_and_conservation():
    raw = raw_fixture().iloc[:5].copy()
    markers = pd.concat([raw.iloc[[0]]] * 8, ignore_index=True)
    markers.PointNumber = ["0X", "0Y", "*D", "OTHER", 0, -1, 9, 10]
    markers.loc[6, "PointWinner"] = 0
    markers.loc[7, "PointServer"] = 3
    raw = pd.concat([raw, markers], ignore_index=True).sample(frac=1, random_state=7)
    valid, flow = demo.clean_points(raw)
    assert valid.point_number.tolist() == [1, 2, 3, 4, 5]
    assert flow.raw_rows.iloc[0] == 13
    assert flow.valid_points.iloc[0] == 5
    assert flow.excluded_rows.iloc[0] == 8
    assert flow.excluded_number.iloc[0] == 6
    assert flow.excluded_winner.iloc[0] == flow.excluded_server.iloc[0] == 1
    assert valid.ElapsedTime.tolist() == ["0:00:30", "0:00:29", "0:00:28", "0:00:27", "0:00:26"]
    with pytest.raises(ValueError, match="Duplicate"):
        demo.clean_points(pd.concat([valid, valid.iloc[[0]]]))


def test_lagged_features_cannot_see_current_or_future_target():
    points, _ = demo.clean_points(raw_fixture())
    original = demo.features(points)
    # Alter this and all later targets in the first match; current prediction inputs stay fixed.
    changed = points.copy()
    changed.loc[5:29, "point_winner"] = 3 - changed.loc[5:29, "point_winner"]
    modified = demo.features(changed)
    pd.testing.assert_frame_equal(
        original.loc[:5, ["past_p1_rate", "previous_point"]],
        modified.loc[:5, ["past_p1_rate", "previous_point"]],
    )
    assert pd.isna(original.loc[0, "past_p1_rate"])
    assert pd.isna(original.loc[30, "previous_point"])
    assert original.loc[5, "past_p1_rate"] == original.loc[:4, "target_p1"].mean()
    assert original.loc[5, "previous_point"] == original.loc[4, "target_p1"]


def test_score_unknowns_remain_missing_and_tiebreaks_numeric():
    score = demo.score_value(pd.Series(["AD", "A", "40", "unknown", "7", "15.0"]))
    assert score.iloc[:3].tolist() == [4, 4, 3]
    assert np.isnan(score.iloc[3])
    assert score.iloc[4:].tolist() == [7, 1]


def test_model_determinism_training_only_preprocessing_calibration_and_loss():
    points, _ = demo.clean_points(raw_fixture())
    points = demo.features(points)
    points["retirement"] = False
    points["reconciliation_status"] = "test_fixture"
    a = demo.fit_models(points)
    b = demo.fit_models(points)
    for x, y in zip(a[:3], b[:3], strict=True):
        pd.testing.assert_frame_equal(x, y, check_exact=True)
    metrics, calibration, predictions, preprocessing = a
    assert len(calibration) == 40
    assert calibration.groupby("model")["count"].sum().eq(90).all()
    assert calibration[calibration["count"].eq(0)].observed_rate.isna().all()
    for row in metrics.itertuples():
        assert row.cumulative_loss_difference == pytest.approx(
            (metrics.iloc[0].log_loss - row.log_loss) * 90
        )
    altered = points.copy()
    altered.loc[altered.event.eq("usopen"), "score_diff"] = 1e6
    c = demo.fit_models(altered)
    assert preprocessing == c[3]  # test values cannot affect fitted medians/scaling/coefficients
    assert not set(points[points.event.eq("wimbledon")].match_id) & set(predictions.match_id)
    overlapping = points.copy()
    overlapping["match_id"] = overlapping.match_id.str.replace("usopen", "wimbledon")
    with pytest.raises(ValueError, match="overlap"):
        demo.fit_models(overlapping)


def test_known_leakage_is_isolated_from_nonleaked_specs_and_production():
    for model in ["server_only_demo", "past_only_within_match_demo"]:
        assert not set(demo.SPECS[model]) & {
            "score_diff",
            "games_diff",
            "momentum_diff",
            "turning_diff",
        }
    # No production module imports the demo; the CLI import is lazy inside unsafe_demo only.
    for path in (ROOT / "src/tennis_momentum").rglob("*.py"):
        if path.name in {"demo.py", "cli.py"}:
            continue
        tree = ast.parse(path.read_text())
        assert not any(
            isinstance(node, ast.ImportFrom) and node.module and node.module.endswith(".demo")
            for node in ast.walk(tree)
        )
    tree = ast.parse((ROOT / "src/tennis_momentum/cli.py").read_text())
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name != "unsafe_demo":
            assert not any(
                isinstance(child, ast.ImportFrom)
                and child.module
                and child.module.endswith(".demo")
                for child in ast.walk(node)
            )


def test_bad_run_ids_mode_and_missing_sources_fail_safely(tmp_path):
    for run_id in ["../escape", "/absolute", "unsafe-demo-../escape"]:
        with pytest.raises(ValueError, match="run_id"):
            demo.run_unsafe_demo(tmp_path, allow_known_leakage=True, run_id=run_id)
    with pytest.raises(ValueError, match="mode"):
        demo.run_unsafe_demo(tmp_path, allow_known_leakage=True, mode="unknown")
    (tmp_path / "configs").mkdir()
    (tmp_path / "configs/demo_sources.json").write_text(
        json.dumps({"sources": [{"path": "absent"}]})
    )
    with pytest.raises(ValueError, match="Missing"):
        demo.run_unsafe_demo(tmp_path, allow_known_leakage=True, run_id="unsafe-demo-failure")
    manifest = json.loads(
        (tmp_path / "runs/unsafe-demo-failure/manifests/run_manifest.json").read_text()
    )
    assert manifest["status"] == "failed_demo"
    assert not (tmp_path / "data/locks").exists()


def test_artifact_verifier_detects_tampering(tmp_path):
    run = tmp_path / "runs/unsafe-demo-test"
    run.mkdir(parents=True)
    artifact = run / "example.txt"
    artifact.write_text(demo.WARNING)
    demo.write_table(
        run / "manifests/artifact_manifest.csv",
        pd.DataFrame(
            [
                {
                    "path": str(artifact.relative_to(tmp_path)),
                    "size_bytes": artifact.stat().st_size,
                    "sha256": demo.sha256_file(artifact),
                }
            ]
        ),
    )
    assert demo.verify_artifacts(tmp_path, run) == 1
    artifact.write_text("tampered")
    with pytest.raises(ValueError, match="Artifact hash mismatch"):
        demo.verify_artifacts(tmp_path, run)
