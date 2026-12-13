"""Stream local, reviewed JSONL jobs. Keep detailed evidence off the agent channel."""

import hashlib
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import time
from collections import Counter
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import Any, BinaryIO

import sympy

from nsforge import __version__
from nsforge.application.derive import derive
from nsforge.domain.measurement_design import design
from nsforge.domain.strict_provenance import canonical_json, canonical_sha256, content_sha256
from nsforge.domain.task_spec import validate_strict_task_spec
from nsforge.infrastructure.cortex import SCRIPT, CortexSession
from nsforge.infrastructure.linear_inference import infer

LIMIT = 65536
SCHEMA = "nsforge.batch/v1"
type Object = dict[str, Any]


def unique_fields(pairs: list[tuple[str, Any]]) -> Object:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate JSON field")
    return fields


def _jobs(stream: BinaryIO, fingerprint: Any) -> Iterator[bytes | None]:
    """Drain oversized lines without allocating a buffer proportional to input size."""
    while raw := stream.readline(LIMIT + 2):
        fingerprint.update(raw)
        if len(raw.rstrip(b"\r\n")) > LIMIT:
            while not raw.endswith(b"\n") and (raw := stream.readline(LIMIT)):
                fingerprint.update(raw)
            yield None
        else:
            yield raw


def _plan(job: Object, mode: str) -> list[str]:
    if "schema" in job:
        if job["schema"] == "nsforge.pk-ode/v1":
            return ["julia"]
        if job["schema"] != "nsforge.pk/v1":
            raise ValueError("unsupported schema")
        return ["pk"]
    if "constraints" in job:
        return ["z3"]
    if "variables" in job:
        return ["design"]
    issues = validate_strict_task_spec(job)
    if issues:
        raise ValueError(canonical_json(issues))
    if not job.get("acceptance"):
        raise ValueError("batch requires explicit acceptance checks")
    requested = job.get("metadata", {}).get("derivation_backend")
    if "derivation_backend" in job.get("metadata", {}):
        if requested not in ("sympy", "cortex/v1") or mode not in ("auto", requested):
            raise ValueError("unknown or conflicting explicit backend")
        return [requested]
    if mode == "compare":
        return ["sympy", "cortex/v1"]
    return ["sympy" if mode == "auto" else mode]


def _run(job: Object, engine: str, session: CortexSession) -> tuple[str, Object]:
    if engine == "z3":
        result = infer(job)
        return (
            "completed" if result["claim_status"] in ("supported", "refuted") else "review",
            result,
        )
    if engine == "design":
        result = design(job)
        return ("completed" if result["status"] == "identified" else "review", result)
    if engine == "julia":
        from nsforge.infrastructure.julia import identify_ode

        result = identify_ode(job)
        return (
            "completed" if set(result["parameters"].values()) == {"globally"} else "review",
            result,
        )
    if engine == "pk":
        from nsforge.application.pk import identify

        result = identify(job)
        return ("completed" if result["unidentified"] == [] else "review", result)
    effective = {**job, "metadata": {**job.get("metadata", {}), "derivation_backend": engine}}
    report: Object = derive(effective, cortex=session)
    report["effective_input_sha256"] = canonical_sha256(effective)
    if report["verification_status"] != "verified":
        return "failed", report
    return ("accepted" if report["formal"].get("model_sha256") else "review", report)


def _execute(job: Object, engines: list[str], session: CortexSession) -> tuple[str, Object]:
    runs: Object = {}
    for engine in engines:
        start = time.perf_counter_ns()
        try:
            status, report = _run(job, engine, session)
            canonical_json(report)
        except (
            ValueError,
            ArithmeticError,
            TypeError,
            KeyError,
            SyntaxError,
            RecursionError,
        ) as exc:
            status, report = "error", {"error": str(exc)[:1024]}
        runs[engine] = {"status": status, "report": report, "ns": time.perf_counter_ns() - start}
    states = [run["status"] for run in runs.values()]
    for status in ("error", "failed", "review"):
        if status in states:
            return status, runs
    if len(runs) > 1:
        hashes = {run["report"]["formal"]["model_sha256"] for run in runs.values()}
        if len(hashes) != 1:
            return "different_models", runs
    return states[0], runs


def _decision(name: str, run: Object) -> Object:
    # Exclude timestamps, random provenance IDs and solver-specific witness choices.
    report = run["report"]
    if name in ("sympy", "cortex/v1"):
        result = report.get("formal", {}).get("model_sha256")
    elif name == "z3":
        result = report.get("claim_status")
    elif name in ("pk", "julia"):
        result = report.get("parameters")
    else:
        result = report
    return {"status": run["status"], "result": result}


