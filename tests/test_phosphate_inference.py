"""Four synthetic phosphate readings. Fixed h and apparent K in nmol/L, species in mmol/L."""

import json
from fractions import Fraction
from itertools import combinations
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "phosphate.json"
K = ("12200000", "219", "0.00166")
EQUILIBRIUM = tuple(map(Fraction, ("0.00001", "1.22", "2.6718", "0.00004435188")))
TOTAL, CHARGE = Fraction("3.89185435188"), Fraction("6.56373305564")
REACTIONS = {
    f"step{i}": {"terms": {f"x{i - 1}": k, f"x{i}": "-100"}, "op": "=", "rhs": "0"}
    for i, k in enumerate(K, 1)
}


@pytest.fixture
def spec():
    task = json.loads(EXAMPLE.read_text())
    digest = "1a49d425dbc99a56a1be64f3dd44e1fe0583c0b6ba0e3063cb5819ab5a6b38bf"
    assert canonical_sha256(task) == digest
    assert task["claim"] == REACTIONS["step2"]
    return task


def observation(i, value):
    return {"terms": {f"x{i}": str(value.denominator)}, "op": "=", "rhs": str(value.numerator)}


def replay(point):
    values = tuple(Fraction(point[f"x{i}"]) for i in range(4))
    assert min(values) >= 0 and sum(values) == TOTAL
    assert sum(i * x for i, x in enumerate(values)) == CHARGE
    return values


def residuals(values):
    # (nmol/L)(mmol/L) has the same numerical scale as (µmol/L)².
    return tuple(Fraction(k) * values[i] - 100 * values[i + 1] for i, k in enumerate(K))


def test_totals_and_either_endpoint_leave_the_middle_reaction_undetermined(spec):
    for measured in ((), (0,), (3,)):
        pins = {f"read{i}": observation(i, EQUILIBRIUM[i]) for i in measured}
        result = infer({**spec, "constraints": spec["constraints"] | pins})
        assert result["claim_status"] == "underdetermined"
        for side in ("claim", "negation"):
            x = replay(result["witnesses"][side])
            assert all(x[i] == EQUILIBRIUM[i] for i in measured)
            assert (residuals(x)[1] == 0) == (side == "claim")


def test_two_interior_allocations_have_equal_inventories_but_different_reaction_residuals(spec):
    shift = Fraction("0.00001")
    changed = tuple(x + shift * sign for x, sign in zip(EQUILIBRIUM, (1, -1, -1, 1), strict=True))
    assert residuals(EQUILIBRIUM) == (0, 0, 0)
    assert residuals(changed) == tuple(map(Fraction, ("122.001", "-0.00119", "-0.0010000166")))
    for x, status, side in [(EQUILIBRIUM, "supported", "claim"), (changed, "refuted", "negation")]:
        assert min(x) > 0
        rows = spec["constraints"] | {"first": observation(0, x[0]), "last": observation(3, x[3])}
        for law in REACTIONS.values():
            result = infer({"constraints": rows, "claim": law})
            assert result["claim_status"] == status
            assert replay(result["witnesses"][side]) == x
        if x == changed:
            contradiction = infer({**spec, "constraints": rows | REACTIONS})
            assert contradiction["claim_status"] == "inconsistent"


def test_two_distinct_species_and_both_totals_fix_the_remaining_species(spec):
    for i, j in combinations(range(4), 2):
        # Remaining species have different valences, so the two balances are independent.
        rows = spec["constraints"] | {
            "first": observation(i, EQUILIBRIUM[i]),
            "second": observation(j, EQUILIBRIUM[j]),
        }
        for k in set(range(4)) - {i, j}:
            result = infer({"constraints": rows, "claim": observation(k, EQUILIBRIUM[k])})
            assert result["claim_status"] == "supported"


def test_total_and_all_three_reactions_determine_the_four_species_without_measuring_charge(spec):
    rows = spec["constraints"] | REACTIONS
    charge = rows.pop("charge")
    for goal in [charge, *(observation(i, value) for i, value in enumerate(EQUILIBRIUM))]:
        result = infer({"constraints": rows, "claim": goal})
        assert result["claim_status"] == "supported"
        assert replay(result["witnesses"]["claim"]) == EQUILIBRIUM
