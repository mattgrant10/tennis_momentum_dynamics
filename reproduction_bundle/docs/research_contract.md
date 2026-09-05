# Research contract

## Governing question

Does recent performance contain genuinely incremental chronological out-of-sample information
about later tennis outcomes after separating structural ability, persistent playing characteristics,
pre-match form, fast within-match state, server/score mechanics, external disruptions, opponent
response, and random variation?

## Primary estimand

For candidate forecast `c` and comparator `0`:

`Delta L = E[L(p0, Y) - L(pc, Y)]`,

where `L` is log loss. Positive values favour the candidate. Brier score and calibration are
safeguards; AUC and classification accuracy are secondary descriptions.

## Populations and units

- Reference universe: validated historical ATP and WTA tour matches used to estimate slow and
  medium-frequency player state.
- Prediction universe: validated Grand Slam main-draw singles point sequences represented by the
  source corpus.
- Dependence unit: complete match. Point rows are not independent observations.
- ATP and WTA are primary separate analyses. Pooling is a secondary hierarchical question.

## Claim standard

The report distinguishes null evidence, form, rapid learning, temporary state persistence, trend,
and regime change. It does not claim confidence, psychology, injury, fatigue, or causation without
a separate identification design and direct evidence.

## Exclusions

Market/economic Stage 2 and live deployment are excluded.

