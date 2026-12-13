"""Exact checks of a fixed-volume, monovalent Donnan equilibrium graph."""

import operator
from fractions import Fraction
from functools import cache
from pathlib import Path

import pytest

from nsforge.application.batch import batch, inspect

EXAMPLE = Path(__file__).parents[1] / "examples/graph/donnan.jsonl"
PARENTS = {
    "outside": [],
    "coion": ["outside"],
    "counterion": ["coion"],
    "excess": ["coion", "counterion", "outside"],
}


@pytest.fixture(scope="module")
def schedule(tmp_path_factory):
    path = tmp_path_factory.mktemp("donnan") / "graph.sqlite3"
    with EXAMPLE.open("rb") as stream:
        summary = batch(stream, path, linked=True)
    assert summary["outcomes"] == {"accepted": 4}
    graph = inspect(path, schedule=True)
    for row, (name, parents) in enumerate(PARENTS.items(), 1):
        output = graph["outputs"][name]
        assert output["parents"] == parents and output["unit"] == "mmol/L"
        report = inspect(path, row)["engines"]["sympy"]["report"]
        assert report["formal"]["status"] == "unchecked"
        assert {c["kind"]: c["status"] for c in report["checks"]} == {
            "equivalence": "verified",
            "boundary": "verified",
        }
        if row == 1:
            digest = "495beb7f6acd446ec9b43b0c1beddd320bbe9037496b2bc2ed52622b3a05c33b"
            assert report["formal"]["model_sha256"] == digest
    return graph


def replay(schedule, salt, fixed):
    inputs = {"salt": Fraction(salt), "fixed": Fraction(fixed)}
    operations = {"+": operator.add, "*": operator.mul, "/": operator.truediv}
    guards = {">": operator.gt, "≥": operator.ge, "≠": operator.ne}

    @cache
    def value(i):
        op, *args = schedule["steps"][i]
        if op == "input":
            return inputs[args[0]]
        if op == "int":
            return Fraction(args[0])
        if op == "pow":
            return value(args[0]) ** args[1]
        return operations[op](value(args[0]), value(args[1]))

    readings = {}
    for name in PARENTS:
        output = schedule["outputs"][name]
        assert set(output["parents"]) <= readings.keys()
        for op, left, right in output["requires"]:
            if not guards[op](value(left), value(right)):
                raise ValueError("outside graph domain")
        readings[name] = value(output["value"])
    return readings


@pytest.mark.parametrize("salt,fixed", [(120, 60), (13, 0), (1, 10**20), (1, Fraction(1, 10**20))])
def test_equal_products_charge_and_independent_inventories(schedule, salt, fixed):
    ions = replay(schedule, salt, fixed)
    y, a, c, excess = (ions[k] for k in PARENTS)
    denominator = 2 * salt + fixed
    assert 0 < y < salt and c >= y >= a > 0
    assert a == Fraction(salt**2, denominator) == salt - y
    assert c == Fraction((salt + fixed) ** 2, denominator) == a + fixed
    assert c * a == y**2
    assert excess == Fraction(fixed**2, denominator) == c + a - 2 * y
    assert (excess == 0) == (fixed == 0)
    volume = Fraction(3, 8)  # L per side
    assert volume * a + volume * y == volume * salt
    assert volume * c + volume * y == volume * (salt + fixed)
    if (salt, fixed) == (120, 60):
        assert (c, a, y, c * a, excess) == (108, 48, 72, 5184, 12)

    # Bracket the root directly from the unsimplified product residual.
    low, high = Fraction(0), Fraction(salt)
    for _ in range(72):
        mid = (low + high) / 2
        if (salt - mid) * (salt - mid + fixed) > mid**2:
            low = mid
        else:
            high = mid
    assert low <= y <= high


@pytest.mark.parametrize("salt,fixed", [(0, 0), (0, 1), (-1, 3), (1, -1), (1, -2)])
def test_guard_before_division_even_at_singular_inputs(schedule, salt, fixed):
    with pytest.raises(ValueError, match="outside graph domain"):
        replay(schedule, salt, fixed)


def test_two_neutral_pools_require_compatible_external_inventories(schedule):
    # Independent totals in mmol, with fixed expressed in negative charge equivalents.
    # The graph accepts only T and X. Its input adapter must check the third total.
    def from_totals(volume, anions, cations, fixed):
        if volume <= 0 or cations - anions != fixed:
            raise ValueError("incompatible volume or inventories")
        return replay(schedule, Fraction(anions, volume), Fraction(fixed, volume))

    assert from_totals(Fraction(1, 2), 60, 90, 30) == replay(schedule, 120, 60)
    for args in [(0, 60, 90, 30), (1, 60, 89, 30), (1, 60, 91, 30)]:
        with pytest.raises(ValueError, match="incompatible"):
            from_totals(*args)
