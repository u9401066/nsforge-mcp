"""Synthetic terminal-site fractions at fixed temperature, hydrogen and dissolved CO₂."""

import json
from fractions import Fraction as F
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "carbamate.json"
HALF, QUARTER = F(1, 2), F(1, 4)
H, D = F(40), F(1)  # nmol/L and mmol/L of cell water
Z, U = HALF, HALF  # neutral terminal fraction and separate proton site occupancy
FIXED = (80, 20, 40)  # Ka (nmol/L), Kc (nmol/mmol), Kb (nmol/L)


@pytest.fixture
def spec():
    task = json.loads(EXAMPLE.read_text())
    digest = "7f9ff9208a4413ab62408fb58c27e0f0fdb13fc8707feb394e33a014008f9e74"
    assert canonical_sha256(task) == digest
    return task


def mix(deoxy, oxy, weight):
    return (1 - weight) * deoxy + weight * oxy


def replay(point):
    a, b, c, d = (F(point[k]) for k in ("aminoDeoxy", "aminoOxy", "carbDeoxy", "carbOxy"))
    assert min(a, b, c, d) >= F(1, 8)
    assert Z + a + c == Z + b + d == 1
    assert mix(a, b, HALF) == mix(c, d, HALF) == QUARTER
    return c, d


def measured(weight, value):
    # Clear denominators to keep the linear input exact, including at the pure endpoints.
    p, q = weight.numerator, weight.denominator
    terms = {"carbDeoxy": str((q - p) * value.denominator), "carbOxy": str(p * value.denominator)}
    return {"terms": terms, "op": "=", "rhs": str(value.numerator * q)}


def test_repeat_at_same_weight_leaves_order_unresolved(spec):
    for extra in ({}, {"repeat": measured(HALF, QUARTER)}):
        result = infer({**spec, "constraints": spec["constraints"] | extra})
        assert result["claim_status"] == "underdetermined"
        for side in ("claim", "negation"):
            deoxy, oxy = replay(result["witnesses"][side])
            assert (deoxy > oxy) == (side == "claim")
    spec["constraints"]["conflict"] = measured(HALF, F(5, 16))
    assert infer(spec)["claim_status"] == "inconsistent"


@pytest.mark.parametrize("weight", [F(0), QUARTER, F(1)])
def test_pure_or_differently_weighted_reading_identifies_both_endpoints(spec, weight):
    for numerator, status in [(1, "refuted"), (2, "refuted"), (3, "supported")]:
        deoxy = F(numerator, 8)
        oxy = HALF - deoxy
        value = mix(deoxy, oxy, weight)
        assert (value - QUARTER) / (weight - HALF) == oxy - deoxy
        rows = spec["constraints"] | {"second": measured(weight, value)}
        result = infer({**spec, "constraints": rows})
        assert result["claim_status"] == status
        side = "claim" if status == "supported" else "negation"
        assert replay(result["witnesses"][side]) == (deoxy, oxy)
        for endpoint, expected in [(F(0), deoxy), (F(1), oxy)]:
            unique = infer({"constraints": rows, "claim": measured(endpoint, expected)})
            assert unique["claim_status"] == "supported"
    spec["constraints"]["tooHigh"] = measured(weight, HALF)
    assert infer(spec)["claim_status"] == "inconsistent"


def residuals(c, constants):
    ka, kc, kb = constants
    a = 1 - Z - c
    return ka * a - H * Z, kc * D * Z - H * c, kb * U - H * (1 - U)


def test_opposite_site_errors_cancel_in_both_charge_and_carbon(spec):
    high, low = F(3, 8), F(1, 8)
    for deoxy, oxy in [(QUARTER, QUARTER), (high, low), (low, high)]:
        # Eight mmol of sites per litre of whole blood. Count only carbamate as carbon.
        carbon = 8 * mix(deoxy, oxy, HALF)
        proton = 8 * mix(1 - Z - deoxy, 1 - Z - oxy, HALF)
        assert (carbon, proton, 8 * U) == (2, 2, 4)
        assert carbon - proton - 8 * U == -4  # signed contribution to negative charge
    assert residuals(QUARTER, FIXED) == (0, 0, 0)
    d, o = residuals(high, FIXED), residuals(low, FIXED)
    assert d == (-10, -5, 0) and o == (10, 5, 0)
    assert all(mix(x, y, HALF) == 0 for x, y in zip(d, o, strict=True))
    # Ka and Kc held at 80 and 20 force 80a = 20 and 40c = 10 in each state.
    for state in ("Deoxy", "Oxy"):
        for prefix, k, rhs in [("amino", "80", "20"), ("carb", "40", "10")]:
            key = prefix + state
            spec["constraints"][key] = {"terms": {key: k}, "op": "=", "rhs": rhs}
    assert infer(spec)["claim_status"] == "refuted"
    spec["constraints"]["displaced"] = measured(F(0), high)
    assert infer(spec)["claim_status"] == "inconsistent"


def test_alternative_constants_realize_each_fraction_at_the_same_h_and_d():
    for c, expected in [(F(1, 8), (F(160, 3), 10, 40)), (QUARTER, FIXED), (F(3, 8), (160, 30, 40))]:
        a = 1 - Z - c
        ka, kc, kb = H * Z / a, H * c / (D * Z), H * (1 - U) / U
        assert (ka, kc, kb) == expected
        assert residuals(c, expected) == (0, 0, 0)
        # Reconstruct the occupancy from the three relative weights.
        z = 1 / (1 + H / ka + kc * D / H)
        assert (z, z * H / ka, z * kc * D / H, H / (kb + H)) == (Z, a, c, U)
