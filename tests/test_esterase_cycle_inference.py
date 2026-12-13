"""Synthetic closed esterase preparation. Five inventories and seven transfers, all in µmol."""

import json
from fractions import Fraction as F
from pathlib import Path

import pytest
from sympy import Matrix, Rational, Symbol, cancel, exp, log, sqrt

from nsforge.application.derive import derive
from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.domain.value_objects import MathContext
from nsforge.infrastructure.linear_inference import infer
from nsforge.infrastructure.sympy_engine import SymPyEngine

EXAMPLES = Path(__file__).parents[1] / "examples"
TASK = json.loads((EXAMPLES / "infer" / "esterase-cycle.json").read_text())
FLOW = (
    "offFirst",
    "convertFirst",
    "restoreFirst",
    "capture",
    "offLast",
    "convertLast",
    "restoreLast",
)
END = (F(113, 128), F(7, 8), 1, F(15, 128), F(1, 8))


def replay(flows, modified=0):
    d, c, h, b, u, v, r = flows
    assert min(flows) >= 0

    def half(state, off, convert, restore):
        E, N, C, M, P = state
        assert off + convert <= C and restore <= M
        return E + off + restore, N + off, C - off - convert, M - restore + convert, P + convert

    start = (1, 1, 1, modified, modified)
    E, N, C, M, P = first = half(start, d, c, h)
    assert b <= min(E, N)
    middle = E - b, N - b, C + b, M, P
    end = half(middle, u, v, r)
    for e, n, x, m, p in (first, middle, end):
        assert min(e, n, x, m, p) >= 0 and e + x + m == n + x + p == 2 + modified
    return first, middle, end


def observe(keys, value, op="="):
    return {
        "terms": {k: str(value.denominator) for k in keys},
        "op": op,
        "rhs": str(value.numerator),
    }


def test_linear_inventory_and_intermediate_observations():
    assert (
        canonical_sha256(TASK) == "2fd4dc1f74782190a30e1aea39033c1c52b0e3c4bfa95a141082a4d826705fe3"
    )
    rows = TASK["constraints"]
    balances = ("complex", "converted", "recovery", "freeParent", "available")
    matrix = Matrix([[int(rows[k]["terms"].get(key, 0)) for key in FLOW] for k in balances])
    # Restore the unspecialized total recovery row before taking the endpoint rank.
    # The JSON already used the empty modified pool to remove the first term.
    matrix[balances.index("recovery"), FLOW.index("restoreFirst")] = 128
    assert matrix.rank() == 3
    assert matrix.col_join(Matrix([[0, 0, 1, 0, 0, 0, 0]])).rank() == 4
    for extra in ({}, {"early": observe(FLOW[:2], F(1, 5))}):
        result = infer({**TASK, "constraints": rows | extra})
        assert result["claim_status"] == "underdetermined"
        for side in ("claim", "negation"):
            values = tuple(F(result["witnesses"][side][k]) for k in FLOW)
            assert replay(values)[2] == END
            early, late = sum(values[:2]), sum(values[4:6])
            assert F(1, 5) <= early <= F(1, 4) and F(1, 4) <= late <= F(1, 3)
            assert (2 * values[3] > 1) == (side == "claim")
            if extra and side == "claim":
                # No common survival fraction could produce this linear witness.
                assert (1 - early) * (1 + late) != 1
    for bound, op in ((F(9, 20), ">="), (F(7, 12), "<=")):
        assert (
            infer({**TASK, "claim": observe(["capture"], bound, op)})["claim_status"] == "supported"
        )
    for b, status in [
        (F(2, 5), "inconsistent"),
        (F(9, 20), "refuted"),
        (F(1, 2), "refuted"),
        (F(7, 12), "supported"),
        (F(3, 5), "inconsistent"),
    ]:
        for keys, measurement in [(["capture"], b), (["offFirst", "offLast"], b - F(1, 8))]:
            observed = rows | {"measured": observe(keys, measurement)}
            assert infer({**TASK, "constraints": observed})["claim_status"] == status


