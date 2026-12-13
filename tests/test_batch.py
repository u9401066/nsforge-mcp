import json
import os
import sqlite3
import subprocess
import sys
from io import BytesIO
from pathlib import Path

import pytest

from nsforge.application.batch import batch, inspect

DATA = Path(__file__).parents[1] / "examples/batch"
TASKS = (DATA / "scalar.jsonl").read_bytes()
FIRST = json.loads(TASKS.splitlines()[0])


def stream(*jobs):
    return BytesIO(b"".join(json.dumps(x).encode() + b"\n" for x in jobs))


def test_auto_batch_deduplicates_exact_inputs_and_preserves_failures(tmp_path):
    path = tmp_path / "a.db"
    bad = {**FIRST, "acceptance": [{"kind": "equivalence", "params": {"reference": "0"}}]}
    missing = {**FIRST, "acceptance": []}
    new = {**FIRST, "assumptions": ["0 < lo", "lo < hi"]}
    out = batch(stream(FIRST, dict(reversed(list(FIRST.items()))), bad, missing, new), path)
    assert out["rows"] == 5 and out["reused"] == 1
    assert out["sample_rows"] == [3, 4]
    assert out["engines"]["sympy"]["attempts"] == 3
    assert inspect(path) == out
    assert inspect(path, 1) == inspect(path, 2)
    assert inspect(path, 3)["status"] == "failed"
    assert inspect(path, 4)["status"] == "invalid"
    assert "provenance" not in json.dumps(out)
    with pytest.raises(FileExistsError):
        batch(stream(FIRST), path)
    with sqlite3.connect(path) as db:
        db.execute("UPDATE evidence SET body='{}'")
    with pytest.raises(ValueError, match="damaged"):
        inspect(path, 1)


def test_stream_limits_and_forbidden_engine(tmp_path):
    path = tmp_path / "b.db"
    raw = b'{"x":1,"x":2}\n' + b"x" * 1000000 + b"\n" + b"\xff\n" + b'{"x":NaN}\n'
    raw += stream({**FIRST, "metadata": {"derivation_backend": "untrusted"}}, FIRST).read()
    out = batch(BytesIO(raw), path)
    assert out["outcomes"] == {"invalid": 5, "accepted": 1}
    assert out["sample_rows"] == [1, 2, 3, 4, 5]
    assert inspect(path, 6)["input"] == FIRST


def test_cli_triages_structural_ambiguity(tmp_path):
    cmd = [sys.executable, "-m", "nsforge.cli"]
    store = ["--store", str(tmp_path / "pk.sqlite3")]
    p = subprocess.run(
        [*cmd, "batch", *store],
        input=(DATA / "bolus.jsonl").read_bytes(),
        capture_output=True,
        timeout=20,
    )
    assert p.returncode == 1
    assert json.loads(p.stdout)["sample_rows"] == [2, 3]
    row = json.loads(subprocess.check_output([*cmd, "inspect", *store, "--row", "2"], timeout=20))
    assert row["engines"]["pk"]["report"]["parameters"]["CL"]["minimum_extra"] == 1


def test_missing_engine_and_explicit_policy(tmp_path, monkeypatch):
    monkeypatch.setattr("nsforge.infrastructure.cortex.shutil.which", lambda _: None)
    out = batch(
        stream(FIRST, {**FIRST, "metadata": {"derivation_backend": "sympy"}}),
        tmp_path / "c.db",
        "compare",
    )
    assert out["outcomes"] == {"error": 1, "invalid": 1}
    assert out["engines"]["sympy"]["outcomes"] == {"accepted": 1}
    assert out["engines"]["cortex/v1"]["outcomes"] == {"error": 1}


