"""Synthetic regional loss in µL and nmol. One assigned donor pays the full interval."""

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


def example(key):
    return json.loads((EXAMPLES / "infer" / f"{key}.json").read_text())


def bound(name, value, op="="):
    return {"terms": {name: str(value.denominator)}, "op": op, "rhs": str(value.numerator)}


def test_reconstruct_the_composite_window_from_evaporation_and_runoff():
    dry = example("evaporation-volume")
    dry["constraints"]["airwayReading"] = bound("a", 4)
    result = infer(dry)
    assert result["claim_status"] == "supported"
    gas = {k: F(v) for k, v in result["witnesses"]["claim"].items()}
    assert gas == {"v": F(1, 100), "s": 6, "a": 4, "q": F(121, 5)}
    wet = example("sweat-loss")
    wet["constraints"]["totalMeasured"] = bound("v", F(12, 1000))
    result = infer(wet)
    assert result["claim_status"] == "refuted"
    row = {k: F(v) for k, v in result["witnesses"]["negation"].items()}
    assert (row["s"], row["r"]) == (6, 2)
    assert gas["s"] == 2 + row["s"] - row["r"]  # basal skin plus evaporated sweat
    assert 1000 * row["v"] == 1000 * gas["v"] + row["r"] == 12
    na, k, cl = (row[key] * 1000 for key in ("na", "k", "cl"))
    assert (na, k, cl) == (300, 30, 330) and na + k == cl
    assert k / (1000 * row["v"]) == F(5, 2)  # nmol/µL of all lost water


def test_split_relaxation_can_pass_when_every_single_donor_fails():
    spec = example("regional-evaporation")
    assert (
        canonical_sha256(spec) == "d9e2c4aa26d8b7d23cbb56acfd18d8276d63d30bbb9aa5b7105fa57e24378aac"
    )
    assert infer(spec)["claim_status"] == "underdetermined"
    for skin, other, relaxed, assigned in [
        (30, 30, "underdetermined", ("supported", "refuted")),
        (30, 20, "underdetermined", ("supported", "inconsistent")),
        (20, 30, "underdetermined", ("inconsistent", "refuted")),
        (20, 20, "underdetermined", ("inconsistent", "inconsistent")),
        (14, 14, "inconsistent", ("inconsistent", "inconsistent")),
    ]:
        rows = spec["constraints"] | {
            "skinLimit": bound("skinPotassium", skin, "<="),
            "otherLimit": bound("otherPotassium", other, "<="),
        }
        result = infer({**spec, "constraints": rows})
        assert result["claim_status"] == relaxed
        for side, witness in result["witnesses"].items():
            x, y, k, other_k = (
                F(witness[key])
                for key in ("skinWater", "otherWater", "skinPotassium", "otherPotassium")
            )
            assert x + y == 12 and k + other_k == 30 and min(x, y, k, other_k) >= 0
            assert 2 * k == 5 * x and 2 * other_k == 5 * y and k <= skin and other_k <= other
            assert (x > 6) == (side == "claim")
        if skin == other == 20:
            tie = rows | {"measured": bound("skinWater", 6)}
            split = infer({**spec, "constraints": tie})
            assert split["claim_status"] == "refuted"
            witness = split["witnesses"]["negation"]
            assert F(witness["skinPotassium"]) == F(witness["otherPotassium"]) == 15
        # The two earlier regions have no spendable potassium in this window.
        for donor, status in zip(("skinWater", "otherWater"), assigned, strict=True):
            pinned = rows | {"assigned": bound(donor, 12)}
            assert infer({**spec, "constraints": pinned})["claim_status"] == status


def expression(task):
    result = derive(task)
    assert result["verification_status"] == "verified"
    engine = SymPyEngine()
    context = MathContext(assumptions={key: {} for key in task["given"]})
    rhs = engine.parse(result["derived_expression"].split("=")[1], context)

    def evaluate(**values):
        return engine.substitute(rhs, {k: Rational(v) for k, v in values.items()}).sympy_expr

    return evaluate


def test_filtration_cannot_make_an_unfunded_local_payment_eligible():
    grant = expression(json.loads((EXAMPLES / "formal" / "bed-grant.json").read_text()))
    allocated = [grant(available=F(1, 10), share=w) for w in (F(1, 2), F(1, 4), F(1, 4), 0)]
    assert sum(allocated) == F(1, 10)
    # Reserve 10 mL and local returns first. Fresh filtration belongs only to the closing balance.
    floor, returned, loss = 10, F(3, 1000), F(12, 1000)
    short = F("10.011") + returned
    assert short - returned - loss < floor <= short - returned - loss + allocated[2]
    # Water (µL), sodium, potassium, chloride (nmol) each have their own limit.
    spec = example("regional-evaporation")
    assigned = spec["constraints"] | {"assigned": bound("skinWater", 12)}
    for key, ratio in (
        ("water", 1),
        ("sodium", 25),
        ("potassium", F(5, 2)),
        ("chloride", F(55, 2)),
    ):
        for missing in (0, 1):
            available = 12 * ratio - missing
            rows = assigned | {key + "Limit": bound("skinWater", F(available) / ratio, "<=")}
            status = "inconsistent" if missing else "supported"
            assert infer({**spec, "constraints": rows})["claim_status"] == status
    for donor in (2, 3):
        opening = [F("10.015")] * 4
        initial_plasma = 100
        closing = [
            v + f - returned - (loss if i == donor else 0)
            for i, (v, f) in enumerate(zip(opening, allocated, strict=True))
        ]
        plasma = initial_plasma - sum(allocated) + 4 * returned
        assert min(closing) >= floor
        assert plasma + sum(closing) + loss == initial_plasma + sum(opening)
        assert closing[donor] == floor + allocated[donor]


def test_equal_final_interstitial_volume_can_hide_the_donor_before_cell_exchange():
    graph = (EXAMPLES / "graph" / "tissue-water.jsonl").read_text().splitlines()
    alpha = expression(json.loads(graph[1]))(dt=F(1, 4), tau=F(1, 4))
    shift = expression(json.loads(graph[2]))
    spec = example("regional-evaporation")
    ic, vi = F("10.048"), 10  # post-capillary interstitial and cellular volumes in mL
    for x, ne, status in [(12, F("3.0108"), "supported"), (0, 3, "refuted")]:
        post = ic - F(x, 1000)
        into_cell = shift(ni=3, ne=ne, vi=vi, ve=post, alpha=alpha)
        end = post - into_cell
        assert end == F("10.036") and 1000 * (ic - end) == 12
        assert ic + vi == end + (vi + into_cell) + F(x, 1000)
        observed = F(1000 * (ic - end - into_cell))
        assert observed == x
        rows = spec["constraints"] | {"localLoss": bound("skinWater", observed)}
        assert infer({**spec, "constraints": rows})["claim_status"] == status
