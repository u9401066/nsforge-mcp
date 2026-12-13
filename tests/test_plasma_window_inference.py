"""Two ordered exchanges of one passive solute. All inventories in mmol."""

import json
from fractions import Fraction as F
from pathlib import Path

import pytest
from sympy import Rational

from nsforge.application.derive import derive
from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.domain.value_objects import MathContext
from nsforge.infrastructure.linear_inference import infer
from nsforge.infrastructure.sympy_engine import SymPyEngine

EXAMPLES = Path(__file__).parents[1] / "examples"


@pytest.fixture
def spec():
    task = json.loads((EXAMPLES / "infer" / "plasma-window.json").read_text())
    assert (
        canonical_sha256(task) == "1557b89c91272260eec99f4de63a10a3c607b5922e2159b0c49353e994fd6bfe"
    )
    return task


def test_unobserved_prime_split_leaves_both_sides_of_the_strict_claim_possible(spec):
    result = infer(spec)
    assert result["claim_status"] == "underdetermined"
    for side in ("claim", "negation"):
        row = {key: F(value) for key, value in result["witnesses"][side].items()}
        t = row["back1"] - row["draw1"]
        assert 0 <= t <= 1 and (t > F(1, 2)) == (side == "claim")
        assert row == {
            "membrane": 2 + 3 * t,
            "placenta": 4 - 3 * t,
            "draw1": 1,
            "back1": 1 + t,
            "middle": 4 + t,
            "draw2": 1 + t / 4,
            "back2": 1 - 3 * t / 4,
            "closing": 4,
        }

    # Prove the whole interval and donor limits, including the mixed first chamber.
    for terms, low, high in [
        ({"middle": "1"}, 4, 5),
        ({"draw2": "4"}, 4, 5),
        ({"back2": "4"}, 1, 4),
        ({"back1": "1"}, 1, 2),
        ({"membrane": "1", "draw1": "1", "back1": "-1"}, 2, 4),
        ({"placenta": "1", "draw2": "1", "back2": "-1"}, 2, 4),
        ({"middle": "4", "draw2": "-4"}, 12, 15),
    ]:
        for op, rhs in [(">=", low), ("<=", high)]:
            claim = {"terms": terms, "op": op, "rhs": str(rhs)}
            assert infer({**spec, "claim": claim})["claim_status"] == "supported"


def test_one_intermediate_or_chamber_measurement_resolves_the_split(spec):
    for n, status in [
        (7, "inconsistent"),
        (8, "refuted"),
        (9, "refuted"),
        (10, "supported"),
        (11, "inconsistent"),
    ]:
        rows = spec["constraints"] | {
            "sample": {"terms": {"middle": "2"}, "op": "=", "rhs": str(n)}
        }
        assert infer({**spec, "constraints": rows})["claim_status"] == status
        if 8 <= n <= 10:
            claim = {"terms": {"membrane": "2"}, "op": "=", "rhs": str(3 * n - 20)}
            assert infer({"constraints": rows, "claim": claim})["claim_status"] == "supported"
    # With t=1/2, either measured final chamber amount is 3 mmol.
    first = {"membrane": "1", "draw1": "1", "back1": "-1"}
    second = {"placenta": "1", "draw2": "1", "back2": "-1"}
    for terms, value in [(first, 3), (second, 3), ({"membrane": "2"}, 7), ({"placenta": "2"}, 5)]:
        rows = spec["constraints"] | {"sample": {"terms": terms, "op": "=", "rhs": str(value)}}
        assert (
            infer({"constraints": rows, "claim": {**spec["claim"], "op": "="}})["claim_status"]
            == "supported"
        )
    total = {"terms": first | second, "op": "=", "rhs": "6"}
    assert (
        infer({**spec, "constraints": spec["constraints"] | {"combined": total}})["claim_status"]
        == "underdetermined"
    )


def expression(name):
    task = json.loads((EXAMPLES / "formal" / f"{name}.json").read_text())
    report = derive(task)
    assert report["verification_status"] == "verified" and task["metadata"]["output_unit"] == "mmol"
    engine = SymPyEngine()
    context = MathContext(assumptions={k: {} for k in task["given"]})
    parsed = engine.parse(report["derived_expression"].split("=")[1], context)

    def evaluate(**values):
        return engine.substitute(parsed, values).sympy_expr

    return evaluate


def test_updated_mobile_pool_is_required_even_when_the_total_closes():
    withdraw = expression("carrier-share")
    excess = expression("mixing-order")
    # Whole-blood litres. Positive uniform plasma fraction, including both parcels.
    fraction = Rational(1, 2)
    mobile, first, second, parcel = [Rational(ml, 1000) for ml in (200, 100, 200, 50)]
    assert [1000 * fraction * v for v in (mobile, first, second, parcel)] == [100, 50, 100, 25]

    def draw(stock, volume):
        return withdraw(stock=stock, fraction=fraction, volume=volume, draw=parcel)

    for t in (Rational(0), Rational(1, 2), Rational(1)):
        x, m, y = 4, 2 + 3 * t, 4 - 3 * t
        w = draw(x, mobile)
        r = draw(m + w, first + parcel)
        assert r - draw(m, first) == excess(
            volume=first, draw=parcel, inlet=parcel, opening=m / first, incoming=w / parcel
        )
        middle = x - w + r
        v, u = draw(middle, mobile), draw(y, second)
        assert draw(y + v, second + parcel) - u == excess(
            volume=second, draw=parcel, inlet=parcel, opening=y / second, incoming=v / parcel
        )
        assert (r - w, u - v) == (t, -t)
        assert (middle - v + u, m + w - r, y + v - u) == (x, 2 + 2 * t, 4 - 2 * t)
        stale = draw(x, mobile)
        wrong = (middle - stale + u, m + w - r, y + stale - u)
        assert wrong == (4 + t / 4, 2 + 2 * t, 4 - 2 * t - t / 4)
        assert sum(wrong) == x + m + y


def test_rejection_preserves_opening_amounts_gross_counters_and_receipt_eligibility():
    # Pure reference rule for two candidate postings. No effect on any external ledger.
    def accept(state, receipts):
        pools, gross, used = state
        candidate = list(pools)
        ids = set(used)
        for index, (key, outgoing, incoming) in enumerate(receipts, 1):
            available = candidate[index] + (outgoing if index == 1 else 0)
            if key in ids or not 0 <= outgoing <= candidate[0] or not 0 <= incoming <= available:
                return state
            candidate[0] += incoming - outgoing
            candidate[index] += outgoing - incoming
            ids.add(key)
        return tuple(candidate), gross + sum(v + w for _, v, w in receipts), frozenset(ids)

    for t in (F(0), F(1, 2), F(1)):
        opening = ((4, 2 + 3 * t, 4 - 3 * t), 0, frozenset())
        first = ("a", 1, 1 + t)
        second = ("b", 1 + t / 4, 1 - 3 * t / 4)
        # Draw-before-mixing cannot return more than the second opening pool.
        bad = ("b", second[1], opening[0][2] + F(1, 4))
        refused = accept(opening, (first, bad))
        assert refused == opening == accept(opening, (first, first))
        retried = accept(refused, (first, second))
        assert retried == accept(opening, (first, second))
        assert retried == ((4, 2 + 2 * t, 4 - 2 * t), 4 + t / 2, frozenset({"a", "b"}))
        assert accept(retried, (first, second)) == retried
