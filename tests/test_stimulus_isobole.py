"""One synthetic endpoint, using dimensionless coordinates throughout."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "stimulus-isobole.json"
X = Fraction(1, 2)


@pytest.fixture
def spec():
    data = json.loads(EXAMPLE.read_text())
    digest = "4dd79bdf1f33844ef6dd89d50f89cbc51cffff72a2db486da013b4904f2ce0c5"
    assert canonical_sha256(data) == digest
    return data


@pytest.mark.parametrize(
    "alpha,status,expected_y",
    [
        (None, "underdetermined", None),
        (0, "refuted", Fraction(1, 2)),
        (2, "supported", Fraction(1, 4)),
        (4, "supported", Fraction(1, 6)),
        (40, "supported", Fraction(1, 42)),
    ],
)
def test_recover_interaction_and_replay_the_original_drive(spec, alpha, status, expected_y):
    if alpha is not None:
        spec["constraints"]["coefficient"] = {
            "terms": {"b": "1", "y": str(-alpha)},
            "op": "=",
            "rhs": "0",
        }
    result = infer(spec)
    assert result["claim_status"] == status
    sides = {
        "underdetermined": {"claim", "negation"},
        "supported": {"claim"},
        "refuted": {"negation"},
    }
    assert set(result["witnesses"]) == sides[status]
    for side, point in result["witnesses"].items():
        y, b = Fraction(point["y"]), Fraction(point["b"])
        assert Fraction(1, 42) <= y <= Fraction(1, 2)
        recovered = b / y
        assert 0 <= recovered <= 40
        assert X + y + recovered * X * y == 1
        assert (4 * y <= 1) == (side == "claim")
        if alpha is not None:
            assert (recovered, y) == (alpha, expected_y)
    if alpha == 2:
        spec["claim"]["op"] = "<"
        assert infer(spec)["claim_status"] == "refuted"


def test_positive_coordinate_outside_the_calibrated_slice(spec):
    for scale, op in [(42, ">="), (2, "<=")]:
        spec["claim"] = {"terms": {"y": str(scale)}, "op": op, "rhs": "1"}
        assert infer(spec)["claim_status"] == "supported"
    spec["constraints"]["observed"] = {"terms": {"y": "50"}, "op": "=", "rhs": "1"}
    assert infer(spec)["claim_status"] == "inconsistent"
    del spec["constraints"]["interactionMax"]
    point = infer(spec)["witnesses"]["claim"]
    y = Fraction(point["y"])
    assert y == Fraction(1, 50)
    assert Fraction(point["b"]) / y == 48


def test_isobole_decreases_between_axis_points_that_cannot_identify_interaction() -> None:
    for u in (Fraction(0), Fraction(1), Fraction(3, 2)):
        for alpha in (0, 2, 40):
            previous = None
            for x in (0 * u, u / 3, 2 * u / 3, u):
                y = (u - x) / (1 + alpha * x)
                assert 0 <= y <= u - x
                assert x + y + alpha * x * y == u
                assert (u - y) / (1 + alpha * y) == x
                if x * y == 0 or alpha == 0:
                    assert y == u - x
                else:
                    assert y < u - x
                    assert (u - x - y) / (x * y) == alpha
                if previous is not None and u > 0:
                    assert y < previous
                previous = y
            outside = u + Fraction(1, 10)
            assert (u - outside) / (1 + alpha * outside) < 0
