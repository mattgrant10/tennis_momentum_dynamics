# Tennis Momentum Dynamics — current handover

Handover version: v0001
Updated UTC: 2026-09-05T10:54:04Z
Reviewed Git commit: 8366b85147f8c1d5d3500af0edf83bf898a98399

## 1. Executive status and meaning of completion

The repository contains a completed, deliberately unsafe real-data demonstration and an unfinished
scientific research programme. Keep those two states separate in every report and future handoff.

The demonstration loads real 2024 Wimbledon and US Open point data, reconciles match metadata to
ATP/WTA histories, fits four simple point-level logistic models, exports metrics and diagnostics,
and produces the user's detailed followable logs. It requires the explicit acknowledgement
`--allow-known-leakage`. Its outputs are labelled:

**UNSAFE DEMO — INVALID FOR SCIENTIFIC INFERENCE**

The demonstration was completed, tested, committed and pushed. The original scientific question—
whether recent performance improves future tennis forecasts beyond structural ability, pre-match
form, score/server mechanics and dynamic current-ability updating—has not been answered. No valid
scientific momentum result, research confirmation result or economic/betting result exists here.

The immediate research milestone should be a validated canonical dataset and a credible leakage-free
sequential baseline. This is a proposed next milestone, not work already completed or a newly approved
change to the research contract.

## 2. Repository, ownership and protected locations

The target repository is `Momentum_in_Tennis`, with remote:

https://github.com/mattgrant10/tennis_momentum_dynamics

The Python project remains in `reproduction_bundle/`; do not assume its `pyproject.toml` or `src/`
is at repository root. The active implementation branch at this handoff is
`feat/unsafe-real-data-demo`. The pushed baseline remains on `main`; the demonstration has not been
merged into `main`, and no pull request has been created by this work.

All future edits belong in this repository. The sibling projects `tennis_sginal_2.0` and
`athenaeum-tennis-research`, and the older Codex workspace `execute-and-document-the-tennis-momentum-3`,
are read-only reference sources. Do not copy code blindly from them, run commands that alter them,
or make the current implementation depend on their absolute paths. This handover deliberately uses
relative paths rather than committing the user's private filesystem locations.

Raw licensed data, environments, caches, IDE state, generated runs, outputs, Parquet and model files
are ignored. The current exclusions explicitly cover nested `**/data/raw/`, canonical and feature
directories. Never use an indiscriminate `git add .` without reviewing exclusions and staged files.

## 3. Preserved history and implementation milestones

| Commit | Meaning |
|---|---|
| `a7b8f282e121ba47023cfe951aba10c438f22226` | Original target-project snapshot. Baseline preparation added exclusions and replaced a private absolute input path with `inputs/Collated`. |
| `aa4a94c1cbe337886acae36ed9b22cf3fd58830b` | Pushed baseline on `main`; joins the existing remote initial history while retaining the complete target layout. |
| `560390453dc7ca4139aba00c86ae6211700f0493` | Separate unsafe real-data demo implementation, tests, source manifest, aliases and instructions. |
| `8366b85147f8c1d5d3500af0edf83bf898a98399` | Restores the requested detailed live/persisted logging; last completed real-data run below uses this clean source revision. |

The remote initially contained the package at repository root, including Python caches. Its Python
source files were compared with the target snapshot and were identical. An ancestry-preserving merge
retained that initial commit without keeping duplicate root-level package files in the final tree.
No force-push or history rewrite was used. Historical remote caches still exist in that original
ancestor; they are absent from the current tracked tree.

The scientific Python modules were preserved. Before the demo delivery, existing CLI function ASTs
were compared with the baseline and all other production Python files were checked byte-for-byte.
The detailed logger is isolated in the demo path. New documentation and handover-tool commits will
naturally follow the last execution revision; do not confuse the snapshot's reviewed commit with
the later commit that contains the snapshot itself.

## 4. Implemented components and where to look

