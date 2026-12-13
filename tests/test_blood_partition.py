"""Synthetic circulation and pericardial inventories in a shared interval."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLES = Path(__file__).parents[1] / "examples" / "infer"


def witnesses(spec, status):
    result = infer(spec)
    assert result["claim_status"] == status
    sides = {
        "underdetermined": {"claim", "negation"},
        "supported": {"claim"},
        "refuted": {"negation"},
        "inconsistent": set(),
    }
    assert set(result["witnesses"]) == sides[status]
    return result["witnesses"]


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
    spec = json.loads((EXAMPLES / "blood-partition.json").read_text())
    digest = "c35f22281454d32f0606bf326562cc8f08302ea5cad75e9b4c3500bc7b3cd111"
    assert canonical_sha256(spec) == digest
    if p is not None:
        spec["constraints"]["transfer"] = {"terms": {"p": "1"}, "op": "=", "rhs": str(p)}
    for side, point in witnesses(spec, status).items():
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


@pytest.mark.parametrize(
    "product_ml,status,factor_nmol",
    [
        (None, "underdetermined", None),
        (4, "refuted", 0),
        (7, "refuted", 6),
        (10, "supported", 12),
        (11, "inconsistent", None),
    ],
)
def test_total_input_and_hb_do_not_identify_factor_input(product_ml, status, factor_nmol):
    spec = json.loads((EXAMPLES / "product-partition.json").read_text())
    digest = "6783c6dbf965609d15b7b304be02059862a3e4bd8b83549b6497d59bc64c2f1f"
    assert canonical_sha256(spec) == digest
    if product_ml is not None:
        spec["constraints"]["product"] = {"terms": {"v": "1"}, "op": "=", "rhs": str(product_ml)}
    hb_g, cell_density = Fraction(34, 25), Fraction(34, 100)
    for side, point in witnesses(spec, status).items():
        w, v, s, f = (Fraction(point[k]) for k in ("w", "v", "s", "f"))
        assert w + v == 10 and 0 <= w <= 6
        assert 0 <= s <= v and v - s == hb_g / cell_density == 4
        assert w + s == 6
        assert 0 <= f == 2 * s <= 12
        assert (f > 6) == (side == "claim")
        if product_ml is not None:
            assert (v, f) == (product_ml, factor_nmol)
    if product_ml == 7:
        spec["claim"]["op"] = ">="
        assert infer(spec)["claim_status"] == "supported"
