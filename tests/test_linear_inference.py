"""Check both polarities against an independent interval oracle and replay results."""

from fractions import Fraction

import pytest

from nsforge.domain.clearance import analyze_clearance
from nsforge.infrastructure.linear_inference import infer


def row(terms, op, rhs):
    return {"terms": terms, "op": op, "rhs": rhs}


@pytest.mark.parametrize("rate", ["0.5", "0.8", "1", "1.2"])
@pytest.mark.parametrize(("lo", "hi"), [("1", "1.2"), ("1", "1.25"), ("1.25", "1.4"), ("1", "3")])
def test_crosscheck_against_independent_interval_solver(rate, lo, hi):
    rows = {
        "measurement": row({"r": "1", "v": "-" + rate}, "=", "0"),
        "lower": row({"v": "1"}, ">=", lo),
        "upper": row({"v": "1"}, "<=", hi),
    }
    claim = row({"r": "1"}, "<", "1")
    result = infer({"constraints": rows, "claim": claim})
    expected = analyze_clearance({"rate_ratio": rate, "volume_ratio": [lo, hi]})
    assert result["claim_status"] == expected["claim_status"]
    for side, point in result["witnesses"].items():
        r, v = Fraction(point["r"]), Fraction(point["v"])
        assert r / v == Fraction(rate)
        assert Fraction(lo) <= v <= Fraction(hi)
        assert (r < 1) == (side == "claim")
    for side, core in result["unsat_cores"].items():
        limited = infer({"constraints": {k: rows[k] for k in core}, "claim": claim})
        assert side in limited["unsat_cores"]


def test_linear_conservation_and_contradictory_premises():
    rows = {"total": row({"a": "1", "b": "1"}, "=", "5"), "a_min": row({"a": "1"}, ">", "2")}
    task = {"constraints": rows, "claim": row({"b": "1"}, "<", "3")}
    assert infer(task)["claim_status"] == "supported"
    rows["b_min"] = row({"b": "1"}, ">=", "3")
    result = infer(task)
    assert result["claim_status"] == "inconsistent"
    assert not result["witnesses"]


@pytest.mark.parametrize(
    "bad",
    [
        row({"a*b": "1"}, "<", "3"),
        row({"a": "1"}, "!", "2"),
        row({"a": 0.1}, "<", "3"),
        row({"a": "10**10"}, "=", "0"),
        row({"b": "1"}, "=", "0"),
    ],
)
def test_invalid_claims_fail_closed(bad):
    with pytest.raises(ValueError):
        infer({"constraints": {"bound": row({"a": "1"}, ">", "0")}, "claim": bad})
