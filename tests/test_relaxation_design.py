"""Two closed linear stores. All volumes are mL and both unstressed volumes are zero."""

import json
from fractions import Fraction
from math import prod
from pathlib import Path

import pytest

from nsforge.domain.measurement_design import design
from nsforge.domain.strict_provenance import canonical_sha256

EXAMPLE = Path(__file__).parents[1] / "examples" / "design" / "relaxation.json"
ML_PER_S = Fraction(1000, 60)  # per L/min
STEP = Fraction(1, 20)  # seconds


def state(volumes, compliances, resistance, external=(0, 0)):
    """Pressures in mmHg. Retain the direction of flow in L/min."""
    assert min(*volumes, *compliances, resistance) > 0
    p1, p2 = (e + Fraction(v, c) for e, v, c in zip(external, volumes, compliances, strict=True))
    drop = p1 - p2
    flow = drop / resistance
    c1, c2 = compliances
    ceq = Fraction(c1 * c2, c1 + c2)
    tau = resistance * ceq / ML_PER_S
    rate = flow * ML_PER_S
    assert -rate / c1 - rate / c2 == -drop / tau
    return {"r": Fraction(resistance), "ceq": ceq, "drop": drop, "flow": flow}


def monomial(row, values):
    if min(values.values()) <= 0:
        raise ValueError("strictly positive design only")
    return prod(values[k] ** int(exponent) for k, exponent in row.items())


def test_pressure_decay_needs_independent_compliance_or_forward_flow():
    spec = json.loads(EXAMPLE.read_text())
    digest = "51a5713b333af89ff858e86ea79c08564c2ec87be9ddff00377c2fc995010df3"
    assert canonical_sha256(spec) == digest
    result = design(spec)
    assert result["domain"] == "strictly_positive"
    assert result["rank"] == 3 and result["unobserved_dimension"] == 1
    assert result["status"] == "additional_measurements" and result["minimum_extra"] == 1
    assert [plan["add"] for plan in result["plans"]] == [["compliance"], ["forwardFlow"]]
    a = state((110, 90), (10, 10), 1)
    b = state((55, 45), (5, 5), 2)
    assert result["target_ratio_for_witness"] == "2"
    assert {k: a[k] * Fraction(2) ** int(v) for k, v in result["log2_ratio"].items()} == b
    rows = spec["laws"] | spec["observations"] | spec["candidates"]
    for sample in (a, b):
        readings = {k: monomial(row, sample) for k, row in rows.items()}
        assert readings["resistance"] == 1 and readings["pressureDrop"] == 2
        assert readings["decayTime"] == ML_PER_S * Fraction(3, 10) == 5
        assert readings["decayRate"] == Fraction(1, 5)
        for plan in result["plans"]:
            assert monomial(plan["powers"], readings) == sample["r"]
    rate_only = design({**spec, "candidates": {"decayRate": rows["decayRate"]}})
    assert rate_only["status"] == "insufficient_candidates"
    assert rate_only["log2_ratio_even_with_all"] == result["log2_ratio"]


def step(volumes, compliances, resistances, seconds):
    """Integrate the signed transfer once, with all branches at the same stage pressure."""
    left, right = volumes

    def transfer(moved):
        pair = left - moved, right + moved
        flows = [state(pair, compliances, r)["flow"] for r in resistances]
        return seconds * ML_PER_S * sum(flows)

    a = transfer(0)
    b = transfer(a / 2)
    c = transfer(b / 2)
    d = transfer(c)
    total = (a + 2 * b + 2 * c + d) / 6
    return left - total, right + total


def test_equal_decay_and_parallel_reduction_hold_even_when_rk4_amplifies():
    for h, factor in [(STEP, Fraction(26329, 31104)), (3 * Fraction(3, 10), Fraction(11, 8))]:
        z = h / Fraction(3, 10)
        assert factor == 1 - z + z**2 / 2 - z**3 / 6 + z**4 / 24
        a, b = (110, 90), (55, 45)
        for n in range(1, 4):
            parallel = step(a, (10, 10), (2, 2), h)
            a = step(a, (10, 10), (1,), h)
            b = step(b, (5, 5), (2,), h)
            assert parallel == a and sum(a) == 200 and sum(b) == 100
            first, second = state(a, (10, 10), 1), state(b, (5, 5), 2)
            assert first["drop"] == second["drop"] == 2 * factor**n
            assert first["flow"] == 2 * second["flow"]


def test_common_pressure_shift_and_signed_flows_outside_positive_design():
    volumes, compliance = (110, 90), (10, 10)
    usual = state(volumes, compliance, 1)
    assert state(volumes, compliance, 1, (8, 8)) == usual
    for offset, flow in [(2, 0), (4, -2)]:
        sample = state(volumes, compliance, 1, (0, offset))
        assert sample["flow"] == flow
        assert sample["drop"] * flow == flow**2 * sample["r"] >= 0
        with pytest.raises(ValueError, match="strictly positive"):
            monomial({"flow": "-1"}, sample)
    forward = step(volumes, compliance, (1,), STEP)
    assert step((90, 110), compliance, (1,), STEP) == forward[::-1]
    assert step((100, 100), compliance, (1,), STEP) == (100, 100)
