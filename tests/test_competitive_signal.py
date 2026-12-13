"""Distinguish total occupancy from the unit-efficacy ligand's share."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "competitive-signal.json"
TOTAL = {"terms": {"u": "8", "v": "8"}, "op": "=", "rhs": "5"}


def test_final_total_is_fixed_but_remeasuring_it_cannot_resolve_signal() -> None:
    spec = json.loads(EXAMPLE.read_text())
    digest = "1c27ca674bef990b11c726e27fec3dec1cd861c371e0a84d6bc95912c470707f"
    assert canonical_sha256(spec) == digest
    assert infer({**spec, "claim": TOTAL})["claim_status"] == "supported"
    for extra in ({}, {"observedTotal": TOTAL}):
        result = infer({**spec, "constraints": spec["constraints"] | extra})
        assert result["claim_status"] == "underdetermined"
        assert set(result["witnesses"]) == {"claim", "negation"}
        for side, point in result["witnesses"].items():
            x, y, u, v, f = (Fraction(point[k]) for k in "xyuvf")
            assert min(x, y, u, v, f) >= 0
            assert x + y == Fraction(1, 2) and f == 1 - u - v == Fraction(3, 8)
            assert 2 * u == x + f and 2 * v == y + f
            assert (16 * u == 7) == (side == "claim")


@pytest.mark.parametrize(
    "four_x,status,signal",
    [(2, "supported", Fraction(7, 16)), (0, "refuted", Fraction(3, 16)), (3, "inconsistent", None)],
)
def test_measured_opening_share_and_decay_of_the_composition_gap(four_x, status, signal):
    spec = json.loads(EXAMPLE.read_text())
    spec["constraints"]["measured"] = {"terms": {"x": "4"}, "op": "=", "rhs": str(four_x)}
    result = infer(spec)
    assert result["claim_status"] == status
    if signal is None:
        assert not result["witnesses"]
        return

    point = result["witnesses"]["claim" if status == "supported" else "negation"]
    x, y, u, v = (Fraction(point[k]) for k in "xyuv")
    assert 4 * x == four_x and u == signal
    # R = 2, G = 1, z = 1. The contrast R E - G T halves per step.
    assert 2 * (u - v) == x - y
    assert 4 * (u + v) == x + y + 2
    next_total = (u + v + 2) / 4
    next_signal = (u + 1 - next_total) / 2
    assert next_total == Fraction(21, 32)
    assert 4 * (2 * next_signal - next_total) == x - y


def test_unequal_off_rates_break_the_total_reduction() -> None:
    spec = json.loads(EXAMPLE.read_text())
    # h = 1/4 s, koff = (1, 4) per second. Only the agonist equation changes.
    spec["constraints"]["agonistStep"]["terms"] = {"u": "5", "x": "-4", "f": "-1"}
    spec["claim"] = {"terms": {"f": "17"}, "op": "=", "rhs": "6"}
    result = infer(spec)
    assert result["claim_status"] == "underdetermined"
    for two_x, side, total in [(1, "claim", Fraction(11, 17)), (0, "negation", Fraction(19, 34))]:
        spec["constraints"]["measured"] = {"terms": {"x": "2"}, "op": "=", "rhs": str(two_x)}
        witnesses = infer(spec)["witnesses"]
        assert set(witnesses) == {side}
        x, y, u, v, f = (Fraction(witnesses[side][k]) for k in "xyuvf")
        assert 2 * x == two_x and x + y == Fraction(1, 2)
        assert 4 * (u - x) == f - u and v - y == f - v
        assert u + v == 1 - f == total
