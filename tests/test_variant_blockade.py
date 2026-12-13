"""Two disjoint blocking labels on three synthetic preparations, in g Hb equivalent."""

import json
from fractions import Fraction as F
from pathlib import Path

from sympy import Rational, Symbol, simplify

from nsforge.application.derive import derive
from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.domain.value_objects import MathContext
from nsforge.infrastructure.linear_inference import infer
from nsforge.infrastructure.sympy_engine import SymPyEngine

EXAMPLES = Path(__file__).parents[1] / "examples"
LABELS = ("adult", "fetal", "soluble")
HALF = F(1, 2)


def example():
    return json.loads((EXAMPLES / "infer" / "variant-blockade.json").read_text())


def constraint(keys, amount, op="="):
    return {
        "terms": {k: str(amount.denominator) for k in keys},
        "op": op,
        "rhs": str(amount.numerator),
    }


def panel(blocked, co, met):
    spec = example()
    rows = spec["constraints"]
    for label, b in zip(LABELS, blocked, strict=True):
        rows[label + "Blocked"] = constraint((label + "CO", label + "Met"), b)
    for mark, total in (("CO", co), ("Met", met)):
        rows["all" + mark] = constraint([label + mark for label in LABELS], total)
    return spec


def replay(point, blocked, co, met):
    c, m = (tuple(F(point[label + mark]) for label in LABELS) for mark in ("CO", "Met"))
    assert min(*c, *m) >= 0 and sum(c) == co and sum(m) == met
    assert tuple(x + y for x, y in zip(c, m, strict=True)) == blocked
    return c


def test_one_observation_resolves_the_two_active_rows():
    spec = example()
    assert (
        canonical_sha256(spec) == "3bf5c2d93e8cd0ae066e41099d4bd2f001308782350c3304648e082ec2080f72"
    )
    result = infer(spec)
    assert result["claim_status"] == "underdetermined"
    assert set(result["witnesses"]) == {"claim", "negation"}
    for side, point in result["witnesses"].items():
        c = replay(point, (HALF, HALF, 0), HALF, HALF)
        assert (c[0] > F(1, 4)) == (side == "claim")
    for x, status in (
        (0, "refuted"),
        (F(1, 4), "refuted"),
        (HALF, "supported"),
        (F(3, 4), "inconsistent"),
    ):
        # Independent Met in the second row equals CO in the first for these margins.
        rows = spec["constraints"] | {"observed": constraint(["fetalMet"], x)}
        answer = infer({**spec, "constraints": rows})
        assert answer["claim_status"] == status
        if status != "inconsistent":
            (w,) = answer["witnesses"].values()
            assert replay(w, (HALF, HALF, 0), HALF, HALF) == (x, HALF - x, 0)


def test_frechet_bounds_are_attainable_individually_including_zero_blockade():
    for blocked, co in [
        ((HALF, HALF, 0), HALF),
        ((F(3, 4), HALF, F(1, 4)), 1),
        ((0, 0, 0), 0),
        ((0, 1, 0), 0),
        ((0, 1, 0), 1),
    ]:
        total = sum(blocked)
        met = total - co
        spec = panel(blocked, co, met)
        for i, (label, b) in enumerate(zip(LABELS, blocked, strict=True)):
            lo, hi = max(0, co + b - total), min(co, b)
            if total:
                # Normalize the selected row versus its complement only when defined.
                p, q = F(co, total), F(b, total)
                assert (F(lo, total), F(hi, total)) == (max(0, p + q - 1), min(p, q))
            else:
                assert lo == hi == 0
            for endpoint, op in ((lo, ">="), (hi, "<=")):
                claim = constraint([label + "CO"], endpoint, op)
                assert infer({**spec, "claim": claim})["claim_status"] == "supported"
                strict = infer({**spec, "claim": {**claim, "op": op[0]}})
                assert strict["claim_status"] == ("refuted" if lo == hi else "underdetermined")
                x = replay(strict["witnesses"]["negation"], blocked, co, met)
                assert x[i] == endpoint


def test_third_positive_row_requires_another_independent_observation():
    spec = panel((F(3, 4), HALF, F(1, 4)), 1, HALF)
    rows = spec["constraints"]
    rows["firstRead"] = constraint(["adultCO"], HALF)
    spec["claim"] = constraint(["solubleCO"], F(1, 8))
    assert infer(spec)["claim_status"] == "underdetermined"
    rows["secondRead"] = constraint(["fetalCO"], F(3, 8))
    assert infer(spec)["claim_status"] == "supported"
    # Each upper endpoint is attainable on its own. Their joint sum exceeds all CO.
    rows["firstRead"] = constraint(["adultCO"], F(3, 4))
    rows["secondRead"] = constraint(["fetalCO"], HALF)
    assert infer(spec)["claim_status"] == "inconsistent"
    for invalid in (
        panel((HALF, HALF, 0), HALF, F(1, 4)),
        panel((HALF, HALF, 0), 2, -1),
        panel((-HALF, 1, HALF), HALF, HALF),
    ):
        assert infer(invalid)["claim_status"] == "inconsistent"


def test_fixed_functional_capacity_hides_label_allocation_at_every_pressure():
    task = json.loads((EXAMPLES / "formal" / "variant-oxygen.json").read_text())
    report = derive(task)
    assert report["verification_status"] == "verified"
    engine = SymPyEngine()
    context = MathContext(assumptions={key: {} for key in task["given"]})
    expr = engine.parse(report["derived_expression"].split("=")[1], context)
    p = Symbol("p", nonnegative=True)
    totals = []
    for x in (0, HALF):
        spec = example()
        spec["constraints"]["measured"] = constraint(["adultCO"], x)
        (point,) = infer(spec)["witnesses"].values()
        # One g per row. Convert only the remaining functional mass to mL O2 STPD.
        functional = [1 - F(point[k + "CO"]) - F(point[k + "Met"]) for k in LABELS]
        assert functional == [HALF, HALF, 1]
        values = {
            k: Rational(m) * factor
            for k, m, factor in zip(
                LABELS, functional, (Rational(5, 4), Rational(4, 3), Rational(6, 5)), strict=True
            )
        }
        values.update(
            pressure=p,
            volume=100,
            solubility=Rational(1, 40000),
            sat_a=p / (p + 32),
            sat_f=p / (p + 16),
            sat_s=p / (p + 48),
        )
        totals.append(engine.substitute(expr, values).sympy_expr)
    assert totals[0].has(p) and simplify(totals[0] - totals[1]) == 0
