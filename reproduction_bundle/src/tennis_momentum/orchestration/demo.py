"""Isolated, explicitly unsafe real-data demonstration; never a research gate pass."""

from __future__ import annotations

import json
import re
import shutil
import unicodedata
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, brier_score_loss, log_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from tennis_momentum.orchestration.demo_logging import WARNING, DemoLog, write_table
from tennis_momentum.orchestration.runlog import sha256_file

SEED = 20260905
EVENTS = ("wimbledon", "usopen")
EXPECTED = {"wimbledon": (252, 47644), "usopen": (253, 44783)}
SPECS = {
    "server_only_demo": ["p1_server"],
    "past_only_within_match_demo": ["p1_server", "past_p1_rate", "previous_point"],
    "known_leaked_score_state": ["p1_server", "score_diff", "games_diff", "set_number"],
    "known_leaked_score_plus_supplied_momentum": [
        "p1_server",
        "score_diff",
        "games_diff",
        "set_number",
        "momentum_diff",
        "turning_diff",
    ],
}
LEAKAGE = {
    "P1Score": "Current row contains after-current-point score",
    "P2Score": "Current row contains after-current-point score",
    "P1GamesWon": "May contain after-current-point game state",
    "P2GamesWon": "May contain after-current-point game state",
    "P1Momentum": "Formula and observation time undocumented",
    "P2Momentum": "Formula and observation time undocumented",
    "P1TurningPoint": "Formula and observation time undocumented",
    "P2TurningPoint": "Formula and observation time undocumented",
    "tourney_date": "Tournament reference date, not exact match day; metadata only",
}


def name_key(value) -> str:
    if value is None or pd.isna(value):
        return ""
    text = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", text.lower())


def pair_key(a, b, aliases=None):
    aliases = aliases or {}
    return tuple(sorted(aliases.get(name_key(x), name_key(x)) for x in (a, b)))


def event_key(value):
    return {"usopen": "usopen", "wimbledon": "wimbledon"}.get(name_key(value), "")


def load_aliases(root):
    ledger = pd.read_csv(root / "configs/demo_aliases_v1.csv")
    keys = ledger.pbp_name.map(name_key)
    if keys.duplicated().any():
        raise ValueError("Duplicate alias keys")
    return ledger, dict(zip(keys, ledger.tour_history_name.map(name_key), strict=True))


def reconcile(metadata, history, available, aliases, log=None):
    """Retain the union of PBP and metadata IDs, including ambiguous/missing rows."""
    history = history.copy()
    history["event"] = history.tourney_name.map(event_key)
    history["year"] = pd.to_numeric(history.tourney_date.astype(str).str[:4], errors="coerce")
    indexed = {}
    for row in history.to_dict("records"):
        key = (row["year"], row["event"], pair_key(row["winner_name"], row["loser_name"], aliases))
        indexed.setdefault(key, []).append(row)
    rows = []
    ids = sorted(set(metadata.match_id) | set(available))
    matches = log.iter_units(ids, "matches", console_every=50) if log else ids
    for match_id in matches:
        group = metadata[metadata.match_id == match_id]
        meta = group.iloc[0].to_dict() if len(group) == 1 else {}
        parts = match_id.split("-")
        year, event = int(parts[0]), event_key(parts[1])
        p1, p2 = meta.get("player1", ""), meta.get("player2", "")
        candidates = indexed.get((year, event, pair_key(p1, p2, aliases)), []) if meta else []
        valid_names = bool(name_key(p1) and name_key(p2))
        candidate = candidates[0] if len(candidates) == 1 and valid_names else {}
        resolved = bool(candidate) and len(group) == 1
        alias_used = [f"{x} -> {aliases[name_key(x)]}" for x in (p1, p2) if name_key(x) in aliases]
        p1_won = aliases.get(name_key(p1), name_key(p1)) == name_key(candidate.get("winner_name"))
        p1_id = candidate.get("winner_id" if p1_won else "loser_id", "")
        p2_id = candidate.get("loser_id" if p1_won else "winner_id", "")
        if resolved and (pd.isna(p1_id) or pd.isna(p2_id) or p1_id == p2_id):
            resolved = False
        status = (
            "demo_reconciled"
            if resolved
            else "missing_metadata"
            if len(group) == 0
            else "duplicate_metadata"
            if len(group) > 1
            else "unresolved"
        )
        rows.append(
            {
                "match_id": match_id,
                "year": year,
                "event": event,
                "player1": p1,
                "player2": p2,
                "p1_id": p1_id,
                "p2_id": p2_id,
                "tour": candidate.get("tour", ""),
                "surface": candidate.get("surface", ""),
                "round": candidate.get("round", ""),
                "winner": candidate.get("winner_name", ""),
                "loser": candidate.get("loser_name", ""),
                "retirement": ("RET" in str(candidate.get("score", "")).upper())
                if resolved
                else None,
                "tourney_date": candidate.get("tourney_date", ""),
                "candidate_count": len(candidates),
                "metadata_rows": len(group),
                "reconciliation_method": "demo_alias_unique"
                if alias_used
                else "demo_normalized_pair",
                "alias_used": "; ".join(alias_used),
                "reconciliation_status": status,
                "has_pbp": match_id in available,
                "scientific_eligibility": False,
            }
        )
    return pd.DataFrame(rows)


