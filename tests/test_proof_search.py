"""Proof discovery must never turn a lexical hit or miss into a verification."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from nsforge.infrastructure.proof_search import search_proofs

QUERY = {"goal": "?s * ?x / (?s * ?y) = ?x / ?y"}
SOURCE = """/- Example /- nested -/
theorem fake : k * x / (k * y) = x / y := sorry
-/
-- lemma commented : True := trivial
@[simp] protected lemma cancel (a b : G₀) (hc : c ≠ 0) :
    c * a / (c * b) = a / b := by
  sorry
theorem stronger {x y k : ℝ} (h : 0 < k) :
    k*x/(k*y)=x/y := sorry
lemma different : k*x/(k*y)=y/x := sorry
"""
HEADER = "topic\tmodule\tline\tname\tstatus\taxioms\n"


def test_goal_pattern_respects_repeated_identifiers_and_exposes_conditions(tmp_path):
    path = tmp_path / "Scale.lean"
    path.write_text(SOURCE)
    other = tmp_path / ".lake"
    other.mkdir()
    (other / "Copy.lean").write_text(SOURCE)
    result = search_proofs(QUERY, [tmp_path])
    assert result["search_status"] == "candidates_found"
    assert result["verification_status"] == "unverified"
    assert result["next_step"] == "review_types_and_assumptions"
    assert result["total_matches"] == 2
    first, second = result["candidates"]
    assert first["line"] == 5 and first["name"] == "cancel"
    assert first["bindings"] == {"?s": "c", "?x": "a", "?y": "b"}
    assert "c ≠ 0" in first["binders"] and "0 < k" in second["binders"]
    assert first["source_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert result["coverage"][0]["entries"] == 3
    assert not result["unparsed_headers_present"]
    assert search_proofs({"goal": "k * x / (k * y) = x / y"}, [path])["total_matches"] == 1


def test_name_search_keeps_ambiguous_rows_and_prioritizes_whole_names(tmp_path):
    catalog = tmp_path / "proofs.tsv"
    catalog.write_text(
        HEADER
        + "A\tOne\t6\tcancel_extra\tchecked\tpropext\n"
        + "B\tTwo\t4\tTwo.cancel\tunchecked\t\n"
        + 'B\tThree\t8\tThree.cancel\tchecked\t""\n'
    )
    path = tmp_path / "Scale.lean"
    path.write_text(SOURCE)
    result = search_proofs({"name": "Cancel", "limit": 3}, [catalog, path])
    assert result["total_matches"] == 4 and result["truncated"]
    assert [r["name"] for r in result["candidates"]] == ["Two.cancel", "Three.cancel", "cancel"]
    assert result["candidates"][1]["catalog_status"] == "checked"
    assert result["candidates"][1]["catalog_axioms"] == ""
    assert result["verification_status"] == "unverified"
    with pytest.raises(ValueError, match="names only"):
        search_proofs(QUERY, [catalog])


def test_missing_or_unparsed_never_means_novel(tmp_path):
    path = tmp_path / "Scale.lean"
    path.write_text(SOURCE)
    query = {"goal": "x / y = z"}
    miss = search_proofs(query, [path])
    assert miss["search_status"] == "no_match_in_scope"
    assert miss["next_step"] == "broaden_search"
    path.write_text(SOURCE + "theorem pending : x / y = z\n")
    incomplete = search_proofs(query, [path])
    assert incomplete["search_status"] == "incomplete"
    assert incomplete["coverage"][0]["unparsed_headers"] == 1
    assert incomplete["coverage"][0]["sha256"] != miss["coverage"][0]["sha256"]
    assert search_proofs({"name": "pending"}, [path])["candidates"][0]["goal"] is None


@pytest.mark.parametrize(
    "spec",
    [
        {},
        {"name": ""},
        {"name": 1},
        {"goal": "?"},
        {"name": "x", "goal": "y"},
        {"name": "x", "limit": True},
        {"name": "x", "limit": 51},
        {"name": "x", "source": "/"},
    ],
)
def test_invalid_specs(spec, tmp_path):
    with pytest.raises(ValueError):
        search_proofs(spec, [tmp_path])


def test_no_silent_fallback_on_unreadable_inputs(tmp_path):
    for paths in ([], [tmp_path], [tmp_path / "missing.lean"]):
        with pytest.raises(ValueError):
            search_proofs(QUERY, paths)
    tsv = tmp_path / "bad.tsv"
    for text in ("bad header", HEADER + "x\tbad\n"):
        tsv.write_text(text)
        with pytest.raises(ValueError):
            search_proofs({"name": "cancel"}, [tsv])


def test_cli_uses_only_explicit_sources(tmp_path: Path):
    path = tmp_path / "Scale.lean"
    path.write_text(SOURCE)
    cmd = [sys.executable, "-m", "nsforge.cli", "proof-search"]
    for flags, code in [([], 2), (["--source", str(path)], 0)]:
        proc = subprocess.run(
            cmd + flags, input=json.dumps(QUERY), capture_output=True, text=True, timeout=20
        )
        assert proc.returncode == code, proc.stderr
        result = json.loads(proc.stdout)
        if flags:
            assert result["total_matches"] == 2
            assert result["input_digest"]
        else:
            assert "--source" in result["error"]
