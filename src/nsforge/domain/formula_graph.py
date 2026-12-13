"""Link scalar equations in one explicitly declared symbol space. No evaluation or I/O."""

from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
from typing import Any

from nsforge.domain.formal_export import equation_task
from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.domain.task_spec import DerivationTaskSpec

type Object = dict[str, Any]
GRAPH = "nsforge.graph/v1"


@dataclass(frozen=True)
class Formula:
    row: int
    job: Object
    engines: list[str]
    unit: str


def _result_in_divisor(term: list[Any], divisor: bool = False) -> bool:
    if term[0] == "result":
        return divisor
    return any(
        _result_in_divisor(child, divisor or (term[0] == "/" and i == 2))
        for i, child in enumerate(term[1:], 1)
        if isinstance(child, list)
    )


def link(header: Object, tasks: list[tuple[Object, list[str]]]) -> dict[str, Formula]:
    """Resolve even forward references. Require explicit roots so typos cannot create inputs."""
    inputs = header.get("inputs")
    if (
        set(header) != {"schema", "inputs"}
        or header["schema"] != GRAPH
        or not isinstance(inputs, dict)
        or not tasks
    ):
        raise ValueError("expected graph/v1 header with inputs, then scalar tasks")
    units = inputs.copy()
    outputs = {}
    for row, (job, engines) in enumerate(tasks, 1):
        task = equation_task(DerivationTaskSpec.from_dict(job))
        name = task["output"]
        if _result_in_divisor(task["equation"]):
            raise ValueError("result in divisor requires branch analysis")
        if name in units:
            raise ValueError(f"duplicate output or shadowed input: {name}")
        unit = job.get("metadata", {}).get("output_unit")
        units[name] = unit
        outputs[name] = Formula(row, job, engines, unit)
    if any(not isinstance(u, str) or not u.strip() for u in units.values()):
        raise ValueError("require input units and metadata.output_unit on every task")
    order: TopologicalSorter[str] = TopologicalSorter()
    used = set()
    for name, task_info in outputs.items():
        parents = []
        for key, unit in task_info.job["given"].items():
            if key not in units:
                raise ValueError(f"undeclared input {key} for {name}")
            if units[key] != unit:
                raise ValueError(f"unit mismatch for {key} in {name}")
            if key in outputs:
                parents.append(key)
            used.add(key)
        order.add(name, *sorted(parents))
    if inputs.keys() - used:
        raise ValueError("unused graph inputs")
    try:
        return {key: outputs[key] for key in order.static_order()}
    except CycleError as exc:
        raise ValueError(f"cyclic formulas: {exc.args[1][:8]}") from exc


class Schedule:
    """Hash-cons pure real arithmetic. Share values only, never evidence or guards."""

    def __init__(self, inputs: dict[str, str]) -> None:
        self.steps: list[list[Any]] = []
        self.ids: dict[tuple[Any, ...], int] = {}
        self.roots = {
            name: self._intern(("input", name, unit)) for name, unit in sorted(inputs.items())
        }
        self.outputs: dict[str, Object] = {}
        self.matches: dict[tuple[str, int], str] = {}
        self.shared = 0
        self.equivalent = 0

    def _intern(self, key: tuple[Any, ...]) -> int:
        if key in self.ids:
            if key[0] != "int":
                self.shared += 1
            return self.ids[key]
        index = len(self.steps)
        self.ids[key] = index
        self.steps.append(list(key))
        return index

    def _term(self, term: list[Any]) -> int:
        op = term[0]
        if op == "result":
            raise ValueError("a denominator depends on the result, branch analysis required")
        if op == "input":
            return self.roots[term[1]]
        if op == "int":
            return self._intern((op, term[1]))
        left = self._term(term[1])
        if op == "exp":
            return self._intern((op, left))
        if op == "pow":
            return self._intern((op, left, term[2]))
        if op not in ("+", "-", "*", "/"):
            raise ValueError("unsupported real/v1 operator")
        right = self._term(term[2])
        if op in ("+", "*") and left > right:
            left, right = right, left
        return self._intern((op, left, right))

    def add(self, model: Object, unit: str, parents: list[str]) -> Object:
        name = model["output"]
        guards = [[op, self._term(a), self._term(b)] for op, a, b in model["requires"]]
        root = self._term(model["expression"])
        self.roots[name] = root
        first = self.matches.setdefault((unit, root), name)
        if first != name:
            self.equivalent += 1
        data = {
            "value": root,
            "unit": unit,
            "requires": guards,
            "parents": parents,
            "same_expression_as": first if first != name else None,
        }
        self.outputs[name] = data
        return data

    def export(self) -> Object:
        return {
            "schema": "nsforge.schedule/v1",
            "formal": "unchecked",
            "steps": self.steps,
            "outputs": self.outputs,
        }

    def summary(self) -> Object:
        return {
            "unique_steps": len(self.steps),
            "shared_operations": self.shared,
            "same_expressions": self.equivalent,
            "schedule_sha256": canonical_sha256(self.export()),
        }
