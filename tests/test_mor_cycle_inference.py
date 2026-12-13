"""Synthetic three-state μ receptor fractions, constant rates within each step."""

import json
from fractions import Fraction as F
from pathlib import Path

from sympy import Matrix, Rational, Symbol, cancel, factor, simplify, solve, symbols

from nsforge.application.derive import derive
from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.domain.value_objects import MathContext
from nsforge.infrastructure.linear_inference import infer
from nsforge.infrastructure.sympy_engine import SymPyEngine

EXAMPLES = Path(__file__).parents[1] / "examples"
DT = Rational(1, 4)
TIE = F(1, 11)


def test_identical_populations_and_known_uncoupling_leave_one_unknown_direction():
    task = json.loads((EXAMPLES / "infer" / "mor-cycle.json").read_text())
    assert (
        canonical_sha256(task) == "3bfb4b043d3c66e0e1065e54905626122f36b7eec9d714410476943d472b4f34"
    )
    result = infer(task)
    assert result["claim_status"] == "underdetermined"
    for side in ("claim", "negation"):
        witness = {k: F(v) for k, v in result["witnesses"][side].items()}
        t = witness["recycle"]
        assert 0 <= t <= F(1, 4) and (t > TIE) == (side == "claim")
        assert witness == {"uncouple": 12, "resensitize": 1 - t, "internalize": 1 + t, "recycle": t}

    # Endpoint differences alone have rank two. Independent U raises it to three.
    keys = list(witness)
    rows = task["constraints"]

    def coefficients(row):
        return [int(rows[row]["terms"].get(k, 0)) for k in keys]

    endpoints = Matrix([coefficients(k) for k in ("competentLoss", "surfaceGain", "internalGain")])
    design = endpoints.col_join(Matrix([coefficients("knownUncoupling")]))
    assert endpoints.rank() == 2 and design.rank() == 3
    change = {"uncouple": 0, "resensitize": -1, "internalize": 1, "recycle": 1}
    assert design * Matrix([change[k] for k in keys]) == Matrix.zeros(4, 1)
    for t, status in [
        (F(-1, 8), "inconsistent"),
        (F(0), "refuted"),
        (TIE, "refuted"),
        (F(7, 37), "supported"),
        (F(1, 4), "supported"),
        (F(1, 3), "inconsistent"),
    ]:
        for key, value in [("resensitize", 1 - t), ("internalize", 1 + t), ("recycle", t)]:
            pin = {"terms": {key: str(value.denominator)}, "op": "=", "rhs": str(value.numerator)}
            assert (
                infer({**task, "constraints": rows | {"measured": pin}})["claim_status"] == status
            )


def operator(u, r, j, q):
    return Matrix([[1 + u, -r, -q], [-u, 1 + r + j, 0], [0, -j, 1 + q]])


def test_simultaneous_implicit_update_is_unique_and_preserves_every_donor():
    u, r, j, q = symbols("u r j q", nonnegative=True)
    a, d, i = symbols("a d i", nonnegative=True)
    matrix = operator(u, r, j, q)
    denominator = (1 + r + j) * (1 + q) + u * (1 + q + j)
    assert denominator.is_positive and matrix.det().expand() == denominator.expand()
    # Each coefficient of the inverse is a nonnegative sum divided by a positive determinant.
    inverse = matrix.adjugate() / denominator
    assert all(x.is_nonnegative for x in inverse)
    assert simplify(Matrix.ones(1, 3) * inverse) == Matrix.ones(1, 3)
    competent, surface, internal = inverse * Matrix([a, d, i])
    U, R, J, Q = u * competent, r * surface, j * surface, q * internal
    for retained, available, spent in (
        (competent, a + R + Q, U),
        (surface, d + U, R + J),
        (internal, i + J, Q),
    ):
        assert retained.is_nonnegative and cancel(available - spent - retained) == 0


