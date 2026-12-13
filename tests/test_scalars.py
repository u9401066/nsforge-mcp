"""An extra worker should require no change to strict verification or MCP provenance."""

import json
from contextlib import closing
from pathlib import Path

import pytest

from nsforge.application.derive import derive
from nsforge.application.scalars import WORKERS, Pool
from nsforge.application.strict_run import StrictRunService
from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.sqlite_run_store import SqliteRunStore
from nsforge_mcp.tools.task import _execute_task_run


@pytest.fixture
def replay_worker(monkeypatch):
    job = json.loads((Path(__file__).parents[1] / "examples/formal/ppv.json").read_bytes())
    original = derive(job)
    response = {
        "backend": "fixture/v1",
        "source": "synthetic-replay",
        "steps": [{"operator": "fixture"}],
        "derived_expression": original["derived_expression"],
        "formal": original["formal"],
    }
    closed = []

    class Replay:
        def request(self, task):
            return {"input_digest": canonical_sha256(task), **response}

        def close(self):
            closed.append(True)

    monkeypatch.setitem(WORKERS, "fixture/v1", Replay)
    return job | {"metadata": {"derivation_backend": "fixture/v1"}}, response, closed


def test_registered_worker_and_lifetime(replay_worker):
    job, _, closed = replay_worker
    with Pool() as pool:
        for _ in range(2):
            result = derive(job, pool=pool)
            assert result["verification_status"] == "verified"
            assert result["derivation_receipt"]["backend"] == "fixture/v1"
            assert not closed
    assert len(closed) == 1
    with closing(SqliteRunStore(":memory:")) as db:
        service = StrictRunService(db, tenant_id="fixture", profile="workflow")
        result = _execute_task_run(job, strict_service=service)
        assert result["provenance"]["entries"][-1]["tool"] == "fixture/v1"
    assert len(closed) == 2


@pytest.mark.parametrize("field", ["backend", "input_digest", "steps", "guards", "formal"])
def test_worker_cannot_assign_trust(replay_worker, field):
    job, response, closed = replay_worker
    if field == "guards":
        formal = response["formal"]
        formal["model"]["requires"] = []
        formal["model_sha256"] = canonical_sha256(formal["model"])
    elif field == "formal":
        response["formal"]["status"] = "checked"
    else:
        response[field] = "wrong"
    with pytest.raises(ValueError, match="round-trip"):
        derive(job)
    assert closed == [True]
