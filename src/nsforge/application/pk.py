"""Exact structural calculation for a fixed, positive two-compartment IV bolus model."""

from copy import deepcopy
from functools import lru_cache
from typing import Any

import sympy as sp

from nsforge.domain.measurement_design import design
from nsforge.domain.strict_provenance import canonical_sha256

OBSERVATIONS = ("absolute_known_dose", "absolute_unknown_dose", "normalized_known_dose")


@lru_cache(maxsize=1)
def _transfer() -> dict[str, Any]:
    """Recover rate constants from the monic rational response of the amount system."""
    s = sp.Symbol("s")
    k10, k12, k21 = rates = sp.symbols("k10 k12 k21", positive=True)
    matrix = sp.Matrix([[-k10 - k12, k21], [k12, -k21]])
    # Unit mass initially in the central compartment, no further input.
    response = sp.cancel(((s * sp.eye(2) - matrix).inv() * sp.Matrix([1, 0]))[0])
    num, den = (sp.Poly(expr, s) for expr in sp.fraction(response))
    if num.all_coeffs()[0] != 1 or den.all_coeffs()[0] != 1:
        raise ArithmeticError("unexpected transfer normalization")
    remainder = sp.factor(den.rem(num).as_expr())
    if remainder.is_negative is not True:
        raise ArithmeticError("cannot exclude pole cancellation")
    labels = sp.symbols("b0 a1 a0", positive=True)
    coefficients = dict(zip(labels, [num.nth(0), den.nth(1), den.nth(0)], strict=True))
    roots = sp.solve([v - k for k, v in coefficients.items()], rates, dict=True)
    if len(roots) != 1 or set(roots[0]) != set(rates):
        raise ArithmeticError("ambiguous rate recovery")
    for rate, expr in roots[0].items():
        if sp.cancel(expr.subs(coefficients) - rate) != 0:
            raise ArithmeticError("rate reconstruction failed")
    return {
        "state_matrix": [[str(x) for x in row] for row in matrix.tolist()],
        "normalized_laplace": str(response),
        "coefficient_form": "(s + b0)/(s**2 + a1*s + a0)",
        "coefficients": {str(k): str(v) for k, v in coefficients.items()},
        "denominator_mod_numerator": str(remainder),
        "recovery": {str(k): str(sp.factor(v)) for k, v in roots[0].items()},
    }


def identify(spec: dict[str, Any]) -> dict[str, Any]:
    if (
        set(spec) != {"schema", "model", "observation"}
        or spec["schema"] != "nsforge.pk/v1"
        or spec["model"] != "two_compartment_iv"
        or spec["observation"] not in OBSERVATIONS
    ):
        raise ValueError("expected nsforge.pk/v1, two_compartment_iv and one supported observation")
    observation = spec["observation"]
    transfer = deepcopy(_transfer())
    clearance, exchange, central, peripheral, dose = variables = sp.symbols(
        "CL Q Vc Vp D", positive=True
    )
    rates = {"k10": clearance / central, "k12": exchange / central, "k21": exchange / peripheral}
    active = rates.copy()
    if observation != "absolute_unknown_dose":
        active["input_mass"] = dose
    if observation != "normalized_known_dose":
        active["initial_concentration"] = dose / central
    options = {"central_volume": central, "peripheral_volume": peripheral}
    if "input_mass" not in active:
        options["input_mass"] = dose
    if "initial_concentration" not in active:
        options["initial_concentration"] = dose / central

    def powers(expr: Any) -> dict[str, str]:
        return {str(k): str(v) for k, v in expr.as_powers_dict().items()}

    base = {
        "model": "positive_monomials",
        "variables": list(map(str, variables)),
        "observations": {k: powers(v) for k, v in active.items()},
        "candidates": {k: powers(v) for k, v in options.items()},
    }
    results = {}
    missing = []
    for target in variables:
        result = design({**base, "target": powers(target)})
        if result["status"] != "identified":
            missing.append(str(target))
            delta = result["log2_ratio"]
            change = {v: v * 2 ** sp.Rational(delta.get(str(v), "0")) for v in variables}
            if (
                any(sp.cancel(v.xreplace(change) - v) != 0 for v in active.values())
                or change[target] != 2 * target
            ):
                raise ArithmeticError("invariance witness failed")
        results[str(target)] = result
    return {
        "backend": f"SymPy {sp.__version__} + exact rational row reduction",
        "scope": "Positive CL,Q,Vc,Vp,D. Central IV bolus at known t=0, empty periphery, constant linear rates, no further input. Exact continuous central curve including t=0.",
        "observation": observation,
        "units": {
            "CL": "L/h",
            "Q": "L/h",
            "Vc": "L",
            "Vp": "L",
            "D": "mg",
            "time": "h",
            "absolute": "mg/L",
            "normalized": "1",
        },
        "transfer": transfer,
        "design": base,
        "design_sha256": canonical_sha256(base),
        "parameters": results,
        "unidentified": missing,
        "formal": "unchecked",
        "limitations": "Structural only. No finite-sample, noisy-data, causal or clinical guarantee. Minimum plans are restricted to the listed candidates.",
    }
