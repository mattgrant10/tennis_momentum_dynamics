from __future__ import annotations

from tennis_momentum.orchestration.phase0 import _elapsed_seconds, _normalise_name, _pair_key


def test_elapsed_parser_rejects_corrupt_or_unbounded_values_without_overflow() -> None:
    assert _elapsed_seconds("24:46:41") == 89201
    assert _elapsed_seconds("-1683640898428624311418880:27:12") is None
    assert _elapsed_seconds("not-a-time") is None


def test_identity_normalisation_is_exact_after_declared_text_normalisation() -> None:
    assert _normalise_name("Jo-Wilfried Tsonga") == "jo wilfried tsonga"
    assert _pair_key("A Player", "B Player") == _pair_key("B Player", "A Player")
    assert _normalise_name("Xin Yu Wang") != _normalise_name("Xinyu Wang")
