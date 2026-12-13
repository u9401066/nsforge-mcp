"""Synthetic sweat secretion in four complete equal windows. Mass in mg, rate in mg/s."""

import json
from fractions import Fraction as F
from pathlib import Path

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLES = Path(__file__).parents[1] / "examples" / "infer"
WINDOWS = ("first", "second", "third", "last")
SECONDS = F(1, 4)


def example(name):
    return json.loads((EXAMPLES / f"{name}.json").read_text())


def bound(name, value, op="="):
    return {"terms": {name: str(value.denominator)}, "op": op, "rhs": str(value.numerator)}


def peak(masses):
    rates = [m / SECONDS for m in masses]
    high = max(rates)
    return high, rates.index(high) * SECONDS


def test_second_above_eight_is_sufficient_but_not_necessary_for_any_crossing():
    spec = example("sweat-peak")
    assert (
        canonical_sha256(spec) == "a8b46903531b9392730a2aa0cf678f7db8d8924f73d9e6dc5dcdcd9179354071"
    )
    result = infer(spec)
    assert result["claim_status"] == "underdetermined"
    assert set(result["witnesses"]) == {"claim", "negation"}
    for side, row in result["witnesses"].items():
        masses = [F(row[key]) for key in WINDOWS]
        assert masses[0] == masses[-1] == 2 and min(masses) >= 0 and sum(masses) == 16
        assert (masses[1] > 8) == (side == "claim")

    # An existential exceedance has two possible interior windows. Its complement
    # requires both upper bounds at once. Neither endpoint can exceed 8 mg.
    base = spec["constraints"]
    for second, status, any_crossing, rate, start in (
        (12, "supported", True, 48, SECONDS),
        (0, "refuted", True, 48, 2 * SECONDS),
        (F(7, 2), "refuted", True, 34, 2 * SECONDS),
        (4, "refuted", False, 32, 2 * SECONDS),
        (8, "refuted", False, 32, SECONDS),
        (6, "refuted", False, 24, SECONDS),
    ):
        rows = base | {"measured": bound("second", second)}
        reply = infer({**spec, "constraints": rows})
        assert reply["claim_status"] == status
        (point,) = reply["witnesses"].values()
        masses = tuple(F(point[key]) for key in WINDOWS)
        assert masses == (2, second, 12 - second, 2)
        assert peak(masses) == (rate, start)
        capped = rows | {k + "Max": bound(k, 8, "<=") for k in ("second", "third")}
        check = infer({**spec, "constraints": capped})
        assert check["claim_status"] == ("inconsistent" if any_crossing else "refuted")
        assert any_crossing == (rate > 32)


def test_sharp_peak_range_and_infeasible_totals():
    spec = example("sweat-peak")
    # The two interior windows sum to 12 mg. Test both sides of the sharp bounds.
    for name in ("second", "third"):
        assert infer({**spec, "claim": bound(name, 12, ">")})["claim_status"] == "refuted"
    below = spec["constraints"] | {k + "Max": bound(k, 6, "<") for k in ("second", "third")}
    assert infer({**spec, "constraints": below})["claim_status"] == "inconsistent"
    assert peak((2, 6, 6, 2)) == (24, SECONDS)
    assert peak((2, 0, 12, 2)) == (48, 2 * SECONDS)
    for total, status in [
        (3, "inconsistent"),
        (4, "refuted"),
        (20, "underdetermined"),
        (21, "underdetermined"),
    ]:
        spec["constraints"]["sumMass"]["rhs"] = str(total)
        assert infer(spec)["claim_status"] == status
        rows = spec["constraints"] | {k + "Max": bound(k, 8, "<=") for k in ("second", "third")}
        # At 21 mg a crossing is forced, but its location is still unknown.
        assert infer({**spec, "constraints": rows})["claim_status"] == (
            "refuted" if 4 <= total <= 20 else "inconsistent"
        )
    assert peak((0, 0, 0, 0)) == (0, 0)
    assert peak((F(5, 2),)) == (10, 0)


def test_fixed_sweat_composition_and_evaporation_totals_hide_peak_order():
    # Reuse the sweat balance on the whole second, with a new aggregate cap.
    wet = example("sweat-loss")
    wet["constraints"]["sweatCap"] = bound("s", 16, "<=")
    wet["constraints"]["measured"] = bound("s", 16)
    result = infer(wet)
    assert result["claim_status"] == "supported"
    s, r, v, na, k, cl = (
        F(result["witnesses"]["claim"][key]) for key in ("s", "r", "v", "na", "k", "cl")
    )
    assert (s, r, v) == (16, 12, F(22, 1000))
    assert (na, k, cl) == (F(4, 5), F(2, 25), F(22, 25)) and na + k == cl  # µmol
    for masses in ((2, 6, 6, 2), (2, 10, 2, 2), (2, 2, 10, 2)):
        evaporated = [F(m, 4) for m in masses]
        assert sum(masses) == s and sum(evaporated) == s - r
        assert sum(m - e for m, e in zip(masses, evaporated, strict=True)) == r
        for concentration, exported in zip((50, 5, 55), (na, k, cl), strict=True):
            assert sum(F(m * concentration, 1000) for m in masses) == exported
        # The additional 6 mg of basal skin and airway evaporation contains no sweat.
        assert F("2.42") * (6 + sum(evaporated)) == F("24.2")
        assert peak(evaporated)[0] * 4 == peak(masses)[0] > s / (len(masses) * SECONDS)