| Path, relative to repository root | Purpose |
|---|---|
| `reproduction_bundle/src/tennis_momentum/cli.py` | Strict command scaffolding plus separately acknowledged `unsafe-demo`. |
| `reproduction_bundle/src/tennis_momentum/orchestration/demo.py` | Real-data verification, reconciliation, point filtering/features, model fitting, evaluation and export. |
| `reproduction_bundle/src/tennis_momentum/orchestration/demo_logging.py` | Detailed demo logger, real-unit progress, bounded previews and evidence narratives. |
| `reproduction_bundle/src/tennis_momentum/orchestration/phase0.py` | Historical blocked-audit implementation; not yet a general pass-capable research validator. |
| `reproduction_bundle/src/tennis_momentum/orchestration/runlog.py` | Existing production logging implementation. |
| `reproduction_bundle/src/tennis_momentum/{contracts,chronology,identity,ingestion}/` | Existing contracts and data/chronology infrastructure; not the missing full model pipeline. |
| `reproduction_bundle/configs/demo_sources.json` | Pinned source paths and expected SHA-256 hashes. |
| `reproduction_bundle/configs/demo_aliases_v1.csv` | Four explicit versioned demo name aliases. |
| `reproduction_bundle/configs/logging.yaml` | `dev`, `test` and `prod` logging settings. |
| `reproduction_bundle/configs/study_v2.yaml` | Original strict research scope and now-exposed 2024 proposed locked block. |
| `reproduction_bundle/docs/` | Research/data contracts, methodology, phase gates and demo execution details. |
| `reproduction_bundle/tests/unit/test_demo*.py` | Demo mechanics, acknowledgement, isolation and logging tests. |
| `reproduction_bundle/tests/integration/test_real_demo.py` | Opt-in real-data acceptance run, repeated fit and artifact checks. |

## 5. Data inventory and verified demonstration coverage

The local `inputs/Collated` collection contains 41 tour workbooks and 49 Grand Slam point files.
The earlier audit's 10,508 point-match IDs and 2,507 unresolved historical identity rows describe
that broader historical audit. They are not the counts of the new 2024 demonstration, and the full
historical reconciliation has not been repaired by the demo.

The demonstration uses two local point files and four companion/history CSVs:

- `inputs/Collated/PBP/Wimbledon/2024-wimbledon-points.csv`;
- `inputs/Collated/PBP/USOpen/2024-usopen-points.csv`;
- `data/raw/upstream/tennis-sackmann-archive/slam_pointbypoint/2024-wimbledon-matches.csv`;
- `data/raw/upstream/tennis-sackmann-archive/slam_pointbypoint/2024-usopen-matches.csv`;
- `data/raw/upstream/tennis-sackmann-archive/atp/atp_matches_2024.csv`;
- `data/raw/upstream/tennis-sackmann-archive/wta/wta_matches_2024.csv`.

These paths are relative to `reproduction_bundle/`. Four source documentation/licence files are
also pinned, for ten verified files total. The mirror is
https://github.com/Aneeshers/tennis-sackmann-archive at revision
`83733587353df8a41f2fd4f516147d5aa83f5a8d`. It attributes the data to Jeff Sackmann. The source licence
and upstream README remain beside the ignored raw files. Preserve attribution and source boundaries;
mirror verification does not establish all provenance required by the strict research contract.

Companion/history documents were recovered from a read-only pinned reference checkout. The local
2024 point files were independently matched to the pinned Git blob IDs. The current script can
acquire missing files directly from the pinned mirror and refuses existing content/hash mismatches.
A full archival Git checkout is not installed in this target just because those selected files exist.

| Item | Verified observed count |
|---|---:|
| Wimbledon matches | 252 |
| US Open matches | 253 |
| Total available/reconciled matches | 505 / 505 |
| Wimbledon raw / valid point rows | 48,155 / 47,644 |
| US Open raw / valid point rows | 45,289 / 44,783 |
| Total raw / valid / excluded rows | 93,444 / 92,427 / 1,017 |
| Retirements, retained | 20 |
| Matches with elapsed-time reversal | 1 |

All 1,017 excluded rows in this run failed the point-number rule. There were no additional exclusions
for invalid winners or servers. Code records mutually exclusive exclusion reasons and checks row
conservation. Do not force these expected values if future source scope changes; report differences.

Reconciliation uses year, normalized tournament and unordered normalized player pair. Exactly one
candidate is required. The explicit alias usage matched expectations:

| PBP name | History name | Match rows |
|---|---|---:|
| Yuriko Lily Miyazaki | Yuriko Miyazaki | 2 |
| Anca Todoni | Anca Alexia Todoni | 2 |
| Yunchaokete Bu | Bu Yunchaokete | 1 |
| Albert Ramos Vinolas | Albert Ramos | 1 |

The crosswalk retains names, IDs, tour, surface, round, winner/loser, retirement, candidate count,
method, alias use and scientific eligibility. All rows remain scientifically ineligible. The code
retains unresolved/ambiguous/missing-metadata rows rather than silently dropping them.

## 6. Demonstration methodology and interpretation boundary

