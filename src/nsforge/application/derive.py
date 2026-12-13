"""Strict local derivation shared by single-task and batch callers."""

import json
from contextlib import closing
from dataclasses import asdict
from typing import Any

from nsforge.application.scalars import Pool, select_isolator
from nsforge.application.strict_run import StrictRunService
from nsforge.domain.task_spec import DerivationTaskSpec, validate_strict_task_spec
from nsforge.infrastructure.sqlite_run_store import SqliteRunStore
from nsforge.infrastructure.sympy_engine import SymPyEngine
from nsforge.infrastructure.verifier import BasicVerifier


def derive(spec: dict[str, Any], *, pool: Pool | None = None) -> dict[str, object]:
    """Run the same strict workflow as the server, using an ephemeral local store."""
    issues = validate_strict_task_spec(spec)
    if issues:
        raise ValueError(json.dumps(issues))
    solver = select_isolator(spec, pool)
    with closing(SqliteRunStore(":memory:")) as store:
        execution = StrictRunService(store, tenant_id="local", profile="workflow").execute_task(
            DerivationTaskSpec.from_dict(spec),
            spec_payload=spec,
            engine=SymPyEngine(),
            isolator=solver,
            verifier=BasicVerifier(),
        )
    result = execution.result
    return {
        "verification_status": execution.verification_status,
        "derived_expression": result.derived_expression,
        "formal": execution.formal,
        **result.backend_receipt,
        "checks": [asdict(check) for check in result.acceptance],
        "provenance": [asdict(entry) for entry in result.provenance.entries],
    }
