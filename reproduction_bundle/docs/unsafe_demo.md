# UNSAFE DEMO — INVALID FOR SCIENTIFIC INFERENCE

This command demonstrates real-data ingestion, identity reconciliation, point preparation,
fitting, evaluation and export. It does not complete the planned scientific study. Improvements
from known-leaked models are expected to be contaminated by the outcome being predicted.
The production `run`, `freeze`, and `confirm` commands remain protected.

## Run

From `reproduction_bundle`, use Python 3.11 with the project dependencies:

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python scripts/acquire_demo_data.py
MPLCONFIGDIR=work/matplotlib .venv/bin/tennis-momentum unsafe-demo --allow-known-leakage --mode dev
```

With the existing `tennissignal2` environment, `make unsafe-demo` is equivalent to:

```bash
MPLCONFIGDIR=work/matplotlib XDG_CACHE_HOME=work/cache PYTHONPATH=src \
/opt/anaconda3/envs/tennissignal2/bin/python -m tennis_momentum.cli \
unsafe-demo --allow-known-leakage --mode dev
```

Omitting `--allow-known-leakage` refuses execution before creating a run. `prod` controls logging
only and never makes the demonstration scientifically eligible. An optional `--run-id` must begin
`unsafe-demo-`; existing run directories are never overwritten. The convenience output directory
contains the most recent successful export. Immutable run copies remain under `runs/<run_id>`.
Re-run hashes of a historical run against its immutable files; shared output copies may have been
replaced by a later run, which correctly produces a mismatch for those shared paths.

## Sources and accounting

`configs/demo_sources.json` pins six CSV data files plus source attribution and dictionary documents
to the archival mirror commit `83733587353df8a41f2fd4f516147d5aa83f5a8d`. Every file has an expected
SHA-256 hash. `scripts/acquire_demo_data.py` downloads missing files and refuses hash mismatches.
It never overwrites an existing mismatched file. The main demonstration does not access the network.
The mirror is https://github.com/Aneeshers/tennis-sackmann-archive; it attributes the underlying data
to Jeff Sackmann. Its licence and original README are retained in ignored raw storage.

Point inputs are `inputs/Collated/PBP/Wimbledon/2024-wimbledon-points.csv` and
`inputs/Collated/PBP/USOpen/2024-usopen-points.csv`. Match metadata and non-PBP ATP/WTA histories live
under `data/raw/upstream/tennis-sackmann-archive`. Source verification happens before analysis.
The 2024 local point files were verified against the pinned Git blob IDs; companion files were
verified against pinned Git blobs in a read-only reference checkout. No reference workspace is
modified or required by the implementation.

The reconciliation key is year, normalized event and unordered normalized player pair.
`configs/demo_aliases_v1.csv` is the versioned four-entry alias ledger. Each crosswalk row retains
source names, resolved IDs, tour, surface, round, winner, loser, retirement, candidate count,
reconciliation method, alias use and scientific eligibility. Exactly one candidate and valid distinct
IDs are required for demo reconciliation. Missing, duplicate and ambiguous matches are retained
with explicit statuses; unresolved matches may still enter this explicitly permissive demonstration.

PointNumber determines ordering. Nonnumeric/nonpositive values, invalid winners and invalid servers
are excluded in that priority order, making exclusion counts mutually exclusive. Duplicate valid
match/point-number keys fail because their order is ambiguous. Elapsed time is diagnostic only.
Retirements are retained and labelled. Observed counts and differences from the requested counts
are logged without forcing expected counts.

## Four demonstration models

All use deterministic median imputation, scaling fitted on Wimbledon only, and logistic regression
with seed 20260905. US Open is the mechanical test event. Empty training feature columns use zero;
unknown scores remain missing until imputation. Standard tennis scores use ordinal 0/1/2/3/4
encoding, while numeric tiebreak scores are retained. No model uses tournament dates as a feature.

- `server_only_demo`: P1 serving indicator.
- `past_only_within_match_demo`: serving indicator, prior cumulative P1 win rate, prior-point winner.
  The first point's prior values are missing and use the training medians. No pseudocount smoothing.
- `known_leaked_score_state`: serving indicator, current-row score difference, games difference,
  and set number.
- `known_leaked_score_plus_supplied_momentum`: leaked-score features plus supplied momentum and
  turning-point differences.

The latter two permit after-current-point state and undocumented supplied variables. The complete
known-leakage register also identifies `tourney_date` as a tournament reference date, not match day.
These models are not replacements for structural, dynamic, form or regime models.

## Detailed live logging

`make unsafe-demo` runs unbuffered in `dev` mode. The logger reads `configs/logging.yaml`:

- `dev`: timestamped DEBUG/INFO events, two live progress rows, bounded three-row/eight-column
  previews, source hashes, file sizes and row counts, validation results, and per-model metrics.
- `test`: the same persisted diagnostics and bounded previews, without animated progress.
- `prod`: INFO/WARNING/ERROR console events and progress, without table previews. DEBUG events
  remain available in the persisted logs.

One bar counts the three actual demonstration stages; the other counts the current real units:
source verification, CSV loading, match reconciliation, feature operations, model fits, or exports.
Both show completed/total, elapsed time, ETA where available, and warning count. These are demo
stages, not a claim that scientific Phases 0–7 ran. No delays are added to make progress visible.
Every match is recorded in JSON; console match updates are bounded to every 50 matches and the last
match. Completed stage and unit lines remain visible after the live bars finish.

Each event retains UTC time, severity, stage, unit, counts, elapsed time, ETA and warning count.
`logs/console.log` provides a plain-text transcript, including preview values. `events.jsonl`
contains the structured fields. `human_progress.md` explains observations, evidence, implications,
blockers, and next actions throughout the run. `stage_status.csv` records start/end timestamps,
status and duration; validation and human-status files are flushed during execution, not only at exit.
The logging settings and logging configuration hash are captured in the run manifest.

For a quieter run:

```bash
PYTHONPATH=src /opt/anaconda3/envs/tennissignal2/bin/python -u -m tennis_momentum.cli \
unsafe-demo --allow-known-leakage --mode prod
```

## Outputs and validation

`outputs/unsafe_demo` contains the report, metrics, crosswalk, calibration, leakage register and
cumulative-loss PNG. The run additionally contains predictions in Parquet, point conservation,
alias usage, logs, environment, source/configuration hashes, fitted preprocessing and coefficients,
and an artifact hash manifest. Each artifact carries the exact unsafe warning. Empty log CSVs use
an explicit `no_records` sentinel so they retain their warning. No research split or confirmation
bundle is produced, and no `phase0_gate.json` pass is written.

Metrics are log loss, Brier score, AUC and accuracy. Calibration uses ten equal-width bins per
model, retaining empty bins with missing rates. Predictions contain each model's point loss and
cumulative server-only loss minus model loss. Positive cumulative differences mean lower mechanical
loss, and have no scientific interpretation. The figure orders matches by ID, not calendar time.

```bash
make test TEST_PYTHON=.venv/bin/python
make lint PYTHON=.venv/bin/python
make test-demo TEST_PYTHON=.venv/bin/python
```

`test-demo` is an opt-in real-data integration test, including an independent repeat fit,
point conservation, complete artifact/label/hash checks and production-command refusals.
Default tests use synthetic fixtures only for unit tests; the demonstration itself uses real data.

## Version history

The original target snapshot is `a7b8f282e121ba47023cfe951aba10c438f22226`.
The pushed baseline is `aa4a94c1cbe337886acae36ed9b22cf3fd58830b`, which preserves the repository's
existing initial commit as a second parent. Its Python sources matched the target snapshot exactly;
the complete target layout was retained rather than duplicating the package at repository root.
Baseline preparation added exclusions and replaced the private absolute input path with a relative
path. Demonstration work follows separately on `feat/unsafe-real-data-demo`.
