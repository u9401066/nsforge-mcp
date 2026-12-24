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


HALF = json.loads((Path(__file__).parents[1] / "examples/design/one-sided.json").read_text())


def check_ray(spec, side, result):
    """Replay a feasible point and outward derivative against every original side."""
    edge = result[side]
    assert edge["value"] is None
    assert dot(spec["target"], edge["ray"]) == (-1 if side == "min" else 1)
    for label, row in spec["observations"].items():
        y = dot(row, edge["point"])
        slope = dot(row, edge["ray"])
        lo, hi = spec["intervals"][label]
        if lo is not None:
            assert y >= F(lo) and slope >= 0
        if hi is not None:
            assert y <= F(hi) and slope <= 0


def test_one_sided_feasible_ray_even_with_full_row_rank():
    r = design(HALF)
    assert r["rank"] == 2 and r["unobserved_dimension"] == 0
    assert r["status"] == "lower_bounded"
    assert r["min"]["value"] == "190"
    assert r["min"]["coefficients"] == {"meter": "1", "nonnegative": "1"}
    check_ray(HALF, "max", r)
    negative = {**HALF, "target": {"input": "-2/3"}}
    r = design(negative)
    assert r["status"] == "upper_bounded" and r["max"]["value"] == "-380/3"
    check_ray(negative, "min", r)


def test_one_sided_inconsistent_degenerate_and_constrained_corners():
    for ceiling, expected in [("189", "inconsistent"), ("190", "identified"), ("192", "bounded")]:
        spec = {
            **HALF,
            "observations": {**HALF["observations"], "cap": {"input": "1"}},
            "intervals": {**HALF["intervals"], "cap": [None, ceiling]},
        }
        result = design(spec)
        assert result["status"] == expected
        if expected == "inconsistent":
            assert result["required_interval"] in (["1", None], [None, "-1"])
        else:
            assert [result[side]["value"] for side in ("min", "max")] == ["190", ceiling]


def test_different_recession_directions_do_not_require_a_common_null_vector():
    spec = {
        **HALF,
        "observations": {"a": {"input": "1"}, "b": {"loss": "1"}},
        "intervals": {"a": ["0", None], "b": ["0", None]},
        "target": {"input": "2", "loss": "-3"},
    }
    result = design(spec)
    assert result["status"] == "unbounded" and result["unobserved_dimension"] == 0
    for side in ("min", "max"):
        check_ray(spec, side, result)
    bad = {**spec, "intervals": {"a": [None, None], "b": ["0", None]}}
    with pytest.raises(ValueError):
        design(bad)


def test_one_sided_in_rank_deficient_slice_and_invisible_axis():
    spec = {**HALF, "variables": [*HALF["variables"], "unused"]}
    report = design(spec)
    assert report["status"] == "lower_bounded" and report["unobserved_dimension"] == 1
    check_ray(spec, "max", report)
    invisible = design({**spec, "target": {"unused": "1"}})
    assert invisible["status"] == "unbounded"
    assert invisible["invisible_delta"]["unused"] == "1"


def test_smallest_common_report_half_width_has_both_a_witness_and_a_dual():
    spec = json.loads(
        (Path(__file__).parents[1] / "examples/design/shared-reading.json").read_text()
    )
    result = design(spec)
    assert result["status"] == "lower_bounded"
    assert result["min"] == {
        "value": "3",
        "point": {"reading": "11", "error": "3"},
        "coefficients": {"first_high": "-1/2", "second_low": "1/2"},
    }
    check_ray(spec, "max", result)
    for label in ("first_low", "first_high"):
        spec["intervals"][label] = ["14" if x else None for x in spec["intervals"][label]]
    assert design(spec)["min"]["value"] == "0"
