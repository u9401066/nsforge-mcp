"""Synthetic liquid sweat outlet, using mJ, mJ/K and °C unless otherwise specified."""

import json
from fractions import Fraction as F
from pathlib import Path

import pytest
from sympy import Rational

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer
from nsforge.infrastructure.sympy_engine import SymPyEngine
from tests.test_physiology_exports import derived_rhs

EXAMPLES = Path(__file__).parents[1] / "examples" / "infer"
OFFSET = F("273.15")


def test_measured_runoff_fixes_capacity_but_not_sensible_export():
    sweat = json.loads((EXAMPLES / "sweat-loss.json").read_text())
    sweat["constraints"]["totalMg"] = {"terms": {"v": "1000"}, "op": "=", "rhs": "12"}
    sweat["claim"] = {"terms": {"r": "1"}, "op": "=", "rhs": "2"}
    result = infer(sweat)
    assert result["claim_status"] == "supported"
    runoff = F(result["witnesses"]["claim"]["r"])
    # 10 mg evaporated. The other 2 mg leave as liquid without another latent heat charge.
    assert (12 - runoff) * F("2.42") == F("24.2")
    loss = runoff * 4000 / 1000
    assert loss == 8

    task = json.loads((EXAMPLES / "runoff-enthalpy.json").read_text())
    assert (
        canonical_sha256(task) == "c8196231c91fb43e34fac2dc7d1a20632b32a1282f10d47061d9d6e7433bbdf6"
    )
    result = infer(task)
    assert result["claim_status"] == "underdetermined"
    assert set(result["witnesses"]) == {"claim", "negation"}
    for side, point in result["witnesses"].items():
        outlet, heat = F(point["outletC"]), F(point["sensibleMilliJ"])
        assert 32 <= outlet <= 34 and heat == loss * (outlet - 30)
        assert (heat > 24) == (side == "claim")
    for x, status in (
        (31, "inconsistent"),
        (32, "refuted"),
        (33, "refuted"),
        (F(265, 8), "supported"),
        (34, "supported"),
        (35, "inconsistent"),
    ):
        task["constraints"]["measured"] = {
            "terms": {"outletC": str(x.denominator)},
            "op": "=",
            "rhs": str(x.numerator),
        }
        result = infer(task)
        assert result["claim_status"] == status
        for point in result["witnesses"].values():
            assert F(point["sensibleMilliJ"]) == loss * (x - 30)


@pytest.fixture(scope="module")
def settle():
    engine = SymPyEngine()
    net = derived_rhs(engine, "bypass-enthalpy")
    rise = derived_rhs(engine, "core-capacity")

    def evaluate(rhs, **values):
        args = {k: Rational(v) for k, v in values.items()}
        return F(engine.substitute(rhs, args).sympy_expr)

    def step(capacity, temperature, heat, runoff, outlet, datum=30):
        loss = F(runoff * 4000, 1000)  # supplied specific heat in J/(kg K), runoff in mg
        if not 0 <= loss < capacity or min(temperature, outlet, datum) <= -OFFSET:
            raise ValueError("requires positive remaining capacity and absolute temperatures")
        # H7 uses the liquid outlet temperature. H8 uses the opening store temperature.
        # Both original tasks take K, J and J/K. No inlet flows, but supply a positive inlet.
        common = {"inlet": temperature + OFFSET, "gain": 0, "loss": loss / 1000}
        export = -1000 * evaluate(net, **common, core=outlet + OFFSET, datum=datum + OFFSET)
        delta = evaluate(
            rise,
            **common,
            core=temperature + OFFSET,
            capacity=F(capacity, 1000),
            other=(heat + loss * (temperature - outlet)) / 1000,
        )
        remaining, closing = capacity - loss, temperature + delta
        assert export == loss * (outlet - datum)
        assert remaining * (closing - datum) == capacity * (temperature - datum) + heat - export
        return remaining, closing, export

    return step


def test_reference_shift_and_persistent_capacity(settle):
    capacity, temperature, exported = settle(40, 34, 16, 2, 32)
    assert (capacity, temperature, exported) == (32, 35, 16)
    assert settle(40, 34, 16, 2, 32, datum=20) == (32, 35, 96)
    assert settle(40, 34, 16, 2, 32, datum=35) == (32, 35, -24)
    final, end, last_export = settle(capacity, temperature, 16, 0, 32)
    assert (final, end, last_export) == (32, F(71, 2), 0)
    assert final * (end - 30) == 40 * (34 - 30) + 32 - exported - last_export
    assert end != temperature + F(16, 40)  # restoring opening capacity biases the next interval


def test_isothermal_exit_zero_runoff_and_capacity_boundary(settle):
    assert settle(40, 34, 0, 2, 34) == (32, 34, 32)
    assert settle(40, 34, 0, 2, 32) == (32, F(69, 2), 16)
    assert settle(40, 34, 0, 2, 36) == (32, F(67, 2), 48)
    assert settle(40, 34, 16, 0, 32) == (40, F(172, 5), 0)
    for runoff in (-1, 10, 11):
        with pytest.raises(ValueError):
            settle(40, 34, 0, runoff, 34)
    with pytest.raises(ValueError):
        settle(40, 34, 0, 2, -OFFSET)
