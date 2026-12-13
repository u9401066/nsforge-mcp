"""Same-beat timing in milliseconds and independent forward volume in millilitres."""

import json
from fractions import Fraction
from pathlib import Path

from nsforge.domain.measurement_design import design
from nsforge.domain.strict_provenance import canonical_sha256

EXAMPLES = Path(__file__).parents[1] / "examples" / "design"


def dot(row, values):
    return sum(Fraction(weight) * values[key] for key, weight in row.items())


def beat(q, j, t, volume):
    """Ordered marks on one clock in seconds, plus a complete mechanical observation."""
    assert q < j < t
    return {"qrs": 1000 * (j - q), "jt": 1000 * (t - j), "ejected": volume}


def replay(spec, plan, delta, first, second):
    result = design(spec)
    assert result["status"] == "additional_measurements" and result["minimum_extra"] == 1
    assert result["plans"] == [plan]
    assert result["rank"] == len(spec["observations"])
    assert result["unobserved_dimension"] == len(first) - result["rank"]
    assert {k: Fraction(v) for k, v in result["invisible_delta"].items()} == delta
    scale = dot(spec["target"], second) - dot(spec["target"], first)
    assert scale and all(second[k] - first[k] == scale * delta[k] for k in delta)

    other = {k: v for k, v in spec["candidates"].items() if k not in plan["add"]}
    insufficient = design({**spec, "candidates": other})
    assert insufficient["status"] == "insufficient_candidates"
    assert insufficient["delta_even_with_all"] == result["invisible_delta"]
    for row in (spec["observations"] | other).values():
        assert dot(row, first) == dot(row, second)
    for state in (first, second):
        rows = spec["observations"] | spec["candidates"]
        readings = {key: dot(row, state) for key, row in rows.items()}
        assert dot(plan["coefficients"], readings) == dot(spec["target"], state)


def test_same_qt_and_forward_volume_need_qrs_to_resolve_jt():
    spec = json.loads((EXAMPLES / "beat-jt.json").read_text())
    digest = "ae295fdad391d2ccee4f2e49496fdfb793dc78588cb8c5474367974d3aca8451"
    assert canonical_sha256(spec) == digest
    plan = {"add": ["qrsWidth"], "coefficients": {"qt": "1", "qrsWidth": "-1"}}
    q, j, t = Fraction(1), Fraction("1.10"), Fraction("1.34")
    first = beat(q, j, t, 50)
    assert first == {"qrs": 100, "jt": 240, "ejected": 50}
    assert dot(spec["observations"]["qt"], first) == 340
    shift = Fraction("0.04")
    assert beat(q + shift, j + shift, t + shift, 50) == first
    second = beat(q, j + shift, t, 50)
    assert second == {"qrs": 140, "jt": 200, "ejected": 50}
    replay(spec, plan, {"qrs": -1, "jt": 1, "ejected": 0}, first, second)


def test_same_qt_qrs_and_jt_do_not_identify_forward_volume():
    spec = json.loads((EXAMPLES / "beat-forward.json").read_text())
    digest = "f940b0c158823d293b3a4abbfdf0bf56c49ff970603ecf012ac4619ef7f6a467"
    assert canonical_sha256(spec) == digest
    plan = {"add": ["forwardVolume"], "coefficients": {"forwardVolume": "1"}}
    marks = (Fraction(1), Fraction("1.10"), Fraction("1.34"))
    # Constant forward flow (mL/s) integrated over each complete synthetic ejection window.
    zero, positive = [flow * Fraction(1, 4) for flow in (0, 200)]
    assert (zero, positive) == (0, 50)
    delta = {"qrs": 0, "jt": 0, "ejected": 1}
    replay(spec, plan, delta, beat(*marks, zero), beat(*marks, positive))
