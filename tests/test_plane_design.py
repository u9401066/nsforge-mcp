"""Reconstruct a target lobe from volume-equivalent, calibrated EIT channels."""

import json
from fractions import Fraction
from pathlib import Path

from nsforge.domain.measurement_design import design

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "design" / "plane.json"


def test_independent_channel_separates_left_lobes_but_rescaling_does_not():
    spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    result = design(spec)
    assert result["rank"] == 2 and result["unobserved_dimension"] == 3
    assert result["invisible_delta"] == {
        "lul": "1",
        "lll": "-1",
        "rul": "0",
        "rml": "0",
        "rll": "0",
    }
    assert result["minimum_extra"] == 1
    assert result["plans"] == [
        {"add": ["independent"], "coefficients": {"plane": "-1", "total": "1", "independent": "1"}}
    ]
    rows = spec["observations"] | spec["candidates"]
    for left_upper in (100, 110):
        volumes = {"lul": left_upper, "lll": 150 - left_upper, "rul": 50, "rml": 60, "rll": 40}
        values = {
            channel: sum(Fraction(w) * volumes[name] for name, w in row.items())
            for channel, row in rows.items()
        }
        assert (values["total"], values["plane"], values["scaled"]) == (300, 450, 900)
        weights = result["plans"][0]["coefficients"]
        assert sum(Fraction(w) * values[k] for k, w in weights.items()) == left_upper


def test_even_all_channels_leave_right_lobe_displacements_unresolved():
    spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    spec["observations"].update(spec.pop("candidates"))
    spec["target"] = {"rul": "1"}
    result = design(spec)
    assert result["status"] == "insufficient_candidates"
    assert result["rank"] == 3 and result["unobserved_dimension"] == 2
    delta = {k: Fraction(v) for k, v in result["invisible_delta"].items()}
    assert delta["rul"] == 1
    for row in spec["observations"].values():
        assert sum(Fraction(w) * delta[k] for k, w in row.items()) == 0
