"""
NSForge Task Orchestrator (L3 skeleton) — drives the reification ladder.

Turns a declarative ``DerivationTaskSpec`` (L2) into an ordered, provenance-tagged
plan of tool calls, and executes the phases it can do deterministically
(concept validation, symbol registry). The symbolic-execution rungs are reified
into a plan whose steps each name the tool that would produce them — the
"birth certificate" (provenance) required by the north star. Wiring those steps
to the real derivation engine / sympy-mcp is the extension point.

Application layer: coordinates the domain spec via the ``SymbolicEngine`` domain
service (injected); performs no I/O. When an engine is wired, the DERIVATION rung
executes deterministically (compose base formulas via substitution); otherwise it
is reified into a plan. See docs/reification-ladder-direction.md.
"""

from __future__ import annotations

import keyword
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from nsforge.domain.codegen import render_python_function
from nsforge.domain.entities import Expression
from nsforge.domain.provenance import ProvenanceEntry, ProvenanceLedger
from nsforge.domain.safe_parse import SYMPY_RESERVED_NAMES
from nsforge.domain.services import SymbolicEngine, Verifier
from nsforge.domain.task_spec import (
    AcceptanceCheck,
    AcceptanceKind,
    DerivationTaskSpec,
    Modification,
)
from nsforge.domain.value_objects import MathContext, VerificationStatus

# Names that must NOT be declared as symbols (SymPy functions / constants).
_FUNCTION_NAMES = SYMPY_RESERVED_NAMES


@dataclass(frozen=True)
class Isolator:
    backend: str
    solve: Callable[[DerivationTaskSpec], tuple[str, dict[str, Any]]]


type ExecutionEventSink = Callable[[str, str, str, dict[str, object]], None]


def _verdict(ok: bool) -> str:
    """Map a boolean oracle result to an acceptance status string."""
    return "verified" if ok else "failed"


class LadderPhase(StrEnum):
    """The four rungs of the reification ladder."""

    CONCEPT = "concept"
    SYMBOL = "symbol"
    DERIVATION = "derivation"
    ALGORITHM = "algorithm"


class PhaseStatus(StrEnum):
    OK = "ok"  # executed deterministically
    PLANNED = "planned"  # reified into a plan; needs engine/tool execution
    SKIPPED = "skipped"
    FAILED = "failed"


@dataclass(frozen=True)
class PlannedStep:
    """One reified, provenance-tagged intended tool call."""

    phase: LadderPhase
    tool: str  # the tool that would produce this entity (its "birth certificate")
    purpose: str
    args: dict[str, Any] = field(default_factory=dict)
    executor: str = "local"  # local | internal | external


@dataclass(frozen=True)
class PhaseResult:
    phase: LadderPhase
    status: PhaseStatus
    detail: str = ""
    steps: list[PlannedStep] = field(default_factory=list)


@dataclass(frozen=True)
class AcceptanceOutcome:
    """The result of executing one acceptance oracle against the derived result."""

    kind: str
    status: str  # verified | failed | inconclusive | error
    detail: str = ""


@dataclass(frozen=True)
class AttemptOutcome:
    """One self-correction attempt: a derivation path and whether it verified."""

    label: str  # "base" or "alternative:<id>"
    derived: str
    verified: bool
    detail: str = ""


@dataclass(frozen=True)
class TaskRunResult:
    spec_name: str
    ok: bool
    phases: list[PhaseResult] = field(default_factory=list)
    derived_expression: str = ""  # set when the DERIVATION rung executes on an engine
    generated_code: str = ""  # set when the ALGORITHM rung reifies code
    acceptance: list[AcceptanceOutcome] = field(default_factory=list)
    verified: bool = True  # False if any acceptance oracle did not pass
    attempts: list[AttemptOutcome] = field(default_factory=list)  # self-correction log
    provenance: ProvenanceLedger = field(default_factory=ProvenanceLedger)  # birth certificates

    @property
    def backend_receipt(self) -> dict[str, Any]:
        for phase in self.phases:
            for step in phase.steps:
                if step.tool == step.args.get("backend") and "steps" in step.args:
                    return {"derivation_receipt": step.args}
        return {}

    @property
    def plan(self) -> list[PlannedStep]:
        steps: list[PlannedStep] = []
        for phase in self.phases:
            steps.extend(phase.steps)
        return steps


