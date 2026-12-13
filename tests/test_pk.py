import json
from pathlib import Path

import pytest

from nsforge.application.pk import identify

CASES = [
    json.loads(line)
    for line in (Path(__file__).parents[1] / "examples/batch/bolus.jsonl").read_text().splitlines()
]


def test_positive_two_compartment_recovery():
    out = identify(CASES[0])
    assert out["unidentified"] == []
    assert out["transfer"]["denominator_mod_numerator"] == "-k12*k21"
    assert out["parameters"]["CL"]["plans"] == [
        {"add": [], "powers": {"input_mass": "1", "initial_concentration": "-1", "k10": "1"}}
    ]
    assert out["formal"] == "unchecked"


@pytest.mark.parametrize("index,extra", [(1, "input_mass"), (2, "initial_concentration")])
def test_invariance_and_minimal_measurements(index, extra):
    out = identify(CASES[index])
    assert out["unidentified"] == ["CL", "Q", "Vc", "Vp"] + (["D"] if index == 1 else [])
    target = out["parameters"]["CL"]
    assert target["minimum_extra"] == 1
    assert {p["add"][0] for p in target["plans"]} == {extra, "central_volume", "peripheral_volume"}
    assert target["log2_ratio"] == {"D": "0", **dict.fromkeys(out["unidentified"], "1")}


def test_reject_hidden_changes_to_model():
    for edit in [{"peripheral_initial": "positive"}, {"model": "oral"}, {"observation": "sparse"}]:
        with pytest.raises(ValueError):
            identify(CASES[0] | edit)
