"""Create the fixed 18-table and 10-figure deliverable register."""

from __future__ import annotations

import csv
from pathlib import Path


TABLES = (
    "data_coverage",
    "baseline_leaderboard",
    "form_specification_cube",
    "within_match_horizon_matrix",
    "serve_return_decomposition",
    "persistence_reversal_curve",
    "dynamic_update_ablation",
    "surface_heterogeneity",
    "atp_wta_comparison",
    "player_characteristic_interactions",
    "disruption_transition",
    "regime_detector_benchmark",
    "simulation_recovery",
    "calibration_panel",
    "temporal_stability",
    "negative_controls",
    "complete_specification_ledger",
    "null_results_appendix",
)

FIGURES = (
    "conceptual_state_architecture",
    "timescale_illustration",
    "innovation_vs_raw_score",
    "momentum_response_curve",
    "effect_decay_by_horizon",
    "serve_return_momentum_decomposition",
    "random_streaks_simulated_vs_observed",
    "interruption_persistence_or_infeasibility",
    "calibration_plots",
    "locked_test_cumulative_loss_difference",
)


def initialise_deliverable_register(path: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for index, name in enumerate(TABLES, start=1):
        rows.append(
            {
                "deliverable_id": f"T{index:02d}",
                "kind": "table",
                "name": name,
                "status": "planned",
                "artifact_path": "",
                "evidence_path": "",
                "reason": "",
            }
        )
    for index, name in enumerate(FIGURES, start=1):
        rows.append(
            {
                "deliverable_id": f"F{index:02d}",
                "kind": "figure",
                "name": name,
                "status": "planned",
                "artifact_path": "",
                "evidence_path": "",
                "reason": "",
            }
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return rows

