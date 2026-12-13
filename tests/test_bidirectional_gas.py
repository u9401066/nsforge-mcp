"""Exact synthetic two-species accounting across one bidirectional port."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "bidirectional-gas.json"
STPD_PER_BTPS = Fraction(4, 5)
OUT, BACK = Fraction(2, 5), Fraction(3, 10)


def parcel(ml_btps: Fraction, fraction: Fraction) -> tuple[Fraction, Fraction]:
    """Oxygen and the remaining dry constituent, both in mL STPD."""
    dry = ml_btps * STPD_PER_BTPS
    return dry * fraction, dry * (1 - fraction)


@pytest.mark.parametrize(
    "direction,volume,status,expected_q",
    [
        (None, None, "underdetermined", None),
        ("d", 0, "refuted", 0),
        ("d", 25, "refuted", 2),
        ("d", 50, "refuted", 4),
        ("d", 75, "supported", 6),
        ("r", 75, "supported", 6),
        ("r", 100, "supported", 8),
        ("d", 101, "inconsistent", None),
        ("r", -1, "inconsistent", None),
    ],
)
def test_zero_net_btps_volume_does_not_fix_oxygen_transfer(direction, volume, status, expected_q):
    spec = json.loads(EXAMPLE.read_text())
    digest = "a02d27801960bda89d9c4444b529f03579f79f4f2194c15d1f89a37bf4d6a3d0"
    assert canonical_sha256(spec) == digest
    if direction is not None:
        spec["constraints"]["meter"] = {"terms": {direction: "1"}, "op": "=", "rhs": str(volume)}
    result = infer(spec)
    assert result["claim_status"] == status
    sides = {
        "underdetermined": {"claim", "negation"},
        "supported": {"claim"},
        "refuted": {"negation"},
        "inconsistent": set(),
    }
    assert set(result["witnesses"]) == sides[status]
    for side, point in result["witnesses"].items():
        d, r, q = (Fraction(point[k]) for k in ("d", "r", "q"))
        assert 0 <= d == r <= 100
        out_o2, out_other = parcel(d, OUT)
        back_o2, back_other = parcel(r, BACK)
        assert 0 <= out_o2 - back_o2 == q <= 8
        assert out_other - back_other == -q
        assert (q > 4) == (side == "claim")
        if volume is not None:
            assert d == volume and q == expected_q
    if volume == 50:
        spec["claim"]["op"] = ">="
        assert infer(spec)["claim_status"] == "supported"


def test_swapping_compositions_reverses_net_transfer_at_unchanged_volume() -> None:
    volume = Fraction(75)
    for sent, returned, expected in [(OUT, BACK, 6), (BACK, OUT, -6), (OUT, OUT, 0)]:
        o2, other = parcel(volume, sent)
        back_o2, back_other = parcel(volume, returned)
        assert o2 > 0 and back_o2 > 0
        assert o2 - back_o2 == expected
        assert other - back_other == -expected


def test_equal_directional_bias_is_invisible_in_a_net_balance() -> None:
    delivered, _ = parcel(Fraction(75), OUT)
    returned, _ = parcel(Fraction(75), BACK)
    bias = Fraction(1, 3)
    measured_out, measured_back = delivered + bias, returned + bias
    assert measured_out - measured_back == delivered - returned
    forward_error, return_error = measured_out - delivered, returned - measured_back
    assert forward_error + return_error == 0
    assert max(abs(forward_error), abs(return_error)) == bias > 0
