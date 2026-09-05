# Tennis Momentum, Form and Regime Dynamics V2.0

This repository contains the Phase-0 audit and scaffolding for a Phases 0–7 empirical programme asking whether
pre-match form, within-match residual momentum, trend, or regime signals improve chronological
out-of-sample tennis forecasts beyond structural ability, server/receiver and score state,
pre-match form, and dynamic current-ability updating.

Market/economic evaluation and live deployment are outside scope. All reported claims are
predictive associations, not causal or psychological statements.

## Current gate

Phase 0 must validate source provenance, point-to-match identities, ATP/WTA membership, calendar
chronology, point order, and historical availability. The local 49 point files do not carry these
fields themselves. The programme therefore requires an exact one-to-one reconciliation with
companion match metadata and tour histories. If that reconciliation fails, the pipeline stops and
emits a blocked report; downstream model commands refuse to run.

## Commands

Use the existing Python 3.11 `tennissignal2` environment or another environment satisfying
`requirements.lock`:

```bash
make test
make audit
PYTHONPATH=src /opt/anaconda3/envs/tennissignal2/bin/python -m tennis_momentum.cli status --latest
```

Planned gated interfaces:

```bash
tennis-momentum audit-data --mode dev
tennis-momentum run --to-phase 6 --mode dev
tennis-momentum freeze --run-id <run-id>
tennis-momentum confirm --freeze-id <freeze-id> --mode prod
tennis-momentum reproduce --manifest <path>
```

`dev` and `prod` show persistent progress for real loading/computation. `test` suppresses animation
for deterministic test output. Every command creates a run-scoped machine-readable log and a
human-readable progress report.

## Evidence boundaries

- The tour and point corpora are distinct observational units and are never naively pooled.
- All ratings, form measures, residuals, scalers, calibrators, and current-match states are computed
  only from information available before the prediction origin.
- Complete matches remain together for splitting and uncertainty estimation.
- Supplied momentum and turning-point columns are prohibited primary predictors until their exact
  construction and lag structure are established.
- Raw data are not committed. Versioned manifests record provenance, licence, revision, schema,
  row counts, and SHA-256 hashes.

See `docs/research_contract.md`, `docs/data_contract.md`, `docs/methodology.md`,
`docs/phase_gates.md`, and `docs/reproduction.md`.


## Unsafe real-data demonstration

**UNSAFE DEMO — INVALID FOR SCIENTIFIC INFERENCE**

A separate `unsafe-demo --allow-known-leakage` command runs four mechanical models on real
2024 Wimbledon and US Open data. It does not unlock production research or implement Phases 1–7.

```bash
make unsafe-demo
```

See [unsafe_demo.md](docs/unsafe_demo.md) for acquisition, setup, outputs and acceptance tests.