@pytest.fixture(scope="module")
def capture():
    task = json.loads((EXAMPLES / "formal" / "heme-competition.json").read_text())
    report = derive(task)
    assert report["verification_status"] == "verified"
    engine = SymPyEngine()
    context = MathContext(assumptions={key: {} for key in task["given"]})
    rhs = engine.parse(report["derived_expression"].split("=")[1], context)

    def bound(E, N, kon):
        volume, dt = 1, F(1, 4)  # L and seconds
        sites, total = Rational(E) / (1000 * volume), Rational(N) / (1000 * volume)  # mmol/L
        g = 1000 * Rational(kon) * Rational(dt) / 60  # L/mmol
        root = sqrt(1 + 2 * g * (sites + total) + g * g * (sites - total) ** 2)
        assert root >= 1
        values = {"sites": sites, "total": total, "g": g, "discroot": root}
        return 1000 * volume * engine.substitute(rhs, values).sympy_expr

    return bound


def family(q, modified=0, gamma=None):
    beta = q / (8 * (1 + q))
    alpha = 1 - q - beta
    if gamma is None:
        gamma = 1 / (128 * beta)
    b = 1 / q - q
    h = gamma * modified
    first_free = 1 + alpha
    kon = 240 * b / ((first_free + h - b) * (first_free - b))
    return (alpha, beta, h, b, alpha / q, beta / q, gamma * (modified - h + beta)), kon, gamma


def test_two_equal_rate_halves_still_allow_opposite_capture_decisions(capture):
    q = Symbol("q", positive=True)
    # Final complex q(q+B)=1 and total conversion β(1+1/q)=1/8.
    b = 1 / q - q
    beta = q / (8 * (1 + q))
    assert cancel(q * (q + b)) == 1 and cancel(beta * (1 + 1 / q)) == Rational(1, 8)
    assert cancel(8 * beta / (1 - 8 * beta)) == q and b.diff(q).is_negative

    for survival, expected in [(F(3, 4), F(7, 12)), (F(4, 5), F(9, 20)), (F(7, 9), F(32, 63))]:
        flows, kon, gamma = family(survival)
        first, middle, end = replay(flows)
        alpha, beta, _, amount, off, converted, restored = flows
        assert end == END and amount == expected
        assert first[2] == survival and middle[2] == 1 / survival
        assert (off, converted, restored) == (
            alpha * middle[2],
            beta * middle[2],
            gamma * middle[3],
        )
        assert capture(*first[:2], kon) == amount
        assert 0 < kon < 1000
        # Half-step = 1/480 min. Trapezoidal upper bound on integral of 1/x.
        assert exp(log(Rational(survival))) == survival
        assert exp(log(1 - Rational(gamma))) == 1 - gamma
        for share in (alpha, beta):
            assert 0 < 480 * share * (1 + 1 / survival) / 2 < 120
        assert 0 < 480 * gamma / (1 - gamma) < 120
        pins = {k + "Paid": observe([k], v) for k, v in zip(FLOW, flows, strict=True)}
        result = infer({**TASK, "constraints": TASK["constraints"] | pins})
        assert result["claim_status"] == ("supported" if amount > F(1, 2) else "refuted")
    assert capture(0, 1, 1) == capture(1, 0, 1) == capture(1, 1, 0) == 0


def test_reassigned_off_steps_conserve_both_inventories_but_break_kinetics(capture):
    flows, kon, _ = family(F(7, 9))
    d, c, h, b, u, v, r = flows
    delta = F(1, 144)
    changed = d + delta, c, h, b, u - delta, v, r
    pins = {k + "Paid": observe([k], x) for k, x in zip(FLOW, changed, strict=True)}
    assert infer({**TASK, "constraints": TASK["constraints"] | pins})["claim_status"] == "supported"
    first, middle, end = replay(changed)
    assert end == END and first[2] * middle[2] != 1
    assert (d + delta) * v - (u - delta) * c == delta / 8
    corrected = capture(*first[:2], kon)
    residual = b - kon * middle[0] * middle[1] / 240
    assert 0 < corrected - b <= abs(residual)


def test_a_nonempty_modified_pool_permits_seven_positive_transfers(capture):
    # Separate preparation outside the JSON's r₁=0 assumption.
    start = F(40, 2807)
    ends = []
    for q, gamma in [(F(3, 4), F(1, 6)), (F(4, 5), F(13, 80))]:
        flows, kon, _ = family(q, start, gamma)
        first, _, end = replay(flows, start)
        assert min(flows) > 0 and 0 < kon < 1000
        assert capture(*first[:2], kon) == flows[3]
        ends.append(end)
    assert ends[0] == ends[1]
