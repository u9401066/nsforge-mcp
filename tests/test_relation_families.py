import json
from pathlib import Path

import pytest

from nsforge.domain.measurement_design import design


def test_different_roles_and_contexts() -> None:
    spec = json.loads(Path("examples/design/relations.json").read_text())
    spec["relations"]["area"]["terms"].extend([["1/2", "t"], ["-0.5", "t"]])
    spec["relations"]["squared"] = {"context": "uniform", "terms": [["1", "A", "A"]]}
    families = design(spec)["families"]
    assert isinstance(families, list)
    assert len(families) == 2
    assert families[1]["by_context"] == {
        "uniform": ["area", "volume"],
        "tapered": ["approximation"],
    }
    assert families[1]["terms"] == [["1", "A", "L"], ["-1", "V"]]


@pytest.mark.parametrize(
    "terms",
    [[], [["0", "x"]], [["1"]], [["1", "x"], ["-1", "x"]], [["1", "a", "b", "c"]], [[1, "x"]]],
)
def test_invalid_relations(terms: list[list[object]]) -> None:
    with pytest.raises(ValueError):
        design(
            {"model": "relation_families", "relations": {"a": {"context": "trial", "terms": terms}}}
        )