def clean_points(raw):
    frame = raw.copy()
    for source, name in [
        ("PointNumber", "point_number"),
        ("PointWinner", "point_winner"),
        ("PointServer", "point_server"),
    ]:
        frame[name] = pd.to_numeric(frame[source], errors="coerce")
    number_ok = np.isfinite(frame.point_number) & (frame.point_number > 0)
    winner_ok = frame.point_winner.isin([1, 2])
    server_ok = frame.point_server.isin([1, 2])
    frame["exclusion_reason"] = np.select(
        [~number_ok, ~winner_ok, ~server_ok],
        ["nonpositive_or_nonnumeric_point_number", "invalid_winner", "invalid_server"],
        default="included",
    )
    flow = []
    for event, group in frame.groupby("event", sort=True):
        included = group.exclusion_reason.eq("included")
        flow.append(
            {
                "event": event,
                "raw_rows": len(group),
                "valid_points": int(included.sum()),
                "excluded_rows": int((~included).sum()),
                "excluded_number": int(
                    (group.exclusion_reason == "nonpositive_or_nonnumeric_point_number").sum()
                ),
                "excluded_winner": int((group.exclusion_reason == "invalid_winner").sum()),
                "excluded_server": int((group.exclusion_reason == "invalid_server").sum()),
                "raw_matches": group.match_id.nunique(),
                "valid_matches": group.loc[included, "match_id"].nunique(),
            }
        )
    valid = frame[frame.exclusion_reason == "included"].copy()
    if valid.duplicated(["match_id", "point_number"]).any():
        raise ValueError("Duplicate point-number keys; ordering is ambiguous")
    valid = valid.sort_values(["event", "match_id", "point_number"], kind="stable").reset_index(
        drop=True
    )
    return valid, pd.DataFrame(flow)


def score_value(series):
    text = series.astype(str).str.upper().str.replace(r"\.0$", "", regex=True)
    numeric = pd.to_numeric(text, errors="coerce")
    # Ordinal tennis scores; numeric tiebreak scores retained. Missing stays missing for imputation.
    return text.map({"0": 0.0, "15": 1.0, "30": 2.0, "40": 3.0, "A": 4.0, "AD": 4.0}).fillna(
        numeric
    )


def features(points):
    points = points.copy()
    points["target_p1"] = (points.point_winner == 1).astype(int)
    points["p1_server"] = (points.point_server == 1).astype(int)
    grouped = points.groupby("match_id", sort=False).target_p1
    prior_n = grouped.cumcount()
    points["past_p1_rate"] = (grouped.cumsum() - points.target_p1) / prior_n.replace(0, np.nan)
    points["previous_point"] = grouped.shift(1)
    points["score_diff"] = score_value(points.P1Score) - score_value(points.P2Score)
    for target, p1, p2 in [
        ("games_diff", "P1GamesWon", "P2GamesWon"),
        ("momentum_diff", "P1Momentum", "P2Momentum"),
        ("turning_diff", "P1TurningPoint", "P2TurningPoint"),
    ]:
        points[target] = pd.to_numeric(points[p1], errors="coerce") - pd.to_numeric(
            points[p2], errors="coerce"
        )
    points["set_number"] = pd.to_numeric(points.SetNo, errors="coerce")
    return points.replace([np.inf, -np.inf], np.nan)