def brief(summary: Object) -> Object:
    keys = ("rows", "reused", "outcomes", "attention", "sample_rows", "decision_sha256")
    return {k: summary[k] for k in keys}


def _versions(session: CortexSession) -> Object:
    versions = {
        "nsforge": __version__,
        "python": platform.python_version(),
        "sympy": sympy.__version__,
        "system": platform.system(),
        "arch": platform.machine(),
    }
    if session.starts:
        versions["cortex"] = json.loads(SCRIPT.with_name("package.json").read_bytes())[
            "dependencies"
        ]["@cortex-js/compute-engine"]
        versions["cortex_adapter_sha256"] = content_sha256(SCRIPT.read_bytes())
        versions["node_lock_sha256"] = content_sha256(
            SCRIPT.with_name("package-lock.json").read_bytes()
        )
        node = shutil.which("node")
        if node:
            versions["node"] = (
                subprocess.check_output([node, "--version"], timeout=5, env={}).decode().strip()
            )
    return versions


def _stats(db: sqlite3.Connection) -> Object:
    metrics: Object = {}
    for engine, n, total, size in db.execute(
        "SELECT engine,count(*),sum(ns),sum(bytes) FROM attempts GROUP BY engine"
    ):
        times = {}
        for label, offset in [
            ("first", 0),
            ("later_p50", (n - 2) // 2),
            ("later_p95", ((n - 1) * 95 - 1) // 100),
        ]:
            if offset < 0:
                continue
            order = "rowid" if label == "first" else "ns"
            condition = (
                ""
                if label == "first"
                else " AND rowid > (SELECT min(rowid) FROM attempts WHERE engine=:e)"
            )
            times[label] = round(
                db.execute(
                    f"SELECT ns FROM attempts WHERE engine=:e{condition} ORDER BY {order} LIMIT 1 OFFSET :i",
                    {"e": engine, "i": offset},
                ).fetchone()[0]
                / 1e6,
                3,
            )
        states = dict(
            db.execute(
                "SELECT status,count(*) FROM attempts WHERE engine=? GROUP BY status", (engine,)
            )
        )
        metrics[engine] = {
            "attempts": n,
            "outcomes": states,
            "ms": {**times, "total": round(total / 1e6, 3)},
            "report_bytes": size,
        }
    return metrics


def batch(stream: BinaryIO, path: Path, mode: str = "auto") -> Object:
    if mode not in ("auto", "sympy", "cortex/v1", "compare"):
        raise ValueError("invalid mode")
    # One private store per invocation. Never reuse another environment's approvals.
    os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    start = time.perf_counter_ns()
    fingerprint = hashlib.sha256()
    decisions = hashlib.sha256()
    counts: Counter[str] = Counter()
    adapters: dict[str, str] = {}
    examples: list[int] = []
    reused = review = rows = 0
    with closing(sqlite3.connect(path)) as db, closing(CortexSession()) as session:
        db.executescript("""
            CREATE TABLE evidence(key TEXT PRIMARY KEY,status TEXT,body TEXT,digest TEXT);
            CREATE TABLE items(i INTEGER PRIMARY KEY,key TEXT);
            CREATE TABLE attempts(engine TEXT,status TEXT,ns INTEGER,bytes INTEGER);
            CREATE TABLE issues(i INTEGER PRIMARY KEY,status TEXT);
            CREATE TABLE summary(body TEXT,digest TEXT);
        """)
        for rows, raw in enumerate(_jobs(stream, fingerprint), 1):
            body: Object | None
            try:
                if raw is None:
                    raise ValueError("line exceeds 64 KiB")
                job = json.loads(raw.decode(), object_pairs_hook=unique_fields)
                if not isinstance(job, dict):
                    raise ValueError("expected JSON object")
                key = canonical_sha256(job)
                engines = _plan(job, mode)
            except (ValueError, RecursionError) as exc:
                status = "invalid"
                key = f"invalid-{rows}"
                body = {"error": str(exc)[:1024]}
            else:
                cached = db.execute("SELECT status FROM evidence WHERE key=?", (key,)).fetchone()
                if cached:
                    status = cached[0]
                    reused += 1
                    body = None
                else:
                    status, runs = _execute(job, engines, session)
                    body = {"input": job, "engines": runs}
                    for name, run in runs.items():
                        report = run["report"]
                        if name == "julia" and "solver" in report:
                            adapters["julia_" + report["source"]] = report["runtime"]
                            adapters["julia_solver"] = report["solver"]
                            adapters["julia_lock_sha256"] = report["manifest_sha256"]
                            adapters["julia_adapter_sha256"] = report["script_sha256"]
                        if name == "z3" and "engine" in report:
                            adapters["z3"] = report["engine"]
                        db.execute(
                            "INSERT INTO attempts VALUES(?,?,?,?)",
                            (
                                name,
                                run["status"],
                                run["ns"],
                                len(canonical_json(run["report"]).encode()),
                            ),
                        )
            if body is not None:
                decisions.update(
                    canonical_json(
                        [
                            key,
                            status,
                            {
                                name: _decision(name, run)
                                for name, run in body.get("engines", {}).items()
                            },
                        ]
                    ).encode()
                )
                if status not in ("accepted", "completed"):
                    db.execute("INSERT INTO issues VALUES(?,?)", (rows, status))
                data = canonical_json({"key": key, "status": status, **body})
                db.execute(
                    "INSERT INTO evidence VALUES(?,?,?,?)",
                    (key, status, data, content_sha256(data.encode())),
                )
            db.execute("INSERT INTO items VALUES(?,?)", (rows, key))
            counts[status] += 1
            if status not in ("accepted", "completed"):
                review += 1
                if len(examples) < 5 and body is not None:
                    examples.append(rows)
            if rows % 256 == 0:
                db.commit()
        if not rows:
            raise ValueError("empty batch")
        summary = {
            "schema": SCHEMA,
            "mode": mode,
            "workload_sha256": fingerprint.hexdigest(),
            "decision_sha256": decisions.hexdigest(),
            "rows": rows,
            "reused": reused,
            "outcomes": dict(counts),
            "attention": review,
            "sample_rows": examples,
            "node_starts": session.starts,
            "processing_ms": round((time.perf_counter_ns() - start) / 1e6, 3),
            "engines": _stats(db),
            "runtime": _versions(session) | adapters,
        }
        encoded = canonical_json(summary)
        db.execute("INSERT INTO summary VALUES(?,?)", (encoded, content_sha256(encoded.encode())))
        db.commit()
        return summary


def inspect(path: Path, row: int | None = None, *, after: int | None = None) -> Object:
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        summary = db.execute("SELECT body,digest FROM summary").fetchone()
        if not summary or content_sha256(summary[0].encode()) != summary[1]:
            raise ValueError("incomplete or damaged batch")
        if after is not None:
            if after < 0 or row is not None:
                raise ValueError("expected a non-negative cursor without --row")
            rows = db.execute(
                "SELECT i,status FROM issues WHERE i>? ORDER BY i LIMIT 21", (after,)
            ).fetchall()
            return {"issues": rows[:20], "next_after": rows[19][0] if len(rows) > 20 else None}
        if row is None:
            return dict(json.loads(summary[0]))
        item = db.execute(
            "SELECT key,body,digest FROM items JOIN evidence USING(key) WHERE i=?", (row,)
        ).fetchone()
        if not item or content_sha256(item[1].encode()) != item[2]:
            raise ValueError("missing or damaged row")
        data = json.loads(item[1])
        if data["key"] != item[0]:
            raise ValueError("row digest mismatch")
        return dict(data)


def compare_history(previous: Path, current: Path) -> Object:
    """Only compare the same ordered workload, routing policy and attempt counts."""
    current_summary = inspect(current)
    if previous.suffix != ".json":
        return _compare(inspect(previous), current_summary)
    with previous.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("oversized history summary")
    try:
        baseline = json.loads(raw, object_pairs_hook=unique_fields)
        canonical_json(baseline)
        return _compare(baseline, current_summary)
    except (KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("invalid history summary") from exc


def _compare(old: Object, new: Object) -> Object:

    def key(summary: Object) -> tuple[Any, ...]:
        return (
            summary["schema"],
            summary["workload_sha256"],
            summary["mode"],
            summary["rows"],
            summary["reused"],
            {name: values["attempts"] for name, values in summary["engines"].items()},
        )

    if key(old) != key(new):
        raise ValueError("different workload, policy or attempts")
    engines = {}
    for name, run in new["engines"].items():
        prior = old["engines"][name]
        engines[name] = {
            "attempts": run["attempts"],
            "outcomes_changed": run["outcomes"] != prior["outcomes"],
            "delta_bytes": run["report_bytes"] - prior["report_bytes"],
            "delta_ms": {k: round(t - prior["ms"][k], 3) for k, t in run["ms"].items()},
        }
    return {
        "decisions_changed": old["decision_sha256"] != new["decision_sha256"],
        "runtime_changes": sorted(
            k
            for k in old["runtime"].keys() | new["runtime"].keys()
            if old["runtime"].get(k) != new["runtime"].get(k)
        ),
        "engines": engines,
    }
