"""Exact transfer in a closed synthetic pair of phases. Amounts are in µmol."""

import json
from fractions import Fraction as F
from pathlib import Path

import pytest
from sympy import Rational, cancel, symbols

from nsforge.application.derive import derive
from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.domain.value_objects import MathContext
from nsforge.infrastructure.linear_inference import infer
from nsforge.infrastructure.sympy_engine import SymPyEngine

EXAMPLES = Path(__file__).parents[1] / "examples"
TASK = json.loads((EXAMPLES / "infer" / "phase-window.json").read_text())


@pytest.fixture(scope="module")
def transfer():
    task = json.loads((EXAMPLES / "formal" / "phase-transfer.json").read_text())
    result = derive(task)
    assert result["verification_status"] == "verified"
    engine = SymPyEngine()
    context = MathContext(assumptions={key: {} for key in task["given"]})
    rhs = engine.parse(result["derived_expression"].split("=")[1], context)

    def evaluate(A, B, a, b):
        values = {"donor": A, "receiver": B, "forward": a, "reverse": b}
        return engine.substitute(rhs, values).sympy_expr

    return evaluate


def equality(key, value):
    return {"terms": {key: str(value.denominator)}, "op": "=", "rhs": str(value.numerator)}


def test_one_transfer_leaves_two_sides_of_the_strict_threshold(transfer):
    assert (
        canonical_sha256(TASK) == "5a43e472aa6f6e3097d203155a48408d57aa14699912be88f6d71e39d0f444bd"
    )
    result = infer(TASK)
    assert result["claim_status"] == "underdetermined"
    for side in ("claim", "negation"):
        row = {k: F(v) for k, v in result["witnesses"][side].items()}
        alpha, beta, j2 = row["alpha"], row["beta"], row["nextTransfer"]
        assert alpha == F(1, 4) and 1 <= 12 * beta <= 5
        assert (2 * j2 > 1) == (side == "claim")
        r = 1 - alpha - beta
        assert j2 == r and F(1, 3) <= r <= F(2, 3)
        a, b = Rational(alpha / r), Rational(beta / r)
        assert transfer(4, 0, a, b) == 1 and transfer(3, 1, a, b) == j2

    for j2, status in [
        (F(1, 4), "inconsistent"),
        (F(1, 3), "refuted"),
        (F(1, 2), "refuted"),
        (F(2, 3), "supported"),
        (F(3, 4), "inconsistent"),
    ]:
        rows = TASK["constraints"] | {"observed": equality("nextTransfer", j2)}
        assert infer({**TASK, "constraints": rows})["claim_status"] == status
        if status != "inconsistent":
            unique = equality("beta", F(3, 4) - j2)
            assert infer({"constraints": rows, "claim": unique})["claim_status"] == "supported"


def test_recovered_exchange_and_partition_predict_a_held_out_reverse_start(transfer):
    # V=1/2 L, W=1/4 L, f=1/2 and h=1 s are independently fixed.
    for j2, q, k, target in [
        (F(2, 3), F(45, 2), 12, 3),
        (F(1, 2), 30, 4, 2),
        (F(1, 3), 45, F(12, 5), F(3, 2)),
    ]:
        r = j2  # ratio J2/J1 with J1=1 µmol
        a, b = Rational(F(1, 4) / r), Rational((F(3, 4) - j2) / r)
        assert 60 * a == q and 4 * a / b == k
        assert 4 * a / (a + b) == target
        assert transfer(0, 4, a, b) == -4 * (F(3, 4) - j2)


def test_distance_contracts_only_under_fixed_closed_conditions(transfer):
    A, B, a, b = symbols("A B a b", positive=True)
    j = transfer(A, B, a, b)
    equilibrium = (A + B) * a / (a + b)
    assert cancel(B + j - equilibrium - (B - equilibrium) / (1 + a + b)) == 0
    assert cancel(transfer(A - j, B + j, a, b) - j / (1 + a + b)) == 0
    assert cancel(A - j) == cancel((A + b * (A + B)) / (1 + a + b))
    assert cancel(B + j) == cancel((B + a * (A + B)) / (1 + a + b))
    for start in (0, 2, 4):
        for h, ratio in [(1, Rational(1, 2)), (Rational(1, 4), Rational(4, 5))]:
            oil = start
            for step in range(1, 5):
                move = transfer(4 - oil, oil, Rational(1, 2) * h, Rational(1, 2) * h)
                assert -oil <= move <= 4 - oil
                oil += move
                assert oil == 2 + (start - 2) * ratio**step
    assert 2 * (1 - Rational(4, 5) ** 4) != 1  # four smaller steps vs one second
    for scale in (1, 2, 3):
        assert transfer(2, 2, scale, scale) == 0  # equilibrium gives no ratio of transfers
    assert transfer(2, 2, 0, Rational(1, 2)) == Rational(-2, 3)  # f=0 permits reverse transfer
    assert transfer(4, 0, 0, 0) == 0  # Q=0 freezes even an off-equilibrium state


def test_volume_and_unbound_fraction_are_independent_inputs(transfer):
    A, B, Q, K, V, W, f, h, s = symbols("A B Q K V W f h s", positive=True)

    def movement(water, oil, q, k, v, w, neutral):
        d = q * h / 60  # L/min times seconds
        return transfer(water, oil, d * neutral / v, d / (k * w))

    j = movement(A, B, Q, K, V, W, f)
    assert cancel(movement(s * A, s * B, s * Q, K, s * V, s * W, f) - s * j) == 0
    assert cancel(movement(A, B, Q, s * K, V, W / s, f) - j) == 0
    assert cancel(movement(A, B, s * Q, s * K, V, W, f / s) - j) == 0  # provided f/s <= 1
    assert cancel(j.subs({Q: 30, K: 4, f: Rational(1, 2)}) - j.subs({Q: 15, K: 2, f: 1})) == 0
    # At W=0 even a zero polynomial residual cannot validate an opening oil
    # inventory. At Q=0 as well, the residual cannot enforce zero movement.
    candidate = symbols("candidate", real=True)
    residual = V * K * W * candidate - Q * h / 60 * (
        f * K * W * (A - candidate) - V * (B + candidate)
    )
    assert cancel(residual.subs(candidate, j)) == 0
    assert residual.subs({W: 0, B: 0}) == Q * h * V * candidate / 60
    assert residual.subs({W: 0, Q: 0}) == 0
    assert residual.subs({W: 0, candidate: -B}) == 0  # illicit B>0 in an absent phase
