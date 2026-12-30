"""Interior extrema and exact shared-variable witnesses for separable bilinear factors."""

import json
from fractions import Fraction as F
from itertools import product
from pathlib import Path
from random import Random

import pytest

from nsforge.domain.measurement_design import design

BASE = json.loads((Path(__file__).parents[1] / "examples/design/affine-products.json").read_bytes())


def evaluate(spec, point):
    assert point.keys() == spec["intervals"].keys()
    for v, (lo, hi) in spec["intervals"].items():
        assert F(lo) <= F(point[v]) <= F(hi)
    return sum(
        F(weight) * (F(a) + F(b) * F(point[v])) * (F(c) + F(d) * F(point[v]))
        for v, weight, a, b, c, d in spec["target"]
    )


def test_endpoints_alone_miss_an_interior_maximum_or_minimum():
    assert evaluate(BASE, {"x": "0"}) == evaluate(BASE, {"x": "1"}) == 400
    report = design(BASE)
    assert report["status"] == "bounded"
    assert report["lower"] == {"value": "400", "witness": {"x": "0"}}
    assert report["upper"] == {"value": "420", "witness": {"x": "1/2"}}
    rows = [["x", "1/2", "80", "20", "1", "4"], ["x", "1/2", "80", "-20", "9", "-4"]]
    inverse = design({**BASE, "target": rows})
    assert inverse["lower"] == {"value": "380", "witness": {"x": "1/2"}}
    assert inverse["upper"] == {"value": "400", "witness": {"x": "0"}}


def test_combining_before_optimization_handles_cancellation_and_clipping():
    # x² - x² gives a constant. Adding -x makes it decreasing.
    rows = [["x", sign, "0", "1", "0", "1"] for sign in ["1", "-1"]]
    assert design({**BASE, "target": rows})["status"] == "identified"
    rows.append(["x", "-1", "1", "0", "0", "1"])
    assert design({**BASE, "target": rows})["lower"]["value"] == "-1"
    report = design({**BASE, "intervals": {"x": ["0", "1/3"]}})
    assert report["upper"] == {"value": "3760/9", "witness": {"x": "1/3"}}


def test_rational_ranges_against_independent_interpolation():
    rng = Random(1521)
    values = ["-2", "-3/7", "0", "1/3", "1", "1.125"]
    for _ in range(24):
        limits = {k: sorted(rng.choices(values, k=2), key=F) for k in ["x", "z"]}
        rows = [[rng.choice(list(limits)), *rng.choices(values, k=5)] for _ in range(6)]
        spec = {**BASE, "target": rows, "variables": list(limits), "intervals": limits}
        candidates = {}
        for k, (lo, hi) in limits.items():
            left, right = F(lo), F(hi)
            axis = [left, right]
            fixed = {v: F(interval[0]) for v, interval in limits.items()}
            # Interpolate from three original evaluations across the actual interval.
            a, b, c = [evaluate(spec, {**fixed, k: t}) for t in (left, (left + right) / 2, right)]
            if second := a - 2 * b + c:
                vertex = (left + right) / 2 + (a - c) * (right - left) / (4 * second)
                if left < vertex < right:
                    axis.append(vertex)
            candidates[k] = axis
        outcomes = [
            evaluate(spec, dict(zip(limits, coords, strict=True)))
            for coords in product(*candidates.values())
        ]
        report = design(spec)
        for key, value in (("lower", min(outcomes)), ("upper", max(outcomes))):
            assert evaluate(spec, report[key]["witness"]) == F(report[key]["value"]) == value


@pytest.mark.parametrize(
    "delta",
    [
        {"target": []},
        {"target": [BASE["target"][0]] * 1025},
        {"target": [["x", "1", "1", "1", "1"]]},
        {"target": [["x", "1", "1", "1", "1", "y"]]},
        {"target": [["z", "1", "1", "1", "1", "2"]]},
        {"target": [["x", 0.5, "1", "1", "1", "2"]]},
        {"intervals": {"x": [None, "1"]}},
        {"intervals": {"x": ["1", "0"]}},
        {"intervals": {}},
        {"laws": {"coupled": {"x": "1"}}},
    ],
)
def test_reject_invalid_inputs(delta):
    with pytest.raises(ValueError):
        design({**BASE, **delta})
