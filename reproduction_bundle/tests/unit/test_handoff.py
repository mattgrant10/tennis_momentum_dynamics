"""Versioning must preserve earlier handovers and expose drift or tampering."""

import importlib.util
import json
from pathlib import Path

import pytest

script = Path(__file__).resolve().parents[3] / "scripts/handoff.py"
spec = importlib.util.spec_from_file_location("project_handoff", script)
handoff = importlib.util.module_from_spec(spec)
spec.loader.exec_module(handoff)


@pytest.fixture
def root(tmp_path, monkeypatch):
    (tmp_path / "HANDOVER.md").write_text(
        "# Handover\n\nHandover version: pending\nUpdated UTC: pending\n"
        "Reviewed Git commit: pending\n\nVerified result: first state.\n"
    )
    monkeypatch.setattr(
        handoff,
        "git_state",
        lambda _: {"reviewed_commit": "a" * 40, "branch": "test", "worktree_dirty": True},
    )
    return tmp_path


def test_new_snapshot_preserves_previous_version_and_tracks_diff(root):
    first = handoff.snapshot(root, "First reviewed handover")
    before = (root / "handoffs/v0001/HANDOVER.md").read_bytes()
    current = root / "HANDOVER.md"
    current.write_text(current.read_text().replace("first state", "second state"))
    assert "+Verified result: second state." in handoff.compare(root, "v0001", "current")
    second = handoff.snapshot(root, "Added second verified result")
    assert first["version"] == "v0001" and second["version"] == "v0002"
    assert second["previous_sha256"] == first["sha256"]
    assert (root / "handoffs/v0001/HANDOVER.md").read_bytes() == before
    assert len(handoff.verify(root)) == 2
    assert "Added second verified result" in (root / "handoffs/CHANGELOG.md").read_text()


def test_unpublished_draft_is_explicit(root):
    handoff.snapshot(root, "Initial handover")
    with (root / "HANDOVER.md").open("a") as handle:
        handle.write("New draft decision.\n")
    with pytest.raises(ValueError, match="unpublished edits"):
        handoff.verify(root)
    assert len(handoff.verify(root, allow_draft=True)) == 1


def test_snapshot_content_tampering_is_detected(root):
    handoff.snapshot(root, "Initial handover")
    (root / "handoffs/v0001/HANDOVER.md").write_text("Overwritten history")
    with pytest.raises(ValueError, match="changed"):
        handoff.verify(root)


def test_orphan_snapshot_directory_is_detected(root):
    handoff.snapshot(root, "Initial handover")
    (root / "handoffs/v0002").mkdir()
    with pytest.raises(ValueError, match="directories disagree"):
        handoff.snapshot(root, "Must not skip interrupted history")


def test_broken_hash_chain_is_detected(root):
    handoff.snapshot(root, "Initial handover")
    handoff.snapshot(root, "Second handover with unchanged conclusions")
    entries = json.loads((root / "handoffs/index.json").read_text())
    entries[-1]["previous_sha256"] = "wrong"
    (root / "handoffs/index.json").write_text(json.dumps(entries))
    (root / "handoffs/v0002/manifest.json").write_text(json.dumps(entries[-1]))
    with pytest.raises(ValueError, match="Broken snapshot chain"):
        handoff.verify(root)


def test_invalid_summary_metadata_and_version_paths_are_rejected(root):
    with pytest.raises(ValueError, match="single-line"):
        handoff.snapshot(root, "bad\nsummary")
    with pytest.raises(ValueError, match="Use current"):
        handoff.document(root, "../../outside")
    (root / "HANDOVER.md").write_text("missing metadata")
    with pytest.raises(ValueError, match="exactly one"):
        handoff.snapshot(root, "Missing required metadata")
    assert not (root / "handoffs").exists()
