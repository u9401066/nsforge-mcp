"""Synthetic one-window ATP turnover, heat in J and binding in a fixed water volume."""

import json
from fractions import Fraction as F
from pathlib import Path

from sympy import Rational

from nsforge.application.derive import derive
from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.domain.value_objects import MathContext
from nsforge.infrastructure.linear_inference import infer
from nsforge.infrastructure.sympy_engine import SymPyEngine

EXAMPLES = Path(__file__).parents[1] / "examples"
TASK = json.loads((EXAMPLES / "infer" / "muscle-turnover.json").read_text())
VOLUME = F("22.414")  # mL STPD per mmol gas
YIELD = 8  # mmol ATP per mmol O2, no clipping in the inference example
HEAT = VOLUME * F("4.184") * (F("3.941") + F("1.106")) / YIELD


def equality(key, value):
    return {"terms": {key: str(value.denominator)}, "op": "=", "rhs": str(value.numerator)}


def test_matching_heat_and_storage_hide_the_source_of_atp():
    assert (
        canonical_sha256(TASK) == "8b350404576efff980b6cd81886d51797321f5507eba7828d26222aaedbba22c"
    )
    result = infer(TASK)
    assert result["claim_status"] == "underdetermined"
    for side in ("claim", "negation"):
        row = {k: F(v) for k, v in result["witnesses"][side].items()}
        o, g = row["oxidative"], row["glycolytic"]
        assert F(1, 16) <= o <= F(3, 16) and g >= 0
        assert (o <= F(1, 8)) == (side == "claim")
        assert row["netStored"] == 0 and row["hydrolysis"] == o + g == F(1, 4)
        oxygen = carbon_dioxide = VOLUME * o / YIELD  # respiratory quotient 1
        respiratory = F("4.184") * (F("3.941") * oxygen + F("1.106") * carbon_dioxide)
        assert respiratory + HEAT * (g - row["netStored"]) == HEAT / 4

    for i, status in enumerate(
        ("inconsistent", "supported", "supported", "refuted", "inconsistent")
    ):
        oxygen = VOLUME * i / (16 * YIELD)
        for key, value in (("oxidative", oxygen * YIELD / VOLUME), ("glycolytic", F(4 - i, 16))):
            rows = TASK["constraints"] | {"measured": equality(key, value)}
            assert infer({**TASK, "constraints": rows})["claim_status"] == status


def test_halving_stored_energy_makes_heat_informative_when_use_is_known():
    # Q/E = 2 O + G - n = O + H when E = HEAT/2.
    def rows(q):
        return TASK["constraints"] | {
            "heatEquivalent": {
                "terms": {"oxidative": "32", "glycolytic": "16", "netStored": "-16"},
                "op": "=",
                "rhs": str(q),
            }
        }

    for q, status in ((4, "inconsistent"), (6, "supported"), (7, "refuted")):
        assert infer({**TASK, "constraints": rows(q)})["claim_status"] == status
        if q != 4:
            assert (
                infer({"constraints": rows(q), "claim": equality("oxidative", F(q - 4, 16))})[
                    "claim_status"
                ]
                == "supported"
            )

    unknown = rows(4)
    unknown["actualUse"] = {"terms": {"hydrolysis": "1"}, "op": ">=", "rhs": "0"}
    assert infer({**TASK, "constraints": unknown})["claim_status"] == "supported"
    tighter = {"constraints": unknown, "claim": TASK["claim"] | {"terms": {"oxidative": "16"}}}
    assert infer(tighter)["claim_status"] == "underdetermined"
    for o, g, h in [(F(1, 16), F(1, 8), F(3, 16)), (F(1, 8), 0, F(1, 8))]:
        assert o + g == h and HEAT * o + HEAT / 2 * g == HEAT / 8
        pinned = unknown | {"observed": equality("oxidative", o)}
        assert (
            infer({"constraints": pinned, "claim": equality("hydrolysis", h)})["claim_status"]
            == "supported"
        )


def expression(name):
    task = json.loads((EXAMPLES / "formal" / f"{name}.json").read_text())
    result = derive(task)
    assert result["verification_status"] == "verified"
    engine = SymPyEngine()
    context = MathContext(assumptions={k: {} for k in task["given"]})
    rhs = engine.parse(result["derived_expression"].split("=")[1], context)

    def evaluate(**values):
        exact = {key: Rational(value.numerator, value.denominator) for key, value in values.items()}
        return engine.substitute(rhs, exact).sympy_expr

    return evaluate


def test_paid_turnover_respects_each_donor_and_both_inventories():
    stored = expression("atp-recovery")
    share = expression("muscle-share")
    # The nonmuscle shares normalize demand only. Actual local oxygen is separate.
    muscle = F(1, 4)
    assert muscle + sum(share(muscle=muscle, weight=w, others=3) for w in [1, 2]) == 1
    for opening, requested, offered, paid in [
        ((4, 1, 2), F(1, 4), (F(1, 16), F(3, 16)), (F(1, 4), F(1, 16), F(3, 16))),
        ((4, 1, 2), F(1, 4), (F(3, 16), F(1, 16)), (F(1, 4), F(3, 16), F(1, 16))),
        ((4, 1, 2), 0, (1, 1), (0, 0, 0)),
        ((4, 0, 0), 1, (2, 2), (1, 1, 0)),
        ((2, 1, 2), 0, (0, 2), (0, 0, 1)),
        ((2, 2, 1), 0, (2, 2), (0, 1, 0)),
        ((1, 1, 2), 2, (0, 0), (1, 0, 0)),
    ]:
        a, d, p = opening
        h = min(a, requested)
        cap = min(4 - a + h, d + h, p + h)
        o = min(cap, offered[0])
        g = min(cap - o, offered[1])
        assert (h, o, g) == paid
        n = stored(oxidative=o, glycolytic=g, hydrolysis=h)
        aa, dd, pp = a + n, d - n, p - n
        assert 0 <= aa <= 4 and min(dd, pp) >= 0
        assert aa + dd == a + d
        assert 3 * aa + 2 * dd + pp == 3 * a + 2 * d + p


def test_magnesium_closure_can_hide_two_opposite_binding_errors():
    free_sites = expression("divalent-sites")
    # Reuse the shared-site algebra with Mg as sites and free ATP and ADP as ligands.
    total, a, d = F(7, 2), 4, 1  # mmol/L in 1 L, both Kd = 1 mmol/L
    for x, y, error in [(2, F(1, 2), 0), (F(7, 4), F(3, 4), F(-1, 2))]:
        m = total - x - y
        assert m == free_sites(total=total, calcium=a - x, magnesium=d - y, kc=1, km=1) == 1
        assert (x - m * (a - x), y - m * (d - y)) == (error, -error)
    assert free_sites(total=total, calcium=a, magnesium=d, kc=1, km=1) == F(7, 12)
    assert free_sites(total=0, calcium=a, magnesium=d, kc=1, km=1) == 0
    assert free_sites(total=total, calcium=0, magnesium=0, kc=1, km=1) == total
