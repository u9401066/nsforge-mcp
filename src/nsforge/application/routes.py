"""Closed registry shared by CLI discovery, direct calls and batch execution.

Keys and callables are maintained here. Job data never selects a module or executable.
"""

import platform
import time
from collections.abc import Callable
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from shutil import which
from typing import Any

import sympy

from nsforge import __version__
from nsforge.application.derive import derive
from nsforge.application.pk import identify
from nsforge.application.scalars import SCALARS, WORKERS, Pool
from nsforge.domain.clearance import analyze_clearance
from nsforge.domain.measurement_design import design
from nsforge.domain.strict_provenance import canonical_json, canonical_sha256
from nsforge.domain.task_spec import validate_strict_task_spec
from nsforge.infrastructure.julia import identify_ode
from nsforge.infrastructure.linear_inference import infer

type Object = dict[str, Any]
type Solver = Callable[[Object], Object]


def _groups(job: Object) -> Object:
    from nsforge.infrastructure.dimension_groups import groups

    return groups(job)


def _conclusive(report: Object) -> bool:
    return report["claim_status"] in ("supported", "refuted")


def _ode_versions(report: Object) -> dict[str, str]:
    return {
        "julia_" + report["source"]: report["runtime"],
        "julia_solver": report["solver"],
        "julia_lock_sha256": report["manifest_sha256"],
        "julia_adapter_sha256": report["script_sha256"],
    }


@dataclass(frozen=True)
class Route:
    command: str
    selector: str
    solve: Solver
    complete: Callable[[Object], bool]
    decision: str | None = None
    runtime: Callable[[Object], dict[str, str]] | None = None
    extra: str | None = None

    def matches(self, job: Object) -> bool:
        if self.selector.startswith("nsforge."):
            return job.get("schema") == self.selector
        return self.selector in job


ROUTES = {
    "design": Route("design", "variables", design, lambda r: r["status"] == "identified"),
    "z3": Route(
        "infer",
        "constraints",
        infer,
        _conclusive,
        "claim_status",
        lambda r: {"z3": r["engine"]} if "engine" in r else {},
        "z3-solver",
    ),
    "pk": Route("pk", "nsforge.pk/v1", identify, lambda r: not r["unidentified"], "parameters"),
    "julia": Route(
        "pk-ode",
        "nsforge.pk-ode/v1",
        identify_ode,
        lambda r: set(r["parameters"].values()) == {"globally"},
        "parameters",
        _ode_versions,
        "julia",
    ),
    "clearance": Route("clearance", "rate_ratio", analyze_clearance, _conclusive),
    "pint": Route(
        "groups",
        "units",
        _groups,
        lambda r: bool(r["candidates"]),
    ),
}
COMMANDS = {r.command: r for r in ROUTES.values()}
MODES = ("auto", *SCALARS, "compare")


def inventory() -> Object:
    """Cheap prerequisites only. No import, installation or execution of an optional solver."""
    try:
        z3 = version("z3-solver")
    except PackageNotFoundError:
        z3 = None
    return {
        "scalar": list(SCALARS),
        "specialists": {
            k: {"command": r.command, "match": r.selector, "optional": r.extra}
            for k, r in ROUTES.items()
        },
        "prerequisites": {
            **{k: v for worker in WORKERS.values() for k, v in worker.prerequisites().items()},
            "julia": bool(which("julia")),
            "z3-solver": z3,
        },
        "scope": "Presence only. Solver versions, dependencies and results require a real run.",
    }


def plan(job: Object, mode: str) -> list[str]:
    selected = [key for key, route in ROUTES.items() if route.matches(job)]
    if len(selected) > 1:
        raise ValueError("ambiguous job type")
    if selected:
        return selected
    issues = validate_strict_task_spec(job)
    if issues:
        raise ValueError(canonical_json(issues))
    if not job.get("acceptance"):
        raise ValueError("batch requires explicit acceptance checks")
    metadata = job.get("metadata", {})
    if "derivation_backend" in metadata:
        requested = metadata["derivation_backend"]
        if requested not in SCALARS or mode not in ("auto", requested):
            raise ValueError("unknown or conflicting explicit backend")
        return [requested]
    if mode == "compare":
        return list(SCALARS)
    return [SCALARS[0] if mode == "auto" else mode]


def run_engine(job: Object, engine: str, session: Pool) -> tuple[str, Object]:
    if engine in ROUTES:
        route = ROUTES[engine]
        result = route.solve(job)
        return ("completed" if route.complete(result) else "review", result)
    if engine not in SCALARS:
        raise ValueError("unsupported scalar backend")
    effective = {**job, "metadata": {**job.get("metadata", {}), "derivation_backend": engine}}
    report: Object = derive(effective, pool=session)
    report["effective_input_sha256"] = canonical_sha256(effective)
    if report["verification_status"] != "verified":
        return "failed", report
    return ("accepted" if report["formal"].get("model_sha256") else "review", report)


def decision(name: str, attempt: Object) -> Object:
    """Ignore timestamps, random provenance IDs and solver-specific witness choices."""
    report = attempt["report"]
    if name in SCALARS:
        result = report.get("formal", {}).get("model_sha256")
    else:
        field = ROUTES[name].decision
        result = report.get(field) if field else report
    return {"status": attempt["status"], "result": result}


def execute(job: Object, engines: list[str], session: Pool) -> tuple[str, Object]:
    runs: Object = {}
    for engine in engines:
        start = time.perf_counter_ns()
        try:
            status, report = run_engine(job, engine, session)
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


def versions(active: set[str]) -> Object:
    versions = {
        "nsforge": __version__,
        "python": platform.python_version(),
        "sympy": sympy.__version__,
        "pint": version("pint"),
        "numpy": version("numpy"),
        "system": platform.system(),
        "arch": platform.machine(),
    }
    for name in sorted(active):
        if name in WORKERS:
            versions.update(WORKERS[name].versions())
    return versions
