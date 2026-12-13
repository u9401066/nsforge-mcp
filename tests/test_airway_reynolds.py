"""Exact synthetic tube-flow witnesses. The comparison value is not a regime cutoff."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLES = Path(__file__).parents[1] / "examples" / "infer"
FLOW = Fraction(1, 2)  # L/s at the section where the two gas properties apply


def reynolds_si(flow_l_s: Fraction, density_kg_m3: Fraction, viscosity_upa_s: Fraction) -> Fraction:
    """Replay from a rectangular cross section in SI, independent of the reduced rows."""
    if viscosity_upa_s <= 0 or density_kg_m3 <= 0:
        raise ValueError("positive gas properties required")
    width, height = Fraction(4, 1000), Fraction(12, 1000)
    area = width * height
    diameter = 4 * area / (2 * (width + height))
    assert (area, diameter) == (Fraction(48, 10**6), Fraction(6, 1000))
    speed = abs(flow_l_s) / 1000 / area
    return density_kg_m3 * speed * diameter / (viscosity_upa_s / 10**6)


def drop(flow: Fraction, linear: int, quadratic: int) -> Fraction:
    """Signed Rohrer pressure drop in cmH₂O, with flow in L/s."""
    return flow * (linear + quadratic * abs(flow))


def witnesses(spec, expected):
    result = infer(spec)
    assert result["claim_status"] == expected
    points = result["witnesses"]
    assert isinstance(points, dict)
    sides = {
        "underdetermined": {"claim", "negation"},
        "supported": {"claim"},
        "refuted": {"negation"},
        "inconsistent": set(),
    }
    assert set(points) == sides[expected]
    return points.items()


@pytest.mark.parametrize(
    "five_rho,status",
    [
        (None, "underdetermined"),
        (4, "refuted"),
        (6, "refuted"),
        (7, "supported"),
        (8, "supported"),
        (9, "inconsistent"),
    ],
)
def test_fixed_flow_and_drop_do_not_identify_reynolds(five_rho, status):
    spec = json.loads((EXAMPLES / "airway-reynolds.json").read_text())
    digest = "7349c018c6986ce017b9eb53ef74a3e55ff604c24d9e30038bb9e3dd56becbc9"
    assert canonical_sha256(spec) == digest
    if five_rho is not None:
        spec["constraints"]["density"] = {"terms": {"rho": "5"}, "op": "=", "rhs": str(five_rho)}
    for side, row in witnesses(spec, status):
        rho, re, dp = (Fraction(row[k]) for k in ("rho", "re", "dp"))
        assert 4 <= 5 * rho <= 8
        if five_rho is not None:
            assert 5 * rho == five_rho
        assert dp == drop(FLOW, 2, 4) == 2
        assert re == reynolds_si(FLOW, rho, Fraction(20)) == 3125 * rho
        assert (re > 3750) == (side == "claim")
    if five_rho == 6:
        spec["claim"]["op"] = ">="
        assert dict(witnesses(spec, "supported"))["claim"]["re"] == "3750"


@pytest.mark.parametrize(
    "viscosity,status",
    [
        (None, "underdetermined"),
        (0, "inconsistent"),
        (19, "supported"),
        (20, "refuted"),
        (21, "refuted"),
        (26, "inconsistent"),
    ],
)
def test_positive_viscosity_allows_the_linear_comparison(viscosity, status):
    spec = json.loads((EXAMPLES / "airway-viscosity.json").read_text())
    digest = "4df1bae7f34992184def4488498ee0df49ce13034b68f0b1e66bdf5563a1a0a7"
    assert canonical_sha256(spec) == digest
    if viscosity is not None:
        spec["constraints"]["density"] = {"terms": {"rho": "5"}, "op": "=", "rhs": "6"}
        spec["constraints"]["viscosity"] = {"terms": {"u": "1"}, "op": "=", "rhs": str(viscosity)}
    for side, row in witnesses(spec, status):
        rho, u = Fraction(row["rho"]), Fraction(row["u"])
        assert 4 <= 5 * rho <= 8 and 15 <= u <= 25
        if viscosity is not None:
            assert (5 * rho, u) == (6, viscosity)
        re = reynolds_si(FLOW, rho, u)
        assert (re - 3750) * u == 1250 * (50 * rho - 3 * u)
        assert (re > 3750) == (side == "claim")


def test_direction_and_common_scaling_leave_the_reynolds_number_unchanged():
    for rho, u in [(Fraction(6, 5), Fraction(20)), (Fraction(9, 10), Fraction(15))]:
        assert reynolds_si(FLOW, rho, u) == reynolds_si(-FLOW, rho, u) == 3750
        assert reynolds_si(Fraction(0), rho, u) == 0
    assert drop(-FLOW, 2, 4) == -drop(FLOW, 2, 4)
    # A different return calibration can change even the magnitude at the same Re.
    assert (drop(FLOW, 2, 4), drop(-FLOW, 4, 8)) == (2, -4)
    for q in [FLOW, -FLOW, Fraction(0)]:
        dp = drop(q, 2, 4) if q >= 0 else drop(q, 4, 8)
        assert dp * q >= 0
        if not q:
            assert dp == 0
    with pytest.raises(ValueError, match="positive"):
        reynolds_si(FLOW, Fraction(1), Fraction(0))
