"""Compare exact shared-coordinate extrema to a small, independent grid of all corners and knots."""

import json
import random
from fractions import Fraction as F
from itertools import product
from pathlib import Path

import pytest

from nsforge.domain.measurement_design import design

BASE = json.loads((Path(__file__).parents[1] / "examples/design/hinge-sum.json").read_text())


def check(spec):
    limits = {v: list(map(F, pair)) for v, pair in spec["intervals"].items()}
    grid = {v: set(pair) for v, pair in limits.items()}
    for v, a, b in spec["target"]:
        if F(b):
            knot = -F(a) / F(b)
            if limits[v][0] <= knot <= limits[v][1]:
                grid[v].add(knot)

    def total(point):
        assert point.keys() == limits.keys()
        assert all(lo <= F(point[v]) <= hi for v, (lo, hi) in limits.items())
        return sum(max(F(0), F(a) + F(b) * F(point[v])) for v, a, b in spec["target"])

    values = [total(dict(zip(grid, coords, strict=True))) for coords in product(*grid.values())]
    report = design(spec)
    for side, extreme in [("lower", min(values)), ("upper", max(values))]:
        assert total(report[side]["witness"]) == extreme == F(report[side]["value"])
    assert (report["status"] == "identified") == (max(values) == min(values))
    return report


def test_distinct_offsets_on_a_shared_coordinate():
    result = check(BASE)
    assert result["lower"] == {"value": "4/3", "witness": {"x": "2/3", "z": "2/3"}}
    assert result["upper"] == {"value": "17/3", "witness": {"x": "0", "z": "1/3"}}
    # Splitting the shared x makes both hinges vanish simultaneously.
    independent = {
        **BASE,
        "variables": ["x", "y", "z"],
        "intervals": {**BASE["intervals"], "y": ["0", "1"]},
        "target": [["x", "4", "-6"], ["y", "-1", "3"], ["z", "3", "-4"]],
    }
    assert check(independent)["lower"]["value"] == "1/3"


def test_monotone_and_identified_plateaus():
    spec = {**BASE, "target": [["x", "2", "-4"], ["x", "3", "-1"], ["z", "1", "0"]]}
    assert check(spec)["lower"]["value"] == "3"
    constant = [["x", "1", "-1"], ["x", "0", "1"], ["z", "1", "-3"]]
    assert check({**BASE, "target": constant})["status"] == "identified"
    tie = [["x", "1", "-2"], ["x", "-1", "2"]]
    assert check({**BASE, "target": tie})["lower"]["witness"]["x"] == "1/2"


def test_mixed_signs_repeated_knots_and_zero_widths():
    rng = random.Random(319)
    source = ["-1", "-2/3", "0", "0.25", "1/2", "5"]
    for _ in range(48):
        limits = {k: sorted(rng.choices(source, k=2), key=F) for k in BASE["variables"]}
        rows = [[rng.choice(BASE["variables"]), *rng.choices(source, k=2)] for _ in range(7)]
        check({**BASE, "target": rows, "intervals": limits})


@pytest.mark.parametrize(
    "changes",
    [
        {"target": []},
        {"target": [["x", "1", "2"]] * 1025},
        {"target": [["x", "1", 0.5]]},
        {"target": [["x", "1", "1/0"]]},
        {"target": [["unknown", "2", "-7"]]},
        {"target": [["x", "1", "2", "3"]]},
        {"target": {"x": "1"}},
        {"intervals": {"x": ["0", "1"]}},
        {"intervals": {**BASE["intervals"], "x": ["1", "0"]}},
        {"intervals": {**BASE["intervals"], "x": [None, "2"]}},
        {"observations": {}},
        {"candidates": {}},
    ],
)
def test_reject_non_box_constraints_and_invalid_rows(changes):
    with pytest.raises(ValueError):
        design({**BASE, **changes})


def test_long_series_and_rational_output_cap():
    # The exact sum with a shared denominator stays small.
    rows = [["x", "1/3", "0"]] * 1024
    assert check({**BASE, "target": rows})["lower"]["value"] == "1024/3"

    # A sum of reciprocals of distinct primes has their product as its
    # denominator. Stop explicitly before decimal serialization overflows.
    from sympy import primerange

    rows = [["x", f"1/{p}", "0"] for p in primerange(100000, 109000)]
    with pytest.raises(ValueError, match="12000 bits"):
        design({**BASE, "target": rows})
