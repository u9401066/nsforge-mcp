"""Replay oxygen balances without counting the muscle store change twice."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "infer" / "regional-oxygen.json"


@pytest.mark.parametrize(
    "regional,change,status,consumption",
    [
        (True, None, "underdetermined", None),
        (True, 1, "supported", 5),
        (True, 0, "refuted", 6),
        (True, -1, "refuted", 7),
        (True, 7, "inconsistent", None),
        (False, 1, "underdetermined", None),
    ],
)
def test_muscle_consumption_requires_both_regional_transfer_and_storage(
    regional, change, status, consumption
):
    spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    rows = spec["constraints"]
    if not regional:
        del rows["regional"]
    if change is not None:
        rows["store"] = {"terms": {"d": "1"}, "op": "=", "rhs": str(change)}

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
        muscle, other, delta = (Fraction(point[key]) for key in ("m", "o", "d"))
        assert muscle >= 0 and other >= 0
        assert muscle + other + 4 == 30
        if regional:
            assert muscle + delta == 6
        if change is not None:
            assert delta == change
        if consumption is not None:
            assert muscle == consumption
        assert (muscle == 5) == (side == "claim")
