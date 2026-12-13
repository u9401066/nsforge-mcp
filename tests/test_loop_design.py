"""Signed transfers in one synthetic three-reservoir interval, all volumes in mL."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.measurement_design import design
from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLES = Path(__file__).parents[1] / "examples"


def problem(kind):
    spec = json.loads((EXAMPLES / kind / "loop.json").read_text(encoding="utf-8"))
    digest = {
        "infer": "3e128ece1419f1cff605115622d08ea988abd7c0db470b352e99ba213507e459",
        "design": "e2b47599e471d22e63f7be7d69822ad63a3f988a82a159c64b281bf258a26264",
    }[kind]
    assert canonical_sha256(spec) == digest
    return spec


def dot(row, state):
    return sum(Fraction(weight) * state[key] for key, weight in row.items())


def post(p, d, r, infusion=3, loss=2):
    # Debit and credit each edge once, retaining the sign of the measured transfer.
    delta = {"a": 0, "v": infusion - loss, "c": 0}
    for start, end, amount in [("c", "a", p), ("a", "v", d), ("v", "c", r)]:
        delta[start] -= amount
        delta[end] += amount
    assert sum(delta.values()) == infusion - loss
    return delta


@pytest.mark.parametrize(
    "outflow,status,sides",
    [
        (None, "underdetermined", {"claim", "negation"}),
        ("20", "refuted", {"negation"}),
        ("23", "refuted", {"negation"}),
        ("23.5", "supported", {"claim"}),
        ("26", "supported", {"claim"}),
        ("26.01", "inconsistent", set()),
    ],
)
def test_pump_threshold_with_bounded_outflow(outflow, status, sides):
    spec = problem("infer")
    if outflow is not None:
        spec["constraints"]["meter"] = {"terms": {"d": "1"}, "op": "=", "rhs": outflow}
    answer = infer(spec)
    assert answer["claim_status"] == status
    points = answer["witnesses"]
    assert isinstance(points, dict) and set(points) == sides
    for side, values in points.items():
        row = {k: Fraction(v) for k, v in values.items()}
        assert (row["i"], row["l"]) == (3, 2)
        assert 20 <= row["d"] <= 26
        assert outflow is None or row["d"] == Fraction(outflow)
        assert post(row["p"], row["d"], row["r"], row["i"], row["l"]) == {"a": 2, "v": -1, "c": 0}
        assert (row["p"] > 25) == (side == "claim")
    if outflow == "23":
        spec["claim"]["op"] = ">="
        assert infer(spec)["claim_status"] == "supported"


def test_reversing_a_measured_transfer_hides_local_errors_in_the_total():
    spec = problem("design")
    good = post(25, 23, 25)
    swapped = post(25, -23, 25)
    assert sum(swapped.values()) == sum(good.values()) == 1
    measured = {"p": 25, "d": 23, "r": 25, "i": 3, "l": 2}
    residuals = {k: dot(row, measured | swapped) for k, row in spec["laws"].items()}
    assert residuals == {"arterial": 46, "venous": -46, "central": 0}
    assert sum(residuals.values()) == 0


def test_one_internal_meter_resolves_the_loop_even_for_signed_transfers():
    spec = problem("design")
    result = design(spec)
    assert result["status"] == "additional_measurements"
    assert result["rank"] == 7 and result["unobserved_dimension"] == 1
    delta = {k: Fraction(v) for k, v in result["invisible_delta"].items()}
    assert delta == {"p": 1, "d": 1, "r": 1, "i": 0, "l": 0, "a": 0, "v": 0, "c": 0}
    assert post(25, 23, 25) == post(26, 24, 26) == {"a": 2, "v": -1, "c": 0}
    assert result["minimum_extra"] == 1
    assert [plan["add"] for plan in result["plans"]] == [["outflow"], ["returnFlow"]]

    active = spec["laws"] | spec["observations"]
    redundant = {k: spec["candidates"][k] for k in ("boundaryNet", "totalChange")}
    assert all(dot(row, delta) == 0 for row in (active | redundant).values())
    insufficient = design({**spec, "candidates": redundant})
    assert insufficient["status"] == "insufficient_candidates"
    assert insufficient["delta_even_with_all"] == result["invisible_delta"]

    # The design is linear and has no outflow bounds. Use nonzero central change too.
    for p, d, r in [(25, 23, 25), (26, 24, 26), (0, 0, 0), (Fraction(-3, 2), -4, 5)]:
        state = {"p": p, "d": d, "r": r, "i": 3, "l": 2} | post(p, d, r)
        assert all(dot(row, state) == 0 for row in spec["laws"].values())
        known = {key: dot(row, state) for key, row in active.items()}
        for plan in result["plans"]:
            (meter,) = plan["add"]
            reading = dot(spec["candidates"][meter], state)
            assert dot(plan["coefficients"], known | {meter: reading}) == p
