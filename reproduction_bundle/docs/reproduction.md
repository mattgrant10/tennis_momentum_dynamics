# Reproduction and audit trail

Every execution receives one immutable `run_id`. Its manifest captures the command, UTC times,
Git state, Python/package versions, seed, source and configuration hashes, split-lock hash, and
terminal status.

Run logs contain:

- `events.jsonl` for append-only structured events;
- `stage_status.csv`, `warnings.csv`, `errors.csv`, and `validation_summary.csv`;
- `human_progress.md` for observation, evidence, implication, blocker, and next action;
- `artifact_manifest.csv` and the fixed 28-item `deliverable_register.csv`;
- `specification_ledger.csv` and agent handoff records.

Resume is permitted only at a completed file, fold, specification batch, bootstrap batch, or
simulation batch, and only when data, environment, split, and specification hashes match.

The final reproduction command must rebuild the report and compare every required artifact against
its recorded hash or declared numerical tolerance. Raw licensed data are reacquired from pinned
sources rather than bundled when redistribution is not permitted.