def fit_models(points, seed=SEED, log=None):
    train, test = (points[points.event == event].copy() for event in EVENTS)
    if set(train.match_id) & set(test.match_id):
        raise ValueError("Training and demonstration test matches overlap")
    if train.target_p1.nunique() != 2 or test.target_p1.nunique() != 2:
        raise ValueError("Both events must contain both target classes")
    predictions = test[
        ["event", "match_id", "point_number", "target_p1", "retirement", "reconciliation_status"]
    ].reset_index(drop=True)
    metrics, calibration, preprocess = [], [], {}
    y = predictions.target_p1.to_numpy()
    specs = (
        log.iter_units(SPECS.items(), "models", describe=lambda item: item[0])
        if log
        else SPECS.items()
    )
    for model, cols in specs:
        estimator = make_pipeline(
            SimpleImputer(strategy="median", keep_empty_features=True),
            StandardScaler(),
            LogisticRegression(random_state=seed, max_iter=2000, solver="lbfgs", tol=1e-8),
        )
        if log:
            log.emit(
                "MODEL_INPUT",
                phase=1,
                message=f"{model}: train={len(train):,}; test={len(test):,}; features={cols}",
                train_points=len(train),
                test_points=len(test),
                features=cols,
                missing_train=train[cols].isna().sum().to_dict(),
                missing_test=test[cols].isna().sum().to_dict(),
            )
        estimator.fit(train[cols], train.target_p1)
        if estimator[-1].n_iter_.max() >= estimator[-1].max_iter:
            raise ValueError(f"{model}: optimizer did not converge")
        p = estimator.predict_proba(test[cols])[:, 1]
        predictions[model] = p
        losses = -(
            y * np.log(np.clip(p, 1e-15, 1 - 1e-15))
            + (1 - y) * np.log(np.clip(1 - p, 1e-15, 1 - 1e-15))
        )
        predictions[model + "_loss"] = losses
        predictions[model + "_cumulative_loss_difference"] = np.cumsum(
            predictions["server_only_demo_loss"].to_numpy() - losses
        )
        metrics.append(
            {
                "model": model,
                "log_loss": log_loss(y, p),
                "brier_score": brier_score_loss(y, p),
                "auc": roc_auc_score(y, p),
                "accuracy": accuracy_score(y, p >= 0.5),
                "train_points": len(train),
                "test_points": len(test),
                "features": "|".join(cols),
                "train_event": EVENTS[0],
                "test_event": EVENTS[1],
                "known_leakage": model.startswith("known_leaked"),
                "cumulative_loss_difference": float(
                    predictions[model + "_cumulative_loss_difference"].iloc[-1]
                ),
            }
        )
        bins = np.minimum((p * 10).astype(int), 9)
        for i in range(10):
            selected = bins == i
            calibration.append(
                {
                    "model": model,
                    "bin": i + 1,
                    "lower": i / 10,
                    "upper": (i + 1) / 10,
                    "count": int(selected.sum()),
                    "mean_predicted": float(p[selected].mean()) if selected.any() else np.nan,
                    "observed_rate": float(y[selected].mean()) if selected.any() else np.nan,
                }
            )
        preprocess[model] = {
            "features": cols,
            "training_medians": estimator[0].statistics_.tolist(),
            "scaler_mean": estimator[1].mean_.tolist(),
            "scaler_scale": estimator[1].scale_.tolist(),
            "coefficients": estimator[-1].coef_.tolist(),
            "intercept": estimator[-1].intercept_.tolist(),
        }
        if log:
            log.emit(
                "MODEL_METRICS",
                phase=1,
                message=f"{model}: log_loss={metrics[-1]['log_loss']:.6f}; Brier={metrics[-1]['brier_score']:.6f}; AUC={metrics[-1]['auc']:.6f}; accuracy={metrics[-1]['accuracy']:.6f}",
                metrics=metrics[-1],
                iterations=int(estimator[-1].n_iter_.max()),
            )
    predictions["warning"] = WARNING
    return pd.DataFrame(metrics), pd.DataFrame(calibration), predictions, preprocess


