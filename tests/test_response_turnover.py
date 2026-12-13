"""Identifiability of a synthetic backward Euler response with an unknown initial state."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "response-turnover.json"
STEP = Fraction(1, 4)
FIRST = Fraction(1, 4)


def update(z: Fraction, tau: Fraction, target=Fraction(0), seconds=STEP) -> Fraction:
    assert tau > 0 and seconds >= 0
    assert 0 <= z <= 1 and 0 <= target <= 1
    return (tau * z + seconds * target) / (tau + seconds)


@pytest.mark.parametrize(
    "second,status,expected_tau,expected_z0",
    [
        (None, "underdetermined", None, None),
        (Fraction(1, 8), "refuted", Fraction(1, 4), Fraction(1, 2)),
        (Fraction(3, 16), "supported", Fraction(3, 4), Fraction(1, 3)),
        (Fraction(1, 6), "supported", Fraction(1, 2), Fraction(3, 8)),
        (Fraction(1, 16), "refuted", Fraction(1, 12), Fraction(1)),
        (Fraction(1, 20), "inconsistent", None, None),  # would require z0 = 5/4
        (FIRST, "inconsistent", None, None),
        (Fraction(0), "inconsistent", None, None),
    ],
)
def test_infer_tau_and_replay_the_original_states(second, status, expected_tau, expected_z0):
    spec = json.loads(EXAMPLE.read_text())
    digest = "bc4a75bc65c2deb8c20e3e331147189f5973ebb0d1a1cfd88fdb10d0252bb83d"
    assert canonical_sha256(spec) == digest
    if second is not None:
        # With z2=m/n, the second zero-drive update gives (n-4m) tau = m.
        m, n = second.numerator, second.denominator
        spec["constraints"]["secondDecay"] = {
            "terms": {"tau": str(n - 4 * m)},
            "op": "=",
            "rhs": str(m),
        }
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
        tau, y = Fraction(point["tau"]), Fraction(point["y"])
        assert tau > 0 and 0 <= y <= tau
        z0 = y / tau
        assert update(z0, tau) == FIRST
        assert (tau >= Fraction(1, 2)) == (side == "claim")
        if second is not None:
            assert (tau, z0) == (expected_tau, expected_z0)
            assert update(FIRST, tau) == second
    if second == Fraction(1, 20):
        del spec["constraints"]["priorMax"]
        relaxed = infer(spec)["witnesses"]["negation"]
        assert Fraction(relaxed["y"]) / Fraction(relaxed["tau"]) == Fraction(5, 4)


def test_second_observation_needs_a_shared_rate_and_a_nonstationary_response() -> None:
    fast, slow = Fraction(1, 4), Fraction(3, 4)
    assert update(Fraction(1, 2), fast) == update(Fraction(1, 3), slow) == FIRST
    # Switching tau at the second step makes the first rate ambiguous again.
    assert update(FIRST, fast) == Fraction(1, 8)
    assert update(FIRST, slow) == Fraction(3, 16)
    for tau in (fast, slow):
        assert update(FIRST, tau, seconds=Fraction(0)) == FIRST
        assert update(FIRST, tau, target=FIRST) == FIRST
        assert update(Fraction(0), tau) == 0
        for target in (Fraction(0), Fraction(1)):
            z = update(FIRST, tau, target)
            assert target - z == tau / (STEP + tau) * (target - FIRST)
            assert min(FIRST, target) <= z <= max(FIRST, target)
            gain = Fraction(-1, 5)
            assert 0 < 1 + gain <= 1 + gain * z <= 1
