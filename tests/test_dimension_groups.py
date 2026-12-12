"""Dimensional candidates have no assumed physiological interpretation."""

import pytest

from nsforge.infrastructure.dimension_groups import groups


def test_clearance_rate_volume_group():
    result = groups({"units": {"cl": "L/min", "k": "1/h", "v": "mL"}})
    assert result["candidates"] == [{"cl": -1, "k": 1, "v": 1}]
    assert "claim_status" not in result


def test_empty_and_trivial_bases():
    assert groups({"units": {"a": "s", "b": "mg"}})["candidates"] == []
    assert groups({"units": {"a": "1"}})["candidates"] == [{"a": 1}]


@pytest.mark.parametrize("unit", ["degC", "invalid_unit", "kg/degF", "mg**9999", "log(mg)"])
def test_invalid_and_nonmultiplicative_units(unit):
    with pytest.raises(ValueError):
        groups({"units": {"a": unit}})
