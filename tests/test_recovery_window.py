"""Replay interval-censored event times on a common clock in seconds."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "infer" / "recovery-window.json"


@pytest.fixture
def spec():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def times(result, side):
    point = result["witnesses"][side]
    t, s = Fraction(point["t"]), Fraction(point["s"])
    assert Fraction("60.125") < t <= 61
    assert 60 <= s <= Fraction("60.25")
    return t, s


def test_overlapping_windows_permit_both_strict_orders(spec):
    result = infer(spec)
    assert result["claim_status"] == "underdetermined"
    t, s = times(result, "claim")
    assert t > s
    t, s = times(result, "negation")
    assert t <= s

    # A tie already refutes strict order. Check that a negative lag is feasible too.
    spec["claim"]["op"] = "<"
    t, s = times(infer(spec), "claim")
    assert t < s


@pytest.mark.parametrize("op,status", [(">", "supported"), (">=", "underdetermined")])
def test_touching_windows_depend_on_lower_bound(spec, op, status):
    spec["constraints"]["afterNegative"].update(op=op, rhs="60.25")
    result = infer(spec)
    assert result["claim_status"] == status
    t, s = times(result, "claim")
    assert t >= Fraction("60.25") and t > s
    if op == ">=":
        t, s = times(result, "negation")
        assert t == s == Fraction("60.25")
    else:
        assert t > Fraction("60.25")
        assert "negation" not in result["witnesses"]


def test_lag_excludes_lower_limit_and_attains_upper_limit(spec):
    spec["claim"].update(op=">", rhs="-0.125")
    assert infer(spec)["claim_status"] == "supported"
    spec["claim"].update(op="<=", rhs="1")
    assert infer(spec)["claim_status"] == "supported"
    spec["claim"]["op"] = "="
    assert times(infer(spec), "claim") == (61, 60)
