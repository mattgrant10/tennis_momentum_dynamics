# Phase-0 data contract

Every source record must contain its local path, acquisition URL, immutable revision, licence,
retrieval time, SHA-256, schema hash, row count, grain, and verification status.

## Canonical datasets

| Dataset | Grain | Required identity | Required chronology | Key |
|---|---|---|---|---|
| `players` | one canonical player | stable source ID and reviewed aliases | validity interval when needed | `player_id` |
| `tour_matches` | one completed match | winner and loser IDs, ATP/WTA | tournament date | `tour_match_id` |
| `slam_matches` | one point-corpus match | P1/P2 IDs, ATP/WTA | exact match date | `pbp_match_id` |
| `points` | one completed point | match ID, server/returner role | strict within-match order | `match_id,set,game,point` |
| `player_crosswalk` | one source alias mapping | source name to canonical ID | provenance/review time | `source,source_name` |

## Hard requirements

- Companion match IDs must equal point-file match IDs exactly.
- Both players, ATP/WTA, tournament, surface, round, and date must be validated for every included
  match.
- Joins must be one-to-one at match level and must not use outcome information to choose a match.
- Point order, score transition, server role, duplicates, pseudo-events, retirements, and missing
  targets must be explicitly audited.
- Every predictor must have an unambiguous historical timestamp and be available strictly before
  its target.

## Prohibited silent substitutions

Filename year is not an exact match date; match-number prefixes are not accepted as ATP/WTA proof;
elapsed-time gaps are not injury, weather, or medical labels; and the supplied momentum or turning
point fields are not accepted as primary predictors.

If a hard requirement is not met, Phase 0 records the evidence and stops the programme.

