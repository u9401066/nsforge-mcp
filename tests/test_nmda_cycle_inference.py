"""Synthetic NMDA state fractions. Constant conditions and time in seconds."""

import json
from pathlib import Path

import pytest
from sympy import Matrix, Rational, Symbol, exp, log, simplify, solve

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

CASE = Path(__file__).parents[1] / "examples" / "infer" / "nmda-cycle.json"
DT = Rational(1, 4)
QUARTER, HALF = Rational(1, 4), Rational(1, 2)
OPENING = Matrix([HALF, HALF, 0, 0])  # closed, open, blocked-open, trapped-closed


def probabilities(a, b, seconds):
    total = a + b
    if total == 0:
        return 0, 0
    scale = (1 - exp(-total * seconds)) / total
    return simplify(a * scale), simplify(b * scale)


def rates(f, g, seconds):
    if seconds <= 0 or min(f, g) < 0 or f + g >= 1:
        raise ValueError("Need finite nonnegative rates and positive duration")
    if f + g == 0:
        return 0, 0
    scale = -log(1 - f - g) / (seconds * (f + g))
    return f * scale, g * scale


def cycle(opening, f, g):
    # Transition matrices act on columns. C<->O and T<->B run in parallel.
    p, q = probabilities(4 * log(2), 4 * log(2), DT / 2)
    assert p == q == QUARTER
    gate = Matrix([[1 - p, q, 0, 0], [p, 1 - q, 0, 0], [0, 0, 1 - q, p], [0, 0, q, 1 - p]])
    binding = Matrix([[1, 0, 0, 0], [0, 1 - f, g, 0], [0, f, 1 - g, 0], [0, 0, 0, 1]])
    middle = gate * opening
    bound = binding * middle
    end = gate * bound
    for state in (opening, middle, bound, end):
        assert sum(state) == 1 and min(state) >= 0
    net = bound[2] - middle[2]
    assert -middle[2] <= net <= middle[1]
    assert net == sum(end[2:]) - sum(opening[2:])
    return middle, bound, end, net


def test_two_held_steps_distinguish_reverse_probabilities_at_the_strict_boundary():
    spec = json.loads(CASE.read_text())
    assert (
        canonical_sha256(spec) == "e34dd62a59c1c3a17b5ae3c21d645c91a8c82fdca99811830213aa544458a76a"
    )
    result = infer(spec)
    assert result["claim_status"] == "underdetermined"
    points = [(QUARTER, 22, True), (Rational(2, 5), 19, False), (HALF, 17, False)]
    for side in ("claim", "negation"):
        witness = result["witnesses"][side]
        assert Rational(witness["forward"]) == QUARTER
        points.append(
            (Rational(witness["reverse"]), 256 * Rational(witness["net2"]), side == "claim")
        )
    for g, n, positive in points:
        f = QUARTER
        assert QUARTER <= g <= HALF
        a, b = rates(f, g, DT)
        assert probabilities(a, b, DT) == (f, g)
        middle, bound, first, net = cycle(OPENING, f, g)
        assert middle == OPENING and net == Rational(1, 8)
        assert first == Matrix([15, 13, 3, 1]) / 32
        assert first[1] - bound[1] == bound[2] - first[2] == Rational(1, 32)
        next_middle, _, second, z = cycle(first, f, g)
        assert next_middle[1:3] == [Rational(27, 64), Rational(5, 64)]
        assert 256 * z == n and bool(256 * z > 19) == positive
        assert sum(second[2:]) == net + z
        assert simplify((27 * f - 64 * z) / 5 - g) == 0
        pin = {"terms": {"net2": str(z.q)}, "op": "=", "rhs": str(z.p)}
        rows = spec["constraints"] | {"measured": pin}
        expected = "supported" if positive else "refuted"
        assert infer({**spec, "constraints": rows})["claim_status"] == expected
        claim = {"terms": {"reverse": str(g.q)}, "op": "=", "rhs": str(g.p)}
        assert infer({"constraints": rows, "claim": claim})["claim_status"] == "supported"
    for n in (16, 23):
        pin = {"terms": {"net2": "256"}, "op": "=", "rhs": str(n)}
        rows = spec["constraints"] | {"measured": pin}
        assert infer({**spec, "constraints": rows})["claim_status"] == "inconsistent"


def test_only_independent_open_and_blocked_populations_can_resolve_both_directions():
    f, g, z = (Symbol(k) for k in ("f", "g", "z"))
    design = Matrix([[HALF, 0], [27, -5]])
    assert design.det() != 0
    prediction = design * Matrix([f, g])
    assert solve([prediction[0] - Rational(1, 8), prediction[1] - 64 * z], [f, g]) == {
        f: QUARTER,
        g: (27 * QUARTER - 64 * z) / 5,
    }
    assert Matrix([[HALF, 0], [HALF, 0]]).rank() == 1
    # No finite rates give a probability sum of one at this positive duration.
    for x, y, t in [(HALF, HALF, DT), (1, 1, DT), (-QUARTER, HALF, DT), (0, HALF, 0)]:
        with pytest.raises(ValueError):
            rates(x, y, t)
    assert rates(0, 0, DT) == probabilities(0, 0, DT) == (0, 0)


def test_empty_donors_and_zero_free_concentration_preserve_the_single_site_pool():
    # The free concentration is clamped. Only O and B can exchange in the middle.
    f, g = probabilities(0, 4 * log(2), DT)
    assert f == 0 and g == HALF
    assert cycle(OPENING, f, g)[2] == OPENING
    trapped = Matrix([0, 0, 0, 1])
    middle, _, _, net = cycle(trapped, f, g)
    assert middle[2] == QUARTER and net == -QUARTER * g
    assert net != -g * trapped[3]
    # An unchanged endpoint can include paths with multiple transitions.
    # At equal rates each site jumps at rate a. Expected jumps exceed
    # the probability of switching sides, which counts only odd paths.
    a = 4 * log(2)
    p, q = probabilities(a, a, DT / 2)
    assert p * HALF - q * HALF == 0 and 0 < p < a * DT / 2


def test_moving_a_transfer_between_half_steps_hides_a_wrong_intermediate_state():
    middle, _, end, net = cycle(OPENING, QUARTER, QUARTER)
    error = Rational(1, 64)
    false_middle = middle + Matrix([-error, error, 0, 0])
    assert min(false_middle) >= 0 and sum(false_middle) == 1
    assert QUARTER * (false_middle[1] - false_middle[2]) != net
    # Keep z fixed and compensate the first transfer in the last gate.
    false_bound = false_middle + Matrix([0, -net, net, 0])
    u, v = Rational(1, 32) - error, -Rational(1, 32)
    assert false_bound + Matrix([-u, u, v, -v]) == end
    assert QUARTER * (false_bound[0] - false_bound[1]) != u
