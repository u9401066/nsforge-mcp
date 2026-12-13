"""Synthetic two-conformation receptor. Concentrations and dissociation constants in µM."""

import json
from fractions import Fraction as F
from itertools import product
from pathlib import Path

import pytest
from sympy import Matrix, Rational

from nsforge.application.derive import derive
from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.domain.value_objects import MathContext
from nsforge.infrastructure.linear_inference import infer
from nsforge.infrastructure.sympy_engine import SymPyEngine

EXAMPLES = Path(__file__).parents[1] / "examples"
STATES = tuple(product("os", range(3), "emf"))
MULTIPLICITY = (1, 2, 1)


@pytest.fixture
def spec():
    task = json.loads((EXAMPLES / "infer" / "gaba-states.json").read_text())
    digest = "01bf91556dd3e1fcf44916c3f76ea0680f980381d76a9a778c1de8981566704c"
    assert canonical_sha256(task) == digest
    assert len(task["constraints"]) == 42
    return task


def table(t):
    sign = {"o": 1, "s": -1}
    shift = {"e": 0, "m": 1, "f": -1}
    return {
        (x, j, b): F(MULTIPLICITY[j] + t * sign[x] * (1 - j) * shift[b], 24) for x, j, b in STATES
    }


def replay(point):
    p = {(x, j, b): F(point[f"{x}{j}{b}"]) for x, j, b in STATES}
    t = 24 * p["o", 0, "m"] - 1
    assert -1 <= t <= 1 and min(p.values()) >= 0 and p == table(t)
    for x, j in product("os", range(3)):
        assert 24 * sum(p[x, j, b] for b in "emf") == 3 * MULTIPLICITY[j]
    for x, b in product("os", "emf"):
        assert 24 * sum(p[x, j, b] for j in range(3)) == 4
    for j, b in product(range(3), "emf"):
        assert 24 * sum(p[x, j, b] for x in "os") == 2 * MULTIPLICITY[j]
    return t


def test_pairwise_marginals_and_three_cells_leave_exactly_one_free_direction(spec):
    rows = spec["constraints"]
    keys = [f"{x}{j}{b}" for x, j, b in STATES]
    matrix = Matrix(
        [
            [int(row["terms"].get(k, 0)) for k in keys]
            for name, row in rows.items()
            if row["op"] == "=" and not name.startswith("observed")
        ]
    )
    assert matrix.shape == (21, 18) and matrix.rank() == 14
    anchors = Matrix([[int(key == k) for k in keys] for key in ("o1m", "o1f", "o0e")])
    assert matrix.col_join(anchors).rank() == 17
    result = infer(spec)
    assert result["claim_status"] == "underdetermined"
    assert replay(result["witnesses"]["claim"]) == 0
    assert replay(result["witnesses"]["negation"]) != 0
    for n in (-1, 0, 2, 3, 4, 5):
        pin = {"terms": {"o0m": "48"}, "op": "=", "rhs": str(n)}
        result = infer({**spec, "constraints": rows | {"pin": pin}})
        if 0 <= n <= 4:
            side = "claim" if n == 2 else "negation"
            assert replay(result["witnesses"][side]) == F(n, 2) - 1
        else:
            assert result["claim_status"] == "inconsistent"


def test_only_eight_single_cell_measurements_resolve_this_ambiguity(spec):
    decisive = set()
    for x, j, b in STATES:
        key = f"{x}{j}{b}"
        pin = {"terms": {key: "24"}, "op": "=", "rhs": str(MULTIPLICITY[j])}
        rows = spec["constraints"] | {"pin": pin}
        status = infer({**spec, "constraints": rows})["claim_status"]
        if status == "supported":
            decisive.add(key)
        else:
            assert status == "underdetermined"
    assert decisive == {f"{x}{j}{b}" for x, j, b in product("os", (0, 2), "mf")}
    # The same conclusion follows if the M-to-empty equilibrium is independently established.
    spec["constraints"]["edge"] = {"terms": {"o0m": "1", "o0e": "-1"}, "op": "=", "rhs": "0"}
    assert infer(spec)["claim_status"] == "supported"


