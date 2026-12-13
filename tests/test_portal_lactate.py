"""Synthetic single-window portal routing. µmol/mL and mmol/L have the same numeric value."""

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


def spec():
    return json.loads((EXAMPLES / "infer" / "portal-lactate.json").read_text())


def formula(name):
    task = json.loads((EXAMPLES / "formal" / f"{name}.json").read_text())
    result = derive(task)
    assert result["verification_status"] == "verified"
    engine = SymPyEngine()
    context = MathContext(assumptions={key: {} for key in task["given"]})
    rhs = engine.parse(result["derived_expression"].split("=")[1], context)

    def evaluate(**supplied):
        return F(engine.substitute(rhs, {k: Rational(v) for k, v in supplied.items()}).sympy_expr)

    return evaluate


def settle(
    d,
    e,
    *,
    source=2,
    generated=3,
    opening=1000,
    infused=0,
    lost=0,
    volume=1000,
    portal=3,
    arterial=1,
):
    # D is already included in G. The remainder and the unextracted part
    # join the common pool. The liver also samples that pool via both inlets.
    if (
        not 0 <= d <= source <= generated
        or not 0 <= e <= 1
        or min(opening, infused, lost, portal, arterial) < 0
        or volume <= 0
    ):
        raise ValueError("invalid opening source or flow")
    if d and not portal:
        raise ValueError("positive increment requires portal flow")
    q = portal + arterial
    first = e * d
    c = F(opening + infused + generated - first, volume + lost + e * q)
    removed = first + e * q * c
    assert opening + infused + generated == volume * c + lost * c + removed
    assert volume * c == opening + infused + (generated - first) - lost * c - e * q * c
    if not q:
        return c, removed, None, None
    mixed = c + F(d, q)
    vein = (1 - e) * mixed
    assert removed == q * (mixed - vein)
    return c, removed, c + F(d, portal) if portal else None, vein


def test_total_removal_and_baseline_hide_the_first_pass():
    task = spec()
    assert (
        canonical_sha256(task) == "f06b814a4e2456c7e63143a57143fd63dfba04f0ac4100ea218792816fb8fe69"
    )
    result = infer(task)
    assert result["claim_status"] == "underdetermined"
    assert set(result["witnesses"]) == {"claim", "negation"}
    mix = formula("hepatic-inlet")
    # One quarter second at 1.6 L/min whole blood and 60% plasma.
    q = F("1.6") * 1000 * F(3, 5) * F(1, 4) / 60
    assert q == 4
    for side, point in result["witnesses"].items():
        d, p, v = (F(point[k]) for k in ("portalIncrement", "portalConcentration", "hepaticVein"))
        assert 0 <= d <= 2 and (v > F(1, 2)) == (side == "claim")
        e = 3 / (q + d)  # check the nonlinear fraction independently of the linear claim
        assert settle(d, e) == (1, 3, p, v)
        mixed = mix(arterial=F(1, 1000), portal=F(3, 1000), baseline=1, absorbed=d / 1000)
        assert mixed == (1 + 3 * p) / q and v == (1 - e) * mixed


def test_measuring_portal_concentration_identifies_the_venous_exit_and_fraction():
    for d, status in (
        (0, "refuted"),
        (1, "refuted"),
        (2, "supported"),
        (3, "inconsistent"),
        (-1, "inconsistent"),
    ):
        task = spec()
        task["constraints"]["measured"] = {
            "terms": {"portalConcentration": "3"},
            "op": "=",
            "rhs": str(3 + d),
        }
        result = infer(task)
        assert result["claim_status"] == status
        if status == "inconsistent":
            continue
        (point,) = result["witnesses"].values()
        assert F(point["portalIncrement"]) == d
        assert F(point["hepaticVein"]) == F(1 + d, 4)
        assert settle(d, F(3, 4 + d)) == (1, 3, F(3 + d, 3), F(1 + d, 4))
    assert settle(0, F(3, 4)) == (1, 3, 1, F(1, 4))
    assert settle(2, F(1, 2)) == (1, 3, F(5, 3), F(3, 4))


def test_only_local_production_can_be_routed_and_removal_is_recycled_once():
    limit = formula("bed-glycolysis")
    # Synthetic complete glycolysis of one µmol of extracted glucose.
    glucose = 1000 * limit(concentration=1, plasma=F(4, 1000), extraction=F(1, 4))
    local = 2 * glucose
    assert local == 2
    with pytest.raises(ValueError, match="source"):
        settle(3, F(1, 2), source=local, generated=3)
    recycle = formula("lactate-recycling")
    for d, e in [(0, F(3, 4)), (local, F(1, 2))]:
        c, removed, _, _ = settle(d, e, source=local, infused=2, lost=2)
        assert c == 1 and removed == 3
        sugar = 1000 * recycle(removed=F(removed, 1000), fraction=F(2, 3))
        assert sugar == 1 and 6 * sugar + 3 * (removed - 2 * sugar) == 3 * removed
        if d:
            assert 1000 * c + 2 * c + removed + e * d > 1000 + 2 + 3  # double debit
            assert 1000 * recycle(removed=F(removed + e * d, 1000), fraction=F(2, 3)) > sugar


def test_zero_carrier_and_both_extraction_endpoints():
    c, removed, p, v = settle(0, 1, source=0, portal=0, arterial=0)
    assert (c, removed, p, v) == (F(1003, 1000), 0, None, None)
    with pytest.raises(ValueError, match="portal"):
        settle(1, 0, portal=0)
    for d in (0, 2):
        c, removed, p, v = settle(d, 0)
        assert c == F(1003, 1000) and removed == 0 and p == c + F(d, 3) and v == c + F(d, 4)
        c, removed, _, v = settle(d, 1)
        assert c == F(1003 - d, 1004) and v == 0 and removed == d + 4 * c
    assert settle(2, F(1, 2))[0] < settle(0, F(1, 2))[0]