def expression(name):
    task = json.loads((EXAMPLES / "formal" / f"{name}.json").read_text())
    result = derive(task)
    assert result["verification_status"] == "verified"
    engine = SymPyEngine()
    context = MathContext(assumptions={k: {} for k in task["given"]})
    rhs = engine.parse(result["derived_expression"].split("=")[1], context)

    def evaluate(**values):
        return engine.substitute(rhs, values).sympy_expr

    return evaluate


def test_one_step_can_transfer_newly_received_sites_and_hide_rate_mismatch():
    retention = expression("vesicle-retention")
    single = expression("junction-state")
    t = Symbol("t", nonnegative=True)
    # External free concentration equals K, giving 1/2 occupancy. The first and
    # third rates are weighted by that occupancy. All four base rates are in 1/s.
    rates = Matrix([Rational(24, 25), 2 * (1 - t) / 5, 4 * (1 + t) / 5, 4 * t])
    for rate in rates:
        assert all(0 <= rate.subs(t, v) <= 1 for v in (0, Rational(1, 4)))
    u, r, j, q = rates.multiply_elementwise(Matrix([DT / 2, DT, DT / 2, DT]))
    opening = Matrix([1, 0, 0])
    step = operator(u, r, j, q)
    competent, surface, internal = closing = Matrix([100, 10, 1]) / 111
    assert (step * closing - opening).applyfunc(cancel) == Matrix.zeros(3, 1)
    paid = Matrix([u * competent, r * surface, j * surface, q * internal])
    assert paid * 111 == Matrix([12, 1 - t, 1 + t, t])
    # Wrong turnover amounts preserve each endpoint at the old settings.
    delta = Rational(1, 4)
    wrong = paid.subs(t, delta)
    U, R, J, Q = wrong
    assert opening + Matrix([-U + R + Q, U - R - J, J - Q]) == closing
    assert 111 * (wrong - paid.subs(t, 0)) == Matrix([0, -delta, delta, delta])
    assert opening[1] < R + J and opening[2] < Q

    # Reuse only the unitless retention ratio by dividing the two amounts in nmol.
    for v in [0, Rational(1, 11), Rational(1, 4)]:
        first = [x.subs(t, v) for x in (u, r, j, q)]
        u1, r1, j1, q1 = first
        U, R, J, Q = paid.subs(t, v)
        for donor, load, remaining in (
            (1 + R + Q, u1, competent),
            (U, r1 + j1, surface),
            (J, q1, internal),
        ):
            ratio = retention(amount=2, base=1, extra=load) / 2
            assert donor * ratio == remaining
        # No internalization and no internal pool reduce to the two-state expression.
        two = operator(u1, r1, 0, q1).inv() * opening
        assert two[1] == single(prior=0, entry=u1 / DT, recovery=r1 / DT, dt=DT)
        assert two[2] == 0


def test_after_withdrawal_one_surface_or_internal_measurement_beats_competence_alone():
    t = Symbol("t", nonnegative=True)
    # Same preparation, second step at zero ligand. Both ligand-driven exits vanish.
    competent, surface, internal = (
        operator(0, (1 - t) / 10, 0, t).inv() * (Matrix([100, 10, 1]) / 111)
    ).applyfunc(cancel)
    assert cancel(surface - 100 / (111 * (11 - t))) == cancel(internal - 1 / (111 * (1 + t))) == 0
    assert cancel(competent + surface + internal) == 1
    assert cancel(11 - 100 / (111 * surface)) == cancel(1 / (111 * internal) - 1) == t
    derivative = factor(competent.diff(t))
    assert solve(derivative, t) == [Rational(1, 11)]
    assert derivative.subs(t, 0) > 0 and derivative.subs(t, Rational(1, 4)) < 0
    assert competent.subs(t, Rational(1, 11)) == Rational(1211, 1332)
    for x, y in [(0, Rational(7, 37)), (Rational(1, 21), Rational(11, 81))]:
        assert 0 <= x < Rational(1, 11) < y <= Rational(1, 4)
        assert competent.subs(t, x) == competent.subs(t, y)
        assert surface.subs(t, x) < surface.subs(t, y) and internal.subs(t, x) > internal.subs(t, y)
    assert competent.subs(t, 0) == Rational(10, 11)
