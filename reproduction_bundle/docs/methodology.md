# Methodology specification

## Chronology

All model development uses nested rolling-origin evaluation with complete matches kept together.
Scalers, ratings, feature transformations, hyperparameters, calibrators, residuals, and latent
states are refit or updated strictly within each historical information set.

The locked split is selected from metadata only. The default rule chooses the latest year with at
least two complete, validated Slam events and adequate earlier tour history; corresponding events
in the previous two years form validation, and earlier eligible events form development.

## Baseline ladder

The structural ladder is ranking, overall Elo, surface Elo, time-decayed Elo/Bradley–Terry,
opponent-adjusted serve/return skill, and a dynamic latent-strength challenger. ATP and WTA are
estimated separately. The one-standard-error rule favours the simpler model.

The sequential baseline adds server/receiver identity, surface, pre-match state, score and leverage,
match format, and a prequential empirical-Bayes update from prior points in the current match.

## Signals

Form uses event windows 3/5/10/20/40, calendar windows 14/30/60/120/240 days, include-last and
skip-one variants, and equivalent decays. Momentum uses only lagged baseline innovations, with
all-point windows 2/4/8/16/32 and role-aligned serve/return windows 2/4/8. Forecast horizons are
next point, next 2/4/8/16 points, next service game, next game, set, and match.

Trend/regime candidates include local slopes, fast-minus-slow filters, state-space models, CUSUM,
Page–Hinkley, BOCPD, and a constrained regime-switching challenger. Offline change points are
descriptive only.

## Evaluation and falsification

Primary evaluation is paired log-loss reduction. Report Brier, calibration intercept and slope,
reliability, AUC, accuracy, balanced accuracy, sharpness, and horizon/state loss. Final uncertainty
uses 2,000 stratified match-cluster bootstrap replicates plus tournament-block sensitivity.

Negative controls are shuffled momentum, a deliberately leaked future sentinel that the pipeline
must reject, server-naive placebo, score-only and dynamic-ability ablations, reverse-time analysis,
no-change simulations, and transient-shock simulations. Holm correction controls the four locked
family contrasts; exploratory matrices use Benjamini–Hochberg at 5%.

