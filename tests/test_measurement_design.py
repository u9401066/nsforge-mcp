"""Independent replay and exhaustive checks against SymPy matrix ranks."""

import itertools
import json
import random
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import pytest
from sympy import Matrix

from nsforge.domain.measurement_design import design

HEAT = {
    "variables": ["core", "skin", "external", "transfer"],
    "laws": {
        "core_balance": {"core": "1", "external": "-1", "transfer": "1"},
        "skin_balance": {"skin": "1", "transfer": "-1"},
    },
    "observations": {"total": {"core": "1", "skin": "1"}},
    "target": {"transfer": "1"},
    "candidates": {
        "core_probe": {"core": "1"},
        "skin_probe": {"skin": "1"},
        "external_meter": {"external": "1"},
    },
}


def test_same_reading_different_transfer_and_two_best_additions():
    result = design(HEAT)
    assert result["status"] == "additional_measurements"
    assert result["rank"] == 3 and result["unobserved_dimension"] == 1
    assert result["invisible_delta"] == {
        "core": "-1",
        "skin": "1",
        "external": "0",
        "transfer": "1",
    }
    assert result["minimum_extra"] == 1
    assert [p["add"] for p in result["plans"]] == [["core_probe"], ["skin_probe"]]
    assert result["subsets_checked"] == 4
    assert design({**HEAT, "target": {"external": "1"}})["minimum_extra"] == 0


def test_rational_and_duplicate_measurements():
    spec = {
        "variables": ["x", "y"],
        "target": {"x": "1/3"},
        "observations": {"meter": {"x": "0.1"}, "repeat": {"x": "0.2"}},
    }
    result = design(spec)
    assert result["status"] == "identified"
    assert result["plans"] == [{"add": [], "coefficients": {"meter": "10/3"}}]
    miss = design({**spec, "target": {"y": "2"}, "candidates": {"again": {"x": "2"}}})
    assert miss["status"] == "insufficient_candidates"
    assert miss["delta_even_with_all"] == {"x": "0", "y": "1/2"}
    assert miss["minimum_extra"] is None


def test_cli_two_channels_required():
    spec = {
        "variables": ["x", "y"],
        "target": {"x": "1", "y": "-1"},
        "candidates": {"a": {"x": "1"}, "b": {"y": "1"}},
    }
    proc = subprocess.run(
        [sys.executable, "-m", "nsforge.cli", "design"],
        input=json.dumps(spec),
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    )
    result = json.loads(proc.stdout)
    assert result["minimum_extra"] == 2 and result["subsets_checked"] == 4
    assert result["plans"][0]["coefficients"] == {"a": "1", "b": "-1"}
    assert result["input_digest"]


def test_random_small_systems_against_independent_rank_oracle():
    rng = random.Random(571)
    variables = ["x", "y", "z", "w"]
    for _ in range(40):

        def row():
            return [rng.choice((-2, -1, 1, 2)) for _ in variables]

        def encode(r):
            return dict(zip(variables, map(str, r), strict=True))

        target = row()
        given = {f"m{i}": row() for i in range(rng.randrange(5))}
        pool = {f"p{i}": row() for i in range(3)}
        result = design(
            {
                "variables": variables,
                "target": encode(target),
                "observations": {k: encode(v) for k, v in given.items()},
                "include_dependencies": True,
                "candidates": {k: encode(v) for k, v in pool.items()},
            }
        )
        independent = result["dependencies"]["independent"]
        relations = result["dependencies"]["relations"]
        assert set(given) - set(independent) == relations.keys()
        assert Matrix([given[k] for k in independent]).rank() == len(independent)
        for name, relation in relations.items():
            assert relation[name] == "1" and set(relation) - {name} <= set(independent)
            assert all(
                sum(Fraction(w) * given[k][j] for k, w in relation.items()) == 0
                for j in range(len(variables))
            )
        expected = []
        for count in range(len(pool) + 1):
            for choice in itertools.combinations(pool, count):
                rows = list(given.values()) + [pool[k] for k in choice]
                if Matrix(rows).rank() == Matrix([*rows, target]).rank():
                    expected.append(list(choice))
            if expected:
                break
        assert expected == [p["add"] for p in result["plans"]]
        for p in result["plans"]:
            used = given | {k: pool[k] for k in p["add"]}
            assert [
                sum(Fraction(w) * used[k][j] for k, w in p["coefficients"].items())
                for j in range(4)
            ] == target
        for key, known in (("invisible_delta", given), ("delta_even_with_all", given | pool)):
            if key in result:
                delta = Matrix([Fraction(result[key][v]) for v in variables])
                assert Matrix(target).dot(delta) == 1
                assert all(Matrix(r).dot(delta) == 0 for r in known.values())


