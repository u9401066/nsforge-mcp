"""Distinguish basal oxygen demand from uptake at a single extraction limit."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "basal-demand.json"


@pytest.mark.parametrize(
    "uptake,status,depth",
    [
        (None, "underdetermined", None),
        (150, "refuted", Fraction(1, 2)),
        (175, "supported", Fraction(3, 4)),
        (200, "supported", 1),
        (201, "inconsistent", None),
        (149, "inconsistent", None),
    ],
)
def test_matching_demand_in_an_independent_supply_rich_window(uptake, status, depth):
    spec = json.loads(EXAMPLE.read_text())
    digest = "45959ffc48139e90a39667ed38a93e98ffcaffbe512c4412d1d7c82a381014ef"
    assert canonical_sha256(spec) == digest
    if uptake is not None:
        # Demand is unchanged and at most 200. The second capacity exceeds 200.
        spec["constraints"]["second"] = {"terms": {"total": "1"}, "op": "=", "rhs": str(uptake)}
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
        d, basal, total = (Fraction(point[k]) for k in ("d", "g", "total"))
        assert Fraction(1, 2) <= d <= 1
        assert basal == (250 - 50) * Fraction(1, 2) * d
        assert total == basal + 20 + 80
        assert min(total, 150) == 150
        assert (total > 150) == (side == "claim")
        if uptake is not None:
            assert total == uptake and d == depth


def test_temperature_and_depth_scale_only_the_remaining_baseline() -> None:
    q10 = Fraction(2)
    cold, reference, warm = (q10 ** (delta // 10) for delta in (-10, 0, 10))
    assert (cold, reference, warm) == (Fraction(1, 2), 1, 2)
    assert cold * 1 == reference * Fraction(1, 2) == warm * Fraction(1, 4)
    baseline, resting, shiver, muscle = 250, 50, 20, 80
    scale = cold * Fraction(3, 4)
    basal = scale * (baseline - resting)
    total = basal + shiver + muscle
    assert basal == 75 and total == 175
    # Retain the resting slot until replacing it with the actual muscle request.
    thermal_input = basal + resting
    assert thermal_input == 125 and thermal_input + shiver - resting + muscle == total
    wrong = baseline * scale + shiver - resting + muscle
    assert wrong == Fraction(575, 4) and wrong - total == (scale - 1) * resting
    assert (baseline - resting + shiver + muscle) * scale == Fraction(225, 2) != total


def test_aerobic_heat_tracks_actual_uptake_not_unmet_demand() -> None:
    seconds, rq = Fraction(1, 4), Fraction(4, 5)
    joules_per_ml = Fraction("4.184") * (Fraction("3.941") + Fraction("1.106") * rq)
    for demand in (150, 175, 200):
        requested, capacity = Fraction(demand, 60), Fraction(150, 60)  # mL STPD/s
        uptake = (requested + capacity - abs(requested - capacity)) / 2
        oxygen = uptake * seconds
        assert uptake == min(requested, capacity)
        assert oxygen == Fraction(5, 8) and oxygen * rq == Fraction(1, 2)
        heat = joules_per_ml * oxygen
        assert heat == Fraction("4.184") * (Fraction(3941, 1600) + Fraction(553, 1000))
        assert (heat < joules_per_ml * requested * seconds) == (demand > 150)