def verify_sources(root, log=None):
    config = json.loads((root / "configs/demo_sources.json").read_text())
    sources = (
        log.iter_units(config["sources"], "source files", describe=lambda item: item["path"])
        if log
        else config["sources"]
    )
    for source in sources:
        path = root / source["path"]
        if not path.exists():
            raise ValueError(f"Missing {source['path']}; run scripts/acquire_demo_data.py")
        if sha256_file(path) != source["sha256"]:
            raise ValueError(f"Source hash mismatch: {source['path']}")
        if log:
            log.emit(
                "SOURCE_VERIFIED",
                phase=0,
                severity="DEBUG",
                message=f"{source['path']}: {path.stat().st_size:,} bytes; SHA-256 matched",
                source_path=source["path"],
                size_bytes=path.stat().st_size,
                sha256=source["sha256"],
            )
    return config


def load_data(root, log=None):
    archive = root / "data/raw/upstream/tennis-sackmann-archive"
    loaded = {"metadata": [], "history": [], "points": []}
    jobs = []
    for event, folder in [("wimbledon", "Wimbledon"), ("usopen", "USOpen")]:
        jobs.append(("metadata", event, archive / f"slam_pointbypoint/2024-{event}-matches.csv"))
        jobs.append(
            ("points", event, root / f"inputs/Collated/PBP/{folder}/2024-{event}-points.csv")
        )
    for tour in ["atp", "wta"]:
        jobs.append(("history", tour, archive / f"{tour}/{tour}_matches_2024.csv"))
    work = log.iter_units(jobs, "CSV files", describe=lambda item: item[2].name) if log else jobs
    for kind, label, path in work:
        frame = (
            pd.read_csv(path, dtype=str)
            if kind == "metadata"
            else pd.read_csv(path, low_memory=False)
        )
        if kind == "points":
            frame["event"] = label
        if kind == "history":
            frame["tour"] = label.upper()
        loaded[kind].append(frame)
        if log:
            log.emit(
                "FILE_LOADED",
                phase=0,
                message=f"{path.name}: rows={len(frame):,}; columns={len(frame.columns)}",
                source_path=str(path.relative_to(root)),
                rows=len(frame),
                columns=len(frame.columns),
            )
            log.preview(path.name, frame)
    return tuple(
        pd.concat(loaded[kind], ignore_index=True) for kind in ["metadata", "history", "points"]
    )


def plot_predictions(predictions, path):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(12, 6))
    for name in list(SPECS)[1:]:
        ax.plot(predictions[name + "_cumulative_loss_difference"], label=name, linewidth=1.2)
    ax.axhline(0, color="black", linewidth=0.7)
    ax.set(
        xlabel="US Open points ordered by match ID then PointNumber (not calendar time)",
        ylabel="Cumulative server-only loss minus model loss",
    )
    fig.suptitle(WARNING, fontsize=13, color="darkred", fontweight="bold")
    ax.set_title(
        "Positive values indicate lower mechanical loss; leaked improvements are contaminated",
        fontsize=10,
    )
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=160, metadata={"Description": WARNING})
    plt.close(fig)


def verify_artifacts(root, run_dir):
    manifest = pd.read_csv(run_dir / "manifests/artifact_manifest.csv")
    for row in manifest.itertuples():
        path = root / row.path
        if path.stat().st_size != row.size_bytes or sha256_file(path) != row.sha256:
            raise ValueError(f"Artifact hash mismatch: {row.path}")
    return len(manifest)


