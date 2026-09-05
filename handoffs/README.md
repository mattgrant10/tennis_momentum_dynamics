# Versioned handovers

`../HANDOVER.md` is the authoritative current narrative. Each snapshot stores a complete copy,
its SHA-256, a link to the previous snapshot hash, the reviewed Git commit/branch, timestamp,
worktree-dirty flag and one-line change summary. [`CHANGELOG.md`](CHANGELOG.md) provides the index.
All paths in documents are relative to the repository; archived document references retain that
meaning even when a Markdown viewer opens the snapshot in its nested directory.

From the repository root:

```bash
# Review archived versions
python3 scripts/handoff.py history

# After editing HANDOVER.md, inspect pending changes
python3 scripts/handoff.py diff

# Archive the reviewed handover
python3 scripts/handoff.py snapshot --summary "Describe what changed, what passed, and what remains"

# Verify snapshot contents, consecutive versions, hash chain and current document
python3 scripts/handoff.py check

# Compare two archived versions once v0002 exists
python3 scripts/handoff.py diff --from v0001 --to v0002

# Verify historical snapshots while allowing unpublished edits to HANDOVER.md
python3 scripts/handoff.py check --allow-draft
```

After snapshotting, review and stage the specific new version directory plus the current document,
index and changelog, then commit. Push only within session authorization. Generated data and runs
remain excluded. The script uses only Python 3.11+ standard-library modules and Git, and does not edit memories.

Snapshots are write-once by convention and by the creation command. `check` detects content or
manifest changes and missing/orphaned version directories. An interruption between file writes can
leave a partial snapshot; inspect and repair that incomplete transaction before making another.
Existing committed snapshots must be restored from Git if altered, not rewritten to conceal changes.
The checksum is not proof that the narrative is true; every handoff still requires evidence review.
