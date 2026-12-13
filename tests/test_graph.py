"""Focused graph contracts. Exercise real strict tasks and a separate schedule consumer."""

import json
import os
import sqlite3
import subprocess
import sys
from io import BytesIO
from pathlib import Path

import pytest

from nsforge.application.batch import batch, inspect
from nsforge.domain.formula_graph import Schedule

EXAMPLE = Path(__file__).parents[1] / "examples/graph/clearance.jsonl"


def jobs():
    return [json.loads(line) for line in EXAMPLE.read_bytes().splitlines()]


def compile_graph(path, rows, prior=None):
    stream = BytesIO(b"".join(json.dumps(row).encode() + b"\n" for row in rows))
    return batch(stream, path, linked=True, reuse=prior)


def test_graph_cli_schedule_and_separate_guards(tmp_path):
    path = tmp_path / "graph.sqlite3"
    cmd = [sys.executable, "-m", "nsforge.cli"]
    run = subprocess.run(
        [*cmd, "graph", "--store", path],
        input=EXAMPLE.read_bytes(),
        capture_output=True,
        timeout=25,
    )
    assert run.returncode == 0, (run.stdout, run.stderr)
    summary = json.loads(run.stdout)
    print(json.dumps(summary))
    assert summary["rows"] == 5 and summary["outcomes"] == {"accepted": 5}
    assert summary["graph"]["same_expressions"] == 1
    assert inspect(path, 1)["parents"] == ["rate"]
    assert inspect(path, 5)["parents"] == ["loss"]
    schedule = json.loads(
        subprocess.check_output([*cmd, "inspect", "--schedule", "--store", path], timeout=20)
    )
    assert schedule["formal"] == "unchecked"
    outputs = schedule["outputs"]
    assert outputs["loss"]["value"] == outputs["flux"]["value"]
    assert outputs["loss"]["requires"] != outputs["flux"]["requires"]
    assert sum(step[0] == "*" for step in schedule["steps"]) == 1
    # Independent replay on one admissible synthetic fixture.
    values = []
    for op, *args in schedule["steps"]:
        if op == "input":
            values.append({"volume": 4, "clearance": 2, "mass": 16}[args[0]])
        elif op == "int":
            values.append(args[0])
        else:
            x, y = (values[i] for i in args)
            values.append({"*": x * y, "/": x / y}[op])
    assert {k: values[v["value"]] for k, v in outputs.items()} == {
        "rate": 0.5,
        "initial": 4,
        "flux": 8,
        "loss": 8,
        "decline": 2,
    }


def test_incremental_only_recomputes_changed_branch(tmp_path):
    a, b, c, d = [tmp_path / x for x in "abcd"]
    rows = jobs()
    first = compile_graph(a, rows)
    second = compile_graph(b, rows, a)
    assert second["reused"] == 5 and second["engines"] == {}
    assert first["decision_sha256"] == second["decision_sha256"]
    rows[1]["assumptions"].append("mass < 100")
    edited = compile_graph(c, rows, b)
    assert edited["reused"] == 3 and edited["engines"]["sympy"]["attempts"] == 2
    assert [i for i in range(1, 6) if "reused_from" not in inspect(c, i)] == [1, 5]
    clean = compile_graph(d, rows)
    assert edited["decision_sha256"] == clean["decision_sha256"]
    assert inspect(c, schedule=True) == inspect(d, schedule=True)


def test_failed_parent_blocks_children_and_is_never_reused(tmp_path):
    rows = jobs()
    rows[2]["acceptance"][0]["params"]["reference"] = "0"
    a, b = tmp_path / "a", tmp_path / "b"
    out = compile_graph(a, rows)
    assert out["outcomes"] == {"failed": 1, "blocked": 3, "accepted": 1}
    assert set(inspect(a, schedule=True)["outputs"]) == {"initial"}
    assert inspect(a, 5)["blocked_by"] == ["loss"]
    again = compile_graph(b, rows, a)
    assert again["reused"] == 1 and again["engines"]["sympy"]["attempts"] == 1


@pytest.mark.parametrize(
    "error", ["duplicate", "cyclic", "unit mismatch", "undeclared", "output_unit"]
)
def test_preflight_rejects_invalid_links_before_creating_store(tmp_path, error):
    rows = jobs()
    match error:
        case "duplicate":
            rows.append(rows[2])
        case "cyclic":
            rows[2]["given"]["decline"] = "mg/L/h"
        case "unit mismatch":
            rows[1]["given"]["rate"] = "1/min"
        case "undeclared":
            del rows[0]["inputs"]["mass"]
        case "output_unit":
            del rows[2]["metadata"]
    with pytest.raises(ValueError, match=error):
        compile_graph(tmp_path / "bad", rows)
    assert not (tmp_path / "bad").exists()


def test_corruption_and_backend_change(tmp_path, monkeypatch):
    rows = jobs()[:4]
    a, b = tmp_path / "a", tmp_path / "b"
    compile_graph(a, rows)
    with sqlite3.connect(a) as db:
        db.execute("UPDATE evidence SET body='{}'")
        db.execute("UPDATE schedule SET body='{}'")
    with pytest.raises(ValueError, match="damaged schedule"):
        inspect(a, schedule=True)
    with pytest.raises(ValueError, match="damaged graph evidence"):
        compile_graph(b, rows, a)
    monkeypatch.setattr("nsforge.application.graph._revision", lambda: "new core")
    assert compile_graph(tmp_path / "c", rows, a)["reused"] == 0


def test_only_safe_commutation():
    plan = Schedule({"a": "L", "b": "L"})
    a, b = ["input", "a"], ["input", "b"]

    def add(name, op, left, right, unit="L"):
        return plan.add({"output": name, "expression": [op, left, right], "requires": []}, unit, [])

    plus = add("sum", "+", a, b)
    assert add("reverse", "+", b, a)["same_expression_as"] == "sum"
    assert add("other", "+", a, b, "mL")["same_expression_as"] is None
    assert plus["value"] != add("minus", "-", a, b)["value"]
    assert add("minus_rev", "-", b, a)["same_expression_as"] is None


def test_target_in_divisor_rejected_before_solve(tmp_path):
    rows = jobs()
    rows[2]["base_formulas"] = ["volume=clearance/rate"]
    with pytest.raises(ValueError, match="divisor"):
        compile_graph(tmp_path / "pending", rows)


@pytest.mark.skipif(os.getenv("NSFORGE_TEST_CORTEX") != "1", reason="optional locked Node worker")
def test_linked_comparison_cannot_inherit_single_engine_acceptance(tmp_path):
    ppv = json.loads((EXAMPLE.parents[1] / "formal/ppv.json").read_bytes())
    ppv["metadata"] = {"output_unit": "%"}
    rows = [{"schema": "nsforge.graph/v1", "inputs": ppv["given"]}, ppv]
    first = tmp_path / "single"
    compile_graph(first, rows)
    data = b"".join(json.dumps(row).encode() + b"\n" for row in rows)
    current = tmp_path / "compare"
    dual = batch(BytesIO(data), current, "compare", linked=True, reuse=first)
    assert dual["reused"] == 0 and dual["outcomes"] == {"accepted": 1}
    assert set(dual["engines"]) == {"cortex/v1", "sympy"}
    again = batch(BytesIO(data), tmp_path / "repeat", "compare", linked=True, reuse=current)
    assert again["reused"] == 1 and not again["engines"]
