"""Stream local, reviewed JSONL jobs. Keep detailed evidence off the agent channel."""

import hashlib
import json
import os
import sqlite3
import time
from collections import Counter
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path
from typing import Any, BinaryIO

from nsforge.application.graph import LinkedJobs, Row
from nsforge.application.routes import MODES, ROUTES, decision, execute, plan, versions
from nsforge.application.scalars import Pool
from nsforge.domain.strict_provenance import canonical_json, canonical_sha256, content_sha256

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


def brief(summary: Object) -> Object:
    keys = ("rows", "reused", "outcomes", "attention", "sample_rows", "decision_sha256")
    report = {k: summary[k] for k in keys}
    if "graph" in summary:
        report["graph"] = summary["graph"]
    return report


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


def _parse(raw: bytes | None) -> Object:
    if raw is None:
        raise ValueError("line exceeds 64 KiB")
    job = json.loads(raw.decode(), object_pairs_hook=unique_fields)
    if not isinstance(job, dict):
        raise ValueError("expected JSON object")
    canonical_json(job).encode()
    return job


def _independent(
    stream: Iterator[bytes | None], db: sqlite3.Connection, mode: str, session: Pool
) -> Iterator[Row]:
    for i, raw in enumerate(stream, 1):
        try:
            job = _parse(raw)
            engines = plan(job, mode)
        except (ValueError, RecursionError) as exc:
            yield i, f"invalid-{i}", "invalid", {"error": str(exc)[:1024]}
            continue
        key = canonical_sha256(job)
        cached = db.execute("SELECT status FROM evidence WHERE key=?", (key,)).fetchone()
        if cached:
            yield i, key, cached[0], None
        else:
            status, runs = execute(job, engines, session)
            yield i, key, status, {"input": job, "engines": runs}


def batch(
    stream: BinaryIO,
    path: Path,
    mode: str = "auto",
    *,
    linked: bool = False,
    reuse: Path | None = None,
) -> Object:
    if mode not in MODES:
        raise ValueError("invalid mode")
    start = time.perf_counter_ns()
    fingerprint = hashlib.sha256()
    decisions = hashlib.sha256()
    counts: Counter[str] = Counter()
    adapters: dict[str, str] = {}
    examples: list[int] = []
    reused = review = rows = 0
    raw_jobs = _jobs(stream, fingerprint)
    if reuse is not None and not linked:
        raise ValueError("--reuse requires graph")
    graph = LinkedJobs(raw_jobs, _parse, mode, reuse) if linked else None
    os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    with closing(sqlite3.connect(path)) as db, Pool() as session:
        db.executescript("""
            CREATE TABLE evidence(key TEXT PRIMARY KEY,status TEXT,body TEXT,digest TEXT);
            CREATE TABLE items(i INTEGER PRIMARY KEY,key TEXT);
            CREATE TABLE attempts(engine TEXT,status TEXT,ns INTEGER,bytes INTEGER);
            CREATE TABLE issues(i INTEGER PRIMARY KEY,status TEXT);
            CREATE TABLE summary(body TEXT,digest TEXT);
        """)
        results = graph.rows(session) if graph else _independent(raw_jobs, db, mode, session)
        for rows, (index, key, status, body) in enumerate(results, 1):
            if body is None or "reused_from" in body:
                reused += 1
            else:
                for name, attempt in body.get("engines", {}).items():
                    report = attempt["report"]
                    route = ROUTES.get(name)
                    if route and route.runtime and attempt["status"] != "error":
                        adapters.update(route.runtime(report))
                    db.execute(
                        "INSERT INTO attempts VALUES(?,?,?,?)",
                        (
                            name,
                            attempt["status"],
                            attempt["ns"],
                            len(canonical_json(report).encode()),
                        ),
                    )
            if body is not None:
                decisions.update(
                    canonical_json(
                        [
                            key,
                            status,
                            {
                                name: decision(name, run)
                                for name, run in body.get("engines", {}).items()
                            },
                        ]
                    ).encode()
                )
                if status not in ("accepted", "completed"):
                    db.execute("INSERT INTO issues VALUES(?,?)", (index, status))
                data = canonical_json({"key": key, "status": status, **body})
                db.execute(
                    "INSERT INTO evidence VALUES(?,?,?,?)",
                    (key, status, data, content_sha256(data.encode())),
                )
            db.execute("INSERT INTO items VALUES(?,?)", (index, key))
            counts[status] += 1
            if status not in ("accepted", "completed"):
                review += 1
                if len(examples) < 5 and body is not None:
                    examples.append(index)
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
            **{k: v for worker in session.opened.values() for k, v in worker.metrics().items()},
            "processing_ms": round((time.perf_counter_ns() - start) / 1e6, 3),
            "engines": _stats(db),
            "runtime": (graph.runtime if graph else versions(set(session.opened))) | adapters,
        }
        if graph:
            db.execute("CREATE TABLE schedule(body TEXT)")
            db.execute("INSERT INTO schedule VALUES(?)", (canonical_json(graph.schedule.export()),))
            summary["graph"] = graph.schedule.summary()
        encoded = canonical_json(summary)
        db.execute("INSERT INTO summary VALUES(?,?)", (encoded, content_sha256(encoded.encode())))
        db.commit()
        return summary


def inspect(
    path: Path, row: int | None = None, *, after: int | None = None, schedule: bool = False
) -> Object:
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        summary = db.execute("SELECT body,digest FROM summary").fetchone()
        if not summary or content_sha256(summary[0].encode()) != summary[1]:
            raise ValueError("incomplete or damaged batch")
        if schedule:
            meta = json.loads(summary[0])
            if "graph" not in meta:
                raise ValueError("no graph in this store")
            value = db.execute("SELECT body FROM schedule").fetchone()
            if not value or content_sha256(value[0].encode()) != meta["graph"]["schedule_sha256"]:
                raise ValueError("damaged schedule")
            return dict(json.loads(value[0]))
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
