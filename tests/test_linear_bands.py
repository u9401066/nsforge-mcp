"""Replay certificates, including consistency before any identification claim."""

import json
import random
from fractions import Fraction as F
from pathlib import Path

import pytest

from nsforge.domain.measurement_design import design

BASE = json.loads((Path(__file__).parents[1] / "examples/design/linear-bands.json").read_text())


def dot(row, point):
    return sum(F(n) * F(point.get(k, 0)) for k, n in row.items())


def replay(spec, report):
    rows = spec["observations"]
    bands = {k: list(map(F, v)) for k, v in spec["intervals"].items()}
    target = spec["target"]

    def feasible(point):
        assert set(point) == set(spec["variables"])
        assert all(bands[k][0] <= dot(row, point) <= bands[k][1] for k, row in rows.items())

    def certificate(weights, expected):
        assert weights.keys() <= rows.keys()
        for variable in spec["variables"]:
            column = {k: row.get(variable, 0) for k, row in rows.items()}
            assert dot(weights, column) == F(expected.get(variable, 0))
        ends = [sorted(F(w) * v for v in bands[k]) for k, w in weights.items()]
        return [sum(col) for col in zip(*ends, strict=True)]

    match report["status"]:
        case "unbounded":
            feasible(report["point"])
            delta = report["invisible_delta"]
            assert dot(target, delta) == 1 and all(dot(r, delta) == 0 for r in rows.values())
        case "inconsistent":
            lo, hi = certificate(report["zero_sum"], {})
            assert [lo, hi] == list(map(F, report["required_interval"]))
            assert lo > 0 or hi < 0
        case "bounded" | "identified":
            for i, key in enumerate(("min", "max")):
                edge = report[key]
                feasible(edge["point"])
                value = dot(target, edge["point"])
                assert value == F(edge["value"]) == certificate(edge["coefficients"], target)[i]
            assert (report["min"]["value"] == report["max"]["value"]) == (
                report["status"] == "identified"
            )
        case _:
            pytest.fail("unexpected decision")


def test_extrema_use_different_rows_and_ignore_shared_shift():
    result = design(BASE)
    assert result["status"] == "bounded" and result["rank"] == 2
    assert [result[k]["value"] for k in ("min", "max")] == ["7", "10"]
    replay(BASE, result)
    # A common shift still makes the absolute value unobservable.
    spec = {**BASE, "target": {"left": "1"}}
    report = design(spec)
    assert report["status"] == "unbounded"
    replay(spec, report)


@pytest.mark.parametrize(
    ("difference", "status"), [(["10", "11"], "identified"), (["11", "12"], "inconsistent")]
)
def test_contact_or_separation_with_three_joint_rows(difference, status):
    spec = {**BASE, "intervals": {**BASE["intervals"], "difference": difference}}
    result = design(spec)
    assert result["status"] == status
    replay(spec, result)
    if status == "inconsistent":
        # Contradictions take precedence even if the target is a free coordinate.
        spec["target"] = {"offset": "1"}
        assert design(spec)["status"] == status


def test_empty_data_and_rational_identity():
    for observations, intervals in [
        ({}, {}),
        ({"calibration": {"x": "-2/3"}}, {"calibration": ["0.25", "0.25"]}),
    ]:
        spec = {
            "model": "linear_bands",
            "variables": ["x"],
            "observations": observations,
            "intervals": intervals,
            "target": {"x": "1"},
        }
        report = design(spec)
        replay(spec, report)
        if observations:
            assert report["min"]["value"] == "-3/8"
        else:
            assert report["status"] == "unbounded"


def test_small_exact_problems_include_degenerate_vertices_and_redundancies():
    rng = random.Random(9542)
    for _ in range(36):
        variables = list("abcde"[: rng.randint(1, 5)])
        rows = {}
        limits = {}
        for i in range(rng.randint(1, 7)):
            name = f"s{i}"
            row = {k: str(n) for k in variables if (n := rng.randint(-2, 2))} or {"a": "1"}
            rows[name] = row
            low = rng.randint(-5, 2)
            limits[name] = [str(low), str(low + rng.randint(0, 5))]
        spec = {
            "model": "linear_bands",
            "variables": variables,
            "observations": rows,
            "intervals": limits,
            "target": {"a": "1"},
        }
        result = design(spec)
        replay(spec, result)
        assert design({**spec, "observations": dict(reversed(rows.items()))}) == result


@pytest.mark.parametrize(
    "bad",
    [
        {"variables": list("abcdefg")},
        {"observations": {f"r{i}": {"left": "1"} for i in range(9)}},
        {"candidates": {}},
        {"laws": {}},
        {"include_dependencies": True},
        {"intervals": {}},
        {"intervals": {**BASE["intervals"], "first": ["1", "0"]}},
        {"intervals": {**BASE["intervals"], "first": [1, 2]}},
        {"intervals": {**BASE["intervals"], "first": ["-inf", "0"]}},
    ],
)
def test_no_implicit_missing_bounds_or_noise_assumptions(bad):
    with pytest.raises(ValueError):
        design({**BASE, **bad})