Wimbledon 2024 is mechanical training; US Open 2024 is demonstration testing. All four models use
training-only median imputation, standardisation and logistic regression, with seed `20260905`.
The first point's lagged rate/previous winner is missing and imputed from training. All-empty training
columns use zero. Unknown score values remain missing until imputation. Point ordering uses numeric
`PointNumber > 0`, with winner/server in `{1,2}`; duplicate valid match/point keys are rejected.
Elapsed time is diagnostic only. Retirements are retained and labelled.

| Model | Features | US Open log loss |
|---|---|---:|
| `server_only_demo` | P1 serving indicator | 0.674314 |
| `past_only_within_match_demo` | Serving indicator, lagged cumulative win rate, previous-point winner | 0.673067 |
| `known_leaked_score_state` | Serving indicator, current-row score/games differences, set number | 0.503054 |
| `known_leaked_score_plus_supplied_momentum` | Leaked score state plus supplied momentum and turning-point differences | 0.503034 |

**UNSAFE DEMO — INVALID FOR SCIENTIFIC INFERENCE.** The large apparent improvement in leaked models
is expected to be contaminated by information from the target point. The small past-only difference
also has no established scientific significance under this demonstration design. Do not interpret
these values as proof of momentum, persistence, regimes, valid forecasting performance or profitability.

Current-row score/game state may incorporate the current target. Supplied momentum and turning-point
formulas/timestamps are undocumented. Tournament reference dates are not exact match dates. The demo
uses none of the planned strong structural/dynamic baselines needed to answer the actual question.

Metrics include log loss, Brier, AUC and accuracy. Calibration has ten equal-width bins per model,
including empty bins. Predictions contain per-point losses and cumulative server-only loss minus
model loss. The figure orders by match ID then point number, not claimed calendar chronology.

## 7. Logging requirements that must be preserved

The user specifically requested a detailed format they can follow while work runs. The first demo
only printed coarse stage boundaries; that was inadequate and was corrected in `8366b85`.

- `dev`: detailed UTC/severity/stage events; overall and current-unit progress; bounded previews;
  file sizes, source hashes, row counts, validation results, missing-value diagnostics and model metrics.
- `test`: persisted diagnostics and bounded previews without animation.
- `prod`: quieter INFO/WARNING/ERROR console with progress and no previews; DEBUG records persist.

There are three actual demonstration stages, not a claim to execute scientific Phases 0–7. Current
units cover ten source checks, six CSV reads, 505 match resolutions, feature operations, four models,
and table/publication exports. No artificial sleeps simulate work. JSON records every match; console
updates are bounded to every 50 matches and the last. Previews are at most three rows/eight columns.

Every structured event records UTC, severity, stage/unit, completed/total, elapsed seconds, ETA when
available and warning count. `console.log` is readable plain text. `human_progress.md` records
observation, evidence, implication, blocker and next action throughout execution. Stage status includes
start/end times and duration. Logging settings and config hash are recorded in the run manifest.

## 8. Verified outputs and evidence locations

The latest completed detailed-logging run at this handoff is:

`reproduction_bundle/runs/unsafe-demo-detailed-logging-final/`

It records clean source revision `8366b85147f8c1d5d3500af0edf83bf898a98399`, has 1,180 structured
events and eight human-progress sections, and passed verification of 24 artifact hashes. Its metrics
were compared exactly with the prior completed run and were unchanged after the logging enhancement.

Useful files beneath that run:

- `logs/console.log`, `logs/events.jsonl`, `logs/human_progress.md`;
- `logs/stage_status.csv`, `warnings.csv`, `errors.csv`, `validation_summary.csv`;
- `tables/demo_crosswalk.csv`, `demo_data_flow.csv`, `demo_alias_audit.csv`;
- `tables/demo_metrics.csv`, `demo_calibration.csv`, `demo_predictions.parquet`;
- `tables/known_leakage_register.csv`;
- `manifests/run_manifest.json`, `artifact_manifest.csv`;
- `unsafe_demo_report.md`, `figures/cumulative_loss_known_leakage.png`.

Convenience exports are under `reproduction_bundle/outputs/unsafe_demo/`. They are overwritten by
the next successful demo; run-specific copies remain preserved. The artifact manifest also includes
those shared paths, so verifying an old run after a newer run overwrites convenience outputs can
correctly report mismatches there. Do not rewrite historical manifests to conceal this distinction.
A future improvement could separate immutable-run and latest-export verification explicitly.

Runs and raw inputs are not on GitHub. A clean checkout needs source acquisition and a new run to
recreate them. `status --latest` means latest modified run directory and can select a demo; specify
`--run-id` when asking about a particular scientific audit. Never treat latest demo status as a gate pass.

