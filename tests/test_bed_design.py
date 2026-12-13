"""Replay the pulmonary transfer design on two indistinguishable volume readings."""

import json
from fractions import Fraction
from pathlib import Path

from nsforge.domain.measurement_design import design

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "design" / "bed.json"


def test_total_lung_volume_cannot_distinguish_internal_transfers():
    spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    result = design(spec)
    assert result["status"] == "additional_measurements"
    assert result["rank"] == 4 and result["unobserved_dimension"] == 1
    delta = {key: Fraction(value) for key, value in result["invisible_delta"].items()}
    assert delta == {"pa": -1, "pv": 1, "right": 0, "bed": 1, "left": 0}
    for row in (spec["laws"] | spec["observations"]).values():
        assert sum(Fraction(w) * delta[k] for k, w in row.items()) == 0
    assert result["minimum_extra"] == 1
    assert [p["add"] for p in result["plans"]] == [["arterial_change"], ["venous_change"]]

    fixed = {"pa_balance": 0, "pv_balance": 0, "right_out": 8, "left_out": 7, "lung_change": 1}
    for bed, pa, pv in [(5, 3, -2), (6, 2, -1)]:
        readings = {"arterial_change": pa, "venous_change": pv}
        for plan in result["plans"]:
            known = fixed | {k: readings[k] for k in plan["add"]}
            assert sum(Fraction(w) * known[k] for k, w in plan["coefficients"].items()) == bed


def test_repeat_total_adds_no_independent_measurement():
    spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    spec["candidates"] = {"repeat_total": spec["candidates"]["repeat_total"]}
    result = design(spec)
    assert result["status"] == "insufficient_candidates"
    assert result["delta_even_with_all"] == result["invisible_delta"]
