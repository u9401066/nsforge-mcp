"""Incremental compilation for an explicitly connected, trusted local DTS file."""

import json
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing, nullcontext
from pathlib import Path
from typing import Any

from nsforge.application.routes import execute, plan, versions
from nsforge.application.scalars import SCALARS, Pool
from nsforge.domain.formula_graph import Schedule, link
from nsforge.domain.strict_provenance import canonical_sha256, content_sha256

type Object = dict[str, Any]
type Row = tuple[int, str, str, Object | None]


def _revision() -> str:
    # Also invalidate local editable builds between releases. No Git checkout required.
    root = Path(__file__).resolve().parents[1]
    return canonical_sha256(
        {str(p.relative_to(root)): content_sha256(p.read_bytes()) for p in root.rglob("*.py")}
    )


def _prior(db: sqlite3.Connection, key: str, job: Object, engines: list[str]) -> Object | None:
    record = db.execute("SELECT body,digest FROM evidence WHERE key=?", (key,)).fetchone()
    if record is None:
        return None
    raw, digest = record
    if content_sha256(raw.encode()) != digest:
        raise ValueError("damaged graph evidence")
    data = json.loads(raw)
    if data.get("key") != key or data.get("input") != job:
        raise ValueError("mismatched graph evidence")
    if data.get("status") != "accepted":
        return None
    runs = data["engines"]
    if set(runs) != set(engines) or any(r["status"] != "accepted" for r in runs.values()):
        raise ValueError("mismatched graph engines")
    return dict(runs)


def _model(runs: Object, name: str, job: Object) -> Object:
    hashes = set()
    for run in runs.values():
        report = run["report"]
        formal = report["formal"]
        model = formal["model"]
        if (
            report["verification_status"] != "verified"
            or formal["status"] != "unchecked"
            or model["schema"] != "nsforge.real/v1"
            or model["output"] != name
            or model["inputs"] != job["given"]
            or canonical_sha256(model) != formal["model_sha256"]
        ):
            raise ValueError("invalid real/v1 evidence")
        hashes.add(formal["model_sha256"])
    if len(hashes) != 1:
        raise ValueError("expected matching scalar models")
    return dict(next(iter(runs.values()))["report"]["formal"]["model"])


class LinkedJobs:
    def __init__(
        self,
        lines: Iterator[bytes | None],
        parse: Callable[[bytes | None], Object],
        mode: str,
        reuse: Path | None,
    ):
        header = parse(next(lines, b"{}"))
        tasks: list[tuple[Object, list[str]]] = []
        total = 0
        for raw in lines:
            total += len(raw or b"")
            if total > 32 * 1024 * 1024 or len(tasks) >= 10_000:
                raise ValueError("graph exceeds 10,000 tasks or 32 MiB")
            job = parse(raw)
            engines = plan(job, mode)
            if not set(engines) <= set(SCALARS):
                raise ValueError("graph supports scalar derivations only")
            tasks.append((job, engines))
        self.formulas = link(header, tasks)
        self.schedule = Schedule(header["inputs"])
        self.runtime = versions({key for f in self.formulas.values() for key in f.engines})
        self.runtime["core_sha256"] = _revision()
        self.reuse = reuse

    def rows(self, session: Pool) -> Iterator[Row]:
        prior = (
            sqlite3.connect(self.reuse.resolve().as_uri() + "?mode=ro", uri=True)
            if self.reuse
            else None
        )
        with closing(prior) if prior else nullcontext():
            source = None
            if prior is not None:
                prior.execute("PRAGMA trusted_schema=OFF")
                summary = prior.execute("SELECT body,digest FROM summary").fetchone()
                if not summary or content_sha256(summary[0].encode()) != summary[1]:
                    raise ValueError("incomplete or damaged previous graph")
                meta = json.loads(summary[0])
                if "graph" not in meta:
                    raise ValueError("reuse requires a graph store")
                source = summary[1]
                if meta["runtime"] != self.runtime or "unknown" in self.runtime.values():
                    prior = None
            yield from self._walk(session, prior, source)

    def _walk(
        self, session: Pool, prior: sqlite3.Connection | None, source: str | None
    ) -> Iterator[Row]:
        lineage: dict[str, str] = {}
        for name, item in self.formulas.items():
            job = item.job
            parents = sorted(self.formulas.keys() & job["given"].keys())
            blocked = [p for p in parents if p not in lineage]
            key = canonical_sha256([job, item.engines, {p: lineage.get(p) for p in parents}])
            body: Object = {"input": job, "parents": parents}
            if blocked:
                yield item.row, key, "blocked", {**body, "blocked_by": blocked}
                continue
            runs = _prior(prior, key, job, item.engines) if prior is not None else None
            if runs is None:
                status, runs = execute(job, item.engines, session)
            else:
                status = "accepted"
                body["reused_from"] = source
            body["engines"] = runs
            if status == "accepted":
                model = _model(runs, name, job)
                body["linked"] = self.schedule.add(model, item.unit, parents)
                lineage[name] = canonical_sha256([key, model])
            yield item.row, key, status, body
