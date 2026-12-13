"""Exact concentration checks with two known affinities and fixed free protein sites."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "protein.json"


@pytest.fixture
def spec():
    task = json.loads(EXAMPLE.read_text())
    digest = "c1f15baf1089ec9e68aa3742ecdaaac34475707b2d81165bfa71c3a7b2f83d05"
    assert canonical_sha256(task) == digest
    return task


def bound(op, value):
    return {"terms": {"pa": str(value.denominator)}, "op": op, "rhs": str(value.numerator)}


def residuals(point):
    a, b, pa, pb = (Fraction(point[key]) for key in ("a", "b", "pa", "pb"))
    assert min(a, b, pa, pb) >= 0
    p = Fraction(2)
    assert a + pa == b + pb == 6 and p + pa + pb == 8
    # The scalar free-site equation tests only the totals and the proposed p.
    assert p + (a + pa) * p / (1 + p) + (b + pb) * p / (4 + p) == 8
    return pa - p * a, 4 * pb - p * b


def test_swapped_complexes_preserve_all_inventories_and_the_free_site_root(spec):
    balances = {k: v for k, v in spec["constraints"].items() if not k.startswith(("low", "high"))}
    task = {"constraints": balances, "claim": bound("=", 4)}
    assert infer(task)["claim_status"] == "underdetermined"
    for pa, expected in [(4, (0, 0)), (2, (-6, 12))]:
        pinned = {"observed": bound("=", pa)}
        result = infer({**task, "constraints": balances | pinned})
        side = "claim" if pa == 4 else "negation"
        assert residuals(result["witnesses"][side]) == expected
        checked = infer({**spec, "constraints": spec["constraints"] | pinned})
        assert checked["claim_status"] == ("supported" if pa == 4 else "inconsistent")


@pytest.mark.parametrize("check_b", [True, False])
def test_sharp_interval_at_fixed_free_sites(spec, check_b):
    if not check_b:
        del spec["constraints"]["lowB"], spec["constraints"]["highB"]
        assert infer(spec)["claim_status"] == "underdetermined"
    else:
        assert infer(spec)["claim_status"] == "supported"

    # Both complexes share the same absolute error since PA + PB is fixed.
    limit = Fraction(1, 8)
    radius = limit / ((4 if check_b else 1) + 2)
    assert radius == (Fraction(1, 48) if check_b else Fraction(1, 24))
    for side, op, strict in [(-1, ">=", ">"), (1, "<=", "<")]:
        endpoint = 4 + side * radius
        assert infer({**spec, "claim": bound(op, endpoint)})["claim_status"] == "supported"
        # Negating the strict inequality now forces an attainable endpoint.
        result = infer({**spec, "claim": bound(strict, endpoint)})
        assert result["claim_status"] == "underdetermined"
        witness = result["witnesses"]["negation"]
        assert Fraction(witness["pa"]) == endpoint
        ra, rb = residuals(witness)
        assert ra == 3 * side * radius and rb == -6 * side * radius
        assert abs(ra) <= limit and (abs(rb) <= limit) == check_b


def test_b_cannot_tighten_a_without_the_shared_site_inventory(spec):
    del spec["constraints"]["boundSites"]
    assert infer(spec)["claim_status"] == "underdetermined"
