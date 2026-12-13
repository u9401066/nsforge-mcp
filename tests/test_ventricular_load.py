"""Check pressure witnesses against the original end-systolic relation."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "infer" / "ventricular-load.json"


@pytest.fixture
def spec():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def replay(result, side, second_pressure=None):
    point = result["witnesses"][side]
    e, b, p = (Fraction(point[key]) for key in ("e", "b", "p"))
    assert Fraction("0.05") <= e <= 20
    v0 = -b / e
    assert -150 <= v0 < 50

    def pressure(volume):
        return e * max(volume - v0, 0)

    assert pressure(50) == 80
    if second_pressure is not None:
        assert pressure(70) == second_pressure
    assert pressure(60) == p
    assert (p == 100) == (side == "claim")
    return p


@pytest.mark.parametrize("repeat", [False, True])
def test_repeating_a_single_load_still_permits_both_outcomes(spec, repeat):
    if repeat:
        spec["constraints"]["repeat"] = spec["constraints"]["firstLoad"].copy()
    result = infer(spec)
    assert result["claim_status"] == "underdetermined"
    replay(result, "claim")
    replay(result, "negation")


@pytest.mark.parametrize(
    "pressure,status,side,target",
    [(120, "supported", "claim", 100), (100, "refuted", "negation", 90)],
)
def test_a_distinct_load_fixes_the_prediction(spec, pressure, status, side, target):
    spec["constraints"]["secondLoad"] = {
        "terms": {"e": "70", "b": "1"},
        "op": "=",
        "rhs": str(pressure),
    }
    result = infer(spec)
    assert result["claim_status"] == status
    assert set(result["witnesses"]) == {side}
    assert replay(result, side, pressure) == target


def test_equal_positive_pressures_at_distinct_loads_exclude_a_positive_slope(spec):
    spec["constraints"]["secondLoad"] = {"terms": {"e": "70", "b": "1"}, "op": "=", "rhs": "80"}
    result = infer(spec)
    assert result["claim_status"] == "inconsistent"
    assert not result["witnesses"]
