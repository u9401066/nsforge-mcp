"""Matched synthetic endpoints. MAC values are fractions and pressures use one common unit."""

import json
from fractions import Fraction
from math import prod
from pathlib import Path

import pytest

from nsforge.domain.measurement_design import design
from nsforge.domain.strict_provenance import canonical_sha256

EXAMPLE = Path(__file__).parents[1] / "examples" / "design" / "oil.json"
A = 50, Fraction(1, 25)
B = 100, Fraction(1, 50)
C = 200, Fraction(1, 80)


def pair(first, second, pressure_a=760, pressure_b=760):
    state = {}
    for key, (oil, fraction), pressure in (("A", first, pressure_a), ("B", second, pressure_b)):
        if min(oil, fraction, pressure) <= 0:
            raise ValueError("strictly positive design only")
        state["oil" + key] = Fraction(oil)
        state["mac" + key] = fraction
        state["pressure" + key] = Fraction(pressure)
        state["partial" + key] = fraction * pressure
    return state


def monomial(row, values):
    return prod(values[k] ** int(exponent) for k, exponent in row.items())


def test_pressure_ratio_or_two_independent_pressures_recover_the_product_ratio():
    spec = json.loads(EXAMPLE.read_text())
    digest = "bb0d216be4713a1f65036f552e7417f64d332c1c79d4c645ed634c15bd73d5ed"
    assert canonical_sha256(spec) == digest
    result = design(spec)
    assert result["domain"] == "strictly_positive"
    assert result["rank"] == 6 and result["unobserved_dimension"] == 2
    assert result["status"] == "additional_measurements" and result["minimum_extra"] == 1
    assert [plan["add"] for plan in result["plans"]] == [["pressureRatio"]]
    target = spec["target"]
    initial, changed = pair(A, B), pair(A, B, 380, 760)
    assert result["target_ratio_for_witness"] == "2"
    direction = result["log2_ratio"]
    assert {k: initial[k] * Fraction(2) ** int(v) for k, v in direction.items()} == changed
    for row in spec["observations"].values():
        assert monomial(row, initial) == monomial(row, changed)
    assert monomial(target, initial) == 1 and monomial(target, changed) == 2

    separate = spec["candidates"].copy()
    del separate["pressureRatio"]
    both = design({**spec, "candidates": separate})
    assert both["minimum_extra"] == 2
    assert [plan["add"] for plan in both["plans"]] == [["pressureFirst", "pressureSecond"]]
    for omit in ("pressureFirst", "pressureSecond"):
        remaining = {k: v for k, v in separate.items() if k != omit}
        assert design({**spec, "candidates": remaining})["status"] == "insufficient_candidates"

    rows = spec["laws"] | spec["observations"] | spec["candidates"]
    for state in (initial, changed, pair(A, C, 400, 1000)):
        readings = {k: monomial(row, state) for k, row in rows.items()}
        assert readings["first"] == readings["second"] == 1
        for plan in result["plans"] + both["plans"]:
            assert monomial(plan["powers"], readings) == monomial(target, state)


def test_decreasing_partial_pressures_do_not_require_constant_products():
    target = json.loads(EXAMPLE.read_text())["target"]
    ab, bc = pair(A, B), pair(B, C)
    assert ab["partialA"] > ab["partialB"] == bc["partialA"] > bc["partialB"]
    assert ab["oilA"] * ab["partialA"] == ab["oilB"] * ab["partialB"] == 1520
    assert bc["oilB"] * bc["partialB"] == 1900
    assert monomial(target, ab) == 1
    assert monomial(target, bc) == Fraction(5, 4)


def test_different_reference_pressures_reverse_the_fraction_ordering():
    target = json.loads(EXAMPLE.read_text())["target"]
    state = pair(A, B, 400, 1000)
    assert state["macA"] > state["macB"]
    assert state["partialA"] == 16 < 20 == state["partialB"]
    ratio = monomial(target, state)
    assert ratio == Fraction(5, 2)
    assert monomial(target, pair(B, A, 1000, 400)) == 1 / ratio
    # Convert both reference pressures from mmHg to cmHg.
    assert monomial(target, pair(A, B, 40, 100)) == ratio
    assert monomial(target, pair(A, B, 400, 100)) != ratio
    for oil, fraction, pressure in [(0, A[1], 760), (50, 0, 760), (50, A[1], -1)]:
        with pytest.raises(ValueError, match="strictly positive"):
            pair((oil, fraction), B, pressure)
