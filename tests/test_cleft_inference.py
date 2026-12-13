"""Exact pmol balances for one synthetic pulse at one junction."""

import json
from fractions import Fraction
from pathlib import Path

import pytest
from sympy import Rational, exp, log

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "cleft.json"


@pytest.fixture
def spec():
    task = json.loads(EXAMPLE.read_text())
    digest = "0f743ebea23219d81a0d8bc079f90878a4dfa67ae93cf447d4a7f5d393f02a1e"
    assert canonical_sha256(task) == digest
    return task


def amount(name, value):
    return {"terms": {name: "1"}, "op": "=", "rhs": str(value)}


def replay(point):
    f, release, h, e = (Fraction(point[k]) for k in ("refill", "release", "hydrolysis", "escape"))
    assert min(f, release, h, e) >= 0
    assert 64 + f - release == 60
    assert release - h - e == 2
    assert 64 + f - h - e == 60 + 2
    return f, release, h, e


def test_inventories_fix_release_and_total_loss_but_not_the_larger_exit(spec):
    result = infer(spec)
    assert result["claim_status"] == "underdetermined"
    for side in ("claim", "negation"):
        f, release, h, e = replay(result["witnesses"][side])
        assert (f, release, h + e) == (0, 4, 2)
        assert (h > e) == (side == "claim")
    claim = {"terms": {"hydrolysis": "1", "escape": "1"}, "op": "=", "rhs": "2"}
    for goal in (claim, amount("release", 4)):
        assert infer({**spec, "claim": goal})["claim_status"] == "supported"


@pytest.mark.parametrize(
    ("h", "status"), [(0, "refuted"), (1, "refuted"), (2, "supported"), (3, "inconsistent")]
)
def test_same_window_hydrolysis_measurement(spec, h, status):
    spec["constraints"]["measured"] = amount("hydrolysis", h)
    result = infer(spec)
    assert result["claim_status"] == status
    if h == 3:
        assert not result["witnesses"]
    else:
        side = "claim" if h > 1 else "negation"
        assert replay(result["witnesses"][side]) == (0, 4, h, 2 - h)


def test_empty_cleft_before_release_cannot_supply_the_observed_loss(spec):
    rows = spec["constraints"]
    del rows["afterPulse"]
    rows["oldCleftOnly"] = {"terms": {"hydrolysis": "1"}, "op": "<=", "rhs": "0"}
    rows["noEscape"] = amount("escape", 0)
    assert infer(spec)["claim_status"] == "inconsistent"


def test_unmeasured_refill_leaves_release_undetermined(spec):
    del spec["constraints"]["synthesis"]
    result = infer({**spec, "claim": amount("release", 4)})
    assert result["claim_status"] == "underdetermined"
    for side in ("claim", "negation"):
        f, release, h, e = replay(result["witnesses"][side])
        assert release == 4 + f and h + e == 2 + f
        assert (f == 0) == (side == "claim")


def test_swapping_constant_exit_rates_preserves_the_cleft_trajectory(spec):
    # Derive the exponential factor independently. The linear solver only sees the exit ratio.
    dt = Rational(1, 4)
    for hydro, escape in ((1, 3), (3, 1)):
        h, e = hydro * log(2) * dt, escape * log(2) * dt
        z = h + e
        assert z == log(2) and 4 * exp(-z) == 2
        phi = (1 - exp(-z)) / z
        ratio = {"terms": {"hydrolysis": str(escape), "escape": str(-hydro)}, "op": "=", "rhs": "0"}
        result = infer({**spec, "constraints": spec["constraints"] | {"rateRatio": ratio}})
        assert result["claim_status"] == ("supported" if hydro > escape else "refuted")
        side = "claim" if hydro > escape else "negation"
        f, release, lost_h, lost_e = replay(result["witnesses"][side])
        assert (f, release) == (0, 4)
        assert lost_h == Fraction(hydro, 2) == 4 * h * phi
        assert lost_e == Fraction(escape, 2) == 4 * e * phi

    # With both rates zero all 4 pmol remain, unlike the observed 2 pmol.
    spec["constraints"]["noHydrolysis"] = amount("hydrolysis", 0)
    spec["constraints"]["noEscape"] = amount("escape", 0)
    assert infer(spec)["claim_status"] == "inconsistent"