The completed manifest explicitly records `complete_demo`, `bypassed_demo`, data gate bypassed and
known leakage permitted, scientific claims not permitted, no synthetic data, no split lock, and no
confirmation bundle. No `phase0_gate.json` pass was created.

## 9. Running and validating the current project

From repository root, the existing local environment is `.venv/`. It was created with access to the
existing Python 3.11 `tennissignal2` packages, and the project was installed editable. This is a local
convenience, not a fully isolated environment guarantee. The completed run records Python 3.11.14,
NumPy 2.3.4, pandas 2.3.3, scikit-learn 1.7.2, PyArrow 22.0.0, Rich 14.2.0 and Typer 0.20.0.

```bash
cd reproduction_bundle
MPLCONFIGDIR="$PWD/work/matplotlib" XDG_CACHE_HOME="$PWD/work/cache" PYTHONUNBUFFERED=1 \
../.venv/bin/tennis-momentum unsafe-demo --allow-known-leakage --mode dev
```

`make unsafe-demo` is the unbuffered detailed-logging shortcut using the configured `tennissignal2`
Python. Set `PYTHON=../.venv/bin/python` to use the local project environment explicitly. For a quieter
console substitute `--mode prod`; for no animation substitute `--mode test`. A user-supplied run ID
must start `unsafe-demo-`, and existing run directories cannot be overwritten.

