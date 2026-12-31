"""Replay stock-balance certificates and distinguish net from gross transfer."""

import json
from fractions import Fraction
from pathlib import Path

from nsforge.domain.measurement_design import design

BASE = Path("examples/design")
BALANCE = json.loads((BASE / "paired-balance.json").read_text())
TRANSFER = json.loads((BASE / "paired-transfer.json").read_text())


def test_internal_edges_cancel_only_if_posted_with_opposite_signs() -> None:
    assert BALANCE["laws"] == TRANSFER["laws"]
    result = design(BALANCE)
    assert result["status"] == "identified"
    assert result["plans"] == [{"add": [], "coefficients": {"stockA": "1", "stockB": "1"}}]
    for name in BALANCE["variables"]:
        assert sum(Fraction(row.get(name, "0")) for row in BALANCE["laws"].values()) == Fraction(
            BALANCE["target"].get(name, "0")
        )
    # Debit without a matching credit or a double debit removes this certificate.
    for sign in ("0", "1"):
        laws = BALANCE["laws"]
        broken = laws | {"stockB": laws["stockB"] | {"toB": sign}}
        assert design(BALANCE | {"laws": broken})["status"] == "insufficient_candidates"


def test_two_directional_totals_can_change_even_if_both_stocks_are_known() -> None:
    result = design(TRANSFER)
    assert result["rank"] == 5 and result["minimum_extra"] == 1
    assert result["plans"] == [
        {"add": ["reverse"], "coefficients": {"stockA": "-1", "first": "1", "reverse": "1"}}
    ]
    delta = result["invisible_delta"]
    assert isinstance(delta, dict)
    assert {k: v for k, v in delta.items() if v != "0"} == {"toA": "1", "toB": "1"}
    rows = TRANSFER["laws"] | TRANSFER["observations"]
    for row in rows.values():
        assert sum(Fraction(x) * Fraction(delta[k]) for k, x in row.items()) == 0
    redundant = {k: v for k, v in TRANSFER["candidates"].items() if k != "reverse"}
    miss = design(TRANSFER | {"candidates": redundant})
    assert miss["status"] == "insufficient_candidates"
    assert miss["delta_even_with_all"] == delta
    assert design(TRANSFER | {"target": redundant["net"]})["status"] == "identified"