def edges(p, free, kg, km, kf, bias):
    g, m, f = free
    gaba = {
        (x, j, b): (j + 1) * kg[x] * p[x, j + 1, b] - (2 - j) * g * p[x, j, b]
        for x, j, b in product("os", range(2), "emf")
    }
    modulation = {
        (x, j, b): (km[x] if b == "m" else kf) * p[x, j, b] - (m if b == "m" else f) * p[x, j, "e"]
        for x, j, b in product("os", range(3), "mf")
    }
    # Scale each K by 1 µM. KF is shared and cancels from the conformation ratio.
    scaled = {(x, j, b): kg[x] ** j * km[x] ** int(b == "m") * p[x, j, b] for x, j, b in STATES}
    conformation = {
        (j, b): scaled["s", j, b] - bias * scaled["o", j, b] for j, b in product(range(3), "emf")
    }
    assert (len(gaba), len(modulation), len(conformation)) == (12, 12, 9)
    return gaba, modulation, conformation


def test_positive_redistribution_hides_signed_errors_from_all_three_marginals():
    kd = {"o": 1, "s": 1}
    for t in (F(0), F(1, 2), F(-1, 2)):
        p = table(t)
        assert min(p.values()) > 0 and sum(p.values()) == 1
        assert sum(j * p[x, j, b] for x, j, b in STATES) == 1
        gaba, mod, switch = edges(p, (1, 1, 1), kd, kd, 1, 1)
        for group in (gaba, mod, switch):
            assert sum(group.values()) == 0
            assert any(group.values()) == (t != 0)
        assert gaba["o", 0, "m"] == gaba["o", 1, "m"] == -t / 12
        assert mod["o", 0, "m"] == t / 24
        assert switch[0, "m"] == -t / 12


def test_asymmetric_affinities_reproduce_gate_and_allow_zero_free_ligands():
    task = json.loads((EXAMPLES / "formal" / "gaba-gate.json").read_text())
    report = derive(task)
    assert report["verification_status"] == "verified"
    engine = SymPyEngine()
    gate = engine.parse(
        report["derived_expression"].split("=")[1],
        MathContext(assumptions={k: {} for k in task["given"]}),
    )
    kg, km, kf, bias = {"o": 1, "s": 2}, {"o": 3, "s": 6}, 2, 3
    for g, m, f in product((0, 2), (0, 3), (0, 1)):
        weights = {
            x: (1 if x == "o" else bias) * (1 + F(g, kg[x])) ** 2 * (1 + F(m, km[x]) + F(f, kf))
            for x in "os"
        }
        total = sum(weights.values())
        p = {}
        for x, j, b in STATES:
            factor = {"e": 1, "m": F(m, km[x]), "f": F(f, kf)}[b]
            p[x, j, b] = (
                (1 if x == "o" else bias) * MULTIPLICITY[j] * F(g, kg[x]) ** j * factor / total
            )
            assert (p[x, j, b] == 0) == (
                (j > 0 and g == 0) or (b == "m" and m == 0) or (b == "f" and f == 0)
            )
        assert sum(p.values()) == 1
        for group in edges(p, (g, m, f), kg, km, kf, bias):
            assert not any(group.values())
        arg = {"kd": Rational(weights["o"]), "free": Rational(weights["s"])}
        opened = sum(p[x, j, b] for x, j, b in STATES if x == "o")
        assert engine.substitute(gate, arg).sympy_expr == opened
        if g and m and f:
            assert opened == F(15, 31)
            assert p["s", 0, "e"] / p["o", 0, "e"] == bias
            for x in "os":
                empty = p[x, 0, "e"]
                assert 2 * g * empty / p[x, 1, "e"] == kg[x]
                assert m * empty / p[x, 0, "m"] == km[x]
                assert f * empty / p[x, 0, "f"] == kf
