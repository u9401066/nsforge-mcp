"""Separate removal of AB from signed rebinding in a synthetic closed specimen."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "capture-clearance.json"


@pytest.mark.parametrize(
    "removed_64,status,net_64",
    [
        (None, "underdetermined", None),
        (0, "refuted", -15),
        (6, "refuted", -9),
        (15, "refuted", 0),
        (17, "supported", 2),
        (23, "supported", 8),
        (24, "inconsistent", None),
    ],
)
def test_complex_clearance_resolves_rebinding_direction(removed_64, status, net_64):
    spec = json.loads(EXAMPLE.read_text())
    digest = "ce53f1b5aff76e4d1f28d8a79f05c51b02974bf4bfaa0582308d9f530da065e5"
    assert canonical_sha256(spec) == digest
    if removed_64 is not None:
        spec["constraints"]["removed"] = {"terms": {"c": "64"}, "op": "=", "rhs": str(removed_64)}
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
        a, b, c, n = (Fraction(point[k]) for k in "abcn")
        assert all(0 <= amount <= Fraction(2, 5) for amount in (a, b, c))
        assert a + c == b + c == Fraction(23, 64)
        assert 1 - c + n == Fraction(49, 64)
        assert 1 - a - n == 1 - b - n == Fraction(7, 8)
        assert -15 <= 64 * n <= 8 and (n > 0) == (side == "claim")
        if removed_64 is not None:
            assert 64 * c == removed_64 and 64 * n == net_64
    if net_64 == 0:
        spec["claim"]["op"] = ">="
        assert infer(spec)["claim_status"] == "supported"


@pytest.mark.parametrize(
    "volume,kd", [(Fraction(1, 4), 4), (Fraction(1, 4), 8), (Fraction(1, 2), 4)]
)
def test_closed_endpoints_and_realizable_clearance_fractions(volume, kd):
    # V in L, Kd in µmol/L. Each opening species has VKd µmol.
    scale = volume * kd
    dt = Fraction(1, 4)  # seconds
    free, bound = 7 * scale / 8, 49 * scale / 64
    for ligand, paired in [(scale, scale), (free, bound)]:
        assert scale * paired == ligand * ligand
        assert kd * (paired / volume) == (ligand / volume) ** 2
    assert (free + bound) / scale == Fraction(105, 64)

    # Independent transfer fractions with no distribution or return.
    for removed_64 in [15] if volume == Fraction(1, 2) else [0, 6, 15, 17, 23]:
        remaining = []
        for numerator in (23 - removed_64, 23 - removed_64, removed_64):
            fraction = Fraction(numerator, 64)
            clearance = 60 * volume * fraction / (dt * (1 - fraction))  # L/min
            assert 0 <= clearance <= 40
            loss = scale * clearance * dt / (60 * volume + clearance * dt)
            assert loss == scale * fraction
            remaining.append(scale - loss)
        first, second, complex_left = remaining
        net = bound - complex_left
        assert -complex_left <= net <= min(first, second)
        assert first - net == second - net == free
        assert net * (scale + first + free) == first * second - scale * complex_left
        assert 64 * net / scale == removed_64 - 15
