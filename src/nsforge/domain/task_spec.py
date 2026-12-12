"""
NSForge Derivation Task Spec (DTS) — L2 of the reification ladder.

A declarative, machine-readable description of a large derivation task, so that
any agent (Copilot / Cline / OpenHands / Hermes) can run it deterministically.
It turns a fuzzy prompt into a checkable job.

The fields map onto the reification ladder
(see docs/reification-ladder-direction.md):

    concept  -> name, goal
    symbols  -> given, unknowns, assumptions
    derive   -> base_formulas, modifications
    verify   -> acceptance

Pure domain: no I/O. Build one from a plain ``dict`` (e.g. parsed JSON) via
``DerivationTaskSpec.from_dict``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class AcceptanceKind(StrEnum):
    """Kinds of acceptance oracle used to verify a derived result."""

    DIMENSIONAL = "dimensional"  # dimensional consistency
    BOUNDARY = "boundary"  # value at a boundary condition
    LIMIT = "limit"  # behaviour in a limit
    EQUIVALENCE = "equivalence"  # equals a known reference expression


@dataclass(frozen=True)
class Modification:
    """A named modification that may be composed onto a base formula."""

    id: str
    description: str = ""
    expression: str = ""  # optional symbolic term, e.g. "-mu*N"
    target: str = ""  # optional: the symbol this modification replaces (enables auto-substitution)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Modification:
        return cls(
            id=str(data["id"]),
            description=str(data.get("description", "")),
            expression=str(data.get("expression", "")),
            target=str(data.get("target", "")),
        )


@dataclass(frozen=True)
class AcceptanceCheck:
    """A single acceptance oracle (how the derived result is verified)."""

    kind: AcceptanceKind
    description: str = ""
    params: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AcceptanceCheck:
        return cls(
            kind=AcceptanceKind(str(data["kind"])),
            description=str(data.get("description", "")),
            params=dict(data.get("params", {})),
        )


@dataclass(frozen=True)
class DerivationTaskSpec:
    """Declarative spec for a derivation task (L2)."""

    name: str
    goal: str
    given: dict[str, str] = field(default_factory=dict)  # symbol -> unit/description
    unknowns: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)  # e.g. "k>0", "T>0"
    base_formulas: list[str] = field(default_factory=list)  # ids or expressions
    modifications: list[Modification] = field(default_factory=list)
    alternatives: list[Modification] = field(default_factory=list)  # tried on acceptance failure
    acceptance: list[AcceptanceCheck] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> list[str]:
        """Return a list of problems; an empty list means the spec is coherent."""
        problems: list[str] = []
        if not self.name.strip():
            problems.append("spec.name is empty")
        if not self.goal.strip():
            problems.append("spec.goal is empty")
        if not self.unknowns:
            problems.append("spec.unknowns is empty (nothing to solve for)")
        if not self.base_formulas:
            problems.append("spec.base_formulas is empty (no starting point)")
        return problems

    @property
    def symbols(self) -> set[str]:
        """All symbol names referenced by the spec (given + unknowns)."""
        return set(self.given) | set(self.unknowns)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DerivationTaskSpec:
        return cls(
            name=str(data["name"]),
            goal=str(data["goal"]),
            given={str(k): str(v) for k, v in dict(data.get("given", {})).items()},
            unknowns=[str(u) for u in data.get("unknowns", [])],
            assumptions=[str(a) for a in data.get("assumptions", [])],
            base_formulas=[str(b) for b in data.get("base_formulas", [])],
            modifications=[Modification.from_dict(m) for m in data.get("modifications", [])],
            alternatives=[Modification.from_dict(m) for m in data.get("alternatives", [])],
            acceptance=[AcceptanceCheck.from_dict(a) for a in data.get("acceptance", [])],
            metadata=dict(data.get("metadata", {})),
        )


def validate_strict_task_spec(value: Any) -> list[dict[str, str]]:
    """Validate a compact-profile DTS before SDK coercion or domain construction."""
    issues: list[dict[str, str]] = []

    def issue(path: str, message: str) -> None:
        issues.append({"path": path, "message": message})

    if not isinstance(value, dict):
        issue("spec", "must be an object")
        return issues

    allowed = {
        "name",
        "goal",
        "given",
        "unknowns",
        "assumptions",
        "base_formulas",
        "modifications",
        "alternatives",
        "acceptance",
        "metadata",
    }
    for key in sorted(set(value) - allowed):
        issue(f"spec.{key}", "unknown field")
    for key in ("name", "goal"):
        field_value = value.get(key)
        if not isinstance(field_value, str) or not field_value.strip():
            issue(f"spec.{key}", "must be a non-empty string")
    for key in ("unknowns", "base_formulas"):
        field_value = value.get(key)
        if not isinstance(field_value, list) or not field_value:
            issue(f"spec.{key}", "must be a non-empty array of strings")
        elif any(not isinstance(item, str) for item in field_value):
            issue(f"spec.{key}", "must contain only strings")
    for key in ("assumptions",):
        field_value = value.get(key, [])
        if not isinstance(field_value, list) or any(
            not isinstance(item, str) for item in field_value
        ):
            issue(f"spec.{key}", "must be an array of strings")
    given = value.get("given", {})
    if not isinstance(given, dict) or any(
        not isinstance(key, str) or not isinstance(item, str) for key, item in given.items()
    ):
        issue("spec.given", "must be an object with string values")

    modification_fields = {"id", "description", "expression", "target"}
    for collection in ("modifications", "alternatives"):
        entries = value.get(collection, [])
        if not isinstance(entries, list):
            issue(f"spec.{collection}", "must be an array")
            continue
        for index, entry in enumerate(entries):
            path = f"spec.{collection}[{index}]"
            if not isinstance(entry, dict):
                issue(path, "must be an object")
                continue
            for key in sorted(set(entry) - modification_fields):
                issue(f"{path}.{key}", "unknown field")
            if not isinstance(entry.get("id"), str) or not entry["id"].strip():
                issue(f"{path}.id", "must be a non-empty string")
            for key in modification_fields - {"id"}:
                if key in entry and not isinstance(entry[key], str):
                    issue(f"{path}.{key}", "must be a string")

    acceptance = value.get("acceptance", [])
    if not isinstance(acceptance, list):
        issue("spec.acceptance", "must be an array")
    else:
        acceptance_fields = {"kind", "description", "params"}
        acceptance_kinds = {"dimensional", "boundary", "limit", "equivalence"}
        for index, entry in enumerate(acceptance):
            path = f"spec.acceptance[{index}]"
            if not isinstance(entry, dict):
                issue(path, "must be an object")
                continue
            for key in sorted(set(entry) - acceptance_fields):
                issue(f"{path}.{key}", "unknown field")
            if not isinstance(entry.get("kind"), str) or entry["kind"] not in acceptance_kinds:
                issue(f"{path}.kind", "must be a supported acceptance kind")
            if "description" in entry and not isinstance(entry["description"], str):
                issue(f"{path}.description", "must be a string")
            if "params" in entry and not isinstance(entry["params"], dict):
                issue(f"{path}.params", "must be an object")

    metadata = value.get("metadata", {})
    if not isinstance(metadata, dict):
        issue("spec.metadata", "must be an object")
    return issues
