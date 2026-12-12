"""Exact linear-real entailment with Z3 and independently replayed witnesses."""

import operator
import re
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

_OPS = {"<": operator.lt, "<=": operator.le, "=": operator.eq, ">=": operator.ge, ">": operator.gt}


def _number(value: object) -> Fraction:
    if not isinstance(value, str) or not re.fullmatch(r"-?[0-9]{1,32}(?:\.[0-9]{1,32})?", value):
        raise ValueError("use signed decimal strings with up to 32 digits per part")
    return Fraction(value)


def _identifier(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,47}", value):
        raise ValueError("expected a short identifier")
    return value


@dataclass(frozen=True)
class _Row:
    terms: dict[str, Fraction]
    op: str
    rhs: Fraction

    @classmethod
    def parse(cls, value: object) -> "_Row":
        if not isinstance(value, dict) or set(value) != {"terms", "op", "rhs"}:
            raise ValueError("rows require exactly terms, op and rhs")
        terms, op = value["terms"], value["op"]
        if not isinstance(terms, dict) or not 1 <= len(terms) <= 32:
            raise ValueError("expected 1 to 32 coefficients")
        if not isinstance(op, str) or op not in _OPS:
            raise ValueError("unsupported comparison")
        return cls(
            {_identifier(k): _number(v) for k, v in terms.items()}, op, _number(value["rhs"])
        )

    def holds(self, point: dict[str, Fraction]) -> bool:
        lhs = sum(c * point[k] for k, c in self.terms.items())
        return bool(_OPS[self.op](lhs, self.rhs))


def infer(spec: dict[str, Any]) -> dict[str, object]:
    """Test both polarities. Unsatisfiable premises cannot support any claim."""
    if set(spec) != {"constraints", "claim"}:
        raise ValueError("expected constraints and claim")
    raw = spec["constraints"]
    if not isinstance(raw, dict) or not 1 <= len(raw) <= 64:
        raise ValueError("expected 1 to 64 named constraints")
    rows = {_identifier(name): _Row.parse(row) for name, row in raw.items()}
    claim = _Row.parse(spec["claim"])
    names = sorted({k for row in rows.values() for k in row.terms})
    if len(names) > 32 or not claim.terms.keys() <= set(names):
        raise ValueError("use up to 32 variables and declare claim variables in constraints")
    try:
        import z3
    except ModuleNotFoundError as exc:
        raise ValueError("install nsforge-mcp[inference] for the Z3 backend") from exc

    variables = {name: z3.Real(f"x_{i}") for i, name in enumerate(names)}

    def encode(row: _Row) -> Any:
        lhs = z3.Sum([z3.RealVal(str(c)) * variables[k] for k, c in row.terms.items()])
        return _OPS[row.op](lhs, z3.RealVal(str(row.rhs)))

    solver = z3.SolverFor("QF_LRA")
    solver.set(timeout=3000)
    labels = {f"p_{i}": name for i, name in enumerate(rows)}
    for label, name in labels.items():
        solver.assert_and_track(encode(rows[name]), z3.Bool(label))
    witnesses: dict[str, dict[str, str]] = {}
    cores: dict[str, list[str]] = {}
    for key, polarity in (("claim", True), ("negation", False)):
        solver.push()
        expr = encode(claim)
        solver.add(expr if polarity else z3.Not(expr))
        outcome = solver.check()
        if outcome == z3.unknown:
            return {"claim_status": "unknown", "reason": solver.reason_unknown()}
        if outcome == z3.sat:
            model = solver.model()
            point = {
                k: model.eval(x, model_completion=True).as_fraction() for k, x in variables.items()
            }
            if not all(r.holds(point) for r in rows.values()) or claim.holds(point) != polarity:
                raise RuntimeError("independent witness replay failed")
            witnesses[key] = {k: str(v) for k, v in point.items()}
        else:
            cores[key] = sorted(labels[str(c)] for c in solver.unsat_core())
        solver.pop()

    status = {
        (True, True): "underdetermined",
        (True, False): "supported",
        (False, True): "refuted",
        (False, False): "inconsistent",
    }["claim" in witnesses, "negation" in witnesses]
    return {
        "claim_status": status,
        "witnesses": witnesses,
        "unsat_cores": cores,
        "engine": f"Z3 {z3.get_version_string()} QF_LRA",
    }