@pytest.mark.skipif(
    os.environ.get("NSFORGE_TEST_CORTEX") != "1", reason="requires optional Node worker"
)
def test_one_worker_and_compact_summary(tmp_path):
    path = tmp_path / "d.db"
    out = batch(BytesIO(TASKS), path, "compare")
    from nsforge.application.batch import compare_history

    baseline = DATA.parents[1] / "docs/batch-history/0.5.0-scalar.json"
    assert not compare_history(baseline, path)["decisions_changed"]
    print("compare", json.dumps(out, separators=(",", ":")))
    assert out["node_starts"] == 1 and out["rows"] == 4 and out["reused"] == 1
    assert out["outcomes"] == {"accepted": 4}
    assert all(x["attempts"] == 3 for x in out["engines"].values())
    assert inspect(path, 4)["engines"]["cortex/v1"]["report"]["formal"]["status"] == "unchecked"
    assert len(json.dumps(out).encode()) < sum(x["report_bytes"] for x in out["engines"].values())


def test_repeated_file_bounded_response_and_history(tmp_path):
    from nsforge.application.batch import brief, compare_history

    one = TASKS.splitlines(keepends=True)[0]
    a, b, c = (tmp_path / name for name in ("a", "b", "c"))
    single = batch(BytesIO(one), a)
    history = batch(BytesIO(one * 4096), b)
    assert history["rows"] == 4096 and history["reused"] == 4095
    assert inspect(b, 4096) == inspect(b, 1)
    assert history["engines"]["sympy"]["attempts"] == 1
    with pytest.raises(ValueError, match="different workload"):
        compare_history(a, b)
    batch(BytesIO(one), c)
    assert not compare_history(a, c)["decisions_changed"]
    baseline = tmp_path / "prior.json"
    baseline.write_text(json.dumps(single | {"decision_sha256": "0" * 64}))
    assert compare_history(baseline, c)["decisions_changed"]
    for report in (single, history):
        payload = json.dumps(brief(report), separators=(",", ":")).encode()
        assert len(payload) < 256
        print(
            "replay",
            report["rows"],
            report["reused"],
            len(payload),
            report["engines"]["sympy"]["report_bytes"],
            report["decision_sha256"],
        )


def test_issue_cursor_and_linear_design(tmp_path):
    path = tmp_path / "mixed"
    design = {"variables": ["x"], "target": {"x": "1"}, "observations": {"reading": {"x": "1"}}}
    batch(stream(*([{}] * 21), design), path)
    assert inspect(path, after=0)["next_after"] == 20
    assert inspect(path, after=20) == {"issues": [(21, "invalid")], "next_after": None}
    assert inspect(path, 22)["status"] == "completed"


def test_different_model_is_reviewed(monkeypatch, tmp_path):
    def different(_task, *, cortex):
        assert cortex is not None
        return {
            "verification_status": "verified",
            "formal": {"model_sha256": _task["metadata"]["derivation_backend"]},
        }

    monkeypatch.setattr("nsforge.application.batch.derive", different)
    out = batch(stream(FIRST), tmp_path / "diff", "compare")
    assert out["outcomes"] == {"different_models": 1} and out["attention"] == 1


def test_distinct_equations_survive_commit_boundaries(tmp_path):
    # Each independent row measures a different known multiple. No repeated-work cache.
    from nsforge.application.batch import brief

    path = tmp_path / "unique.sqlite3"
    jobs = stream(
        *(
            {
                "variables": ["mass"],
                "target": {"mass": "1"},
                "observations": {"reading": {"mass": str(scale)}},
            }
            for scale in range(1, 514)
        )
    )
    out = batch(jobs, path)
    assert out["rows"] == 513 and out["reused"] == 0 and out["engines"]["design"]["attempts"] == 513
    for i in [1, 256, 257, 512, 513]:
        plan = inspect(path, i)["engines"]["design"]["report"]["plans"][0]
        assert plan["coefficients"]["reading"] == ("1" if i == 1 else f"1/{i}")
    size = len(json.dumps(brief(out), separators=(",", ":")).encode())
    print(
        "distinct",
        out["rows"],
        size,
        out["engines"]["design"]["report_bytes"],
        out["decision_sha256"],
    )
    assert size < 256


def test_ode_batch_replay(tmp_path):
    jobs = [
        json.loads(row) | {"source": "recorded"}
        for row in (DATA / "ode.jsonl").read_bytes().splitlines()
    ]
    out = batch(stream(*jobs), tmp_path / "julia.db")
    assert out["runtime"]["julia_recorded"] == "1.12.7"
    assert out["outcomes"] == {"completed": 1, "review": 2}
