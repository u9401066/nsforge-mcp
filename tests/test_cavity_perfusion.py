"""One synthetic blood allocation in mL, with separate signed gas balances in mL STPD."""

import json
from fractions import Fraction as F
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLES = Path(__file__).parents[1] / "examples" / "infer"


def example(name):
    return json.loads((EXAMPLES / f"{name}.json").read_text())


def reading(key, value):
    return {"terms": {key: str(value.denominator)}, "op": "=", "rhs": str(value.numerator)}


def allocate(organ, reserved, request, total=100):
    spec = example("cavity-perfusion")
    rows = spec["constraints"]
    rows["totalBlood"]["rhs"] = str(total)
    rows["assigned"] = reading("organ", organ)
    rows["cavity"] = reading("request", request)
    if reserved is not None:
        rows["meter"] = reading("reserved", reserved)
    return infer(spec)


def test_aggregate_surplus_does_not_grant_a_named_bed():
    spec = example("cavity-perfusion")
    assert (
        canonical_sha256(spec) == "a012f51654a7e423983aeab6ab1433aabbeb58ae4378d0ea2ddd48118f58baf8"
    )
    result = infer(spec)
    assert result["claim_status"] == "underdetermined"
    assert set(result["witnesses"]) == {"claim", "negation"}
    for side, point in result["witnesses"].items():
        organ, reserved, other, request = (
            F(point[k]) for k in ("organ", "reserved", "other", "request")
        )
        assert min(reserved, other) >= 0 and organ == 80 and request == 20
        assert reserved + other == 100 - organ == request
        assert (reserved >= request) == (side == "claim")
    for reserved, request, status in (
        (20, 20, "supported"),
        (F(39, 2), 20, "refuted"),
        (0, 20, "refuted"),
        (None, 30, "refuted"),
        (21, 20, "inconsistent"),
        (0, 0, "supported"),
        (20, -1, "inconsistent"),
    ):
        assert allocate(80, reserved, request)["claim_status"] == status
    assert allocate(0, 0, 0, total=0)["claim_status"] == "supported"
    assert allocate(0, 0, 1, total=0)["claim_status"] == "refuted"


def test_same_total_flow_and_resistance_can_reverse_the_local_decision():
    # Reuse parallel conductances as a synthetic flow split, with the fixed
    # 5/8 branch assigned to tissue. No anatomical assignment is inferred.
    for b, status in [(1, "refuted"), (2, "supported")]:
        spec = example("parallel-beds")
        spec["constraints"]["measured"] = reading("b", b)
        (point,) = infer(spec)["witnesses"].values()
        q = F(point["q"])  # L/min
        reserved = q * 1000 / 60  # mL in one second at 6 L/min total
        assert reserved == 100 * F(b, 8)
        assert allocate(F(125, 2), reserved, 20)["claim_status"] == status


def settle(blood, content, stored, transfers):
    # Signed tissue and cavity gains. A release can only spend that compartment's
    # opening store and requires a perfused path even when stock is positive.
    returned = blood[-1] * content
    for ml, stock, change in zip(blood[:2], stored, transfers, strict=True):
        if not -stock <= change <= ml * content or (ml == 0 and change):
            raise ValueError("unfunded transfer")
        returned += ml * content - change
    closing = tuple(s + t for s, t in zip(stored, transfers, strict=True))
    assert sum(blood) * content + sum(stored) == returned + sum(closing)
    return returned, closing


def test_unused_blood_returns_unchanged_and_species_share_one_pass():
    result = allocate(80, 15, 10)
    assert result["claim_status"] == "supported"
    witness = result["witnesses"]["claim"]
    tissue, reserve, other, cavity = (
        F(witness[k]) for k in ("organ", "reserved", "other", "request")
    )
    unused = reserve - cavity + other
    blood = tissue, cavity, unused
    assert blood == (80, 10, 10) and sum(blood) == 100
    # Two permeating species and an impermeant tracer all use the same 10 mL.
    assert tissue + 2 * cavity + unused > sum(blood)
    assert settle(blood, F(1, 5), (2, 1), (16, -1)) == (5, (18, 0))
    assert settle(blood, F(1, 10), (2, 1), (-2, 1)) == (11, (0, 2))
    assert settle(blood, F(1, 8), (2, 1), (0, 0)) == (F(25, 2), (2, 1))
    # Equal and opposite transfers can leave the total unchanged at nonzero flow.
    gas = example("bidirectional-gas")
    gas["constraints"]["measured"] = reading("d", 25)
    gas_amount = F(infer(gas)["witnesses"]["negation"]["q"])
    assert gas_amount == 2  # use only the mL STPD magnitude as a control
    assert settle(blood, F(1, 5), (2, 1), (-gas_amount, gas_amount)) == (20, (0, 3))


def test_same_net_exchange_can_overdraw_a_local_source():
    for content, changes in [(F(1, 5), (17, -1)), (F(1, 10), (-2, 2)), (F(1, 5), (1, -2))]:
        # Even the aggregate closing amounts stay nonnegative in these bad cases.
        assert 100 * content - sum(changes) >= 0 and 3 + sum(changes) >= 0
        with pytest.raises(ValueError, match="unfunded"):
            settle((80, 10, 10), content, (2, 1), changes)
    for transfer in (-1, 1):
        with pytest.raises(ValueError, match="unfunded"):
            settle((80, 0, 20), F(1, 5), (2, 1), (0, transfer))
    assert settle((0, 0, 0), F(1, 5), (2, 1), (0, 0)) == (0, (2, 1))
