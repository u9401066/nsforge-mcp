"""Exact identifiability of linear and positive monomial observables.

All rows act on differences between two states with the same known offsets.
A target in the row span has a reconstruction certificate. Otherwise a vector
in the null space changes the target without changing any measured value.
"""

import re
from fractions import Fraction
from itertools import combinations
from typing import Any

type Vector = tuple[Fraction, ...]
type Rows = dict[str, Vector]
type Basis = dict[int, tuple[Vector, Vector]]


def _name(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch("[a-zA-Z][a-zA-Z0-9_]{0,47}", value):
        raise ValueError("use identifiers of 1 to 48 ASCII letters, digits or underscores")
    return value


def _coefficient(value: object) -> Fraction:
    if not isinstance(value, str) or not re.fullmatch(
        r"-?[0-9]{1,12}(?:\.[0-9]{1,12}|/[1-9][0-9]{0,11})?", value
    ):
        raise ValueError("use exact decimal or rational strings, up to 12 digits per part")
    return Fraction(value)


def _row(raw: object, variables: list[str]) -> Vector:
    if not isinstance(raw, dict) or not raw.keys() <= set(variables):
        raise ValueError("expected a row over declared variables")
    row = tuple(_coefficient(raw.get(v, "0")) for v in variables)
    if not any(row):
        raise ValueError("rows must be nonzero")
    return row


def _rows(raw: object, variables: list[str], limit: int) -> Rows:
    if not isinstance(raw, dict) or len(raw) > limit:
        raise ValueError(f"expected at most {limit} named rows")
    return {_name(k): _row(raw[k], variables) for k in sorted(raw)}


def _subtract(x: Vector, scale: Fraction, y: Vector) -> Vector:
    return tuple(a - scale * b for a, b in zip(x, y, strict=True))


def _reduce(row: Vector, weights: Vector, basis: Basis) -> tuple[Vector, Vector]:
    for pivot, (vector, coefficients) in sorted(basis.items()):
        scale = row[pivot]
        if scale:
            row = _subtract(row, scale, vector)
            if weights:
                weights = _subtract(weights, scale, coefficients)
    return row, weights


def _extend(basis: Basis, row: Vector, unit: Vector) -> Vector | None:
    """Insert a pivot or return a zero-row combination with the new row at +1."""
    row, weights = _reduce(row, unit, basis)
    for pivot, value in enumerate(row):
        if value:
            basis[pivot] = tuple(x / value for x in row), tuple(x / value for x in weights)
            return None
    return weights


def _dot(x: Vector, y: Vector) -> Fraction:
    return sum((a * b for a, b in zip(x, y, strict=True)), Fraction(0))


def _replay(rows: Rows, weights: Vector, expected: Vector) -> dict[str, str]:
    # Replay against original columns independently of the elimination order.
    reconstructed = tuple(_dot(weights, col) for col in zip(*rows.values(), strict=True))
    if reconstructed != expected:
        raise ArithmeticError("invalid row-span certificate")
    return {name: str(w) for name, w in zip(rows, weights, strict=True) if w}


def _certificate(basis: Basis, target: Vector, rows: Rows) -> dict[str, str] | None:
    residual, negative = _reduce(target, (Fraction(0),) * len(rows), basis)
    if any(residual):
        return None
    weights = tuple(-x for x in negative)
    return _replay(rows, weights, target)


def _witness(basis: Basis, target: Vector, active: Rows, variables: list[str]) -> dict[str, str]:
    residual, _ = _reduce(target, (), basis)
    free = next(i for i, x in enumerate(residual) if x)
    delta = [Fraction(0)] * len(target)
    delta[free] = 1 / residual[free]
    for pivot, (row, _) in sorted(basis.items(), reverse=True):
        delta[pivot] = -_dot(row, tuple(delta))
    direction = tuple(delta)
    if _dot(target, direction) != 1 or any(_dot(row, direction) for row in active.values()):
        raise ArithmeticError("invalid null-space witness")
    return {name: str(x) for name, x in zip(variables, direction, strict=True)}


def design(spec: dict[str, Any]) -> dict[str, object]:
    """Find all smallest subsets within the supplied finite candidate list."""
    # On the full positive orthant log2 is a bijection. Exponents become
    # linear rows and a unit log difference doubles the target exactly.
    model = spec.get("model", "linear_state_differences")
    if model not in ("linear_state_differences", "positive_monomials"):
        raise ValueError("expected linear_state_differences or positive_monomials")
    options = {"model", "laws", "observations", "candidates", "include_dependencies"}
    required = {"variables", "target"}
    if not required <= spec.keys() <= required | options:
        raise ValueError("expected variables, target and optional design fields")
    include = spec.get("include_dependencies", False)
    if not isinstance(include, bool):
        raise ValueError("include_dependencies must be a boolean")
    raw = spec["variables"]
    if not isinstance(raw, list) or not 1 <= len(raw) <= 24:
        raise ValueError("provide 1 to 24 variables")
    variables = [_name(v) for v in raw]
    if len(set(variables)) != len(variables):
        raise ValueError("duplicate variable")
    target = _row(spec["target"], variables)
    laws = _rows(spec.get("laws", {}), variables, 24)
    observations = _rows(spec.get("observations", {}), variables, 24)
    candidates = _rows(spec.get("candidates", {}), variables, 8)
    active = laws | observations
    rows = active | candidates
    if len(rows) != len(laws) + len(observations) + len(candidates):
        raise ValueError("row names must be unique across all three groups")
    units = {k: tuple(Fraction(i == j) for j in range(len(rows))) for i, k in enumerate(rows)}
    base: Basis = {}
    independent: list[str] = []
    relations: dict[str, dict[str, str]] = {}
    for name, row in active.items():
        dependency = _extend(base, row, units[name])
        if include:
            if dependency is None:
                independent.append(name)
            else:
                # Elimination uses only prior pivots. Each relation has its own
                # distinct non-pivot row, so these form a left-nullspace basis.
                relations[name] = _replay(rows, dependency, (Fraction(0),) * len(variables))
    result: dict[str, object] = {
        "model": model,
        "rank": len(base),
        "unobserved_dimension": len(variables) - len(base),
    }
    multiplicative = model == "positive_monomials"
    if include:
        result["dependencies"] = {
            "independent": independent,
            "identity": "unit_product" if multiplicative else "zero_sum",
            "relations": relations,
        }
    if multiplicative:
        result["domain"] = "strictly_positive"
        result["target_ratio_for_witness"] = "2"
    checked = 0
    for size in range(len(candidates) + 1):
        plans = []
        for names in combinations(candidates, size):
            checked += 1
            trial = base.copy()
            for name in names:
                _extend(trial, candidates[name], units[name])
            coefficients = _certificate(trial, target, rows)
            if coefficients is not None:
                key = "powers" if multiplicative else "coefficients"
                plans.append({"add": list(names), key: coefficients})
        if plans:
            return {
                **result,
                "status": "identified" if not size else "additional_measurements",
                "minimum_extra": size,
                "plans": plans,
                "subsets_checked": checked,
            }
        if size == 0:
            result["log2_ratio" if multiplicative else "invisible_delta"] = _witness(
                base, target, active, variables
            )
    # The last combination includes every candidate, even for an empty pool.
    return {
        **result,
        "status": "insufficient_candidates",
        "minimum_extra": None,
        "plans": [],
        "subsets_checked": checked,
        ("log2_ratio_even_with_all" if multiplicative else "delta_even_with_all"): _witness(
            trial, target, rows, variables
        ),
    }
