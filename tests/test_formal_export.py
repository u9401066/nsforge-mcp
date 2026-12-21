import json
from contextlib import closing
from pathlib import Path

import pytest

from nsforge.application.strict_run import StrictRunService
from nsforge.cli import derive
from nsforge.domain.formal_export import formal_export
from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.domain.task_spec import DerivationTaskSpec
from nsforge.infrastructure.sqlite_run_store import SqliteRunStore
from nsforge_mcp.tools.task import _execute_task_run

TASK = json.loads((Path(__file__).parents[1] / "examples/formal/ppv.json").read_text())


def test_shared_export() -> None:
    formal = derive(TASK)["formal"]
    assert isinstance(formal, dict) and formal["status"] == "unchecked", formal
    assert formal["model_sha256"] == canonical_sha256(formal["model"])
    assert formal["arguments"] == ["hi", "lo"]
    assert "≠" in formal["lean"]
    assert formal["common_scale"]["status"] == "invariant"
    with closing(SqliteRunStore(":memory:")) as store:
        service = StrictRunService(store, tenant_id="test", profile="workflow")
        assert _execute_task_run(TASK, strict_service=service)["formal"] == formal


@pytest.mark.parametrize(
    "bad",
    [
        "hi**0",
        "hi**-1",
        "hi**9",
        "hi**lo",
        "hi**True",
        "f(hi)",
        "unknown",
        "hi #comment",
        "1.3",
        "True",
        "hi\nend NSForgeExport",
    ],
)
def test_reject_unsupported(bad: str) -> None:
    task = DerivationTaskSpec.from_dict(TASK)
    assert formal_export(task, "ppv = " + bad, "verified")["status"] == "unsupported"


def test_preserve_original_denominators_and_fail_closed() -> None:
    spec = DerivationTaskSpec.from_dict(
        {**TASK, "base_formulas": ["ppv = hi/hi"], "assumptions": []}
    )
    assert formal_export(spec, "ppv = 1", "verified")["model"]["requires"] == [
        ["≠", ["input", "hi"], ["int", 0]]
    ]
    assert formal_export(spec, "ppv = 1", "failed")["status"] == "blocked"
    spec.assumptions.append("if clinically appropriate")
    assert formal_export(spec, "ppv = 1", "verified")["status"] == "unsupported"


def test_each_definition_keeps_unused_arguments_in_position() -> None:
    spec = DerivationTaskSpec.from_dict(
        {**TASK, "base_formulas": ["ppv = hi/hi"], "assumptions": []}
    )
    export = formal_export(spec, "ppv = 1", "verified")
    assert export["arguments"] == ["hi", "lo"]
    assert "def value (_x0 _x1 : ℝ)" in export["lean"]
    assert "def admissible (x0 _x1 : ℝ)" in export["lean"]
    assert "(value x0 x1)" in export["lean"]
    assert export["status"] == "unchecked"
    assert export["model_sha256"] == canonical_sha256(export["model"])


def test_lean_parameters_do_not_match_prefixes_or_vacuous_guards() -> None:
    spec = DerivationTaskSpec.from_dict(
        {
            **TASK,
            "given": {f"a{i:02}": "1" for i in range(11)},
            "base_formulas": ["ppv = a10"],
            "assumptions": [],
        }
    )
    lean = formal_export(spec, "ppv = a10", "verified")["lean"]
    unused = " ".join(f"_x{i}" for i in range(10))
    assert f"def value ({unused} x10 : ℝ) : ℝ := x10" in lean
    assert f"def admissible ({unused} _x10 : ℝ) : Prop := True" in lean


def test_power_tracks_degree_and_fixed_measurements() -> None:
    spec = {
        **TASK,
        "base_formulas": ["ppv = (hi-lo)**2"],
        "acceptance": [{"kind": "equivalence", "params": {"reference": "hi*hi-2*hi*lo+lo*lo"}}],
    }
    export = derive(spec)["formal"]
    assert isinstance(export, dict) and export["status"] == "unchecked"
    assert export["model"]["expression"][0] == "pow"
    assert "^ (2 : ℕ)" in export["lean"]
    assert export["common_scale"]["degree"] == 2
    anchored = DerivationTaskSpec.from_dict({**TASK, "assumptions": ["lo > 2"]})
    assert formal_export(anchored, "ppv = hi/lo", "verified")["common_scale"] == {
        "status": "unknown"
    }
    shifted = DerivationTaskSpec.from_dict({**TASK, "base_formulas": ["ppv = hi + 1"]})
    assert formal_export(shifted, "ppv = hi + 1", "verified")["common_scale"] == {
        "status": "unknown"
    }


def test_bolus_export_preserves_units_exponential_and_equation() -> None:
    spec = json.loads((Path(__file__).parents[1] / "examples/formal/bolus.json").read_text())
    result = derive(spec)
    assert result["verification_status"] == "verified"
    formal = result["formal"]
    assert isinstance(formal, dict) and formal["status"] == "unchecked"
    assert formal["arguments"] == ["clearance", "mass", "time", "volume"]
    assert formal["model"]["inputs"] == spec["given"]
    assert formal["model"]["expression"][1][2][0] == "exp"
    assert formal["lean"].count("Real.exp") == 2
    assert ["≠", ["input", "volume"], ["int", 0]] in formal["model"]["requires"]
    assert formal["common_scale"] == {"status": "unknown"}


@pytest.mark.parametrize("expr", ["exp()", "exp(hi,lo)", "exp(x=lo)", "hi.exp(lo)", "expm1(hi)"])
def test_only_unary_real_exp_is_exported(expr: str) -> None:
    spec = DerivationTaskSpec.from_dict(TASK)
    assert formal_export(spec, "ppv = " + expr, "verified")["status"] == "unsupported"


def test_biexponential_preserves_ordered_modes_and_time_domain() -> None:
    spec = json.loads(
        (Path(__file__).parents[1] / "examples/formal/biexponential.json").read_text()
    )
    result = derive(spec)
    assert result["verification_status"] == "verified"
    formal = result["formal"]
    assert isinstance(formal, dict) and formal["status"] == "unchecked"
    assert formal["arguments"] == ["alpha", "beta", "fast", "slow", "time"]
    assert formal["model"]["inputs"] == spec["given"]
    assert formal["model"]["requires"][0] == [">", ["input", "alpha"], ["input", "beta"]]
    assert formal["model"]["requires"][-1] == ["≥", ["input", "time"], ["int", 0]]
    assert formal["lean"].count("Real.exp") == 4
    assert formal["common_scale"] == {"status": "unknown"}
