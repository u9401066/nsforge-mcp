import json
from io import BytesIO

import pytest

from nsforge.application.batch import batch, inspect
from nsforge.application.routes import COMMANDS, ROUTES, inventory, plan


def test_registry_is_closed_and_unambiguous():
    assert len(ROUTES) == len(COMMANDS) == len({r.selector for r in ROUTES.values()})
    assert inventory()["specialists"].keys() == ROUTES.keys()
    for name, route in ROUTES.items():
        selector = route.selector
        assert plan(
            {"schema": selector} if selector.startswith("nsforge.") else {selector: {}}, "auto"
        ) == [name]
        assert COMMANDS[route.command] is route
    with pytest.raises(ValueError, match="ambiguous"):
        plan({"constraints": {}, "variables": []}, "auto")
    with pytest.raises(ValueError):
        plan({"schema": "other/command"}, "auto")


@pytest.mark.parametrize(
    ("cmd", "spec", "state"),
    [
        ("clearance", {"rate_ratio": "0.8", "volume_ratio": ["1", "1.4"]}, "review"),
        ("groups", {"units": {"k": "1/h", "time": "h"}}, "completed"),
    ],
)
def test_specialists_batch_and_direct_agree(tmp_path, cmd, spec, state):
    path = tmp_path / "jobs"
    assert batch(BytesIO(json.dumps(spec).encode()), path)["outcomes"] == {state: 1}
    assert next(iter(inspect(path, 1)["engines"].values()))["report"] == COMMANDS[cmd].solve(spec)
