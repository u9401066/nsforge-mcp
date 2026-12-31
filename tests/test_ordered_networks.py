"""Exhaust the small independent boxes and replay the returned exact witnesses."""

import json
from fractions import Fraction as F
from itertools import product
from pathlib import Path

import pytest

from nsforge.domain.measurement_design import design

EXAMPLES = Path(__file__).parents[1] / "examples/design"
STOCK = json.loads((EXAMPLES / "ordered-transfers.json").read_bytes())
MIX = json.loads((EXAMPLES / "serial-mixture.json").read_bytes())


def test_transfer_corners_match_full_grid_and_budget():
    r = design(STOCK)
    assert r["status"] == "bounded"
    assert r["lower"]["moved"] == ["2", "2", "1", "1"]
    assert r["upper"]["moved"] == ["5", "2", "4", "3/2"]
    values = []
    for b, i in product(range(2, 7), range(1, 3)):
        f = min(b, 5)
        returned = min(i + f, 2)
        t = min(i + f - returned, 4)
        values.append(max(F(0), t - F("3/2")))
    for key, expected in [("lower", min(values)), ("upper", max(values))]:
        point = r[key]
        assert F(point["value"]) == expected == F(point["final"]["receiver"])
        assert sum(map(F, point["final"].values())) == sum(map(F, point["witness"].values()))
    total = design({**STOCK, "target": dict.fromkeys(STOCK["variables"], "1")})
    assert [total[k]["value"] for k in ("lower", "upper")] == ["3", "8"]


def test_moves_are_in_order_signed_requests_do_not_reverse():
    f, returned, t, r = STOCK["moves"]
    # Earlier withdrawal wins when two destinations compete for the same stock.
    early = design({**STOCK, "moves": [f, t, returned, r]})
    assert early["lower"]["value"] == "3/2"
    assert early["upper"]["value"] == "5/2"
    no_flow = design({**STOCK, "moves": [["source", "receiver", "-2"]]})
    assert no_flow["status"] == "identified" and no_flow["upper"]["moved"] == ["0"]


def test_residual_fractions_and_inverse_replay_both_directions():
    for a, b in [(20, 12), (12, 20)]:
        spec = {**MIX, "target": {"through": str(a), "bypass": str(b)}}
        r = design(spec)
        assert r["status"] == "bounded"
        assert r["inverse"]["status"] == "unique_on_range"
        for n in range(11):
            u = F(n, 20)
            value = (a * 97 * (1 - u) + b * (3 + 97 * u)) / 100
            assert F(r["lower"]["value"]) <= value <= F(r["upper"]["value"])
            assert F(r["inverse"]["offset"]) + F(r["inverse"]["slope"]) * value == u
        for key in ("lower", "upper"):
            v = r[key]
            s = F(v["witness"]["second"])
            assert F(v["bypass_fraction"]) == F(3, 100) + F(97, 100) * s
            assert F(v["value"]) == b + (a - b) * F(97, 100) * (1 - s)


def test_constant_measurement_does_not_determine_a_hidden_split():
    for delta in [
        {"target": {"through": "1", "bypass": "1"}},
        {"intervals": {"first": ["1", "1"], "second": ["0", "1"]}},
    ]:
        r = design({**MIX, **delta})
        assert r["status"] == "identified"
        assert r["inverse"] == {"variable": "second", "status": "unidentifiable"}
    many = design({**MIX, "intervals": {"first": ["0", "1"], "second": ["0", "1"]}})
    assert (many["lower"]["value"], many["upper"]["value"]) == ("12", "20")
    assert "inverse" not in many


@pytest.mark.parametrize(
    ("spec", "delta"),
    [
        (STOCK, {"moves": []}),
        (STOCK, {"moves": [["buffer", "buffer", "4"]]}),
        (STOCK, {"moves": [["x", "source", "1"]]}),
        (STOCK, {"moves": [["buffer", "source", 2.0]]}),
        (STOCK, {"moves": STOCK["moves"] * 33}),
        (STOCK, {"target": {"source": "-1"}}),
        (STOCK, {"intervals": {**STOCK["intervals"], "source": ["-1", "3"]}}),
        (MIX, {"target": {"through": "2"}}),
        (MIX, {"intervals": {"first": ["0", "1.1"], "second": ["0", "1"]}}),
        (MIX, {"intervals": {"first": ["0", None], "second": ["0", "1"]}}),
        (MIX, {"moves": []}),
        (MIX, {"laws": {}}),
    ],
)
def test_reject_unmodeled_assumptions_and_invalid_domains(spec, delta):
    with pytest.raises(ValueError):
        design({**spec, **delta})
