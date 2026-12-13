"""Replay the two W1 exports and their exact graph composition on synthetic pools."""

import operator
from fractions import Fraction
from pathlib import Path

from nsforge.application.batch import batch, inspect

EXAMPLE = Path(__file__).parents[1] / "examples/graph/tissue-water.jsonl"


def test_tissue_water_graph_and_signed_transfer(tmp_path):
    path = tmp_path / "water.sqlite3"
    with EXAMPLE.open("rb") as stream:
        assert batch(stream, path, linked=True)["outcomes"] == {"accepted": 2}
    schedule = inspect(path, schedule=True)
    outputs = schedule["outputs"]
    assert outputs["alpha"]["parents"] == []
    assert outputs["alpha"]["unit"] == "1"
    assert outputs["shift"]["parents"] == ["alpha"]
    assert outputs["shift"]["unit"] == "mL"
    for row, arguments, digest in [
        (1, ["dt", "tau"], "f2210599fb44ad813b2ace359dfb0fb97d6061fbac714059ec5ef7d7c1a9825e"),
        (
            2,
            ["alpha", "ne", "ni", "ve", "vi"],
            "38dc03734da555bbd91aa7a5f95e18b24469d15122c0a089a2d62bda3a73c8e2",
        ),
    ]:
        report = inspect(path, row)["engines"]["sympy"]["report"]
        assert report["formal"]["arguments"] == arguments
        assert report["formal"]["model_sha256"] == digest
        assert report["formal"]["status"] == "unchecked"
        assert {c["kind"]: c["status"] for c in report["checks"]} == {
            "boundary": "verified",
            "equivalence": "verified",
        }

    operations = {"+": operator.add, "-": operator.sub, "*": operator.mul, "/": operator.truediv}
    guards = {"≥": operator.ge, ">": operator.gt, "≠": operator.ne, "≤": operator.le}
    # At equal pool volumes the sign follows ni - ne.
    for dt, ni, ne, direction in [(1, 2, 1, 1), (1, 1, 2, -1), (1, 1, 1, 0), (0, 2, 1, 0)]:
        inputs = {"dt": dt, "tau": 2, "ni": ni, "ne": ne, "vi": 6, "ve": 6}
        values = []
        for op, *args in schedule["steps"]:
            if op == "input":
                values.append(Fraction(inputs[args[0]]))
            elif op == "int":
                values.append(Fraction(args[0]))
            else:
                values.append(operations[op](*(values[i] for i in args)))
        for name in ("alpha", "shift"):
            for guard, left, right in outputs[name]["requires"]:
                assert guards[guard](values[left], values[right])
        alpha = values[outputs["alpha"]["value"]]
        shift = values[outputs["shift"]["value"]]
        assert alpha == Fraction(dt, dt + 2)
        assert (shift > 0) - (shift < 0) == direction
        vi, ve = inputs["vi"], inputs["ve"]
        assert ni * (ve - shift) - ne * (vi + shift) == (1 - alpha) * (ni * ve - ne * vi)
