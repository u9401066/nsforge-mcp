"""Discover dimensionless products. No empirical relationship is assumed."""

import re
from collections.abc import Callable
from typing import Any

import pint


def groups(spec: dict[str, Any]) -> dict[str, object]:
    """Buckingham Pi candidates, checked again against the base dimensions."""
    units = spec.get("units")
    if set(spec) != {"units"} or not isinstance(units, dict) or not 1 <= len(units) <= 24:
        raise ValueError("expected a units map with 1 to 24 quantities")
    registry = pint.UnitRegistry()
    quantities = {}
    for key, unit in sorted(units.items()):
        if not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,47}", key):
            raise ValueError("invalid quantity identifier")
        if not isinstance(unit, str) or not re.fullmatch(
            r"(?:1|[A-Za-z_]{1,32})(?:[*/][A-Za-z_]{1,32}){0,5}", unit
        ):
            raise ValueError("use simple unit names combined with * or /")
        try:
            for token in re.split(r"[*/]", unit):
                if registry.Quantity(0, token).to_base_units().magnitude != 0:
                    raise ValueError("convert offset or logarithmic units to absolute units first")
            quantities[key] = registry.Unit(unit)
        except pint.PintError as exc:
            raise ValueError(f"invalid unit for {key}: {unit}") from exc

    physical = {k: u for k, u in quantities.items() if not u.dimensionless}
    # An all-dimensionless matrix has no rows. Include its trivial basis explicitly.
    products = [{k: 1} for k in quantities if k not in physical]
    pi_basis: Callable[[dict[str, Any]], list[dict[str, float]]] = registry.pi_theorem
    for powers in pi_basis(physical) if physical else []:
        product = registry.Unit("dimensionless")
        for k, exponent in powers.items():
            if exponent != int(exponent):
                raise ValueError("nonintegral basis returned by Pint")
            product *= physical[k] ** int(exponent)
        if not product.dimensionless:
            raise ValueError("candidate failed dimensional replay")
        products.append({k: int(v) for k, v in powers.items()})
    return {
        "engine": f"Pint {pint.__version__} Buckingham Pi",
        "candidates": products,
        "scope": "Dimensionless products only. No equality, constant or clinical law inferred.",
    }
