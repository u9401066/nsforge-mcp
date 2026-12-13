"""The optional symbolic backend must really solve and never inherit approval."""

import json
import os
import subprocess
from contextlib import closing
from pathlib import Path

import pytest

from nsforge.application.strict_run import StrictRunService
from nsforge.cli import derive
from nsforge.domain.formal_export import equation_task
from nsforge.domain.task_spec import DerivationTaskSpec
from nsforge.infrastructure.cortex import SCRIPT
from nsforge.infrastructure.sqlite_run_store import SqliteRunStore
from nsforge.infrastructure.sympy_engine import SymPyEngine
from nsforge_mcp.tools.task import _execute_task_run

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
ENABLED = pytest.mark.skipif(
    os.getenv("NSFORGE_TEST_CORTEX") != "1", reason="requires opt-in Cortex backend"
)


def spec(name="bolus"):
    return dict(
        json.loads((EXAMPLES / "formal" / f"{name}.json").read_bytes()),
        metadata={"derivation_backend": "cortex/v1"},
    )


def test_backend_selection_is_closed(monkeypatch):
    monkeypatch.setattr("nsforge.infrastructure.cortex.shutil.which", lambda _: None)
    with pytest.raises(ValueError, match="requires Node"):
        derive(spec())
    with pytest.raises(ValueError, match="unknown derivation"):
        derive(dict(spec(), metadata={"derivation_backend": "./other"}))


@ENABLED
@pytest.mark.parametrize("name", ["biexponential", "ppv", "bolus"])
def test_backend_parity(name, monkeypatch):
    task = spec(name)
    expected = derive(dict(task, metadata={}))["formal"]
    data = (EXAMPLES / "equations" / f"{name}.json").read_bytes()
    assert json.loads(data) == equation_task(DerivationTaskSpec.from_dict(task))
    out = json.loads(
        subprocess.run(
            ["node", str(SCRIPT)], input=data, capture_output=True, check=True, timeout=8
        ).stdout
    )
    assert out["formal"]["status"] == "unchecked"
    assert out["formal"]["model"] == expected["model"]

    def forbidden(*_args, **_kwargs):
        pytest.fail("unexpected fallback")

    monkeypatch.setattr(SymPyEngine, "solve", forbidden)
    with closing(SqliteRunStore(":memory:")) as store:
        service = StrictRunService(store, tenant_id="comparison", profile="workflow")
        result = _execute_task_run(task, strict_service=service)
        assert result.get("verification_status") == "verified", result
        assert result["formal"] == expected
        assert result["derivation_receipt"]["steps"] == out["steps"]
        assert result["provenance"]["entries"][-1]["tool"] == "cortex/v1"
        assert result["derivation_receipt"]["model_sha256"] == expected["model_sha256"]


@ENABLED
def test_reject_ambiguity_contradiction_and_failed_acceptance():
    with pytest.raises(ValueError, match="target under"):
        derive(dict(spec(), base_formulas=["mass=concentration**2"]))
    with pytest.raises(ValueError, match="contradictory"):
        derive(dict(spec(), assumptions=["mass > volume", "volume >= mass"]))
    bad = derive(dict(spec(), acceptance=[{"kind": "equivalence", "params": {"reference": "0"}}]))
    assert bad["formal"]["status"] == "blocked"
    assert bad["verification_status"] == "failed"
