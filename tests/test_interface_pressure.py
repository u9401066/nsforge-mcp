"""Synthetic single spherical interfaces. A pressure difference is gas minus liquid."""

import json
from fractions import Fraction as F
from pathlib import Path

from sympy import Rational, cancel, pi, solve, symbols

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).parents[1] / "examples" / "infer" / "interface-pressure.json"
TASK = json.loads(EXAMPLE.read_text())
M = 8_000_000  # total volume divided by 4π/3, in µm³
TENSION = "tensionMilliNewtonPerM"
PRESSURE = "secondPressurePa"


def reading(name, value, op="="):
    return {"terms": {name: str(value.denominator)}, "op": op, "rhs": str(value.numerator)}


def test_hemisphere_force_balance_in_si_and_geometric_scaling():
    radius, s = symbols("radius s", positive=True)
    count = symbols("count", integer=True, positive=True)
    gamma, pressure = symbols("gamma pressure", nonnegative=True)
    metres, newtons_per_m = radius / 10**6, gamma / 1000
    # One uniform interface. The force balance is an explicit premise.
    [p] = solve(pressure * pi * metres**2 - 2 * pi * metres * newtons_per_m, pressure)
    assert p == 2000 * gamma / radius
    area = 4 * pi * radius**2
    volume_ml = count * 4 * pi * metres**3 * 10**6 / 3
    point = {radius: 100, gamma: 10, count: 8}
    assert p.subs(point) == 200
    assert p.subs(point) / Rational(196133, 2000) == Rational(400000, 196133)
    assert volume_ml.subs(point) == 4 * pi * M / (3 * 10**12)
    assert (p.diff(radius).subs(point), p.diff(gamma).subs(point)) == (-2, 20)
    assert volume_ml.diff(radius) == 3 * volume_ml / radius
    assert p.subs(radius, 2 * radius) == p / 2
    assert area.subs(radius, 2 * radius) == 4 * area
    assert volume_ml.subs(radius, 2 * radius) == 8 * volume_ml
    scaled = {radius: s * radius, gamma: s * gamma, count: count / s**3}
    for obs in (p, volume_ml):
        assert cancel(obs.subs(scaled, simultaneous=True) - obs) == 0
    assert p.subs(gamma, 0) == 0  # No radius inverse at zero tension.


def test_fixed_tension_identifies_a_range_without_the_count_constraint():
    assert (
        canonical_sha256(TASK) == "bcf566378500ee8514b69fc0a5921f3e83b3c2a7576502005dff6e5cf606f24e"
    )
    result = infer(TASK)
    assert result["claim_status"] == "underdetermined"
    for side in ("claim", "negation"):
        row = result["witnesses"][side]
        r, g, p = (F(row[k]) for k in ("radiusUm", TENSION, PRESSURE))
        assert 50 <= r <= 200 and 200 * r == 2000 * g == 100 * p
        assert (p > 200) == (side == "claim")
    for pressure, op in [(100, ">="), (400, "<=")]:
        assert (
            infer({**TASK, "claim": reading(PRESSURE, pressure, op)})["claim_status"] == "supported"
        )
    for pressure in (99, 401):
        rows = TASK["constraints"] | {"measured": reading(PRESSURE, pressure)}
        assert infer({**TASK, "constraints": rows})["claim_status"] == "inconsistent"


def test_positive_integer_counts_filter_linear_solutions_without_rounding():
    # For known M, N P₂³ = 8 M in the example's numerical units.
    assert (M // 200**3, M // 50**3) == (1, 64)
    for p, n in [(100, 64), (F(400, 3), 27), (200, 8), (300, F(64, 27)), (400, 1)]:
        rows = TASK["constraints"] | {"measured": reading(PRESSURE, p)}
        result = infer({**TASK, "constraints": rows})
        assert result["claim_status"] == ("supported" if p > 200 else "refuted")
        [row] = result["witnesses"].values()
        radius, tension = F(row["radiusUm"]), F(row[TENSION])
        assert radius == F(p) / 2 and tension == F(p) / 20
        assert 2000 * tension / 200 == F(p) / 2  # independent 200 µm holdout
        assert M / radius**3 == n
        possible = [i for i in range(1, 65) if i * p**3 == 8 * M]
        assert possible == ([] if p == 300 else [n])
        if possible:
            assert (p > 200) == (n < 8)
        if p == 200:
            assert (
                infer({"constraints": rows, "claim": reading(PRESSURE, 200, ">=")})["claim_status"]
                == "supported"
            )


def test_changing_material_defeats_radius_reconstruction():
    # The original preparation stays at 100 µm and 10 mN/m. Only the second tension varies.
    rows = TASK["constraints"] | {
        "original": reading("radiusUm", 100),
        "referenceRadius": {
            "terms": {PRESSURE: "100", "secondTension": "-2000"},
            "op": "=",
            "rhs": "0",
        },
        "otherLow": reading("secondTension", 5, ">="),
        "otherHigh": reading("secondTension", 20, "<="),
    }
    result = infer({**TASK, "constraints": rows})
    assert result["claim_status"] == "underdetermined"
    for side, row in result["witnesses"].items():
        next_tension = F(row["secondTension"])
        assert F(row[TENSION]) == 10 and 5 <= next_tension <= 20
        assert (F(row[PRESSURE]) > 200) == (next_tension > 10) == (side == "claim")
    # Halving the radius can raise, preserve or lower the pressure.
    assert [2000 * g / 50 for g in map(F, [10, 5, "5/2"])] == [400, 200, 100]
