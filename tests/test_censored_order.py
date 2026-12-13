"""Check endpoint order in seconds without replacing timeouts by exact values."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "infer" / "censored-order.json"


@pytest.fixture
def spec():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def times(result, side):
    point = result["witnesses"][side]
    a, b = Fraction(point["a"]), Fraction(point["b"])
    assert (b > a) == (side == "claim")
    return a, b


def test_two_timeouts_do_not_order_the_endpoints(spec):
    result = infer(spec)
    assert result["claim_status"] == "underdetermined"
    for side in ("claim", "negation"):
        a, b = times(result, side)
        assert a > 20 and b > 30


@pytest.mark.parametrize("op,status", [(">", "supported"), (">=", "underdetermined")])
def test_only_a_strict_lower_bound_excludes_a_tie(spec, op, status):
    spec["constraints"]["first"].update(op="=", rhs="30")
    spec["constraints"]["second"]["op"] = op
    result = infer(spec)
    assert result["claim_status"] == status
    a, b = times(result, "claim")
    assert a == 30 and b > 30
    if op == ">=":
        assert times(result, "negation") == (30, 30)
    else:
        assert "negation" not in result["witnesses"]


def test_exact_times_can_refute_the_claim(spec):
    spec["constraints"]["first"]["op"] = "="
    spec["constraints"]["second"].update(op="=", rhs="10")
    result = infer(spec)
    assert result["claim_status"] == "refuted"
    assert times(result, "negation") == (20, 10)
    assert "claim" not in result["witnesses"]


def test_contradictory_bounds_have_no_witness(spec):
    spec["constraints"]["upper"] = {"terms": {"b": "1"}, "op": "<=", "rhs": "30"}
    result = infer(spec)
    assert result["claim_status"] == "inconsistent"
    assert not result["witnesses"]
