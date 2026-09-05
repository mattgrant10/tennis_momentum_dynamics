from __future__ import annotations

import csv

from tennis_momentum.reporting.registry import FIGURES, TABLES, initialise_deliverable_register


def test_deliverable_register_is_exact(tmp_path) -> None:
    path = tmp_path / "deliverables.csv"
    rows = initialise_deliverable_register(path)
    assert len(TABLES) == 18
    assert len(FIGURES) == 10
    assert len(rows) == 28
    with path.open(encoding="utf-8") as handle:
        persisted = list(csv.DictReader(handle))
    assert [row["deliverable_id"] for row in persisted] == [
        *(f"T{i:02d}" for i in range(1, 19)),
        *(f"F{i:02d}" for i in range(1, 11)),
    ]

