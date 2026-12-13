"""Two synthetic time windows can hide a swapped antagonist input."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "respiratory-shift.json"


@pytest.mark.parametrize(
    "twice_x,status,ratios",
    [
        (None, "underdetermined", None),
        (32, "supported", (15, 0)),
        (2, "refuted", (0, 15)),
        (17, "refuted", (Fraction(15, 2), Fraction(15, 2))),
        (34, "inconsistent", None),
    ],
)
def test_first_raw_input_resolves_antagonist_order(twice_x, status, ratios):
    spec = json.loads(EXAMPLE.read_text())
    digest = "98877ef9ca7ad75806abfcd4489973c2ca9116cca8cb2fbd31ee6aa3b306be63"
    assert canonical_sha256(spec) == digest
    if twice_x is not None:
        spec["constraints"]["measured"] = {"terms": {"x": "2"}, "op": "=", "rhs": str(twice_x)}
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
        x, y, a, b = (Fraction(point[k]) for k in "xyab")
        assert x + y == 17 and a + b == 15
        assert 0 <= a <= 64 and 0 <= b <= 64
        assert x / (1 + a) == y / (1 + b) == 1
        assert (a > b) == (side == "claim")
        if twice_x is not None:
            assert 2 * x == twice_x and (a, b) == ratios
    if twice_x == 17:
        spec["claim"]["op"] = ">="
        assert infer(spec)["claim_status"] == "supported"


def test_equal_mean_can_hide_swapped_windows_for_a_single_unclipped_hill_term() -> None:
    # Check the positive fourth root separately so the fifth power stays exact.
    def residual(q: Fraction, root: Fraction) -> Fraction:
        assert root > 0 and root**4 == q
        return 1 / (1 + root**5)

    x, y = Fraction(16), Fraction(1)
    a, b = 15, 0
    aligned = (x / (1 + a), y / (1 + b))
    swapped = (x / (1 + b), y / (1 + a))
    assert aligned == (1, 1) and swapped == (16, Fraction(1, 16))
    first = tuple(residual(q, Fraction(1)) for q in aligned)
    second = (residual(swapped[0], Fraction(2)), residual(swapped[1], Fraction(1, 2)))
    assert first == (Fraction(1, 2), Fraction(1, 2))
    assert second == (Fraction(1, 33), Fraction(32, 33))
    assert sum(first) / 2 == sum(second) / 2 == Fraction(1, 2)

    # Shifting the Hill power instead of the raw input also changes the result.
    wrong = 1 / (1 + Fraction(2**5, 1 + a))
    assert wrong == Fraction(1, 3) != first[0]
