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


def _scale_degree(tree: Tree, result_degree: int | None = None) -> int | None:
    """Sufficient syntactic homogeneity check for simultaneous positive rescaling."""
    op = tree[0]
    if op == "input":
        return 1
    if op == "result":
        return result_degree
    if op == "int":
        return 0
    a = _scale_degree(tree[1], result_degree)
    if a is None:
        return None
    if op == "exp":
        return 0 if a == 0 else None
    if op == "pow":
        return a * int(tree[2])
    b = _scale_degree(tree[2], result_degree)
    if b is None:
        return None
    if op in ("+", "-"):
        return a if a == b else None
    if op == "*":
        return a + b
    if op == "/":
        return a - b
    raise ValueError


def _common_scale(tree: Tree, conditions: list[Tree], equation: Tree) -> dict[str, object]:
    degree = _scale_degree(tree)
    if degree is None:
        return {"status": "unknown"}
    for _, left, right in [*conditions, equation]:
        a, b = _scale_degree(left, degree), _scale_degree(right, degree)
        if a is None or b is None or (a != b and ["int", 0] not in (left, right)):
            return {"status": "unknown"}
    return {
        "status": "invariant" if degree == 0 else "homogeneous",
        "degree": degree,
        "scope": "Scale every input by the same positive factor. Requires a feasible nonzero input and no additional fixed observations. No uniqueness claim.",
    }


def equation_task(spec: DerivationTaskSpec) -> dict[str, Any]:
    """Lower only the unsolved input. The solver must supply denominator guards."""
    try:
        return _export(spec, None)
    except (ValueError, SyntaxError, RecursionError) as exc:
        raise ValueError("expected a single supported real equation and explicit inputs") from exc


def candidate_model(spec: DerivationTaskSpec, derived: str) -> dict[str, Any]:
    """Reparse a proposed expression, without accepting it or releasing a proof."""
    try:
        return _export(spec, derived)["model"]
    except (ValueError, SyntaxError, RecursionError) as exc:
        raise ValueError("candidate is outside real/v1") from exc


def _export(spec: DerivationTaskSpec, derived: str | None) -> dict[str, Any]:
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

    names = {name: f"x{i}" for i, name in enumerate(inputs)}
    binders = " ".join(names.values())
    denominators: list[Tree] = []
    remaining = 256

    def lower(node: ast.expr, allow_output: bool = False) -> Tree:
        nonlocal remaining
        remaining -= 1
        if remaining < 0:
            raise ValueError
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
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "exp"
            and "exp" not in names
            and output != "exp"
            and len(node.args) == 1
            and not node.keywords
        ):
            return ["exp", lower(node.args[0], allow_output)]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return ["-", ["int", 0], lower(node.operand, allow_output)]
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            exponent = node.right
            if (
                not isinstance(exponent, ast.Constant)
                or type(exponent.value) is not int
                or not 1 <= exponent.value <= 8
            ):
                raise ValueError
            return ["pow", lower(node.left, allow_output), exponent.value]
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
        if t[0] == "exp":
            return f"(Real.exp {lean(t[1])})"
        if t[0] == "pow":
            return f"({lean(t[1])} ^ ({t[2]} : ℕ))"
        if t[0] == "int":
            return f"({t[1]} : ℝ)"
        return f"({lean(t[1])} {t[0]} {lean(t[2])})"

    if derived is not None:
        lhs, rhs = derived.split("=")
        if lhs.strip() != output:
            raise ValueError
        tree = lower(_parse(rhs))
    left, right = spec.base_formulas[0].split("=")
    sides = (_parse(left), _parse(right))
    if not any(
        isinstance(n, ast.Name) and n.id == output for side in sides for n in ast.walk(side)
    ):
        raise ValueError
    equation = ["=", *(lower(side, True) for side in sides)]
    conditions: list[Tree] = []
    for text in spec.assumptions:
        cmp = _parse(text)
        if not isinstance(cmp, ast.Compare) or len(cmp.ops) != 1 or type(cmp.ops[0]) not in REL:
            raise ValueError
        conditions.append([REL[type(cmp.ops[0])], lower(cmp.left), lower(cmp.comparators[0])])
    if derived is None:
        return {
            "schema": "nsforge.equation/v1",
            "inputs": spec.given,
            "output": output,
            "requires": conditions,
            "equation": equation,
        }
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

    def parameters(body: str) -> str:
        # All identifiers are generated here. Match whole names (x1 vs x10).
        # Retain the same arity even when a guard is True or a term cancels.
        used = set(re.findall(r"\bx[0-9]+\b", body))
        return " ".join(name if name in used else "_" + name for name in names.values())

    value = lean(tree)
    source = (
        "import Mathlib.Tactic\nnamespace NSForgeExport\n"
        f"noncomputable def value ({parameters(value)} : ℝ) : ℝ := {value}\n"
        f"def admissible ({parameters(guard)} : ℝ) : Prop := {guard}\n"
        f"def satisfies ({binders} : ℝ) : Prop := {lean(equation)}\n"
        "end NSForgeExport\n"
    )
    return {
        "status": "unchecked",
        "model": model,
        "model_sha256": canonical_sha256(model),
        "lean": source,
        "arguments": inputs,
        "common_scale": _common_scale(tree, conditions, equation),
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
