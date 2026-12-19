"""Replay the positive orifice example using exact arithmetic and non-unit conversion."""

import json
from collections.abc import Mapping
from fractions import Fraction
from math import prod
from pathlib import Path
from typing import Any

from nsforge.domain.measurement_design import design

BASE = Path(__file__).resolve().parents[1] / "examples/design/indirect-area.json"
SPEC = json.loads(BASE.read_text(encoding="utf-8"))
STATE = {"area": 2, "speed": 6, "drive": 9, "flow": 12, "gain": 5, "signal": 60}


def value(row: dict[str, str], state: Mapping[str, int | Fraction]) -> Fraction:
    answer = Fraction(1)
    for key, exponent in row.items():
        answer *= Fraction(state[key]) ** int(exponent)
    return answer


def test_reading_cannot_resolve_area_even_with_flow_and_calibration() -> None:
    redundant = {k: SPEC["candidates"][k] for k in ("reading_squared", "flow_meter", "gain_check")}
    result: dict[str, Any] = design({**SPEC, "candidates": redundant})
    assert result["status"] == "insufficient_candidates"
    active = SPEC["laws"] | SPEC["observations"]
    for field, extra in (("log2_ratio", {}), ("log2_ratio_even_with_all", redundant)):
        delta = result[field]
        changed = {k: v * Fraction(2) ** int(delta[k]) for k, v in STATE.items()}
        assert changed["area"] == 2 * STATE["area"]
        if extra:
            assert changed["drive"] == Fraction(STATE["drive"], 4)
        for row in (active | extra).values():
            assert value(row, changed) == value(row, STATE)


def test_minimal_instrument_pairs_reconstruct_with_nonunit_conversion() -> None:
    result: dict[str, Any] = design(SPEC)
    assert result["status"] == "additional_measurements"
    assert result["minimum_extra"] == 2
    expected = {
        frozenset([x, y])
        for x in ("flow_meter", "gain_check")
        for y in ("drive_meter", "speed_meter")
    }
    assert {frozenset(p["add"]) for p in result["plans"]} == expected
    assert len(result["plans"]) == len(expected)
    for plan in result["plans"]:
        extra = {k: SPEC["candidates"][k] for k in plan["add"]}
        observations = SPEC["observations"] | extra
        exact: dict[str, Any] = design({**SPEC, "observations": observations, "candidates": {}})
        assert exact["status"] == "identified"
        rows = SPEC["laws"] | observations
        rhs = {name: value(row, STATE) for name, row in rows.items()}
        assert rhs["conversion"] == 4
        # Square both sides first. All powers become integers and all values are positive.
        for cert in (plan, exact["plans"][0]):
            squared = {k: 2 * Fraction(w) for k, w in cert["powers"].items()}
            assert all(n.denominator == 1 for n in squared.values())
            assert prod(rhs[k] ** int(n) for k, n in squared.items()) == STATE["area"] ** 2
