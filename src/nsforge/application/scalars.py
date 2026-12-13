"""Host-owned scalar adapters. A batch owns its workers, individual calls own one."""

from contextlib import ExitStack, closing
from typing import Any, Protocol

from nsforge.application.task_orchestrator import Isolator
from nsforge.domain.formal_export import candidate_model, equation_task
from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.domain.task_spec import DerivationTaskSpec
from nsforge.infrastructure.cortex import CortexSession

type Object = dict[str, Any]


class Worker(Protocol):
    @staticmethod
    def versions() -> dict[str, str]: ...

    @staticmethod
    def prerequisites() -> Object: ...

    def request(self, task: Object) -> Object: ...
    def close(self) -> None: ...
    def metrics(self) -> dict[str, int]: ...


# Only reviewed classes can execute. No entry point names or shell commands from JSON.
WORKERS: dict[str, type[Worker]] = {"cortex/v1": CortexSession}
SCALARS = ("sympy", *WORKERS)


class Pool(ExitStack):
    def __init__(self) -> None:
        super().__init__()
        self.opened: dict[str, Worker] = {}

    def worker(self, name: str) -> Worker:
        if name not in self.opened:
            self.opened[name] = self.enter_context(closing(WORKERS[name]()))
        return self.opened[name]


def select_isolator(spec: Object, pool: Pool | None = None) -> Isolator | None:
    name = spec.get("metadata", {}).get("derivation_backend", "sympy")
    if name == "sympy":
        return None
    if not isinstance(name, str) or name not in WORKERS:
        raise ValueError("unknown derivation_backend")

    def solve(dts: DerivationTaskSpec) -> tuple[str, Object]:
        if not dts.acceptance:
            raise ValueError(f"{name} in task_run requires an explicit acceptance check")
        task = equation_task(dts)
        if pool is not None:
            report = pool.worker(name).request(task)
        else:
            with closing(WORKERS[name]()) as worker:
                report = worker.request(task)
        return _checked(name, dts, task, report)

    return Isolator(name, solve)


def _checked(
    name: str, spec: DerivationTaskSpec, task: Object, report: Object
) -> tuple[str, Object]:
    """Transport is checked before the independent strict acceptance oracles run."""
    if not isinstance(report, dict) or not isinstance(report.get("derived_expression"), str):
        raise ValueError("invalid scalar result")
    derived = report["derived_expression"]
    expected = candidate_model(spec, derived)
    formal = report.get("formal")
    if (
        report.get("input_digest") != canonical_sha256(task)
        or report.get("backend") != name
        or not isinstance(formal, dict)
        or formal.get("status") != "unchecked"
        or expected != formal.get("model")
        or canonical_sha256(expected) != formal.get("model_sha256")
        or not isinstance(report.get("steps"), list)
        or not report["steps"]
        or not isinstance(report.get("source"), str)
        or not report["source"]
    ):
        raise ValueError("isolation result does not round-trip through real/v1")
    return derived, {
        "backend": name,
        "source": report["source"],
        "input_digest": report["input_digest"],
        "steps": report["steps"],
        "model_sha256": formal["model_sha256"],
    }
