"""Identical synthetic inventories can hide distinct inhibition pathways."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "inhibition-extents.json"
# H, A, P, HA, HP, X, Xa, AX in nmol of model equivalents
OPENING = (64, 64, 0, 64, 0, 12, 63, 0)
CLOSING = (64, 63, 0, 64, 0, 11, 63, 1)


def problem():
    spec = json.loads(EXAMPLE.read_text())
    digest = "681e339cb24b0409fb7e9a206435f2fa8d6c1cf7ace476adc95d539065bd8619"
    assert canonical_sha256(spec) == digest
    return spec


def groups(stock):
    h, a, p, ha, hp, x, xa, ax = stock
    return h + ha + hp, a + ha + ax, p + hp, x + xa + ax


def replay(stock, activated, on, off, neutral, reverse, native, cat):
    """One activation followed by six simultaneous nonnegative transfers."""
    h, a, p, ha, hp, x, xa, ax = stock
    if min(activated, on, off, neutral, reverse, native, cat) < 0 or activated > x:
        raise ValueError("invalid transfer")
    # No borrowing from other reactions' products in this explicit step.
    costs = (on + neutral, on + native, neutral, off + cat, reverse, native + cat)
    donors = (h, a, p, ha, hp, xa + activated)
    if any(cost > donor for cost, donor in zip(costs, donors, strict=True)):
        raise ValueError("shared donor exceeded")
    end = (
        h - on + off - neutral + reverse + cat,
        a - on + off - native,
        p - neutral + reverse,
        ha + on - off - cat,
        hp + neutral - reverse,
        x - activated,
        xa + activated - native - cat,
        ax + native + cat,
    )
    assert min(end) >= 0
    assert groups(stock) == groups(end)
    return end


@pytest.mark.parametrize(
    "on,status,sides",
    [
        (None, "underdetermined", {"claim", "negation"}),
        ("0", "refuted", {"negation"}),
        ("0.5", "refuted", {"negation"}),
        ("1", "supported", {"claim"}),
        ("2", "inconsistent", set()),
    ],
)
def test_forward_binding_resolves_the_claim_only_with_no_reverse_flux(on, status, sides):
    spec = problem()
    if on is not None:
        spec["constraints"]["measuredOn"] = {"terms": {"on": "1"}, "op": "=", "rhs": on}
    result = infer(spec)
    assert result["claim_status"] == status
    points = result["witnesses"]
    assert isinstance(points, dict) and set(points) == sides
    for side, row in points.items():
        bound, native, cat = (Fraction(row[k]) for k in ("on", "native", "cat"))
        assert bound == cat == 1 - native
        assert on is None or bound == Fraction(on)
        assert (cat > Fraction(1, 2)) == (side == "claim")
        assert replay(OPENING, 1, bound, 0, 0, 0, native, cat) == CLOSING
    if on == "0.5":
        spec["claim"]["op"] = ">="
        assert infer(spec)["claim_status"] == "supported"


def test_gross_binding_is_insufficient_when_dissociation_is_allowed():
    spec = problem()
    rows = spec["constraints"]
    rows["measuredOn"] = {"terms": {"on": "1"}, "op": "=", "rhs": "1"}
    rows["offNonnegative"] = {"terms": {"off": "1"}, "op": ">=", "rhs": "0"}
    rows["freeSiteUnchanged"]["terms"]["off"] = "1"
    rows["freeInhibitorLoss"]["terms"]["off"] = "-1"
    result = infer(spec)
    assert result["claim_status"] == "underdetermined"
    points = result["witnesses"]
    assert isinstance(points, dict) and set(points) == {"claim", "negation"}
    for side, row in points.items():
        on, off, native, cat = (Fraction(row[k]) for k in ("on", "off", "native", "cat"))
        assert on == 1 and on - off == cat == 1 - native
        assert (cat > Fraction(1, 2)) == (side == "claim")
        assert replay(OPENING, 1, on, off, 0, 0, native, cat) == CLOSING
    for off, status in [(0, "supported"), (1, "refuted")]:
        rows["measuredOff"] = {"terms": {"off": "1"}, "op": "=", "rhs": str(off)}
        assert infer(spec)["claim_status"] == status


@pytest.mark.parametrize("theta", [Fraction(0), Fraction(1, 2), Fraction(1)])
def test_distinct_rates_produce_the_same_eight_endpoints_in_one_explicit_step(theta):
    h, a, _, ha, _, _, xa, _ = OPENING
    activated = 1
    seconds, litres = Fraction(1, 4), Fraction(1)
    # Bimolecular rates in nM^-1 s^-1. The reaction samples Xa after activation.
    on = theta / 1024 * seconds * h * a / litres
    native = (1 - theta) / 1024 * seconds * a * (xa + activated) / litres
    cat = theta / 1024 * seconds * ha * (xa + activated) / litres
    assert (on, native, cat) == (theta, 1 - theta, theta)
    assert replay(OPENING, activated, on, 0, 0, 0, native, cat) == CLOSING


def test_group_balances_do_not_prove_species_changes_or_shared_donor_feasibility():
    assert replay(OPENING, 1, 0, 0, 0, 0, 0, 0) != CLOSING
    assert replay((4, 3, 4, 2, 1, 1, 2, 0), 1, 1, 0, 2, 1, 1, 1) == (3, 1, 3, 2, 2, 0, 1, 2)
    # The off reaction can mask an overdraw of A in the final inventory.
    with pytest.raises(ValueError, match="shared donor"):
        replay((1, 1, 0, 1, 0, 0, 1, 0), 0, 1, 1, 0, 0, 1, 0)
