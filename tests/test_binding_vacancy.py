"""Check the shared vacancy against implicit mass action at fixed free concentrations."""

import json
from fractions import Fraction
from pathlib import Path

from nsforge.application.derive import derive
from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.infrastructure.linear_inference import infer

EXAMPLES = Path(__file__).parents[1] / "examples"


def test_vacancy_export_has_dimensionless_aggregates_and_a_zero_weight_boundary() -> None:
    task = json.loads((EXAMPLES / "formal/binding-vacancy.json").read_text())
    task_digest = "277df816a32f2a17cfbcac9392c86ba1f0e880b58ce523cf75877223fcc18eaa"
    assert canonical_sha256(task) == task_digest
    report = derive(task)
    assert report["verification_status"] == "verified"
    checks = report["checks"]
    assert isinstance(checks, list)
    assert [(c["kind"], c["status"]) for c in checks] == [
        ("equivalence", "verified"),
        ("boundary", "verified"),
    ]
    formal = report["formal"]
    assert isinstance(formal, dict) and formal["status"] == "unchecked"
    assert formal["arguments"] == ["opening", "released", "weight"]
    assert formal["model"]["inputs"] == {"opening": "1", "released": "1", "weight": "1"}
    digest = "4a9259b64b3174d23a5a84498021fd0ef33fa51a004ce91eb37ed35c530b0670"
    assert formal["model_sha256"] == digest


def test_dual_binding_uses_the_same_final_vacancy_for_both_ligands() -> None:
    spec = json.loads((EXAMPLES / "infer/dual-binding.json").read_text())
    digest = "4e12f18b6f326e74cec0026cc45e0beaf2d8eb2e62d847e0f95303f048ae292f"
    assert canonical_sha256(spec) == digest
    result = infer(spec)
    assert result["claim_status"] == "supported"
    witnesses = result["witnesses"]
    assert isinstance(witnesses, dict) and set(witnesses) == {"claim"}
    f, u, v = (Fraction(witnesses["claim"][k]) for k in ("f", "u", "v"))
    assert (f, u, v) == (Fraction(6, 17), Fraction(8, 17), Fraction(3, 17))

    # Both free concentrations equal their respective Kd. The step lasts 1/4 s.
    opening = Fraction(1, 2)
    first, second = Fraction(1, 4), Fraction(4, 4)
    a, b = first / (1 + first), second / (1 + second)
    released, weight = a * (1 - opening), a + b
    assert f == (opening + released) / (1 + weight)
    assert f + u + v == 1
    assert u - (1 - opening) == first * (f - u)
    assert v == second * (f - v)

    # Substituting the opening vacancy still balances the sites but violates the step.
    wrong_u = 1 - opening - released + a * opening
    wrong_v = b * opening
    wrong_f = 1 - wrong_u - wrong_v
    assert (wrong_f, wrong_u, wrong_v) == (Fraction(1, 4), Fraction(1, 2), Fraction(1, 4))
    assert wrong_v != second * (wrong_f - wrong_v)


def test_same_kd_hides_different_binding_rates_at_equilibrium() -> None:
    # One ligand with C = Kd. Compare an empty site with an equilibrated site.
    for koff, expected in [(1, Fraction(1, 6)), (4, Fraction(1, 3))]:
        z = Fraction(koff, 4)
        turnover = z / (1 + z)
        for prior in (Fraction(0), Fraction(1, 2)):
            vacancy = (1 - prior + turnover * prior) / (1 + turnover)
            bound = 1 - vacancy
            assert bound - prior == z * (vacancy - bound)
            assert bound == (expected if prior == 0 else prior)
