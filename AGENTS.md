# Working in this repository

Read `HANDOVER.md` first for current state, scope, evidence, known limitations and next actions.
Read `handoffs/CHANGELOG.md` when resuming work across handoffs. Verify live Git/files/data before
relying on a handover; a snapshot describes the reviewed state, not future state.

## Scope and research boundaries

- Write only in this repository. The sibling `tennis_sginal_2.0`, `athenaeum-tennis-research`, and
  earlier `execute-and-document-the-tennis-momentum-3` workspace are read-only reference sources.
- Preserve the separation between the unsafe demonstration and strict research execution.
- Do not present a demonstration completion, permissive reconciliation or passing software tests
  as scientific validation. Do not bypass the production research gate.
- Never commit raw licensed datasets, private absolute paths, credentials, environments or runs.
- Preserve the detailed logging modes and actual-work progress. Do not add delays to simulate work.

## Handoff maintenance

Whenever ending work with a handoff to another person, agent, team or session:

1. Update `HANDOVER.md` with current verified state, changes since the previous version, decisions,
   validation commands/results, unresolved issues, output locations and the next concrete actions.
   Distinguish completed, provisional, blocked, not run, infeasible and proposed work.
2. Run `python3 scripts/handoff.py diff` to review changes from the latest snapshot.
3. Run `python3 scripts/handoff.py snapshot --summary "Concrete summary of changes since the last handoff"`.
4. Run `python3 scripts/handoff.py check`. Review and deliberately stage the handover, new snapshot,
   `handoffs/index.json`, and `handoffs/CHANGELOG.md` with relevant implementation changes.
5. Commit the handoff. Push when authorized by the session; report exactly what was committed/pushed.

Never edit existing `handoffs/vNNNN/` snapshots or their manifests. Correct mistakes by updating the
current document and creating the next version. Snapshot hashes detect accidental changes; Git
provides the independent historical record. Do not describe this mechanism as tamper-proof.

Routine code changes do not each require a snapshot. A handoff does. The tool does not infer research
status, run tests, or watch the workspace automatically: the outgoing team must review and update
its narrative. `Reviewed Git commit` is the commit that existed at snapshot creation; the later commit
containing that snapshot will differ, and is discoverable via Git history.
