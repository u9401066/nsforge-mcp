"""Audit independent single-site fractions at fixed synthetic concentrations in nmol/L."""

import json
from fractions import Fraction as F
from pathlib import Path

import pytest
from sympy import Rational, Symbol, cancel, solve

from nsforge.application.derive import derive
from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.domain.value_objects import MathContext
from nsforge.infrastructure.linear_inference import infer
from nsforge.infrastructure.sympy_engine import SymPyEngine

EXAMPLES = Path(__file__).parents[1] / "examples"
SITES = {"central": (12, 4), "vascular": (4, 4), "net": (4, 12)}
THREE_QUARTERS = F(3, 4)


@pytest.fixture
def spec():
    task = json.loads((EXAMPLES / "infer" / "held-sites.json").read_text())
    assert (
        canonical_sha256(task) == "25afd31b5c19dbd89d9126a14624059c7ec7571ef70c9d7e6c5dd5f116dca6ac"
    )
    return task


def check_readings(point):
    bound = [F(point[site + "Bound"]) for site in SITES]
    vacant = [F(point[site + "Free"]) for site in SITES]
    t = bound[0] - THREE_QUARTERS
    assert -THREE_QUARTERS <= t <= F(1, 4)
    assert bound == [THREE_QUARTERS + t, F(1, 2), F(1, 4) - t]
    errors = []
    for p, f, (x, k) in zip(bound, vacant, SITES.values(), strict=True):
        assert 0 <= p <= 1 and f + p == 1
        errors.append(k * p - x * f)
    assert sum(bound) == F(3, 2) and sum(errors) == 0
    assert errors == [16 * t, 0, -16 * t]
    return errors


def test_independent_errors_cancel_even_after_normalization(spec):
    result = infer(spec)
    assert result["claim_status"] == "underdetermined"
    for side in ("claim", "negation"):
        errors = check_readings(result["witnesses"][side])
        assert (errors == [0, 0, 0]) == (side == "claim")
    # These two equalities and nonnegativity reduce the feasible set to one segment.
    for terms, rhs in [
        ({"vascularBound": "2"}, "1"),
        ({"centralBound": "1", "netBound": "1"}, "1"),
    ]:
        claim = {"terms": terms, "op": "=", "rhs": rhs}
        assert infer({**spec, "claim": claim})["claim_status"] == "supported"
    for n in range(-1, 6):
        pin = {"terms": {"centralBound": "4"}, "op": "=", "rhs": str(n)}
        rows = spec["constraints"] | {"measured": pin}
        res = infer({**spec, "constraints": rows})
        if n < 0 or n > 4:
            assert res["claim_status"] == "inconsistent"
            continue
        assert res["claim_status"] == ("supported" if n == 3 else "refuted")
        errors = check_readings(next(iter(res["witnesses"].values())))
        if n == 1:
            assert errors == [-8, 0, 8]  # central and NET fractions interchanged


def test_only_a_measurement_sensitive_to_the_hidden_exchange_fixes_it(spec):
    for site, (x, k) in SITES.items():
        bound, free = site + "Bound", site + "Free"
        for terms, rhs in [
            ({bound: str(x + k)}, x),
            ({free: str(x + k)}, k),
            ({bound: str(k), free: str(-x)}, 0),
        ]:
            pin = {"terms": terms, "op": "=", "rhs": str(rhs)}
            rows = spec["constraints"] | {"assay": pin}
            expected = "underdetermined" if site == "vascular" else "supported"
            assert infer({**spec, "constraints": rows})["claim_status"] == expected
    # Measuring their difference works. Repeating their sum adds no information.
    for terms, rhs, status in [
        ({"centralBound": "2", "netBound": "-2"}, "1", "supported"),
        ({"centralBound": "1", "netBound": "1"}, "1", "underdetermined"),
        ({"vascularBound": "4"}, "1", "inconsistent"),
    ]:
        pin = {"terms": terms, "op": "=", "rhs": rhs}
        rows = spec["constraints"] | {"assay": pin}
        assert infer({**spec, "constraints": rows})["claim_status"] == status


def test_reuse_vacancy_identity_with_held_concentrations_and_conditional_inverse():
    task = json.loads((EXAMPLES / "formal" / "net-availability.json").read_text())
    assert (
        task["given"] == {"free": "nmol/L", "kd": "nmol/L"}
        and task["metadata"]["output_unit"] == "1"
    )
    assert task["assumptions"] == ["kd > 0", "free >= 0"]
    result = derive(task)
    assert result["verification_status"] == "verified"
    engine = SymPyEngine()
    context = MathContext(assumptions={k: {} for k in task["given"]})
    rhs = engine.parse(result["derived_expression"].split("=")[1], context)

    def vacancy(x, k):
        return engine.substitute(rhs, {"free": x, "kd": k}).sympy_expr

    for x, k in SITES.values():
        f = vacancy(x, k)
        assert 0 < f < 1 and f == Rational(k, x + k)
        assert k * (1 - f) == x * f and vacancy(3 * x, 3 * k) == f
        assert vacancy(0, k) == 1
    # Recovering K needs occupied sites. Recovering X needs nonzero vacancy.
    x, k, p = (Symbol(s, positive=True) for s in ("x", "k", "p"))
    residual = k * p - x * (1 - p)
    [k_of_p] = solve(residual, k)
    [x_of_p] = solve(residual, x)
    assert cancel(k_of_p - x * (1 - p) / p) == 0
    assert cancel(x_of_p - k * p / (1 - p)) == 0
    assert residual.subs({p: 0, x: 0}) == 0  # every K>0 fits
    assert residual.subs(p, 1) == k  # impossible with finite X and positive K
