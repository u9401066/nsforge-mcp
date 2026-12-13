"""Portable skill examples and the JSON process contract."""

import json
import re
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import pytest

from nsforge.domain.clearance import analyze_clearance
from nsforge.domain.strict_provenance import canonical_sha256

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/nsforge"
SKILL = PLUGIN / "skills/nsforge/SKILL.md"


def cli(command: str, payload: str, expected: int) -> dict[str, object]:
    proc = subprocess.run(
        [sys.executable, "-m", "nsforge.cli", command],
        input=payload,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert proc.returncode == expected, (proc.stdout, proc.stderr)
    return json.loads(proc.stdout)


def test_installer_contracts_and_examples():
    marketplace = json.loads((ROOT / ".agents/plugins/marketplace.json").read_text())
    entry = marketplace["plugins"][0]
    assert ROOT / entry["source"]["path"] == PLUGIN
    for host in ("codex", "claude"):
        manifest = json.loads((PLUGIN / f".{host}-plugin/plugin.json").read_text())
        assert manifest["name"] == entry["name"]
        assert PLUGIN / manifest["skills"] / "nsforge/SKILL.md" == SKILL
    refs = SKILL.parent / "references"
    for link in re.findall(r"\]\((references/[^)]+)\)", SKILL.read_text()):
        assert (SKILL.parent / link).is_file()
    task, claim, inference, groups = [
        re.findall(r"```json\n(.*?)\n```", (refs / f"{name}.md").read_text(), re.S)[0]
        for name in ("derive", "clearance", "infer", "groups")
    ]
    assert len(cli("groups", groups, 0)["candidates"]) == 2
    result = cli("derive", task, 0)
    assert result["verification_status"] == "verified"
    assert result["input_digest"] == canonical_sha256(json.loads(task))
    assert result["provenance"]
    assert cli("clearance", claim, 0)["claim_status"] == "underdetermined"
    assert cli("infer", inference, 0)["claim_status"] == "underdetermined"

    spec = json.loads(task)
    spec["acceptance"][0]["params"]["reference"] = "0"
    assert cli("derive", json.dumps(spec), 1)["verification_status"] == "failed"
    del spec["acceptance"]
    assert cli("derive", json.dumps(spec), 1)["verification_status"] != "verified"
    spec["verified"] = True
    assert "error" in cli("derive", json.dumps(spec), 2)


@pytest.mark.parametrize(
    ("lo", "hi", "status"),
    [
        ("1", "1.2", "supported"),
        ("1", "1.4", "underdetermined"),
        ("1", "1.25", "underdetermined"),
        ("1.25", "1.25", "refuted"),
        ("1.3", "1.4", "refuted"),
        ("1", "1", "supported"),
        ("1", "1.249999999999999999", "supported"),
        ("1", "1.250000000000000001", "underdetermined"),
    ],
)
def test_clearance_direction_and_witnesses(lo, hi, status):
    result = analyze_clearance({"rate_ratio": "0.8", "volume_ratio": [lo, hi]})
    assert result["claim_status"] == status
    assert result["volume_ratio_at_equality"] == "5/4"
    for point, volume in zip(result["endpoints"], (lo, hi), strict=True):
        assert Fraction(point["volume_ratio"]) == Fraction(volume)
        assert Fraction(point["clearance_ratio"]) / Fraction(volume) == Fraction(4, 5)


@pytest.mark.parametrize("bad", [["2", "1"], ["0", "1"], ["1", "nan"], [1, 2], ["1e8", "2"], ["1"]])
def test_invalid_intervals(bad):
    with pytest.raises(ValueError):
        analyze_clearance({"rate_ratio": "0.8", "volume_ratio": bad})


def test_duplicate_keys_are_rejected():
    assert "duplicate" in cli("clearance", '{"rate_ratio":"1","rate_ratio":"2"}', 2)["error"]
