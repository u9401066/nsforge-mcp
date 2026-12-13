"""Regression for apparent definitions whose right side still contains the output."""

from typing import Any

import pytest

from nsforge.application.derive import derive


def implicit_update() -> dict[str, Any]:
    """One implicit Euler step with a bounded target and two nonnegative rates."""
    return {
        "name": "implicit_update",
        "goal": "Isolate the unknown on both sides of a scalar update",
        "given": {"prior": "1", "dt": "s", "entry": "1/s", "recovery": "1/s"},
        "unknowns": ["slow"],
        "assumptions": ["prior >= 0", "prior <= 1", "dt >= 0", "entry >= 0", "recovery >= 0"],
        "base_formulas": ["slow = prior + dt*(entry*(1-slow) - recovery*slow)"],
        "acceptance": [
            {
                "kind": "equivalence",
                "params": {"reference": "(prior+dt*entry)/(1+dt*(entry+recovery))"},
            },
            {"kind": "boundary", "params": {"variable": "dt", "at": "0", "expected": "prior"}},
        ],
        "metadata": {"output_unit": "1"},
    }


def test_implicit_update_is_solved_before_acceptance() -> None:
    report: dict[str, Any] = derive(implicit_update())
    assert report["verification_status"] == "verified"
    assert "engine.solve" in [step["tool"] for step in report["provenance"]]
    assert "slow" not in report["derived_expression"].split("=")[1]
    assert [c["kind"] for c in report["checks"]] == ["equivalence", "boundary"]
    formal = report["formal"]
    assert formal["status"] == "unchecked"
    assert formal["arguments"] == ["dt", "entry", "prior", "recovery"]
    assert formal["model_sha256"] == (
        "9d738cc59803ebf18a1772534631eca1616864b340cd8b1f86ab84ffbdca24b4"
    )


@pytest.mark.parametrize("rhs", ["slow + 1", "slow", "slow**2"])
def test_implicit_equation_without_one_candidate_cannot_pass_a_weak_oracle(rhs: str) -> None:
    task = implicit_update()
    task["base_formulas"] = [f"slow = {rhs}"]
    task["acceptance"] = [{"kind": "equivalence", "params": {"reference": "0"}}]
    report: dict[str, Any] = derive(task)
    assert report["derived_expression"] == ""
    assert report["verification_status"] == "not_checked"
    assert report["formal"]["status"] == "blocked"


def test_larger_symbol_name_does_not_make_an_explicit_definition_implicit() -> None:
    task = implicit_update()
    task["given"] = {"slow_initial": "1"}
    task["assumptions"] = []
    task["base_formulas"] = ["slow = slow_initial"]
    task["acceptance"] = [{"kind": "equivalence", "params": {"reference": "slow_initial"}}]
    report: dict[str, Any] = derive(task)
    assert report["verification_status"] == "verified"
    assert "engine.solve" not in [step["tool"] for step in report["provenance"]]
