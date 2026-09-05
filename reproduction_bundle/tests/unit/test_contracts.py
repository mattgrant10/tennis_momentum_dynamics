from __future__ import annotations

import pytest

from tennis_momentum.contracts.models import ensure_relative_artifact_path


def test_artifact_paths_must_be_repository_relative() -> None:
    assert ensure_relative_artifact_path("outputs/tables/table.csv") == "outputs/tables/table.csv"
    with pytest.raises(ValueError):
        ensure_relative_artifact_path("/tmp/table.csv")
    with pytest.raises(ValueError):
        ensure_relative_artifact_path("../table.csv")