@dataclass
class TaskOrchestrator:
    """Drives a ``DerivationTaskSpec`` through the reification ladder."""

    spec: DerivationTaskSpec
    engine: SymbolicEngine | None = None  # inject an engine to execute the DERIVATION rung
    verifier: Verifier | None = None  # inject to execute DIMENSIONAL acceptance oracles
    event_sink: ExecutionEventSink | None = field(default=None, repr=False)
    require_verification: bool = False
    isolator: Isolator | None = None

    def _emit(
        self,
        phase: str,
        status: str,
        tool: str,
        payload: dict[str, object] | None = None,
    ) -> None:
        if self.event_sink is not None:
            self.event_sink(phase, status, tool, payload or {})

    def plan(self) -> list[PlannedStep]:
        """Reify the spec into an ordered list of intended tool calls."""
        steps: list[PlannedStep] = []

        # SYMBOL rung: introduce every symbol into the registry.
        for sym, meta in self.spec.given.items():
            steps.append(
                PlannedStep(
                    LadderPhase.SYMBOL,
                    "sympy-mcp:intro_many",
                    f"introduce given symbol {sym} ({meta})",
                    {"symbol": sym},
                    "external",
                )
            )
        for sym in self.spec.unknowns:
            steps.append(
                PlannedStep(
                    LadderPhase.SYMBOL,
                    "sympy-mcp:intro_many",
                    f"introduce unknown {sym}",
                    {"symbol": sym},
                    "external",
                )
            )

        # DERIVATION rung: load base formulas, apply modifications, solve.
        for base in self.spec.base_formulas:
            steps.append(
                PlannedStep(
                    LadderPhase.DERIVATION,
                    "derivation_load_formula",
                    f"load base formula: {base}",
                    {"formula": base},
                )
            )
        for mod in self.spec.modifications:
            steps.append(
                PlannedStep(
                    LadderPhase.DERIVATION,
                    "derivation_substitute",
                    f"apply modification {mod.id}",
                    {"modification": mod.id, "expression": mod.expression},
                )
            )
        for unknown in self.spec.unknowns:
            steps.append(
                PlannedStep(
                    LadderPhase.DERIVATION,
                    "derivation_solve_for",
                    f"solve for {unknown}",
                    {"target": unknown},
                )
            )
        acceptance_tools = {
            AcceptanceKind.EQUIVALENCE: ("verify_equality", "local"),
            AcceptanceKind.BOUNDARY: ("internal:boundary_check", "internal"),
            AcceptanceKind.LIMIT: ("calculate_limit", "local"),
            AcceptanceKind.DIMENSIONAL: ("check_dimensions", "local"),
        }
        for check in self.spec.acceptance:
            tool, executor = acceptance_tools[check.kind]
            steps.append(
                PlannedStep(
                    LadderPhase.DERIVATION,
                    tool,
                    check.description or f"acceptance oracle: {check.kind.value}",
                    dict(check.params),
                    executor,
                )
            )

        # ALGORITHM rung: reify the verified derivation into code.
        steps.append(
            PlannedStep(
                LadderPhase.ALGORITHM,
                "internal:render_pseudocode",
                "reify the verified derivation into human-checkable pseudocode",
                executor="internal",
            )
        )
        steps.append(
            PlannedStep(
                LadderPhase.ALGORITHM,
                "internal:generate_python_function",
                "compile pseudocode into provenance-bound executable code",
                executor="internal",
            )
        )
        return steps

    def run(self) -> TaskRunResult:
        """Execute the deterministic phases; reify the rest into a plan."""
        phases: list[PhaseResult] = []
        plan = self.plan()

        # CONCEPT: validate coherence (deterministic).
        self._emit("concept", "running", "task.validate")
        problems = self.spec.validate()
        if problems:
            phases.append(PhaseResult(LadderPhase.CONCEPT, PhaseStatus.FAILED, "; ".join(problems)))
            self._emit(
                "concept",
                "failed",
                "task.validate",
                {"problem_count": len(problems)},
            )
            return TaskRunResult(self.spec.name, ok=False, phases=phases)
        phases.append(PhaseResult(LadderPhase.CONCEPT, PhaseStatus.OK, f"goal: {self.spec.goal}"))
        self._emit("concept", "ok", "task.validate")

        # SYMBOL: build the registry (deterministic).
        symbol_steps = [s for s in plan if s.phase is LadderPhase.SYMBOL]
        phases.append(
            PhaseResult(
                LadderPhase.SYMBOL,
                PhaseStatus.OK,
                f"{len(self.spec.symbols)} symbols: {', '.join(sorted(self.spec.symbols))}",
                symbol_steps,
            )
        )
        self._emit(
            "symbol",
            "ok",
            "task.register_symbols",
            {"symbol_count": len(self.spec.symbols)},
        )

        # DERIVATION + VERIFY with self-correction: try the base derivation, then
        # each alternative candidate, stopping at the first that passes acceptance.
        derived_expression = ""
        acceptance: list[AcceptanceOutcome] = []
        verified = True
        attempts: list[AttemptOutcome] = []
        provenance = ProvenanceLedger()
        if self.engine is not None:
            self._emit("derivation", "running", "task.derive")
            candidates: list[Modification | None] = [None, *self.spec.alternatives]
            derivation_result: PhaseResult | None = None
            for candidate in candidates:
                extra = [candidate] if candidate is not None else []
                phase, derived = self._execute_derivation(extra)
                oracles = (
                    self._execute_acceptance(derived) if derived and self.spec.acceptance else []
                )
                ok = bool(derived) and all(o.status == "verified" for o in oracles)
                label = "base" if candidate is None else f"alternative:{candidate.id}"
                attempts.append(AttemptOutcome(label, derived, ok, phase.detail))
                self._emit(
                    "derivation",
                    phase.status.value,
                    "task.derive_candidate",
                    {"candidate": label, "has_result": bool(derived)},
                )
                for outcome in oracles:
                    verification_tool = {
                        AcceptanceKind.EQUIVALENCE.value: "verify_equality",
                        AcceptanceKind.BOUNDARY.value: "internal:boundary_check",
                        AcceptanceKind.LIMIT.value: "calculate_limit",
                        AcceptanceKind.DIMENSIONAL.value: "check_dimensions",
                    }.get(outcome.kind, "internal:acceptance")
                    self._emit(
                        "verification",
                        outcome.status,
                        verification_tool,
                        {"candidate": label},
                    )
                derivation_result = phase
                derived_expression, acceptance, verified = derived, oracles, ok
                if ok:
                    break
            assert derivation_result is not None  # candidates always has the base
            phases.append(derivation_result)
            if derived_expression:
                provenance = self._build_ledger(derivation_result, derived_expression)
        else:
            derivation_steps = [s for s in plan if s.phase is LadderPhase.DERIVATION]
            phases.append(
                PhaseResult(
                    LadderPhase.DERIVATION,
                    PhaseStatus.PLANNED,
                    f"{len(derivation_steps)} planned tool calls "
                    "(wire to derivation engine / sympy-mcp)",
                    derivation_steps,
                )
            )
            self._emit(
                "derivation",
                "planned",
                "task.derive",
                {"planned_steps": len(derivation_steps)},
            )

        # ALGORITHM: reify the derivation into code ONLY when its provenance is
        # complete — the north star enforced as architecture (no un-sourced code).
        generated_code = ""
        verification_eligible = verified and (bool(acceptance) or not self.require_verification)
        if (
            derived_expression
            and self.engine is not None
            and provenance.is_complete
            and verification_eligible
        ):
            algo_result, generated_code = self._execute_algorithm(derived_expression)
            phases.append(algo_result)
            self._emit(
                "algorithm",
                "materialized",
                "internal:generate_python_function",
                {"has_artifact": True},
            )
        elif derived_expression and self.engine is not None:
            if not provenance.is_complete:
                refusal = "derivation lacks complete provenance"
            elif not verified:
                refusal = "verification failed"
            else:
                refusal = "trusted verification evidence is required"
            phases.append(
                PhaseResult(
                    LadderPhase.ALGORITHM,
                    PhaseStatus.PLANNED,
                    f"refused: {refusal} (no code emitted)",
                )
            )
            self._emit(
                "algorithm",
                "blocked",
                "internal:generate_python_function",
                {"reason": refusal},
            )
        else:
            algo_steps = [s for s in plan if s.phase is LadderPhase.ALGORITHM]
            phases.append(
                PhaseResult(
                    LadderPhase.ALGORITHM,
                    PhaseStatus.PLANNED,
                    "pseudocode -> code (needs the verified derivation)",
                    algo_steps,
                )
            )
            self._emit(
                "algorithm",
                "planned",
                "internal:generate_python_function",
                {"has_derivation": False},
            )

        return TaskRunResult(
            self.spec.name,
            ok=True,
            phases=phases,
            derived_expression=derived_expression,
            generated_code=generated_code,
            acceptance=acceptance,
            verified=verified,
            attempts=attempts,
            provenance=provenance,
        )

    def _execute_derivation(
        self, extra_mods: list[Modification] | None = None
    ) -> tuple[PhaseResult, str]:
        """Compose the base formulas via substitution using the injected engine.

        Deterministically resolves "lhs = rhs" base formulas into a single derived
        expression for the primary unknown, recording each substitution with
        provenance. Falls back to PLANNED (an extension point for the derivation
        engine / sympy-mcp handoff) for anything it cannot handle.

        Returns (phase_result, derived_expression).
        """
        engine = self.engine
        assert engine is not None  # guarded by caller

        backend = self.spec.metadata.get("derivation_backend", "sympy")
        if backend != "sympy":
            if self.isolator is None or self.isolator.backend != backend:
                raise ValueError("unsupported derivation backend for this operation")
            derived, receipt = self.isolator.solve(self.spec)
            self._emit("derivation", "ok", backend, receipt)
            step = PlannedStep(
                LadderPhase.DERIVATION,
                backend,
                "isolate the scalar target with the selected backend",
                receipt,
            )
            return PhaseResult(LadderPhase.DERIVATION, PhaseStatus.OK, derived, [step]), derived

        # Declare every identifier as a symbol so digit-suffixed names (C0, V1,
        # k10) parse as single symbols instead of implicit products (C*0).
        context = self._symbol_context()

        # Split "lhs = rhs" base formulas into (lhs_symbol, rhs_str).
        defs: list[tuple[str, str]] = []
        for formula in self.spec.base_formulas:
            if "=" not in formula:
                return (
                    PhaseResult(
                        LadderPhase.DERIVATION,
                        PhaseStatus.PLANNED,
                        f"base formula is not an equation: {formula!r} (needs handoff)",
                    ),
                    "",
                )
            lhs, rhs = formula.split("=", 1)
            defs.append((lhs.strip(), rhs.strip()))

        # Target = the definition whose LHS is an unknown (else the first).
        unknowns = set(self.spec.unknowns)
        target_idx = next((i for i, (lhs, _) in enumerate(defs) if lhs in unknowns), 0)
        target_lhs, target_rhs = defs[target_idx]

        working = engine.parse(target_rhs, context)
        self._emit(
            "derivation",
            "ok" if working.is_valid else "failed",
            "engine.parse",
            {"operation": "parse_target", "output": working.raw},
        )
        if not working.is_valid:
            return (
                PhaseResult(
                    LadderPhase.DERIVATION,
                    PhaseStatus.PLANNED,
                    f"could not parse target formula: {target_rhs!r} (needs handoff)",
                ),
                "",
            )

        # Substitution rules: other base formulas + modifications with a target.
        rules: list[tuple[str, str, str]] = []  # (symbol, replacement, source)
        for i, (lhs, rhs) in enumerate(defs):
            if i != target_idx and lhs:
                rules.append((lhs, rhs, "base_formula"))
        for mod in [*self.spec.modifications, *(extra_mods or [])]:
            if mod.target and mod.expression:
                rules.append((mod.target, mod.expression, f"modification:{mod.id}"))

        # Apply each substitution rule once, in order (give base formulas
        # target-first so a single pass resolves the chain). A single pass also
        # keeps self-referential modifications (e.g. F -> F - mu*N) from runaway
        # re-application.
        steps: list[PlannedStep] = []
        for symbol, replacement, source in rules:
            repl = engine.parse(replacement, context)
            if not repl.is_valid:
                continue
            substituted = engine.substitute(working, {symbol: repl.sympy_expr}, context)
            if substituted.raw != working.raw:
                before = working.raw
                steps.append(
                    PlannedStep(
                        LadderPhase.DERIVATION,
                        "engine.substitute",
                        f"substitute {symbol} -> {replacement} (from {source})",
                        {"symbol": symbol, "replacement": replacement, "source": source},
                    )
                )
                working = substituted
                self._emit(
                    "derivation",
                    "ok",
                    "engine.substitute",
                    {
                        "input": before,
                        "output": working.raw,
                        "symbol": symbol,
                        "source": source,
                    },
                )

        # A bare target on the left can still be implicit after substitution.
        primary = self.spec.unknowns[0] if self.spec.unknowns else ""

        def contains_target(expr: Expression) -> bool:
            return any(str(symbol) == primary for symbol in expr.sympy_expr.free_symbols)

        implicit = primary == target_lhs and contains_target(working)
        if primary and (primary != target_lhs or implicit):
            equation = engine.parse(f"({working.raw}) - ({target_lhs})", context)
            solutions = engine.solve(equation, primary, context) if equation.is_valid else []
            if implicit and (len(solutions) != 1 or contains_target(solutions[0])):
                return (
                    PhaseResult(
                        LadderPhase.DERIVATION,
                        PhaseStatus.PLANNED,
                        f"could not isolate a single explicit candidate for {primary} (needs handoff)",
                        steps,
                    ),
                    "",
                )
            if solutions:
                before = working.raw
                working = solutions[0]
                steps.append(
                    PlannedStep(
                        LadderPhase.DERIVATION,
                        "engine.solve",
                        f"solve {target_lhs} = ... for {primary}",
                        {"target": primary},
                    )
                )
                target_lhs = primary
                self._emit(
                    "derivation",
                    "ok",
                    "engine.solve",
                    {"input": before, "output": working.raw, "target": primary},
                )

        before = working.raw
        working = engine.simplify(working)
        self._emit(
            "derivation",
            "ok",
            "engine.simplify",
            {"input": before, "output": working.raw},
        )
        derived = f"{target_lhs} = {working.raw}"
        detail = f"executed: {derived}  ({len(steps)} step(s))"
        return (PhaseResult(LadderPhase.DERIVATION, PhaseStatus.OK, detail, steps), derived)

    def _symbol_context(self) -> MathContext:
        """Declare every identifier in the spec as a symbol.

        Prevents SymPy's implicit-multiplication parser from splitting
        digit-suffixed names (e.g. ``C0`` -> ``C*0``), essential for
        pharmacokinetic notation (C0, V1, k10, ...).
        """
        names = set(self.spec.given) | set(self.spec.unknowns)
        texts = [
            *self.spec.base_formulas,
            *(m.expression for m in self.spec.modifications),
            *(m.expression for m in self.spec.alternatives),
        ]
        for text in texts:
            for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text):
                if token not in _FUNCTION_NAMES:
                    names.add(token)
        assumptions: dict[str, dict[str, bool]] = {name: {} for name in names}
        # Apply simple sign assumptions ("k>0", "T>=0") so limits/simplifications
        # behave (e.g. lim t->oo of exp(-k*t) needs k>0).
        for raw in self.spec.assumptions:
            match = re.match(r"\s*([A-Za-z_]\w*)\s*(>=|>)\s*0\s*$", raw)
            if match:
                name, op = match.group(1), match.group(2)
                assumptions.setdefault(name, {})
                assumptions[name]["positive" if op == ">" else "nonnegative"] = True
        return MathContext(assumptions=assumptions)

    def _execute_acceptance(self, derived: str) -> list[AcceptanceOutcome]:
        """Run each acceptance oracle against the derived result (the VERIFY step).

        A derived formula is trusted only when its oracles pass -- the provenance
        of *correctness*, executed by tools rather than asserted by the agent.
        """
        engine = self.engine
        assert engine is not None  # guarded by caller

        context = self._symbol_context()
        rhs = derived.split("=", 1)[1].strip() if "=" in derived else derived
        working = engine.parse(rhs, context)
        return [self._run_oracle(check, working, context) for check in self.spec.acceptance]

    def _run_oracle(
        self, check: AcceptanceCheck, working: Expression, context: MathContext
    ) -> AcceptanceOutcome:
        """Execute a single acceptance oracle; never raises."""
        engine = self.engine
        assert engine is not None  # guarded by caller
        kind = check.kind
        params = check.params

        try:
            if kind is AcceptanceKind.EQUIVALENCE:
                ref = engine.parse(str(params.get("reference", "")), context)
                ok = ref.is_valid and engine.equals(working, ref, context)
                return AcceptanceOutcome(kind.value, _verdict(ok), f"reference={ref.raw}")

            if kind is AcceptanceKind.BOUNDARY:
                var = str(params.get("variable", ""))
                at = engine.parse(str(params.get("at", "")), context)
                got = (
                    engine.substitute(working, {var: at.sympy_expr}, context)
                    if at.is_valid
                    else working
                )
                exp = engine.parse(str(params.get("expected", "")), context)
                ok = exp.is_valid and engine.equals(got, exp, context)
                return AcceptanceOutcome(kind.value, _verdict(ok), f"{var}@{at.raw} -> {got.raw}")

            if kind is AcceptanceKind.LIMIT:
                var = str(params.get("variable", ""))
                to = str(params.get("to", ""))
                got = engine.limit(working, var, to, context)
                exp = engine.parse(str(params.get("expected", "")), context)
                ok = got.is_valid and exp.is_valid and engine.equals(got, exp, context)
                return AcceptanceOutcome(kind.value, _verdict(ok), f"lim {var}->{to}: {got.raw}")

            if kind is AcceptanceKind.DIMENSIONAL:
                if self.verifier is None:
                    return AcceptanceOutcome(kind.value, "inconclusive", "no verifier injected")
                units = {str(k): str(v) for k, v in dict(params.get("units", {})).items()}
                expected = params.get("expected_units")
                result = self.verifier.check_dimensions(
                    working, units, str(expected) if expected is not None else None
                )
                status = (
                    "error"
                    if result.status is VerificationStatus.ERROR
                    else _verdict(result.is_verified)
                )
                return AcceptanceOutcome(kind.value, status, result.message)
        except Exception as exc:  # an oracle must never crash the run
            return AcceptanceOutcome(kind.value, "error", str(exc))
        return AcceptanceOutcome(kind.value, "inconclusive", "unhandled acceptance kind")

    def _build_ledger(self, phase: PhaseResult, derived: str) -> ProvenanceLedger:
        """Assemble the derivation's provenance: base formulas (inputs), each executed
        step (its tool = birth certificate), and the final expression.
        """
        entries: list[ProvenanceEntry] = [
            ProvenanceEntry(entity=base, tool="input:base_formula", source="spec")
            for base in self.spec.base_formulas
        ]
        entries.extend(
            ProvenanceEntry(
                entity=step.purpose, tool=step.tool, source=str(step.args.get("source", ""))
            )
            for step in phase.steps
        )
        if derived:
            entries.append(
                ProvenanceEntry(
                    entity=derived,
                    tool=self.isolator.backend if self.isolator else "engine.simplify",
                    source="derivation",
                )
            )
        return ProvenanceLedger(entries=tuple(entries))

    def _execute_algorithm(self, derived: str) -> tuple[PhaseResult, str]:
        """Reify the verified derivation into an executable Python function.

        The ALGORITHM rung: assemble the derived expression into provenance-tagged
        code via the domain code renderer (no hand-writing). Returns
        (phase_result, generated_code).
        """
        engine = self.engine
        assert engine is not None  # guarded by caller

        context = self._symbol_context()
        lhs, _, rhs = derived.partition("=")
        lhs, rhs = lhs.strip(), rhs.strip()

        expr = engine.parse(rhs, context)
        rhs_syms = {str(s) for s in expr.sympy_expr.free_symbols} if expr.is_valid else set()

        parameters: list[dict[str, str]] = [
            {"name": name, "type": "float", "description": str(self.spec.given.get(name, ""))}
            for name in sorted(self.spec.given)
            if name in rhs_syms
        ]
        for name in sorted(rhs_syms - set(self.spec.given)):
            parameters.append({"name": name, "type": "float", "description": ""})

        steps: list[dict[str, str]] = [
            {
                "description": self.spec.goal or f"compute {lhs}",
                "expression": rhs,
                "result_var": lhs,
            }
        ]
        func_name = re.sub(r"\W+", "_", self.spec.name).strip("_").lower()
        if (
            not func_name
            or func_name[0].isdigit()
            or keyword.iskeyword(func_name)
            or func_name.startswith("__")
        ):
            func_name = f"derived_{func_name.lstrip('_') or 'function'}"
        code = render_python_function(
            func_name, self.spec.goal or self.spec.name, parameters, steps, [lhs]
        )
        step = PlannedStep(
            LadderPhase.ALGORITHM,
            "internal:generate_python_function",
            "reify the verified derivation into provenance-bound code",
            {"function": func_name},
            "internal",
        )
        return (
            PhaseResult(LadderPhase.ALGORITHM, PhaseStatus.OK, f"generated {func_name}()", [step]),
            code,
        )