@pytest.mark.parametrize(
    "change",
    [
        {"variables": ["x", "x"]},
        {"target": {"other": "1"}},
        {"target": {"core": 0.1}},
        {"target": {"skin": "1/0"}},
        {"target": {"skin": "0"}},
        {"target": {"skin": "1e9"}},
        {"candidates": {"total": {"skin": "1"}}},
        {"candidates": {f"x{i}": {"core": "1"} for i in range(9)}},
        {"unknown": True},
    ],
)
def test_reject_invalid_models(change):
    with pytest.raises(ValueError):
        design({**HEAT, **change})


def test_positive_monomial_minimum_and_invisible_scale():
    # k = CL/V. A second power of k adds no independent information.
    spec = {
        "model": "positive_monomials",
        "variables": ["CL", "V", "k"],
        "laws": {"identity": {"CL": "1", "V": "-1", "k": "-1"}},
        "observations": {"rate": {"k": "1"}},
        "target": {"CL": "1"},
        "candidates": {"square_rate": {"k": "2"}, "volume": {"V": "1"}},
    }
    result = design(spec)
    assert result["log2_ratio"] == {"CL": "1", "V": "1", "k": "0"}
    assert result["plans"] == [
        {"add": ["volume"], "powers": {"identity": "1", "rate": "1", "volume": "1"}}
    ]
    assert result["minimum_extra"] == 1
    assert result["target_ratio_for_witness"] == "2"
    miss = design({**spec, "candidates": {"square_rate": {"k": "2"}}})
    assert miss["status"] == "insufficient_candidates"
    assert miss["log2_ratio_even_with_all"] == result["log2_ratio"]
    for cl, volume in [(3, 5), (7, 11)]:
        assert Fraction(cl, volume) == Fraction(2 * cl, 2 * volume)


def test_positive_root_cli_and_invalid_model():
    spec = {
        "model": "positive_monomials",
        "variables": ["x"],
        "observations": {"square": {"x": "2"}},
        "target": {"x": "1"},
    }
    proc = subprocess.run(
        [sys.executable, "-m", "nsforge.cli", "design"],
        input=json.dumps(spec),
        text=True,
        capture_output=True,
        check=True,
    )
    result = json.loads(proc.stdout)
    assert result["domain"] == "strictly_positive"
    assert result["plans"] == [{"add": [], "powers": {"square": "1/2"}}]
    with pytest.raises(ValueError, match="positive_monomials"):
        design({**spec, "model": "unrestricted_polynomial"})


def test_active_dependencies_replay_measurements_separately_from_state_ambiguity():
    # Three sites, two independent differences. Both a common shift and
    # relabeling sites before taking differences preserve the row relations.
    fixture = Path(__file__).resolve().parents[1] / "examples/design/difference-network.json"
    spec = json.loads(fixture.read_text())
    given = spec["observations"]
    detail = design(spec)
    del spec["include_dependencies"]
    plain = design(spec)
    assert "dependencies" not in plain
    deps = detail.pop("dependencies")
    assert detail == plain == design({**spec, "include_dependencies": False})
    assert detail["rank"] == 2 and detail["minimum_extra"] == 1
    assert deps == {
        "identity": "zero_sum",
        "independent": ["ab", "ac"],
        "relations": {
            "bc": {"ab": "1", "ac": "-1", "bc": "1"},
            "midpoint": {"ab": "-1/2", "ac": "-1/2", "midpoint": "1"},
        },
    }
    weights = Matrix(
        [[Fraction(rel.get(k, "0")) for k in given] for rel in deps["relations"].values()]
    )
    matrix = Matrix([[Fraction(row.get(k, "0")) for k in "abc"] for row in given.values()])
    assert weights.rank() == matrix.rows - matrix.rank()
    assert (weights * matrix).is_zero_matrix
    for state in ([3, 6, -4], [6, 3, -4]):
        actual = matrix * Matrix(state)
        assert (weights * actual).is_zero_matrix
        actual[2] += 1
        assert not (weights * actual).is_zero_matrix


def test_dependency_certificates_include_law_values_and_preserve_model_semantics():
    spec = {
        "variables": ["p", "q"],
        "laws": {"ratio": {"p": "1", "q": "-1"}},
        "observations": {"two": {"p": "2", "q": "-2"}},
        "target": {"p": "1"},
        "include_dependencies": True,
    }
    result = design({**spec, "model": "positive_monomials"})
    assert result["status"] == "insufficient_candidates"
    assert result["dependencies"] == {
        "identity": "unit_product",
        "independent": ["ratio"],
        "relations": {"two": {"ratio": "-2", "two": "1"}},
    }
    assert design({**spec, "observations": {}})["dependencies"]["relations"] == {}
    for flag in (1, "true", None, [], {}):
        with pytest.raises(ValueError, match="include_dependencies"):
            design({**spec, "include_dependencies": flag})
