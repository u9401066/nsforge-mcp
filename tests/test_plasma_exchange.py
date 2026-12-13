"""Equal carrier volumes allow gain, loss or no net change of a passive solute."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "plasma-exchange.json"


@pytest.mark.parametrize(
    "prime,status,net,contrast",
    [
        (None, "underdetermined", None, None),
        (1, "refuted", Fraction(-1, 10), Fraction(1, 20)),
        (4, "supported", 0, 0),
        (7, "refuted", Fraction(1, 10), Fraction(-1, 20)),
        (-1, "inconsistent", None, None),
    ],
)
def test_equal_plasma_flow_needs_the_prime_concentration(prime, status, net, contrast):
    spec = json.loads(EXAMPLE.read_text())
    digest = "d087295647ddc129b93792c9aedcdaa3ae574533f6ec7fbb692287fd57be0464"
    assert canonical_sha256(spec) == digest
    if prime is not None:
        spec["constraints"]["observed"] = {"terms": {"p": "1"}, "op": "=", "rhs": str(prime)}

    result = infer(spec)
    assert result["claim_status"] == status
    witnesses = result["witnesses"]
    expected = {
        "underdetermined": {"claim", "negation"},
        "supported": {"claim"},
        "refuted": {"negation"},
        "inconsistent": set(),
    }
    assert set(witnesses) == expected[status]

    # Plasma volumes in L, with the same plasma fraction in all parcels.
    fraction = Fraction(1, 2)
    volume = Fraction(200, 1000) * fraction
    inlet = draw = Fraction(100, 1000) * fraction
    for side, point in witnesses.items():
        c, p, w, r, d = (Fraction(point[k]) for k in ("c", "p", "w", "r", "d"))
        assert c == 4 and p >= 0
        assert w == inlet * c == Fraction(1, 5)
        opening = volume * p
        assert r == draw * (opening + w) / (volume + inlet)
        remaining = opening + w - r
        assert remaining >= 0 and remaining + d == opening
        assert (d == 0) == (side == "claim")

        # P5 compares against a draw before mixing. This difference is never posted.
        excess = r - draw * p
        assert excess == draw * inlet * (c - p) / (volume + inlet)
        if prime is not None:
            assert (p, d, excess) == (prime, net, contrast)
