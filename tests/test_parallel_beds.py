"""Check local perfusion against exact controls with a shared pressure drop."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "parallel-beds.json"
WEIGHTS = (Fraction(1, 8), Fraction(1, 4), Fraction(5, 8))
CONTENT = Fraction(1, 5)  # mL oxygen per mL blood at the start of the interval


@pytest.mark.parametrize(
    "coronary,status,delivery",
    [
        (None, "underdetermined", None),
        (2, "supported", 150),
        (1, "refuted", 300),
        (3, "inconsistent", None),
    ],
)
def test_equal_resistance_and_total_delivery_do_not_fix_brain_delivery(coronary, status, delivery):
    spec = json.loads(EXAMPLE.read_text())
    digest = "a97470c74cd4031f7b57d521d0474dacff178596099870190659338c29f9052c"
    assert canonical_sha256(spec) == digest
    if coronary is not None:
        spec["constraints"]["measured"] = {"terms": {"k": "1"}, "op": "=", "rhs": str(coronary)}
    result = infer(spec)
    assert result["claim_status"] == status
    expected = {
        "underdetermined": {"claim", "negation"},
        "supported": {"claim"},
        "refuted": {"negation"},
        "inconsistent": set(),
    }
    assert set(result["witnesses"]) == expected[status]
    for side, point in result["witnesses"].items():
        b, k, o, q, d = (Fraction(point[key]) for key in "bkoqd")
        assert Fraction(1, 2) <= b <= 2 and 1 <= k <= 4 and o == 5
        assert b + k + o == 8
        assert q == 6 * b / (b + k + o)
        assert d == 1000 * CONTENT * q
        assert (d == 150) == (side == "claim")
        if coronary is not None:
            assert k == coronary and d == delivery


@pytest.mark.parametrize("flow", [0, 6])
def test_equal_shares_and_equal_resistance_are_different_controls(flow):
    # Hold tone at one. The flow in L/min is prescribed, not inferred from resistance.
    def split(factors):
        g = tuple(w / r for w, r in zip(WEIGHTS, factors, strict=True))
        total = sum(g)
        shares = tuple(value / total for value in g)
        flows = tuple(flow * value for value in shares)
        deliveries = tuple(1000 * CONTENT * value for value in flows)
        assert sum(shares) == 1 and sum(flows) == flow
        assert sum(deliveries) == 1000 * CONTENT * flow
        return 1 / total, shares, flows, deliveries

    ratio, shares, flows, oxygen = split((1, 1, 1))
    assert ratio == 1 and shares == WEIGHTS
    assert split((Fraction(1, 2), 2, 1)) == (
        ratio,
        (shares[1], shares[0], shares[2]),
        (flows[1], flows[0], flows[2]),
        (oxygen[1], oxygen[0], oxygen[2]),
    )
    assert split((2, 2, 2)) == (2, shares, flows, oxygen)
    if flow:
        assert oxygen == (150, 300, 750)
        assert sum(flows) * 1000 * Fraction(1, 4) / 60 == 25  # mL per quarter second
    else:
        assert flows == oxygen == (0, 0, 0)

    # Even keeping the third bed fixed, total flow alone does not establish G=1.
    other_ratio, _, _, other_delivery = split((2, 1, 1))
    assert other_ratio == Fraction(16, 15)
    assert sum(other_delivery) == sum(oxygen)
