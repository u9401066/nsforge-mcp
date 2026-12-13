"""Check what a partial charge balance can identify in a protein-site-free sample."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "citrate-pairs.json"


@pytest.mark.parametrize(
    "six_free_ca,status,ca_pair,kd",
    [
        (None, "underdetermined", None, None),
        (5, "supported", Fraction(1, 6), (Fraction(5, 2), 1)),
        (4, "refuted", Fraction(1, 3), (1, Fraction(5, 2))),
        (0, "inconsistent", None, None),
    ],
)
def test_citrate_charge_cannot_separate_the_pairs_without_free_ca(six_free_ca, status, ca_pair, kd):
    spec = json.loads(EXAMPLE.read_text())
    digest = "db2da25bdd218c29633193a9d935a334265cc70441b2102fcfce92438d8746ab"
    assert canonical_sha256(spec) == digest
    if six_free_ca is not None:
        spec["constraints"]["measured"] = {
            "terms": {"c": "6"},
            "op": "=",
            "rhs": str(six_free_ca),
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
    for side, point in result["witnesses"].items():
        c, m, ligand, a, b, q = (Fraction(point[k]) for k in ("c", "m", "l", "a", "b", "q"))
        assert min(c, m, ligand, a, b) >= 0
        assert c + a == m + b == ligand + a + b == 1
        assert ligand == a + b == Fraction(1, 2)
        assert 2 * (c + m) - 3 * ligand - a - b == q == 1
        assert (6 * a == 1) == (side == "claim")
        if six_free_ca is not None:
            # The two fixed observations force interior points, even if the
            # unconstrained linear solver happens to pick a boundary witness.
            assert 6 * c == six_free_ca and a == ca_pair
            assert min(c, m, ligand, a, b) > 0
            assert (ligand * c / a, ligand * m / b) == kd
