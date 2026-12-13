"""Exact amounts and pooled concentrations for two synthetic collection intervals."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "urine-window.json"


def concentration(mmol: Fraction, ml: Fraction) -> Fraction | None:
    if ml < 0 or mmol < 0 or (ml == 0 and mmol != 0):
        raise ValueError("invalid urine parcel")
    return 1000 * mmol / ml if ml else None


@pytest.mark.parametrize(
    "first,status,expected",
    [
        (None, "underdetermined", None),
        (0, "inconsistent", None),
        (1, "refuted", 75),
        (2, "refuted", 100),
        (3, "supported", 125),
        (4, "inconsistent", None),
    ],
)
def test_terminal_concentration_does_not_determine_pooled_concentration(first, status, expected):
    spec = json.loads(EXAMPLE.read_text())
    digest = "e71869c282d58f0433c98b69221713ba88b15457e11d6574590f9b91a503f40c"
    assert canonical_sha256(spec) == digest
    if first is not None:
        spec["constraints"]["measured"] = {"terms": {"a": "80"}, "op": "=", "rhs": str(first)}
    result = infer(spec)
    assert result["claim_status"] == status
    sides = {
        "underdetermined": {"claim", "negation"},
        "supported": {"claim"},
        "refuted": {"negation"},
        "inconsistent": set(),
    }
    assert set(result["witnesses"]) == sides[status]
    u = v = Fraction(1, 4)
    for side, point in result["witnesses"].items():
        a, b, c, last, gap = (Fraction(point[k]) for k in ("a", "b", "c", "last", "gap"))
        assert 1 <= 80 * a <= 3 and 40 * b == 1
        assert c == concentration(a + b, u + v)
        assert last == concentration(b, v) == 100
        assert gap == c - last == 1000 * (a * v - b * u) / (v * (u + v))
        assert (gap > 0) == (side == "claim")
        if first is not None:
            assert (80 * a, c) == (first, expected)
    if first == 2:
        spec["claim"]["op"] = ">="
        assert infer(spec)["claim_status"] == "supported"


def test_unequal_volumes_weight_the_concentrations_independently_of_order() -> None:
    small = Fraction(1, 80), Fraction(1, 4)
    large = Fraction(3, 40), Fraction(3, 4)
    for (a, u), (b, v) in [(small, large), (large, small)]:
        first, last = concentration(a, u), concentration(b, v)
        pooled = concentration(a + b, u + v)
        assert first is not None and last is not None and pooled is not None
        assert min(first, last) == 50 < pooled == Fraction(175, 2) < max(first, last) == 100
        assert (first + last) / 2 == 75
        assert pooled * (u + v) == first * u + last * v
        assert (pooled - last) * v * (u + v) == 1000 * (a * v - b * u)


def test_dry_intervals_and_water_only_have_distinct_denominators() -> None:
    zero, volume, amount = Fraction(0), Fraction(1, 4), Fraction(1, 40)
    assert concentration(zero, zero) is None
    assert concentration(zero, volume) == 0
    with pytest.raises(ValueError, match="invalid urine parcel"):
        concentration(amount, zero)
    # A dry last interval leaves the pooled value intact but has no last value.
    assert concentration(amount + zero, volume + zero) == 100
    assert concentration(amount + zero, volume + volume) == 50


def test_salt_exchange_preserves_listed_charge_but_cannot_verify_individual_amounts() -> None:
    # Amounts in mmol. Exchange replaces sodium with secreted potassium once.
    sodium = potassium = chloride = bicarbonate = free = paired = Fraction(0)
    for secreted in [Fraction(1, 400), Fraction(1, 200)]:
        salt, unrecovered = Fraction(1, 40), Fraction(1, 800)
        b, f, ca, mg = (Fraction(n, 1000) for n in (5, 2, 3, 1))
        sodium += salt - secreted + b + 3 * f + ca + mg
        potassium += unrecovered + secreted
        chloride += salt + unrecovered
        bicarbonate += b
        free += f
        paired += ca + mg
        anions = chloride + bicarbonate + 3 * (free + paired)
        assert sodium + potassium + 2 * paired == anions
        assert sodium + potassium - anions == -2 * paired < 0
    # Reporting the same extra NaCl in both channels passes the charge check.
    bias = Fraction(1, 1000)
    positive = sodium + bias + potassium + 2 * paired
    negative = chloride + bias + bicarbonate + 3 * (free + paired)
    assert positive == negative
    assert positive - (sodium + potassium + 2 * paired) == bias > 0


def test_opposing_receipt_errors_disappear_in_both_net_and_window_totals() -> None:
    bias = Fraction(1, 800)
    plasma_errors, urine_errors = [], []
    for actual, error in [(Fraction(1, 80), bias), (Fraction(1, 40), -bias)]:
        plasma_debit, reported, urine_credit = actual, actual + error, actual
        plasma_errors.append(plasma_debit - reported)
        urine_errors.append(reported - urine_credit)
        assert plasma_errors[-1] + urine_errors[-1] == 0
        assert max(abs(plasma_errors[-1]), abs(urine_errors[-1])) == bias > 0
    assert sum(plasma_errors) == sum(urine_errors) == 0
