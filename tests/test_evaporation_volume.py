"""Replay a single water loss in both the heat and volume balances."""

import json
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "infer" / "evaporation-volume.json"


def test_latent_heat_fixes_volume_but_leaves_airway_loss_underdetermined() -> None:
    spec = json.loads(EXAMPLE.read_text())
    digest = "fe9d2c62a1d31032e2e410aefc0034f6820d1c7f5f60bd1f37e10201ac4a951f"
    assert canonical_sha256(spec) == digest
    assert infer(spec)["claim_status"] == "supported"

    spec["claim"] = {"terms": {"a": "1"}, "op": "=", "rhs": "4"}
    airway_digest = "a99f2e5a228bd81f27f1e798aec9ba0aaef8b90297e84a7cb57e19f4afbc4d5e"
    assert canonical_sha256(spec) == airway_digest
    result = infer(spec)
    assert result["claim_status"] == "underdetermined"
    witnesses = result["witnesses"]
    assert isinstance(witnesses, dict) and set(witnesses) == {"claim", "negation"}
    for side, point in witnesses.items():
        s, a, q, v = (Fraction(point[k]) for k in ("s", "a", "q", "v"))
        assert s >= 0 and a >= 0 and s + a == 10
        assert (a == 4) == (side == "claim")
        assert q == Fraction(121, 50) * (s + a) == Fraction(121, 5)
        assert v == (s + a) / 1000 == Fraction(1, 100)


@pytest.mark.parametrize(
    "returned,status",
    [(3, "supported"), (7, "refuted"), (8, "inconsistent")],
)
def test_airway_split_requires_actual_hme_return(returned, status):
    spec = json.loads(EXAMPLE.read_text())
    rows = spec["constraints"]
    rows["humidification"] = {"terms": {"a": "1", "returned": "1"}, "op": "=", "rhs": "7"}
    rows["supply"] = {"terms": {"returned": "1"}, "op": "=", "rhs": str(returned)}
    spec["claim"] = {"terms": {"a": "1"}, "op": "=", "rhs": "4"}
    result = infer(spec)
    assert result["claim_status"] == status
    for point in result["witnesses"].values():
        assert Fraction(point["a"]) == 7 - returned
        assert Fraction(point["s"]) == 3 + returned
        assert Fraction(point["v"]) == Fraction(1, 100)


def test_expiratory_capture_cannot_be_charged_as_a_second_body_loss() -> None:
    spec = json.loads(EXAMPLE.read_text())
    rows = spec["constraints"]
    rows["capture"] = {"terms": {"captured": "1"}, "op": "=", "rhs": "2"}
    spec["claim"] = {
        "terms": {"v": "1000", "s": "-1", "a": "-1", "captured": "-1"},
        "op": "=",
        "rhs": "0",
    }
    result = infer(spec)
    assert result["claim_status"] == "refuted"
    witnesses = result["witnesses"]
    assert isinstance(witnesses, dict)
    point = witnesses["negation"]
    s, a, captured, v = (Fraction(point[k]) for k in ("s", "a", "captured", "v"))
    assert (s + a + captured) / 1000 == Fraction(12, 1000) > v == Fraction(10, 1000)
