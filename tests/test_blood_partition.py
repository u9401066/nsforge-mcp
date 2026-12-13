"""Synthetic circulation and pericardial inventories in a shared interval."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "blood-partition.json"


@pytest.mark.parametrize(
    "p,status,external",
    [
        (None, "underdetermined", None),
        (0, "supported", 30),
        (9, "supported", 21),
        (10, "refuted", 20),
        (30, "refuted", 0),
        (31, "inconsistent", None),
        (-1, "inconsistent", None),
    ],
)
def test_whole_blood_and_hb_do_not_identify_the_exit(p, status, external):
    spec = json.loads(EXAMPLE.read_text())
    digest = "c35f22281454d32f0606bf326562cc8f08302ea5cad75e9b4c3500bc7b3cd111"
    assert canonical_sha256(spec) == digest
    if p is not None:
        spec["constraints"]["transfer"] = {"terms": {"p": "1"}, "op": "=", "rhs": str(p)}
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
        e, moved, v, h = (Fraction(point[k]) for k in ("e", "p", "v", "h"))
        assert min(e, moved) >= 0
        assert e + moved == v == 30
        assert v * Fraction(1, 10) == h == 3
        assert (e > 20) == (side == "claim")
        if p is not None:
            assert (e, moved) == (external, p)
    if p == 10:
        spec["claim"]["op"] = ">="
        assert infer(spec)["claim_status"] == "supported"


def test_equal_closing_stores_hide_the_partition_until_drainage_is_known() -> None:
    circulating, pericardial, incoming = map(Fraction, (100, 6, 7))
    for external, moved, drain in [(21, 9, 4), (20, 10, 5)]:
        blood_end = circulating + incoming - external - moved
        sac_end = pericardial + moved - drain
        assert (blood_end, sac_end) == (77, 11)
        assert sac_end - pericardial + drain == moved
        change = blood_end + sac_end - circulating - pericardial
        assert change == incoming - external - drain == -18
        assert change != incoming - external - moved - drain
        assert blood_end != circulating + incoming - external - moved - drain
        # A biased transfer cancels in the combined balance but fails each local check.
        reported = moved + Fraction(1, 3)
        blood_error = circulating + incoming - external - reported - blood_end
        sac_error = pericardial + reported - drain - sac_end
        assert blood_error == -sac_error == -Fraction(1, 3)


def test_same_final_factor_concentration_does_not_fix_two_beat_loss() -> None:
    # Half of each withdrawn whole-blood volume is plasma. The factor is
    # measured in arbitrary units per mL of plasma at each withdrawal.
    first, second = (volume * Fraction(1, 2) for volume in (10, 20))
    losses = []
    for between, after, expected in [
        ((10, 0), (0, 0), Fraction(35, 3)),
        ((0, 0), (10, Fraction(10, 3)), Fraction(15)),
    ]:
        plasma, units = Fraction(25), Fraction(25)
        lost_first = first * units / plasma
        plasma += between[0] - first
        units += between[1] - lost_first
        lost_second = second * units / plasma
        plasma += after[0] - second
        units += after[1] - lost_second
        assert (plasma, units) == (20, Fraction(40, 3))
        assert units / plasma == Fraction(2, 3)
        lost = lost_first + lost_second
        assert lost == expected == 25 + between[1] + after[1] - units
        assert (first + second) * units / plasma == 10 != lost
        losses.append(lost)
    assert losses[1] - losses[0] == Fraction(10, 3)
