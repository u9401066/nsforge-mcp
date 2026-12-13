"""Replay exact witnesses for a two-branch flow with fixed conductances."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "infer" / "caval-conductance.json"


@pytest.mark.parametrize(
    "extra,status",
    [
        (None, "underdetermined"),
        (("3", "1.5", "2.25"), "underdetermined"),
        (("6", "6", "6"), "supported"),
        (("6", "6", "7.5"), "refuted"),
        (("0", "0", "1"), "inconsistent"),
        (("0", "0", "0"), "underdetermined"),
    ],
)
def test_total_flow_at_new_pressure_drops(extra, status):
    spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    if extra:
        upper_drop, lower_drop, flow = extra
        spec["constraints"]["additional"] = {
            "terms": {"u": upper_drop, "l": lower_drop},
            "op": "=",
            "rhs": flow,
        }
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
        upper, lower, q = (Fraction(point[key]) for key in ("u", "l", "q"))
        assert upper > 0 and lower > 0
        assert Fraction("0.1") <= upper + lower <= 10
        assert 6 * upper + 3 * lower == Fraction("4.5")
        if extra:
            du, dl, observed = map(Fraction, extra)
            assert du * upper + dl * lower == observed
        assert q == 4 * upper + 3 * lower
        assert (q == Fraction("3.5")) == (side == "claim")
        if status == "refuted":
            assert q == 4