def run_unsafe_demo(root, *, allow_known_leakage=False, mode="dev", run_id=None):
    if not allow_known_leakage:
        raise ValueError("Explicit --allow-known-leakage acknowledgement required")
    if mode not in {"dev", "test", "prod"}:
        raise ValueError("mode must be dev, test, or prod")
    root = Path(root).resolve()
    run_id = run_id or datetime.now(UTC).strftime("unsafe-demo-%Y%m%dT%H%M%S%fZ")
    if not re.fullmatch(r"unsafe-demo-[A-Za-z0-9_-]+", run_id):
        raise ValueError("run_id must start unsafe-demo- and contain only letters, numbers, _ or -")
    if (root / "runs" / run_id).exists():
        raise ValueError("Refusing to overwrite existing run")
    log = DemoLog(root, run_id, mode, "tennis-momentum unsafe-demo --allow-known-leakage", SEED)
    log.manifest.update(
        warning=WARNING,
        data_gate_bypassed=True,
        known_leakage_permitted=True,
        scientific_claims_permitted=False,
        synthetic_data_used=False,
    )
    log._write_manifest()
    log.warnings.append({"message": WARNING, "reason": "Deliberate use of contaminated inputs"})
    output = root / "outputs/unsafe_demo"
    try:
        with log.stage(0, "Verify immutable real-data sources"):
            sources = verify_sources(root, log=log)
            ledger, aliases = load_aliases(root)
            metadata, history, raw = load_data(root, log=log)
            crosswalk = reconcile(metadata, history, set(raw.match_id), aliases, log=log)
            log.preview(
                "Match crosswalk",
                crosswalk,
                [
                    "match_id",
                    "player1",
                    "player2",
                    "candidate_count",
                    "reconciliation_status",
                    "retirement",
                ],
            )
            log.note(
                "Match reconciliation",
                "All available matches retained in crosswalk",
                str(crosswalk.reconciliation_status.value_counts().to_dict()),
                "Permissive demo identity resolution only",
                "Filter and order actual point rows",
            )
            log.emit(
                "FEATURE_START",
                phase=0,
                message=f"Filtering and preparing {len(raw):,} rows; order=PointNumber",
            )
            points, flow = log.call("Filter and order actual points", clean_points, raw)
            points = points.merge(
                crosswalk[["match_id", "retirement", "reconciliation_status"]],
                on="match_id",
                how="left",
                validate="many_to_one",
            )
            points = log.call("Construct demonstration features", features, points)
            log.preview("Point-row conservation", flow)
            log.preview(
                "Prepared point features",
                points,
                [
                    "match_id",
                    "point_number",
                    "p1_server",
                    "past_p1_rate",
                    "previous_point",
                    "score_diff",
                ],
            )
            log.note(
                "Point preparation",
                "Filtered markers; reconstructed lagged comparator features",
                f"raw={len(raw):,}; included={len(points):,}; excluded={len(raw) - len(points):,}",
                "Known-leaked specifications remain unsafe",
                "Validate counts, aliases and elapsed-time diagnostics",
            )
            observed = {
                event: (
                    int((crosswalk.has_pbp & crosswalk.event.eq(event)).sum()),
                    int(points.event.eq(event).sum()),
                )
                for event in EVENTS
            }
            for event in EVENTS:
                log.validate(
                    0,
                    f"{event}_expected_counts",
                    observed[event] == EXPECTED[event],
                    f"Observed matches/points {observed[event]}; expected {EXPECTED[event]}",
                )
            for row in flow.itertuples():
                assert row.raw_rows == row.valid_points + row.excluded_rows
                assert (
                    row.excluded_rows
                    == row.excluded_number + row.excluded_winner + row.excluded_server
                )
            log.validate(
                0, "point_conservation", True, f"{len(raw)} raw rows; {len(points)} valid points"
            )
            log.validate(
                0, "all_available_matches_accounted", set(raw.match_id) <= set(crosswalk.match_id)
            )
            retirements = int(crosswalk.loc[crosswalk.has_pbp, "retirement"].fillna(False).sum())
            log.validate(
                0, "expected_retirements", retirements == 20, f"observed={retirements}; expected=20"
            )
            ledger["observed_rows"] = [
                int(
                    crosswalk[["player1", "player2"]]
                    .apply(lambda col, name=name: col.map(name_key).eq(name_key(name)))
                    .any(axis=1)
                    .sum()
                )
                for name in ledger.pbp_name
            ]
            for alias in ledger.itertuples():
                log.validate(
                    0,
                    f"alias_{name_key(alias.pbp_name)}",
                    alias.observed_rows == alias.expected_rows,
                    f"observed={alias.observed_rows}; expected={alias.expected_rows}",
                )
            # Elapsed time is diagnostics only; it never determines order or features.
            elapsed = pd.to_timedelta(points.ElapsedTime, errors="coerce")
            reversals = elapsed.groupby(points.match_id).diff().lt(pd.Timedelta(0))
            elapsed_reversal_matches = int(points.loc[reversals, "match_id"].nunique())
            log.preview("Alias usage", ledger)
            log.note(
                "Data checks",
                "Expected counts compared with observations",
                f"retirements={retirements}; elapsed-reversal matches={elapsed_reversal_matches}",
                "Elapsed time excluded from ordering; retirements retained",
                "Fit four models using Wimbledon only",
            )
        with log.stage(1, "Fit four mechanical models: Wimbledon to US Open"):
            metrics, calibration, predictions, preprocessing = fit_models(points, log=log)
            log.preview(
                "Mechanical model metrics",
                metrics,
                ["model", "log_loss", "brier_score", "auc", "accuracy"],
            )
            log.note(
                "Model evaluation",
                "Four models fitted and evaluated",
                f"train={int(metrics.train_points.iloc[0]):,}; test={len(predictions):,}; models={len(metrics)}",
                "Leaked-model improvements are contaminated by the target point",
                "Export metrics, predictions, calibration and report",
            )
        with log.stage(2, "Export unmistakably unsafe artifacts"):
            tables = log.run_dir / "tables"
            exports = [
                ("demo_crosswalk", crosswalk),
                ("demo_data_flow", flow),
                ("demo_metrics", metrics),
                ("demo_calibration", calibration),
                ("demo_alias_audit", ledger),
                (
                    "known_leakage_register",
                    pd.DataFrame(
                        [
                            {
                                "field": key,
                                "reason": reason,
                                "demo_only": True,
                                "scientific_use_permitted": False,
                            }
                            for key, reason in LEAKAGE.items()
                        ]
                    ),
                ),
            ]
            for name, frame in log.iter_units(
                exports, "table exports", describe=lambda item: item[0]
            ):
                path = tables / f"{name}.csv"
                write_table(path, frame)
                log.emit(
                    "ARTIFACT_WRITTEN",
                    phase=2,
                    message=f"{path.name}: rows={len(frame):,}; bytes={path.stat().st_size:,}",
                    artifact_path=str(path.relative_to(root)),
                    rows=len(frame),
                    size_bytes=path.stat().st_size,
                )
            log.emit(
                "EXPORT_START", phase=2, message=f"Parquet predictions: {len(predictions):,} rows"
            )
            predictions.to_parquet(tables / "demo_predictions.parquet", index=False)
            log.emit(
                "ARTIFACT_WRITTEN",
                phase=2,
                message="demo_predictions.parquet",
                rows=len(predictions),
                size_bytes=(tables / "demo_predictions.parquet").stat().st_size,
            )
            figure = log.run_dir / "figures/cumulative_loss_known_leakage.png"
            log.emit("EXPORT_START", phase=2, message="Render cumulative-loss figure")
            log.call("Render cumulative loss figure", plot_predictions, predictions, figure)
            log.emit(
                "ARTIFACT_WRITTEN", phase=2, message=figure.name, size_bytes=figure.stat().st_size
            )
            reconciliation = crosswalk.reconciliation_status.value_counts().to_dict()
            table = ["| Model | Log loss | Brier | AUC | Accuracy |", "|---|---:|---:|---:|---:|"]
            for row in metrics.itertuples():
                table.append(
                    f"| {row.model} | {row.log_loss:.6f} | {row.brier_score:.6f} | {row.auc:.6f} | {row.accuracy:.6f} |"
                )
            report = f"""# {WARNING}

Run: `{run_id}`. Status: `complete_demo`. Scientific claims permitted: **false**.

This is a real-data software demonstration, not the structural, dynamic, form or regime study.
Wimbledon 2024 is mechanical training; US Open 2024 is the demonstration test event.
No synthetic observations were used. No research test lock or confirmation bundle was created.

## Data accounting

Observed (matches, valid points): {observed}. Expected: {EXPECTED}.
Raw rows: {len(raw):,}; included: {len(points):,}; excluded: {len(raw) - len(points):,}.
See `demo_data_flow.csv` in the run for mutually exclusive exclusions and conservation.
Available PBP matches: {raw.match_id.nunique()}; crosswalk rows: {len(crosswalk)}.
Reconciliation: {reconciliation}. Unresolved matches are retained and labelled, not silently dropped.
Retirement matches retained: {retirements} (expected 20).
Elapsed-time reversal matches: {elapsed_reversal_matches}; order uses PointNumber only.
Aliases and deviations from expected counts are recorded in the alias audit and validation log.

## Mechanical metrics

{chr(10).join(table)}

Improvement from a known-leaked model is expected to be contaminated by information from the
point being predicted. These results do not establish momentum, persistence, trend, regime change,
or valid forecasting performance. Even the past-only comparator is only a mechanical demonstration.

Ten equal-width calibration bins are reported per model, including empty bins as missing values.
Cumulative loss differences are server-only loss minus model loss; positive means lower model loss.
The figure uses match-ID/point-number ordering, not claimed calendar chronology.

## Feature and provenance limitations

Current-row scores and games may incorporate the target point. Supplied momentum and turning-point
fields have undocumented construction. Tournament reference dates are metadata, not exact match days.
Missing feature values are median-imputed using Wimbledon only; all-missing training features use
zero. Scaling also uses Wimbledon only. The first point has no past rate or previous winner.
Names use demo-only normalization and a versioned explicit alias ledger.
Pinned archival mirror: {sources["archive_url"]} at `{sources["archive_revision"]}`.
Mirror attribution/licence documentation is preserved alongside raw inputs. Canonical upstream
availability has not been repaired by this demonstration. All source hashes are in the manifest.

Production `run`, `freeze`, and `confirm` remain protected. This command does not create a gate pass.

![{WARNING}](cumulative_loss_known_leakage.png)
"""
            (log.run_dir / "unsafe_demo_report.md").write_text(report)
            # Keep the report image link usable within the immutable run too.
            shutil.copy2(figure, log.run_dir / figure.name)
            output.mkdir(parents=True, exist_ok=True)
            publications = [
                log.run_dir / "unsafe_demo_report.md",
                figure,
                *(
                    tables / f"{name}.csv"
                    for name in [
                        "demo_metrics",
                        "demo_crosswalk",
                        "demo_calibration",
                        "known_leakage_register",
                    ]
                ),
            ]
            for path in log.iter_units(
                publications, "published artifacts", describe=lambda item: item.name
            ):
                shutil.copy2(path, output / path.name)
            log.manifest.update(
                archive_revision=sources["archive_revision"],
                sources=sources,
                input_counts={
                    "raw_rows": len(raw),
                    "valid_points": len(points),
                    "available_matches": int(raw.match_id.nunique()),
                    "retirement_matches": retirements,
                    "events": observed,
                },
                reconciliation_counts=reconciliation,
                preprocessing=preprocessing,
                alias_ledger_sha256=sha256_file(root / "configs/demo_aliases_v1.csv"),
                source_config_sha256=sha256_file(root / "configs/demo_sources.json"),
                elapsed_reversal_matches=elapsed_reversal_matches,
                split_lock_created=False,
                confirmation_bundle_created=False,
            )
        log.note(
            "Demonstration completed",
            WARNING,
            f"{len(points)} real points processed",
            "No scientific inference is permitted",
            "Use strict remediation for research",
        )
        log.finish("complete_demo", gate_status="bypassed_demo")
    except Exception as exc:
        log.manifest["failure"] = str(exc)
        log.finish("failed_demo", gate_status="bypassed_demo")
        raise
    artifacts = []
    for path in sorted([*log.run_dir.rglob("*"), *output.rglob("*")]):
        if path.is_file() and path.name != "artifact_manifest.csv":
            artifacts.append(
                {
                    "path": str(path.relative_to(root)),
                    "size_bytes": path.stat().st_size,
                    "sha256": sha256_file(path),
                }
            )
    write_table(log.manifests_dir / "artifact_manifest.csv", pd.DataFrame(artifacts))
    verify_artifacts(root, log.run_dir)
    return log.run_dir
