"""Check what a detection limit implies for the fourth-to-first amplitude ratio."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "infer" / "twitch-limit.json"


@pytest.fixture
def spec():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def witness(result, side):
    point = result["witnesses"][side]
    v, r = Fraction(point["v"]), Fraction(point["r"])
    assert v == 2 * r and v >= 0
    return v, r


def test_below_limit_allows_zero_and_nonzero_amplitudes(spec):
    result = infer(spec)
    assert result["claim_status"] == "underdetermined"
    assert witness(result, "claim") == (0, 0)
    v, r = witness(result, "negation")
    assert 0 < v < Fraction("0.2")
    assert 0 < r < Fraction("0.1")


@pytest.mark.parametrize(
    "op,rhs,status", [(">=", "0", "supported"), ("<", "0.1", "supported"), (">=", "0.1", "refuted")]
)
def test_strict_detection_limit_bounds_the_ratio(spec, op, rhs, status):
    spec["claim"].update(op=op, rhs=rhs)
    result = infer(spec)
    assert result["claim_status"] == status
    v, r = witness(result, "claim" if status == "supported" else "negation")
    assert v < Fraction("0.2") and r < Fraction("0.1")


def test_inclusive_limit_admits_the_endpoint(spec):
    spec["constraints"]["belowLimit"]["op"] = "<="
    spec["claim"].update(op="<", rhs="0.1")
    result = infer(spec)
    assert result["claim_status"] == "underdetermined"
    assert witness(result, "claim")[1] < Fraction("0.1")
    assert witness(result, "negation") == (Fraction("0.2"), Fraction("0.1"))


def test_no_detection_limit_leaves_even_the_inclusive_bound_unproven(spec):
    del spec["constraints"]["belowLimit"]
    spec["claim"].update(op="<=", rhs="0.1")
    result = infer(spec)
    assert result["claim_status"] == "underdetermined"
    assert witness(result, "claim")[1] <= Fraction("0.1")
    assert witness(result, "negation")[1] > Fraction("0.1")
