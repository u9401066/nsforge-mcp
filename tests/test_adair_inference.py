"""Five conditional oxygen states at fixed effective pressure and material conditions."""

import json
from fractions import Fraction as F
from pathlib import Path

import pytest
from sympy import Rational, Symbol, simplify

from nsforge.application.derive import derive
from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.domain.value_objects import MathContext
from nsforge.infrastructure.linear_inference import infer
from nsforge.infrastructure.sympy_engine import SymPyEngine

EXAMPLES = Path(__file__).parents[1] / "examples"
WEIGHTS = (1, 4, 6, 4, 1)
DIRECTION = (1, -4, 6, -4, 1)


@pytest.fixture
def spec():
    task = json.loads((EXAMPLES / "infer" / "adair.json").read_text())
    digest = "e07144dde8529ce234ff2e11a13afe131e997c8765ba7035b2d644f7d8d3ec3f"
    assert canonical_sha256(task) == digest
    return task


def fractions(t):
    return tuple(F(w + t * d, 16) for w, d in zip(WEIGHTS, DIRECTION, strict=True))


def replay(point):
    x = tuple(F(point[f"x{j}"]) for j in range(5))
    assert min(x) >= 0
    moments = [sum(j**k * v for j, v in enumerate(x)) for k in range(4)]
    assert moments == [1, 2, 5, 14]
    t = 16 * x[4] - 1
    assert -1 <= t <= 1 and x == fractions(t)
    return x


def bound(j, op, value):
    return {"terms": {f"x{j}": str(value.denominator)}, "op": op, "rhs": str(value.numerator)}


def test_four_moments_leave_a_segment_and_one_extra_fraction_identifies_all_five(spec):
    result = infer(spec)
    assert result["claim_status"] == "underdetermined"
    assert replay(result["witnesses"]["claim"]) == fractions(0)
    assert replay(result["witnesses"]["negation"])[2] != F(3, 8)
    for j in range(5):
        lo, hi = sorted((fractions(-1)[j], fractions(1)[j]))
        assert lo == 0
        for op, value in [(">=", lo), ("<=", hi)]:
            assert infer({**spec, "claim": bound(j, op, value)})["claim_status"] == "supported"
        for t in (-1, F(1, 2), 1):
            expected = fractions(t)
            rows = spec["constraints"] | {"observed": bound(j, "=", expected[j])}
            # Pick an unmeasured coordinate. Every component of the null direction is nonzero.
            k = (j + 1) % 5
            selected = infer({"constraints": rows, "claim": bound(k, "=", expected[k])})
            assert selected["claim_status"] == "supported"
            assert replay(selected["witnesses"]["claim"]) == expected
    spec["constraints"]["impossible"] = bound(2, ">", F(3, 4))
    assert infer(spec)["claim_status"] == "inconsistent"


def amounts(x, sites):
    y = tuple(sites * v / 4 for v in x)
    assert 4 * sum(y) == sites
    assert sum(j * v for j, v in enumerate(y)) == F(sites, 2)
    return y


def test_same_bound_oxygen_can_hide_wrong_state_and_adjacent_ratios():
    # w_j = binom(4,j) at 64 mmHg. The cumulative coefficients include degeneracy.
    for t in (F(0), F(1, 2), F(-1, 2)):
        x = fractions(t)
        assert min(x) > 0
        assert tuple(16 * x[j] - WEIGHTS[j] for j in range(5)) == tuple(t * d for d in DIRECTION)
        assert amounts(x, 0) == (0,) * 5
        y = amounts(x, 8)
        r = tuple(j * y[j] - (5 - j) * y[j - 1] for j in range(1, 5))
        assert r == (-t, 3 * t, -3 * t, t)
        for j in range(1, 5):
            cross = WEIGHTS[j - 1] * y[j] - WEIGHTS[j] * y[j - 1]
            assert cross == WEIGHTS[j - 1] * r[j - 1] / j


@pytest.mark.parametrize(("steps", "radius"), [((1, 2, 3, 4), F(1, 24)), ((1, 4), F(1, 8))])
def test_sharp_synthetic_error_bounds_on_the_fourth_occupancy(spec, steps, radius):
    # At N=8, y=2x. Enforce |j*y_j - (5-j)*y_(j-1)| <= 1/8 with integer coefficients.
    rows = spec["constraints"]
    for j in steps:
        terms = {f"x{j}": str(16 * j), f"x{j - 1}": str(-16 * (5 - j))}
        rows[f"low{j}"] = {"terms": terms, "op": ">=", "rhs": "-1"}
        rows[f"high{j}"] = {"terms": terms, "op": "<=", "rhs": "1"}
    for sign, op in [(-1, ">="), (1, "<=")]:
        t = sign * radius
        end = fractions(t)[4]
        assert infer({**spec, "claim": bound(4, op, end)})["claim_status"] == "supported"
        strict = infer({**spec, "claim": bound(4, op[0], end)})
        assert strict["claim_status"] == "underdetermined"
        y = amounts(replay(strict["witnesses"]["negation"]), 8)
        assert y[4] == F(1 + t, 8)
        assert max(abs(j * y[j] - (5 - j) * y[j - 1]) for j in steps) == F(1, 8)


def test_two_materials_match_at_one_pressure_and_local_slope_but_separate_at_another():
    # Use the existing oxygen balance with only one positive functional capacity (mL STPD).
    task = json.loads((EXAMPLES / "formal" / "variant-oxygen.json").read_text())
    report = derive(task)
    assert report["verification_status"] == "verified"
    engine = SymPyEngine()
    context = MathContext(assumptions={key: {} for key in task["given"]})
    oxygen = engine.parse(report["derived_expression"].split("=")[1], context)
    p = Symbol("p", nonnegative=True)
    totals = []
    for t in (F(0), F(1, 2)):
        x = fractions(t)
        weights = [Rational(v / x[0]) * (p / 64) ** j for j, v in enumerate(x)]
        z = sum(weights)
        for scale in (1, 7):
            assert tuple((scale * w / (scale * z)).subs(p, 64) for w in weights) == x
        saturation = p * z.diff(p) / (4 * z)
        variance = sum(j**2 * w for j, w in enumerate(weights)) / z - (4 * saturation) ** 2
        assert simplify(p * saturation.diff(p) - variance / 4) == 0
        assert saturation.subs(p, 0) == 0
        assert saturation.subs(p, 64) == Rational(1, 2)
        assert (p * saturation.diff(p)).subs(p, 64) == Rational(1, 4)
        held_out = saturation.subs(p, 32)
        sample = {
            "pressure": 32,
            "volume": 100,
            "solubility": Rational(1, 40000),
            "adult": 1,
            "fetal": 0,
            "soluble": 0,
            "sat_a": held_out,
            "sat_f": 0,
            "sat_s": 0,
        }
        totals.append(engine.substitute(oxygen, sample).sympy_expr)
    dissolved = Rational(32 * 100, 40000)
    assert totals == [dissolved + Rational(1, 3), dissolved + Rational(53, 163)]
