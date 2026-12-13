"""Replay the two-channel pressure-foot measurement design using exact milliseconds."""

import json
from fractions import Fraction
from pathlib import Path

from nsforge.domain.measurement_design import design

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "design" / "foot.json"


def test_foot_difference_requires_sync_and_calibration():
    spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    result = design(spec)
    assert result["status"] == "additional_measurements"
    assert result["rank"] == 1 and result["unobserved_dimension"] == 2
    delta = result["invisible_delta"]
    assert Fraction(delta["vascular"]) == 1
    assert sum(Fraction(delta[key]) for key in spec["variables"]) == 0
    assert result["minimum_extra"] == 2
    assert result["plans"] == [
        {
            "add": ["calibration", "sync"],
            "coefficients": {"foot": "1", "calibration": "-1", "sync": "-1"},
        }
    ]
    coefficients = result["plans"][0]["coefficients"]
    for sign in (1, -1):
        readings = {"foot": 18 * sign, "sync": 4 * sign, "calibration": 3 * sign}
        assert sum(Fraction(w) * readings[k] for k, w in coefficients.items()) == 11 * sign


def test_independent_combined_correction_is_one_measurement():
    spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    spec["candidates"]["combined"] = {"clock": "1", "device": "1"}
    result = design(spec)
    assert result["minimum_extra"] == 1
    assert result["plans"] == [
        {"add": ["combined"], "coefficients": {"foot": "1", "combined": "-1"}}
    ]
