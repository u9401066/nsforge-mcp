"""Lower a supported scalar task to a real expression tree and Lean obligations."""

import ast
import re
from typing import Any

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.domain.task_spec import DerivationTaskSpec

type Tree = list[Any]
OPS: dict[type[ast.operator], str] = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/"}
REL: dict[type[ast.cmpop], str] = {
    ast.Lt: "<",
    ast.LtE: "≤",
    ast.Gt: ">",
    ast.GtE: "≥",
    ast.Eq: "=",
    ast.NotEq: "≠",
}


def _parse(text: str) -> ast.expr:
    if len(text) > 512 or not re.fullmatch(r"[a-zA-Z0-9_ ()+*/<>=!.-]+", text):
        raise ValueError
    return ast.parse(text.strip(), mode="eval").body


def _export(spec: DerivationTaskSpec, derived: str) -> dict[str, Any]:
    if (
        len(spec.unknowns) != 1
        or len(spec.base_formulas) != 1
        or spec.modifications
        or spec.alternatives
    ):
        raise ValueError
    inputs = sorted(spec.given)
    output = spec.unknowns[0]
    if not 1 <= len(inputs) <= 32 or output in inputs or len(spec.assumptions) > 16:
        raise ValueError
    if not all(re.fullmatch("[A-Za-z][A-Za-z0-9_]*", n) for n in [*inputs, output]):
        raise ValueError
    lhs, rhs = derived.split("=")
    if lhs.strip() != output:
        raise ValueError
    names = {name: f"x{i}" for i, name in enumerate(inputs)}
    binders = " ".join(names.values())
    denominators: list[Tree] = []

    def lower(node: ast.expr, allow_output: bool = False) -> Tree:
        if isinstance(node, ast.Name):
            if node.id in names:
                return ["input", node.id]
            if allow_output and node.id == output:
                return ["result"]
        if (
            isinstance(node, ast.Constant)
            and type(node.value) is int
            and node.value.bit_length() <= 53
        ):
            return ["int", node.value]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return ["-", ["int", 0], lower(node.operand, allow_output)]
        if isinstance(node, ast.BinOp) and type(node.op) in OPS:
            a, b = lower(node.left, allow_output), lower(node.right, allow_output)
            if isinstance(node.op, ast.Div) and b not in denominators:
                denominators.append(b)
            return [OPS[type(node.op)], a, b]
        raise ValueError

    def lean(t: Tree) -> str:
        if t[0] == "input":
            return names[t[1]]
        if t[0] == "result":
            return f"(value {binders})"
        if t[0] == "int":
            return f"({t[1]} : ℝ)"
        return f"({lean(t[1])} {t[0]} {lean(t[2])})"

    tree = lower(_parse(rhs))
    left, right = spec.base_formulas[0].split("=")
    sides = (_parse(left), _parse(right))
    if not any(
        isinstance(n, ast.Name) and n.id == output for side in sides for n in ast.walk(side)
    ):
        raise ValueError
    equation = ["=", *(lower(side, True) for side in sides)]
    conditions = []
    for text in spec.assumptions:
        cmp = _parse(text)
        if not isinstance(cmp, ast.Compare) or len(cmp.ops) != 1 or type(cmp.ops[0]) not in REL:
            raise ValueError
        conditions.append([REL[type(cmp.ops[0])], lower(cmp.left), lower(cmp.comparators[0])])
    conditions.extend(["≠", d, ["int", 0]] for d in denominators)
    model = {
        "schema": "nsforge.real/v1",
        "inputs": spec.given,
        "output": output,
        "expression": tree,
        "requires": conditions,
        "equation": equation,
    }
    guard = " ∧ ".join(map(lean, conditions)) or "True"
    source = (
        "import Mathlib.Tactic\nnamespace NSForgeExport\n"
        f"noncomputable def value ({binders} : ℝ) : ℝ := {lean(tree)}\n"
        f"def admissible ({binders} : ℝ) : Prop := {guard}\n"
        f"def satisfies ({binders} : ℝ) : Prop := {lean(equation)}\n"
        "end NSForgeExport\n"
    )
    return {
        "status": "unchecked",
        "model": model,
        "model_sha256": canonical_sha256(model),
        "lean": source,
        "arguments": inputs,
    }


def formal_export(
    spec: DerivationTaskSpec, derived: str, verification_status: str
) -> dict[str, Any]:
    if verification_status != "verified":
        return {"status": "blocked", "reason": "symbolic acceptance required"}
    try:
        return _export(spec, derived)
    except (ValueError, SyntaxError, RecursionError):
        return {
            "status": "unsupported",
            "reason": "requires a single scalar arithmetic equation with explicit inputs and simple comparisons",
        }
