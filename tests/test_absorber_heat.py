"""Resolve a synthetic absorber heat balance with an independent deposit measurement."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "absorber-heat.json"


@pytest.mark.parametrize(
    "deposit,claimed_heat,status",
    [
        (None, 0, "underdetermined"),
        (0, 0, "supported"),
        (1, 0, "refuted"),
        (1, 5, "supported"),
        (3, 0, "inconsistent"),
    ],
)
def test_unchanged_alkali_needs_a_same_window_deposit(deposit, claimed_heat, status):
    spec = json.loads(EXAMPLE.read_text())
    digest = "e2e15ffb055d97dd7553f22fecd91644e3dd36d7eb92c1df6598451e09687f3a"
    assert canonical_sha256(spec) == digest
    if deposit is not None:
        spec["constraints"]["calcite"] = {"terms": {"y": "1"}, "op": "=", "rhs": str(deposit)}
    spec["claim"]["rhs"] = str(claimed_heat)

    result = infer(spec)
    assert result["claim_status"] == status
    expected = {
        "underdetermined": {"claim", "negation"},
        "supported": {"claim"},
        "refuted": {"negation"},
        "inconsistent": set(),
    }
    assert set(result["witnesses"]) == expected[status]
    for side, point in result["witnesses"].items():
        x, y, n, q = (Fraction(point[k]) for k in ("x", "y", "n", "q"))
        assert 0 <= x <= 2 and 0 <= y <= min(1 + x, 2)
        assert n == 4 - 2 * x + 2 * y == 4
        assert q == 3 * x + 2 * y
        assert (q == claimed_heat) == (side == "claim")
        if deposit is not None:
            assert x == y == deposit
            assert q == 5 * deposit

        # Include the original 1 mmol sodium carbonate in both sodium and carbon.
        gas, carbonate, hydroxide = 2 - x, 1 + x - y, 2 - y
        water, calcite = x, y
        assert n + 2 * carbonate == 6
        assert gas + carbonate + calcite == 3
        assert hydroxide + calcite == 2
        assert n + 2 * hydroxide + 2 * water == 8
        assert 2 * gas + n + 3 * carbonate + 2 * hydroxide + water + 3 * calcite == 15
