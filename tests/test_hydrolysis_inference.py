"""Synthetic reaction pool. Inventories and interval transfers in µmol, loads dimensionless."""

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
PATHS = ("hofmann", "other", "hydrolysis", "acrylateExit", "alcoholExit")


@pytest.fixture
def spec():
    task = json.loads((EXAMPLES / "infer" / "hydrolysis.json").read_text())
    digest = "57b1a02d53cc97170d2c97e4675e4e95e41b1d81b50b9de2376cbd619030db7d"
    assert canonical_sha256(task) == digest
    return task


def bound(key, value, op="="):
    return {"terms": {key: str(value.denominator)}, "op": op, "rhs": str(value.numerator)}


def replay(point):
    h, n, j, x, y = (F(point[key]) for key in PATHS)
    assert min(h, n, j, x, y) >= 0
    assert (12 - h - n, h - j - x, j - y, h + x + y) == (4, 1, 1, 6)
    assert (h, n, x, y) == (4, 4, 3 - j, j - 1)
    return j, x, y


def test_four_endpoints_and_structural_units_leave_secondary_exit_order_open(spec):
    # Two units per parent, including the parent removed by the unspecified exit.
    units = {"terms": {"other": "2"}, "op": "=", "rhs": str(2 * 12 - (2 * 4 + 1 + 1 + 6))}
    for extra in ({}, {"structuralUnits": units}):
        result = infer({**spec, "constraints": spec["constraints"] | extra})
        assert result["claim_status"] == "underdetermined"
        for side in ("claim", "negation"):
            j, x, y = replay(result["witnesses"][side])
            assert (x > y) == (j < 2) == (side == "claim")
    for goal in (
        bound("hofmann", 4),
        bound("other", 4),
        bound("hydrolysis", 1, ">="),
        bound("hydrolysis", 3, "<="),
    ):
        assert infer({**spec, "claim": goal})["claim_status"] == "supported"


@pytest.mark.parametrize(
    ("j", "status"),
    [
        (0, "inconsistent"),
        (1, "supported"),
        (F(3, 2), "supported"),
        (2, "refuted"),
        (F(5, 2), "refuted"),
        (3, "refuted"),
        (4, "inconsistent"),
    ],
)
def test_extra_measurement_and_strict_tie(spec, j, status):
    rows = spec["constraints"]
    measured = rows | {"measured": bound("hydrolysis", j)}
    result = infer({**spec, "constraints": measured})
    assert result["claim_status"] == status
    if status == "inconsistent":
        assert not result["witnesses"]
        return
    side = "claim" if j < 2 else "negation"
    assert replay(result["witnesses"][side]) == (j, 3 - j, j - 1)
    if j == 2:
        weak = {**spec["claim"], "op": ">="}
        assert infer({"constraints": measured, "claim": weak})["claim_status"] == "supported"
    for key, amount in [("acrylateExit", 3 - j), ("alcoholExit", j - 1)]:
        extra = rows | {"measured": bound(key, amount)}
        assert (
            infer({"constraints": extra, "claim": bound("hydrolysis", j)})["claim_status"]
            == "supported"
        )


def test_second_alcohol_reading_recovers_load_and_detects_reassigned_transfers(spec):
    task = json.loads((EXAMPLES / "formal" / "intermediate-hydrolysis.json").read_text())
    report = derive(task)
    assert report["verification_status"] == "verified"
    engine = SymPyEngine()
    context = MathContext(assumptions={key: {} for key in task["given"]})
    rhs = engine.parse(report["derived_expression"].split("=")[1], context)

    def step(opening, loads):
        parent, acrylate, alcohol, product = opening  # No additional parent in either window.
        h, n, e, x, y = loads
        values = {
            "parent": parent,
            "acrylate": acrylate,
            "hofmann": h,
            "other": n,
            "esterase": e,
            "secondary": x,
        }
        moved = engine.substitute(rhs, values).sympy_expr
        p = Rational(parent) / (1 + h + n)
        a = (acrylate + h * p) / (1 + e + x)
        b = (alcohol + moved) / (1 + y)
        assert moved == a * e
        formed = product + h * p + x * a + y * b
        assert 2 * parent + acrylate + alcohol + product == 2 * (p + n * p) + a + b + formed
        return (p, a, b, formed), (h * p, n * p, moved, x * a, y * b)

    first = []
    for e, b2 in [(Rational(3, 2), F(5, 4)), (Rational(5, 2), F(59, 60))]:
        loads = (1, 1, e, 3 - e, e - 1)
        closing, flows = step((Rational(12), 0, 0, 0), loads)
        assert closing == (4, 1, 1, 6)
        assert all(v > 0 for v in flows)
        first.append((loads, flows))
        assert step((0, 0, 0, 0), loads) == ((0, 0, 0, 0), (0,) * 5)
        second, _ = step(closing, loads)
        assert second[:3] == (Rational(4, 3), Rational(7, 12), b2)
        assert b2 - F(7, 12) == 1 / e
        # At fixed loads e=J1/A1 and y=Y1/B1. A1=B1=1 µmol here.
        # Clear denominators in A2*J1 - B2*Y1 = B2 - 1 (numerical amounts in µmol).
        scale = 12 * b2.denominator
        observation = {
            "terms": {"hydrolysis": str(7 * scale // 12), "alcoholExit": str(-scale * b2)},
            "op": "=",
            "rhs": str(scale * (b2 - 1)),
        }
        rows = spec["constraints"] | {"nextAlcohol": observation}
        for key, v in zip(PATHS, flows, strict=True):
            assert (
                infer({"constraints": rows, "claim": bound(key, F(v))})["claim_status"]
                == "supported"
            )

    # Apply the first loads to the second candidate's reported transfers at the same endpoint.
    for (_, flows), expected in zip(first, [(0,) * 5, (0, 0, 1, -1, 1)], strict=True):
        donors = (4, 4, 1, 1, 1)
        residuals = tuple(v - k * d for v, k, d in zip(flows, first[0][0], donors, strict=True))
        assert residuals == expected
