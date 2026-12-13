"""One synthetic channel step. Amounts in µmol, rates constant within each preparation."""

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
LOW, TIE, HIGH = Rational(1, 16), Rational(3, 32), Rational(1, 8)


@pytest.fixture
def spec():
    task = json.loads((EXAMPLES / "infer" / "sodium-cycle.json").read_text())
    digest = "c416a6e750c607dc236b58242cbb571689da46560ba162236502fc661f3a3b9e"
    assert canonical_sha256(task) == digest
    return task


def test_zero_net_in_each_conformation_does_not_determine_total_release(spec):
    result = infer(spec)
    assert result["claim_status"] == "underdetermined"
    for side in ("claim", "negation"):
        point = result["witnesses"][side]
        t = F(point["releaseR"])
        assert LOW <= t <= HIGH
        assert all(F(point[key]) == t for key in ("bindR", "bindH", "releaseH"))
        assert (2 * t > F(3, 16)) == (side == "claim")
    for n, status in [
        (1, "inconsistent"),
        (2, "refuted"),
        (3, "refuted"),
        (4, "supported"),
        (5, "inconsistent"),
    ]:
        pin = {"terms": {"releaseH": "32"}, "op": "=", "rhs": str(n)}
        rows = spec["constraints"] | {"measured": pin}
        assert infer({**spec, "constraints": rows})["claim_status"] == status
        if n == 3:
            equal = {**spec["claim"], "op": "="}
            assert infer({"constraints": rows, "claim": equal})["claim_status"] == "supported"


def expression(name):
    task = json.loads((EXAMPLES / "formal" / f"{name}.json").read_text())
    report = derive(task)
    assert report["verification_status"] == "verified"
    engine = SymPyEngine()
    context = MathContext(assumptions={key: {} for key in task["given"]})
    parsed = engine.parse(report["derived_expression"].split("=")[1], context)

    def evaluate(**values):
        return engine.substitute(parsed, values).sympy_expr

    return evaluate


def test_gate_directions_on_free_and_bound_chains_have_separate_donor_bounds():
    transfer = expression("phase-transfer")
    tau = Rational(1, 4)
    for dt in (0, tau, 2):
        for target in (0, Rational(1, 2), Rational(2, 3), 1):
            for r, h in [(0, 0), (1, 0), (0, 1), (tau, tau), (1, tau)]:
                forward, reverse = target * dt / tau, (1 - target) * dt / tau
                net = transfer(donor=r, receiver=h, forward=forward, reverse=reverse)
                to_h = r * target * dt / (tau + dt)
                to_r = h * (1 - target) * dt / (tau + dt)
                assert 0 <= to_h <= r and 0 <= to_r <= h
                assert net == to_h - to_r and -h <= net <= r
                assert (r - net, h + net) == (r - to_h + to_r, h - to_r + to_h)
                if r == h == dt == tau and target == Rational(1, 2):
                    assert to_h == to_r == LOW and net == 0


@pytest.fixture(scope="module")
def moved():
    # Borrow only the saturable-pass rational identity. The load and drive here
    # are dimensionless, not masses. The resulting fraction scales a donor in µmol.
    ratio = expression("saturable-pass")

    def apply(amount, drive, load=1):
        return amount * ratio(available=1, load=load, drive=drive)

    return apply


def test_rebinding_uses_both_available_site_pools_and_one_shared_drug_donor(moved):
    for free, bound, off, drug, k in [
        ((0, 0), (0, 0), (0, 0), 1, 3),
        ((2, 3), (0, 0), (0, 0), 0, 3),
        ((1, 2), (2, 1), (0, 1), 0, 0),
        ((0, 0), (1, 2), (2, 3), 0, 1),
        ((2, 3), (1, 2), (1, 2), 1, 20),
    ]:
        free = [Rational(v, 5) for v in free]
        bound = [Rational(v, 5) for v in bound]
        drug = Rational(drug, 5)
        releases = [moved(b, u) for b, u in zip(bound, off, strict=True)]
        available = [a + r for a, r in zip(free, releases, strict=True)]
        shared = drug + sum(releases)
        total = sum(available)
        binds = [moved(a, k * shared, 1 + k * total) for a in available]
        assert all(0 <= r <= b for r, b in zip(releases, bound, strict=True))
        assert all(0 <= v <= a for v, a in zip(binds, available, strict=True))
        assert 0 <= sum(binds) == moved(shared, k * total, 1 + k * shared) <= shared
        closing = sum(bound) - sum(releases) + sum(binds)
        assert closing + shared - sum(binds) == drug + sum(bound)
        assert closing + total - sum(binds) == sum(free) + sum(bound)
        if k == 20:
            # Reusing the entire drug stock separately for each pathway overspends it.
            assert sum(moved(a, k * shared, 1 + k * a) for a in available) > shared


def test_matched_drug_free_preparation_strictly_orders_the_hidden_release(moved):
    t, off, on = (Symbol(key, positive=True) for key in ("t", "off", "on"))
    dt, charged, volume = Rational(1, 4), Rational(1, 2), Rational(1, 100)
    site = Rational(1, 4)
    release = moved(site, off * dt)
    [off_rate] = solve(release - t, off)
    assert cancel(off_rate - 4 * t / (site - t)) == 0
    k = on * dt * charged / volume
    available = site + t

    def bind(drug):
        return moved(available, k * (drug + 2 * t), 1 + k * 2 * available)

    [on_rate] = solve(bind(1) - t, on)
    assert cancel(on_rate - Rational(2, 25) * t / (site - 2 * t**2)) == 0
    assert site - HIGH > 0 and site - 2 * HIGH**2 > 0
    assert cancel(bind(1).subs(on, on_rate) - t) == 0
    second = cancel(bind(0).subs(on, on_rate) - t)
    denominator = 1 + 2 * t + 8 * t**2
    assert cancel(second + t / denominator) == 0
    assert cancel(second.diff(t) * denominator**2) == 8 * t**2 - 1
    assert 8 * HIGH**2 < 1
    for v, expected, off_value, on_value in [
        (LOW, -Rational(2, 37), Rational(4, 3), Rational(16, 775)),
        (TIE, -Rational(12, 161), Rational(12, 5), Rational(96, 2975)),
        (HIGH, -Rational(1, 11), 4, Rational(8, 175)),
    ]:
        assert off_rate.subs(t, v) == off_value
        assert on_rate.subs(t, v) == on_value
        assert release.subs(off, off_rate.subs(t, v)) == v
        assert second.subs(t, v) == expected
        roots = solve(second - expected, t)
        assert [r for r in roots if LOW <= r <= HIGH] == [v]
