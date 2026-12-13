"""Simultaneous partial pressures under a synthetic water pressure and volume floor."""

import json
from fractions import Fraction as F
from pathlib import Path

from sympy import Rational

from nsforge.application.derive import derive
from nsforge.domain.measurement_design import design
from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.domain.value_objects import MathContext
from nsforge.infrastructure.linear_inference import infer
from nsforge.infrastructure.sympy_engine import SymPyEngine

EXAMPLES = Path(__file__).parents[1] / "examples"
SEVO, NITROUS = F(1, 50), F(2, 5)


def example(key):
    return json.loads((EXAMPLES / f"{key}.json").read_text())


def reading(key, value):
    return {"terms": {key: str(value.denominator)}, "op": "=", "rhs": str(value.numerator)}


def test_simultaneous_ratio_is_fixed_while_the_pressure_threshold_is_open():
    spec = example("infer/carrier-pressure")
    assert (
        canonical_sha256(spec) == "77dfdcef9d43cb54b254dadb6e074b0ab7207553b400d1d3eab5a85046205755"
    )
    result = infer(spec)
    assert result["claim_status"] == "underdetermined"
    assert set(result["witnesses"]) == {"claim", "negation"}
    for side, point in result["witnesses"].items():
        k, s, n = (F(point[name]) for name in ("occupancy", "sevoMmHg", "nitrousMmHg"))
        assert 0 < k <= 1
        assert s == SEVO * k * 713 and n == NITROUS * k * 713
        assert (s > 14) == (k > F(700, 713)) == (side == "claim")
    ratio = {"terms": {"nitrousMmHg": "1", "sevoMmHg": "-20"}, "op": "=", "rhs": "0"}
    assert infer({**spec, "claim": ratio})["claim_status"] == "supported"
    for value, status in [
        (0, "inconsistent"),
        (F(1, 2), "refuted"),
        (F(700, 713), "refuted"),
        (1, "supported"),
        (F(101, 100), "inconsistent"),
    ]:
        rows = spec["constraints"] | {"occupancyMeasured": reading("occupancy", value)}
        assert infer({**spec, "constraints": rows})["claim_status"] == status
    for n, status in [(280, "refuted"), (281, "supported"), (304, "inconsistent")]:
        rows = spec["constraints"] | {"gasMeasured": reading("nitrousMmHg", n)}
        assert infer({**spec, "constraints": rows})["claim_status"] == status
    # A full-volume sevo reading cannot share a denominator with a half-volume nitrous reading.
    rows = spec["constraints"] | {
        "s": reading("sevoMmHg", 713 * SEVO),
        "n": reading("nitrousMmHg", 713 * NITROUS / 2),
    }
    assert infer({**spec, "constraints": rows})["claim_status"] == "inconsistent"


def test_common_volume_basis_at_and_below_the_floor():
    task = example("formal/wet-volume")
    result = derive(task)
    assert result["verification_status"] == "verified"
    engine = SymPyEngine()
    context = MathContext(assumptions={key: {} for key in task["given"]})
    rhs = engine.parse(result["derived_expression"].split("=")[1], context)

    def wet(mass_volume):
        values = {
            "pressure": 760,
            "vapour": 47,
            "standard": 760,
            "temperature": F("310.15"),
            "reference": F("273.15"),
            "dry": mass_volume,
        }
        return F(engine.substitute(rhs, {k: Rational(x) for k, x in values.items()}).sympy_expr)

    floor = 100  # dry mL at the same standard conditions as all species
    for dry, k in [(200, 1), (100, 1), (50, F(1, 2)), (0, 0)]:
        held = max(dry, floor)
        assert wet(dry) / wet(held) == k
        amounts = [fraction * dry for fraction in (SEVO, NITROUS, 1 - SEVO - NITROUS)]
        pressures = [713 * a / held for a in amounts]
        assert sum(pressures) == 713 * k
        s, n, _ = pressures
        if dry:
            assert n / s == 20 and s == 713 * SEVO * k
            assert s == (F("14.26") if dry >= floor else F("7.13"))
        else:
            assert s == n == 0  # the empty sample has no measured dry fraction or ratio
        assert 713 - sum(pressures) == 713 * (1 - k)


def test_ambient_index_is_not_a_humid_partial_pressure_reference():
    ambient = 760
    indices = [f * ambient for f in (SEVO, NITROUS)]
    assert indices == [F("15.2"), 304]
    assert [i * F(713, 760) for i in indices] == [F("14.26"), F("285.2")]
    assert indices[0] > 14 > SEVO * 713 / 2
    # Change ambient pressure only. Hold water pressure at 47 mmHg.
    lower = SEVO * (700 - 47)
    assert lower == F("13.06")
    assert lower / (SEVO * 713) == F(653, 713) != F(700, 760)
    for k in (F(1, 2), F(1)):
        s, n = SEVO * k * 713, NITROUS * k * 713
        assert n / s == (n / 10) / (s / 10) == 20  # both mmHg or both cmHg
    assert (NITROUS * 713 / 2) / (SEVO * 713) == 10  # mixing samples invalidates the ratio


def test_pressure_reference_metadata_cannot_be_supplied_by_common_units():
    # Reuse the positive product design with partition factors fixed. The
    # unobserved pressure ratio still changes the target across preparations.
    spec = example("design/oil")
    report = design(spec)
    assert report["status"] == "additional_measurements"
    assert [plan["add"] for plan in report["plans"]] == [["pressureRatio"]]
    observed = SEVO * 713
    reference_fraction = F(1, 50)
    anchors = [reference_fraction * pressure for pressure in (713, 760)]
    assert [observed / p for p in anchors] == [1, F(713, 760)]
    # A dry fraction alone selects neither anchor. No effect model is used.
