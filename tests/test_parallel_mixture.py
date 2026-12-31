"""Reuse design's exact row and interval solvers for three parallel streams."""

import json
from fractions import Fraction as F
from pathlib import Path

from nsforge.domain.measurement_design import design

DIR = Path(__file__).parents[1] / "examples/design"


def example(tag):
    return json.loads((DIR / f"parallel-{tag}.json").read_bytes())


def shares(row):
    return tuple(F(row["point"][v]) for v in ("first", "second", "third"))


def bounds(spec):
    result = design(spec)
    assert result["status"] in {"bounded", "identified"}
    for k in ("min", "max"):
        row = result[k]
        a, b, c = shares(row)
        assert min(a, b, c) >= 0 and a + b + c == 1
        assert F(row["value"]) == c
        for name, obs in spec["observations"].items():
            value = sum(F(w) * F(row["point"][v]) for v, w in obs.items())
            lo, hi = spec["intervals"][name]
            assert lo is None or F(lo) <= value
            assert hi is None or value <= F(hi)
        # Reconstruct the exact readout from the original coefficient rows.
        for v in spec["variables"]:
            assert sum(
                F(w) * F(spec["observations"][name].get(v, 0))
                for name, w in row["coefficients"].items()
            ) == F(spec["target"].get(v, 0))
    return result


def test_one_reading_allows_distinct_feasible_splits():
    report = bounds(example("mixture"))
    assert report["status"] == "bounded"
    assert shares(report["min"]) == (F(3, 5), F(2, 5), 0)
    assert shares(report["max"]) == (F(4, 5), 0, F(1, 5))
    # Rank includes nonnegativity constraints. A full rank need not fix the shares.
    assert report["rank"] == 3


def test_one_additional_contrast_is_sufficient_but_a_scaled_copy_is_not():
    report = design(example("candidates"))
    assert report["minimum_extra"] == 1
    assert [p["add"] for p in report["plans"]] == [["contrast"]]
    assert report["invisible_delta"] == {"first": "1", "second": "-2", "third": "1"}
    resolved = bounds(example("paired"))
    assert resolved["status"] == "identified"
    assert shares(resolved["min"]) == shares(resolved["max"]) == (F(7, 10), F(1, 5), F(1, 10))
    assert report["plans"][0]["coefficients"] == resolved["min"]["coefficients"]
    copy = example("paired")
    copy["observations"]["contrast"] = example("candidates")["candidates"]["copy"]
    copy["intervals"]["contrast"] = ["9.2", "9.2"]
    # A scaled row may replace the original row in a valid certificate.
    duplicate, original = bounds(copy), bounds(example("mixture"))
    for end in ("min", "max"):
        assert shares(duplicate[end]) == shares(original[end])


def test_noisy_contrast_and_near_dependence_preserve_alternatives():
    spec = example("paired")
    spec["intervals"]["contrast"] = ["18.7", "18.9"]
    report = bounds(spec)
    assert [report[k]["value"] for k in ("min", "max")] == ["3/40", "1/8"]
    # Even a narrower second band need not help when the rows nearly coincide.
    spec["observations"]["contrast"]["second"] = "16.1"
    spec["intervals"]["contrast"] = ["18.40", "18.44"]
    report = bounds(spec)
    assert [report[k]["value"] for k in ("min", "max")] == ["0", "1/5"]


def test_algebraic_inverse_outside_simplex_is_rejected():
    spec = example("paired")
    spec["intervals"]["contrast"] = ["19.3", "19.3"]
    assert design(spec)["status"] == "inconsistent"
