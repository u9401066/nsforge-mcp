"""Conditional inversion of a synthetic 37 °C Figge charge balance."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "figge-phosphate.json"
PH = Fraction("7.10")
SID4 = 140 + 4 - 104 - 2  # Na + K - Cl - lactate, mEq/L
ALBUMIN = 40 * (Fraction("0.123") * PH - Fraction("0.631"))
BICARBONATE = Fraction("0.0307") * 50 * Fraction(10) ** (PH - Fraction("6.10"))


def phosphate_charge_per_mmol(ph: Fraction) -> Fraction:
    return Fraction("0.309") * ph - Fraction("0.469")


def test_fixed_coefficients_and_positive_charge_across_the_ph_domain() -> None:
    z = phosphate_charge_per_mmol(PH)
    assert Fraction("15.35") == BICARBONATE
    assert Fraction("9.692") == ALBUMIN
    assert Fraction("12.958") == SID4 - BICARBONATE - ALBUMIN
    assert z == Fraction("1.7249")
    assert phosphate_charge_per_mmol(Fraction("6.9")) == Fraction("1.6631")
    assert phosphate_charge_per_mmol(Fraction("7.9")) == Fraction("1.9721")


@pytest.mark.parametrize(
    "independent_x,status,expected_p",
    [
        (None, "underdetermined", None),
        ("11.2331", "refuted", 1),
        ("9.5082", "supported", 2),
        ("10.37065", "refuted", Fraction(3, 2)),
        ("12.958", "refuted", 0),
        ("-12.9155", "supported", 15),
        ("13", "inconsistent", None),
        ("-13", "inconsistent", None),
    ],
)
def test_phosphate_threshold_requires_independent_residual(independent_x, status, expected_p):
    spec = json.loads(EXAMPLE.read_text())
    digest = "0eb5bf8934ca7e2a0269016232c76458749b9eac487260d36a37f8367debdad6"
    assert canonical_sha256(spec) == digest
    z = phosphate_charge_per_mmol(PH)
    if independent_x is not None:
        charge = Fraction(independent_x)
        spec["constraints"]["external"] = {
            "terms": {"x": str(charge.denominator)},
            "op": "=",
            "rhs": str(charge.numerator),
        }
        y = SID4 - BICARBONATE - ALBUMIN - charge
        assert (0 <= y <= 15 * z) == (expected_p is not None)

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
        p, x = Fraction(point["p"]), Fraction(point["x"])
        assert 0 <= p <= 15 and -1000 <= x <= 1000
        assert BICARBONATE + ALBUMIN + z * p + x == SID4
        assert (2 * p > 3) == (side == "claim")
        if independent_x is not None:
            assert x == Fraction(independent_x) and p == expected_p
    if expected_p == Fraction(3, 2):
        spec["claim"]["op"] = ">="
        assert infer(spec)["claim_status"] == "supported"


def test_recycling_target_charge_is_circular_and_mixing_bases_biases_the_inverse() -> None:
    z = phosphate_charge_per_mmol(PH)
    offset = 2 * (Fraction("1.2") + Fraction("0.5"))  # ionized Ca and Mg
    sid6 = SID4 + offset
    for target in (1, 2):
        # A residual computed from the target recovers either answer by construction.
        x4 = SID4 - BICARBONATE - ALBUMIN - z * target
        x6 = x4 + offset
        assert (SID4 - BICARBONATE - ALBUMIN - x4) / z == target
        assert (sid6 - BICARBONATE - ALBUMIN - x6) / z == target
        assert (sid6 - BICARBONATE - ALBUMIN - x4) / z == target + offset / z != target
