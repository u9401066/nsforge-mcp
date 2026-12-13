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
