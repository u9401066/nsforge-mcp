"""Separate exported sweat from evaporation in a synthetic three-ion balance."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "sweat-loss.json"
LATENT = Fraction("2.42")  # J/mg
DENSITY = 1000  # mg/mL


@pytest.mark.parametrize(
    "mass,status,efficiency",
    [
        (None, "underdetermined", None),
        (10, "refuted", 1),
        (12, "refuted", Fraction(2, 3)),
        (14, "supported", Fraction(1, 2)),
        (9, "inconsistent", None),
        (15, "inconsistent", None),
    ],
)
def test_independent_total_water_distinguishes_sodium_losses(mass, status, efficiency):
    spec = json.loads(EXAMPLE.read_text())
    digest = "d2d4ddd66d3040b40c182229897935c80d17bfee4cb9228ee4c1f53b818b7170"
    assert canonical_sha256(spec) == digest
    if mass is not None:
        spec["constraints"]["measured"] = {"terms": {"v": "1000"}, "op": "=", "rhs": str(mass)}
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
        s, r, v, na, k, cl = (Fraction(point[key]) for key in ("s", "r", "v", "na", "k", "cl"))
        assert 4 <= s <= 8 and s - r == 4
        assert DENSITY * v == 4 + 2 + s
        assert LATENT * (DENSITY * v - r) == Fraction(121, 5)
        assert (na, k, cl) == tuple(c * s / DENSITY for c in (50, 5, 55))  # µmol
        assert na + k == cl and (na > Fraction(3, 10)) == (side == "claim")
        if mass is not None:
            assert DENSITY * v == mass and (s - r) / s == efficiency
    if mass == 12:
        spec["claim"]["op"] = ">="
        assert infer(spec)["claim_status"] == "supported"


def test_independently_supplied_chloride_closes_charge_only_at_the_matching_ratio() -> None:
    spec = json.loads(EXAMPLE.read_text())
    spec["claim"] = {"terms": {"na": "1", "k": "1", "cl": "-1"}, "op": "=", "rhs": "0"}
    assert infer(spec)["claim_status"] == "supported"
    spec["constraints"]["chloride"]["terms"]["s"] = "-10"
    assert infer(spec)["claim_status"] == "refuted"


def test_zero_and_full_evaporation_have_the_same_salt_export() -> None:
    for sweat in (Fraction(0), Fraction(8)):
        salts = tuple(c * sweat / DENSITY / 1000 for c in (50, 5, 55))  # mmol
        if sweat == 0:
            assert salts == (0, 0, 0)
        else:
            assert salts == (Fraction(1, 2500), Fraction(1, 25000), Fraction(11, 25000))
        for fraction in (0, 1):
            evaporated = fraction * sweat
            runoff = sweat - evaporated
            heat = LATENT * (6 + evaporated)
            loss = (6 + sweat) / DENSITY
            assert loss - heat / (LATENT * DENSITY) == runoff / DENSITY
            assert salts[0] == 50 * (evaporated + runoff) / DENSITY / 1000


def test_concentration_can_move_in_either_direction_before_cell_exchange() -> None:
    # The 14 mg window removes 0.4 µmol sodium, including the runoff.
    volume, water, exported = Fraction(1000), Fraction(14, 1000), Fraction(1, 2500)
    neutral = exported * volume / water
    for amount, sign in [(neutral / 2, -1), (neutral, 0), (2 * neutral, 1)]:
        assert 0 <= exported <= amount
        delta = (amount - exported) / (volume - water) - amount / volume
        assert delta == (amount * water - exported * volume) / (volume * (volume - water))
        assert (delta > 0) - (delta < 0) == sign