For a fresh environment, from repository root:

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -e 'reproduction_bundle[dev]'
.venv/bin/python reproduction_bundle/scripts/acquire_demo_data.py
```

Validation from `reproduction_bundle/`:

```bash
make test-demo TEST_PYTHON=../.venv/bin/python
make lint PYTHON=../.venv/bin/python
```

Before this handover tooling was added, the last committed demo/logging suite had **56 passing tests**,
and both lint passes succeeded. Those tests cover acknowledgement refusal, protected commands,
name normalization/aliases, candidate uniqueness, ordering/filtering, lagged-target exclusion,
deterministic real-data refits, calibration, labels, manifests, no locks, artifact hashes and logging
modes/failure narratives. This is software evidence, not scientific confirmation.

The lint rule set is explicitly pinned to baseline correctness checks across the project; new demo
code additionally receives import, upgrade, bugbear and simplification checks. Do not claim that all
legacy files satisfy every rule enabled by newer Ruff defaults.

Handover-tool verification is recorded in the changes section after its checks are completed.

## 10. Research blockers and important implementation limitations

**The production audit is not merely waiting for another file.** `orchestration/phase0.py` contains
hard-coded false checks for chronology, provenance and pre-point state, a literal blocked status,
and historical fixed inventory claims. It must be refactored into evidence-driven validation capable
of passing only when the actual conditions are satisfied. Do not change the literal status to pass.

The target currently contains selected 2024 companion/history files rather than the complete archive
expected by that older audit. Its source revision check expects Git checkout metadata absent from
this selected-file acquisition. Strict-path source manifests, inventory, provenance checks and input
root resolution therefore need coordinated work. A fresh complete strict audit has not been run on
this selected-file layout; historical blocked counts are not a newly verified target audit.

The CLI `run`, `freeze`, `confirm` and `reproduce` contain refusals/placeholders. Even a valid Phase-0
pass would not reveal an already implemented full research pipeline. The substantive baseline, form,
dynamic, residual-signal, regime and confirmation execution still needs implementation.

Scientific data work remains: broader companion metadata/history coverage, reviewed stable IDs,
authoritative match chronology, documented eligibility and exclusions, and validated pre-point state.
The local historical workbooks stop during 2023 and cannot by themselves cover the proposed 2024
confirmation period. No exact-date evidence or authoritative disruption timeline was supplied by the
demo. Do not infer match dates or disruption classes from tournament dates or elapsed-time gaps.

**The proposed 2024 locked test is exposed.** `study_v2.yaml` still names Wimbledon and US Open 2024.
Wimbledon has now trained models and US Open metrics have been inspected. Neither should later be
represented as untouched confirmation data. A revised, documented holdout strategy must be agreed
before additional model selection; new genuinely unexamined eligible data or a prospective period
may be needed. No replacement period or relaxed chronology policy has been approved in this handoff.

## 11. Proposed execution sequence for the next research team

1. **Establish current state.** Read this handover and contracts, inspect Git/data, verify handover
   hashes, and distinguish demonstration outputs from historical strict-audit outputs. Preserve the
   existing baseline and unsafe branch. Use a separate research implementation branch for substantive
   changes. Agree the replacement confirmation policy and population before outcome-driven selection.
2. **Close data fitness.** Acquire/pin the necessary earlier tour and PBP metadata; reconcile all
   included matches with reviewed identities; establish date/availability semantics; record exclusions
   and unresolved records. Decide whether exact match day is enough for every intended update rule;
   do not assume it establishes within-day availability or overlapping-match order.
3. **Build canonical pre-point state.** Reconstruct score, games, sets, server and match format before
   the target point. Test starts, resets, tiebreaks, retirements and invalid rows. A blanket one-row lag
   is not a substitute for verifying each field's meaning. Reject a future/current-target sentinel.
4. **Make Phase 0 evidence-driven.** Tie every gate outcome to the actual source/canonical evidence;
   remove historical hard-coded claims; support a justified pass without weakening admission criteria.
   Preserve detailed logging and failure artifacts. Test positive and negative admissibility cases.
5. **Implement the baseline ladder.** Structural/ranking/Elo/surface/serve-return comparisons, then
   pre-match form and a sequential no-momentum current-ability update. Primary ATP/WTA analyses stay
   separate. Select and calibrate on development/validation only.
6. **Test residual signals.** Compare the same strong dynamic baseline with and without lagged,
   past-only baseline innovations across the specified windows, roles and horizons. Do not label raw
   score movement, point streaks or supplied momentum fields as evidence of the intended mechanism.
7. **Complete planned robustness and regime work.** Use realistic no-change/transient-shock simulations,
   ablations, shuffled/placebo/future-sentinel tests, chronological evaluation, clustered uncertainty
   and multiple-testing correction. Online regime claims require appropriate forecast/detection tests;
   offline segmentation alone is descriptive.
8. **Handle disruptions explicitly.** Obtain reproducible timestamped event labels or report those
   deliverables as evidence-backed infeasible. Missing disruption evidence limits conclusions; it
   must not be silently manufactured or treated as proof of no disruption effect.
9. **Freeze, confirm and reproduce.** Freeze all choices before one untouched evaluation, report null
   and adverse results, generate the contracted outputs and reproduce them from documented sources
   and environment. Update the handover with actual status and evidence, including unfinished items.

The existing methodology specifies nested rolling-origin evaluation with complete matches grouped,
paired log loss as primary, calibration/Brier safeguards, 2,000 stratified match-cluster bootstrap
replicates plus tournament sensitivity, and correction for the locked family contrasts. Retain these
requirements unless a documented methodological revision is approved. Market/economic Stage 2 and
live deployment remain outside the research scope.

## 12. Decisions and unresolved questions

Settled: target-repository-only writes; protected reference repositories; preserved two-stage baseline
and demo history; real-data demonstration; explicit unsafe acknowledgement; production isolation;
PointNumber ordering; retained/labelled retirements; versioned alias rules; detailed logging; no
scientific inference from demo results.

Unresolved: replacement untouched holdout; full historical research cohort; authoritative exact-date
and information-availability sources; scientific approval of aliases/exclusions; whether a chronology
contract amendment is acceptable; which disruption outputs are feasible. The outgoing team has not
silently resolved those questions. Seek decisions when they change the user's agreed methodology,
while progressing independently on already-authorized data/software verification.

## 13. Handover maintenance and changes in this version

This is the initial versioned handover, assembled from live repository inspection, committed source,
verified demonstration artifacts and the previously stated research requirements. It supersedes
fragmented chat-only handoffs as the current repository narrative; it does not supersede user instructions
or automatically amend the scientific contract.

Added in this handoff: the current document, repository handoff-maintenance instructions, immutable
numbered snapshot convention, machine-readable index/checksum chain, generated change log, and a
standard-library command for snapshotting, comparing and verifying versions.

Verification: **62 tests passed**, including the real-data integration test and six handover-tool
tests. Project/demo/handover lint checks passed. Snapshot tests exercised preservation of prior
versions, meaningful diffs, unpublished-draft detection, tampered content, orphaned versions, broken
hash chains and invalid input rejection. Version 1 was then created and checked with the actual CLI.

At each future handoff, update this document's factual state and this changes section, run the snapshot
command with a specific summary, verify it, and commit the new version. Do not manually edit generated
metadata or old snapshots. Use `python3 scripts/handoff.py history`, `diff`, `snapshot --summary ...`,
and `check` from repository root. Full workflow: `handoffs/README.md` and `AGENTS.md`.

Snapshot versions record document changes; Git commits record repository changes. Both are needed:
compare narrative versions with the handoff tool, and inspect implementation changes using Git between
the snapshots' reviewed commits. A checksum confirms retained bytes, not the truth of a claim. The
outgoing team remains responsible for evidence review, honest limitations and clear next actions.
