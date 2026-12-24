"""Proof discovery must never turn a lexical hit or miss into a verification."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from nsforge_discovery.search import search_proofs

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


def test_related_terms_cover_aliases_and_interleave_sources(tmp_path):
    local = tmp_path / "proofs.tsv"
    local.write_text(
        HEADER + "PK\tCurve\t1\tBiexpExport.a\tchecked\t\nPK\tCurve\t2\tBiexpExport.b\tchecked\t\n"
    )
    upstream = tmp_path / "Upstream.lean"
    upstream.write_text("lemma twoComp_solves : x = x := rfl\nlemma conc_biexp : a = a := rfl\n")
    assert not search_proofs({"name": "two compartment"}, [upstream])["candidates"]
    for term in ("two-compartment", "雙指數", "biexp"):
        result = search_proofs({"terms": [term], "limit": 2}, [local, upstream])
        assert result["total_matches"] == 4 and result["truncated"]
        assert result["next_step"] == "narrow_search"
        assert [e["name"] for e in result["candidates"]] == ["BiexpExport.a", "twoComp_solves"]
        assert result["verification_status"] == "unverified" and not result["new_proof_authorized"]
    result = search_proofs({"terms": ["兩室"], "goal": "a = a"}, [local, upstream])
    assert result["candidates"][0]["match"] == "goal_tokens"
    assert result["candidates"][0]["name"] == "conc_biexp"
    assert result["total_matches"] == 4


def test_ambiguous_abbreviation_retrieves_both_topics_without_claiming_equivalence(tmp_path):
    path = tmp_path / "Names.lean"
    path.write_text(
        "lemma positive_predictive_value : True := trivial\nlemma pulsePressureVariation : True := trivial"
    )
    result = search_proofs({"terms": ["PPV"]}, [path])
    assert result["total_matches"] == 2
    assert all(c["match"] == "related_name" for c in result["candidates"])


@pytest.mark.parametrize("terms", [None, [], [""], [" "], ["___"], ["x"] * 13, "abc", [42]])
def test_reject_invalid_terms(terms, tmp_path):
    with pytest.raises(ValueError, match="terms|fragments"):
        search_proofs({"terms": terms}, [tmp_path])


def test_isolated_plugin_matches_cli_without_dependencies(tmp_path):
    import shutil

    plugin = Path(__file__).resolve().parents[1] / "plugins/nsforge"
    shutil.copytree(plugin, tmp_path / "installed")
    script = tmp_path / "installed/skills/nsforge/scripts/nsforge_discovery/search.py"
    source = tmp_path / "Local.lean"
    source.write_text("theorem twoComp_unique : True := trivial")
    args = ["--source", str(source)]
    raw = json.dumps({"terms": ["雙指數"]})
    proc = subprocess.run(
        [sys.executable, "-I", "-S", str(script), *args],
        input=raw,
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=True,
        timeout=10,
    )
    response = json.loads(proc.stdout)
    cli = subprocess.run(
        [sys.executable, "-m", "nsforge.cli", "proof-search", *args],
        input=raw,
        text=True,
        capture_output=True,
        check=True,
        timeout=20,
    )
    expected = json.loads(cli.stdout)
    assert expected.pop("version")
    assert response == expected
    assert response["candidates"][0]["name"] == "twoComp_unique"


def test_qualified_lookup_ranks_namespace_hints_without_claiming_identity(tmp_path):
    source = tmp_path / "Sqrt.lean"
    source.write_text(
        "namespace NNReal\nlemma sqrt_div : True := trivial\nend NNReal\n"
        "namespace Real\nsection Example\n-- end Real\n"
        "/- namespace Dummy -/\nlemma sqrt_div : False := sorry\nend Example\nend Real\n"
        "lemma Other.sqrt_div : True := trivial\nlemma sqrt_div : True := trivial\n"
    )
    catalog = tmp_path / "proofs.tsv"
    catalog.write_text(
        HEADER + "A\tOne\t3\tsqrt_div\tchecked\t\nB\tTwo\t2\tReal.sqrt_div\tchecked\t\n"
    )
    result = search_proofs({"name": "Real.sqrt_div"}, [source, catalog])
    exact, hint, other, bare = result["candidates"]
    assert exact["match"] == "name" and exact["name"] == "Real.sqrt_div"
    assert hint["match"] == "namespace_hint" and hint["namespace_hint"] == "Real"
    assert hint["name"] == "sqrt_div" and hint["line"] == 8 and hint["goal"] == "False"
    assert other["match"] == bare["match"] == "unqualified_hint"
    assert other["namespace_hint"] == "NNReal" and bare["namespace_hint"] is None
    assert all(hit["namespace_verified"] is False for hit in (hint, other, bare))
    assert result["verification_status"] == "unverified" and not result["new_proof_authorized"]
    limited = search_proofs({"name": "Real.sqrt_div", "limit": 1}, [source])
    assert limited["candidates"] == [hint] and limited["truncated"]
    assert limited["next_step"] == "narrow_search"


def test_nested_and_reopened_namespaces_keep_sections_out_of_the_name(tmp_path):
    source = tmp_path / "Nested.lean"
    source.write_text(
        "namespace Patient\nnamespace Curve\nnoncomputable section\n"
        "theorem fit : True := trivial\nend\nend Curve\nend Patient\n"
        "namespace Patient.Curve\nlemma fit : True := trivial\nend Patient.Curve\n"
    )
    result = search_proofs({"name": "Patient.Curve.fit"}, [source])
    assert [hit["namespace_hint"] for hit in result["candidates"]] == ["Patient.Curve"] * 2
    assert search_proofs({"name": "Curve..fit"}, [source])["total_matches"] == 0
    bare = search_proofs({"name": "fit"}, [source])
    assert all(hit["match"] == "name" and "namespace_hint" not in hit for hit in bare["candidates"])


def test_qualified_terms_share_one_pass_with_fragments_and_respect_namespace(tmp_path):
    path = tmp_path / "Window.lean"
    path.write_text(
        "namespace Measure\nnamespace Flow\n"
        "theorem sample_at : True := trivial\n"
        "theorem sampleat : True := trivial\nend Flow\n"
        "lemma Bag.sample_at : True := trivial\nend Measure\n"
        "namespace Other\nlemma sample_at : True := trivial\nend Other\n"
    )
    catalog = tmp_path / "proofs.tsv"
    catalog.write_text(HEADER + "A\tUnit\t3\tMeasure.Flow.sample_at\tchecked\tpropext\n")
    query = {"terms": ["Measure.Flow.sample_at", "measure.bag.sample_at", "sample"]}
    result = search_proofs(query, [path, catalog])
    assert result["total_matches"] == 5 and not result["new_proof_authorized"]
    first, tsv, second, other1, other2 = result["candidates"]
    assert [x["match"] for x in (first, tsv, second)] == ["qualified_term"] * 3
    assert first["namespace_hint"] == "Measure.Flow" and first["namespace_verified"] is False
    assert second["namespace_hint"] == "Measure"
    assert tsv["name"] == "Measure.Flow.sample_at"
    assert first["matched_terms"] == tsv["matched_terms"] == ["Measure.Flow.sample_at", "sample"]
    assert other1["matched_terms"] == other2["matched_terms"] == ["sample"]
    exact = search_proofs({"terms": ["Measure.Flow.sample_at", "measure.bag.sample_at"]}, [path])
    assert [x["name"] for x in exact["candidates"]] == ["sample_at", "Bag.sample_at"]


@pytest.mark.parametrize("bad", [".foo", "foo.", "Foo..bar", "Foo.1x", "A.B/../code", "a.b c"])
def test_qualified_terms_reject_malformed_paths(bad, tmp_path):
    with pytest.raises(ValueError, match="fragments"):
        search_proofs({"terms": [bad]}, [tmp_path])
