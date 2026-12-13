"""Synthetic size-only scaling in one compartment. CL in L/min, V in L, k in 1/min."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.measurement_design import design
from nsforge.domain.strict_provenance import canonical_sha256

EXAMPLE = Path(__file__).parents[1] / "examples" / "design" / "allometry.json"


def sample(t: Fraction, cl_ref: int, v_ref: int):
    if min(t, cl_ref, v_ref) <= 0:
        raise ValueError("positive fourth root and reference parameters required")
    size = t**4
    cl, vol = cl_ref * t**3, v_ref * size
    return {
        "size": size,
        "clRef": Fraction(cl_ref),
        "vRef": Fraction(v_ref),
        "cl": cl,
        "vol": vol,
        "k": cl / vol,
    }


def monomial(powers, values, t):
    """Evaluate the fractional powers of W/Wref exactly from its positive fourth root."""
    result = Fraction(1)
    for name, power in powers.items():
        value, exponent = values[name], Fraction(power)
        if exponent.denominator != 1:
            assert name in {"size", "massRatio"} and t > 0 and value == t**4
            value, exponent = t, 4 * exponent
        assert exponent.denominator == 1
        result *= value**exponent.numerator
    return result


def test_reference_clearance_needs_an_independent_scale():
    spec = json.loads(EXAMPLE.read_text())
    digest = "54ede065a720d48490fcfa61bd6938f0a62cc8a2a0cd46f85d2773382537bf39"
    assert canonical_sha256(spec) == digest
    result = design(spec)
    assert result["domain"] == "strictly_positive"
    assert result["rank"] == 5 and result["unobserved_dimension"] == 1
    assert result["status"] == "additional_measurements" and result["minimum_extra"] == 1
    assert [p["add"] for p in result["plans"]] == [["clearance"], ["referenceVolume"], ["volume"]]
    t = Fraction(6, 5)
    a, b = sample(t, 2, 8), sample(t, 4, 16)
    assert a["size"] == b["size"] == Fraction(1296, 625)
    assert a["k"] == b["k"] == Fraction(5, 24)
    assert result["target_ratio_for_witness"] == "2"
    assert {k: a[k] * Fraction(2) ** int(v) for k, v in result["log2_ratio"].items()} == b
    rows = spec["laws"] | spec["observations"] | spec["candidates"]
    for state in (a, b):
        readings = {k: monomial(row, state, t) for k, row in rows.items()}
        assert all(readings[k] == 1 for k in spec["laws"])
        assert readings["timeConstant"] == Fraction(24, 5)
        for plan in result["plans"]:
            assert monomial(plan["powers"], readings, t) == state["clRef"]
    repeated = design({**spec, "candidates": {"timeConstant": rows["timeConstant"]}})
    assert repeated["status"] == "insufficient_candidates"
    assert repeated["log2_ratio_even_with_all"] == result["log2_ratio"]


def test_positive_root_reference_and_two_size_ratios():
    ref = sample(Fraction(1), 2, 8)
    assert ref["cl"] == ref["clRef"] == 2
    assert ref["vol"] == ref["vRef"] == 8
    assert ref["k"] == Fraction(1, 4)
    small, large = sample(Fraction(4, 5), 2, 8), sample(Fraction(6, 5), 2, 8)
    ratio = Fraction(3, 2)
    assert large["size"] / small["size"] == ratio**4
    assert large["cl"] / small["cl"] == ratio**3
    assert large["vol"] / small["vol"] == ratio**4
    assert large["k"] / small["k"] == 1 / ratio
    for t in (Fraction(0), Fraction(-6, 5)):
        with pytest.raises(ValueError, match="positive fourth root"):
            sample(t, 2, 8)
