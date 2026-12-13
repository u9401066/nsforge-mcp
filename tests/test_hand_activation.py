"""Exact synthetic force and EMG observations from one hand stimulus."""

import json
from fractions import Fraction
from operator import eq, le, lt
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "hand-activation.json"
LOW, HIGH = Fraction(1, 4), Fraction(3, 4)


def channels(a: Fraction) -> tuple[Fraction, Fraction]:
    """Return normalized force and voltage in mV, including both clipping branches."""
    assert 0 <= a <= 1
    recruited = (a - LOW) / (HIGH - LOW)
    force = min(Fraction(1), 2 * a)
    voltage = 2 * min(Fraction(1), max(Fraction(0), recruited))
    return force, voltage


@pytest.mark.parametrize(
    "op,mv,status",
    [
        (None, None, "underdetermined"),
        ("<", "1.5", "refuted"),
        ("<=", "1.5", "underdetermined"),
        ("=", "1.5", "supported"),
        ("=", "0.5", "inconsistent"),
    ],
)
def test_same_pulse_emg_limit_on_the_calibrated_segment(op, mv, status):
    spec = json.loads(EXAMPLE.read_text())
    digest = "3db4ca824f810c30e69b0e297e4ecee9ed426cf8a49b90884fc1c8c0628d81a2"
    assert canonical_sha256(spec) == digest
    if op is not None:
        spec["constraints"]["emg"] = {"terms": {"e": "1"}, "op": op, "rhs": mv}
    result = infer(spec)
    assert result["claim_status"] == status
    sides = {
        "underdetermined": {"claim", "negation"},
        "supported": {"claim"},
        "refuted": {"negation"},
        "inconsistent": set(),
    }
    assert set(result["witnesses"]) == sides[status]
    for side, point in result["witnesses"].items():
        a, e = Fraction(point["a"]), Fraction(point["e"])
        assert LOW <= a <= HIGH
        assert channels(a) == (1, e)
        assert (8 * a >= 5) == (side == "claim")
        if op is not None:
            assert {"<": lt, "<=": le, "=": eq}[op](e, Fraction(mv))
            if side == "claim":
                assert (a, e) == (Fraction(5, 8), Fraction(3, 2))


def test_force_ceiling_does_not_establish_the_linear_emg_segment() -> None:
    assert channels(Fraction(1, 2)) == (1, 1)
    assert channels(Fraction(5, 8)) == (1, Fraction(3, 2))
    # Outside the segment, even two exact readings can lose activation information.
    assert channels(HIGH) == channels(Fraction(1)) == (1, 2)
    assert channels(LOW / 2) == (LOW, 0)
    assert 4 * Fraction(1) - 1 > channels(Fraction(1))[1]
