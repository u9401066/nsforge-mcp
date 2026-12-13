"""Check a site's delivery rate against a total over one complete time window."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "infer" / "oxygen-window.json"


@pytest.mark.parametrize(
    "amount,status,shortfall",
    [
        (None, "underdetermined", None),
        ("0", "refuted", 1),
        ("0.5", "refuted", Fraction(1, 2)),
        ("239/240", "refuted", Fraction(1, 240)),
        ("1", "supported", 0),
        ("5", "supported", 0),
        ("6", "inconsistent", None),
    ],
)
def test_site_delivery_requires_a_same_window_split(amount, status, shortfall):
    spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    if amount is not None:
        # The input accepts decimal strings. Clear denominators without rounding.
        site_amount = Fraction(amount)
        spec["constraints"]["site"] = {
            "terms": {"a": str(site_amount.denominator)},
            "op": "=",
            "rhs": str(site_amount.numerator),
        }

    result = infer(spec)
    assert result["claim_status"] == status
    expected = {
        "underdetermined": {"claim", "negation"},
        "supported": {"claim"},
        "refuted": {"negation"},
        "inconsistent": set(),
    }
    assert set(result["witnesses"]) == expected[status]
    minutes = Fraction(1, 4) / 60
    for side, point in result["witnesses"].items():
        site, rest, rate = (Fraction(point[key]) for key in ("a", "b", "q"))
        assert site >= 0 and rest >= 0 and site + rest == 5
        assert rate == site / minutes
        assert (rate >= 240) == (side == "claim")
        if amount is not None:
            assert site == site_amount
            assert max(0, 240 - rate) * minutes == shortfall
