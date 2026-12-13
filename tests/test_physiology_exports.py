"""Keep independent synthetic physiology tasks aligned with their formal handoff."""

import json
from pathlib import Path

from sympy import Rational, Symbol, exp, log, simplify, sqrt

from nsforge.application.derive import derive
from nsforge.domain.entities import Expression
from nsforge.domain.measurement_design import design
from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.domain.value_objects import MathContext
from nsforge.infrastructure.sympy_engine import SymPyEngine

EXAMPLES = Path(__file__).parents[1] / "examples" / "formal"


def replay(
    name: str,
    unit: str,
    arguments: list[str],
    digest: str,
    *,
    boundaries: tuple[tuple[str, str], ...],
) -> str:
    task = json.loads((EXAMPLES / f"{name}.json").read_text())
    assert task["metadata"]["output_unit"] == unit
    params = (item["params"] for item in task["acceptance"] if item["kind"] == "boundary")
    assert tuple((p["variable"], p["at"]) for p in params) == boundaries
    report = derive(task)
    assert report["verification_status"] == "verified"
    checks = report["checks"]
    assert isinstance(checks, list)
    assert [(c["kind"], c["status"]) for c in checks] == [
        ("equivalence", "verified"),
        *[("boundary", "verified")] * len(boundaries),
    ]
    formal = report["formal"]
    assert isinstance(formal, dict) and formal["status"] == "unchecked"
    assert formal["arguments"] == arguments
    assert formal["model_sha256"] == digest
    return formal["lean"]


def test_fractional_reduction_shared_real_identity_distinct_unit_models() -> None:
    args = ["filtered", "fraction"]
    water = replay(
        "renal-water",
        "mL",
        args,
        "132b6a13ec0a64554b3f4fb8a4063c4df1cc461d3acc9f35aad1a2b56d25ea20",
        boundaries=(("fraction", "0"), ("fraction", "1")),
    )
    solute_digest = "7b2a127c000972d09af8d68d866ac5ff31548daee03e9cfed247400c28846650"
    solute, bicarbonate, citrate = [
        replay(
            name,
            "mmol",
            args,
            solute_digest,
            boundaries=(("fraction", "0"), ("fraction", "1")),
        )
        for name in ("renal-solute", "urinary-bicarbonate", "urinary-citrate")
    ]
    flow = replay(
        "supply-split",
        "L/s",
        ["available", "fraction"],
        "cdf6c3bc5e78de5372f11d238234d21c2c30f89372e1830f47d26432702b6a46",
        boundaries=(("fraction", "0"), ("fraction", "1")),
    )
    resistance = replay(
        "shock-resistance",
        "mmHg*min/L",
        ["baseline", "fraction"],
        "62fd1d795ad7cf6e505e17186ac8f3cda79232a361223310583c8c3c2e3b4a93",
        boundaries=(("fraction", "0"), ("fraction", "1")),
    )
    insulin = replay(
        "insulin-pass",
        "mU",
        ["available", "fraction"],
        "e995e54583c9718d999f33a90c697f7a69f2af500d890e330d04c02c08159a54",
        boundaries=(("fraction", "0"), ("fraction", "1")),
    )
    upper = replay(
        "caval-volume",
        "mL",
        ["available", "fraction"],
        "0bd62900f563d23c6a5435b9b6714e18a88082eb0f99e5a1f3f73a5a4858cac8",
        boundaries=(("fraction", "0"), ("fraction", "1")),
    )
    assert water == solute == bicarbonate == citrate == flow == resistance == insulin == upper


def test_thermal_window_relative_bias() -> None:
    replay(
        "thermal-bias",
        "1",
        ["area", "tail"],
        "980c794395c3d2f64fc014fcb9f0e7de72a5da48c4f8e3b8d83d53cb9d256359",
        boundaries=(("tail", "0"),),
    )


def test_oxygen_balance_credit_limited_by_prior_debt() -> None:
    replay(
        "oxygen-balance",
        "mL",
        ["credit", "deficit", "prior"],
        "891bf3353be858a1c0c9aabaeb4fd4d847f9005e423a7313d6f521869d330a58",
        boundaries=(("credit", "0"),),
    )


def test_breath_rate_and_ventricular_frequency_share_quotient() -> None:
    breath = replay(
        "breath-rate",
        "1/min",
        ["target", "volume"],
        "f6041c29485bd9c14bf2ce0d3e482e2d9931fc0e66e52a8a3079028fae3a98af",
        boundaries=(("target", "0"),),
    )
    ventricular = replay(
        "ventricular-frequency",
        "1/s",
        ["count", "window"],
        "c8ed1b9a8878054f174ba60a1efe42844f36211a79d87bdea9876637f4e16410",
        boundaries=(("count", "0"),),
    )
    assert breath == ventricular


def test_chemical_recruitment() -> None:
    replay(
        "chemo-reserve",
        "1/min",
        ["reserve", "stimulus"],
        "4481cb8704e152151c0f3f749098e3166b94a4fda40c674558b73a3f5eb753ae",
        boundaries=(("stimulus", "0"),),
    )


def test_lung_recruitment_and_caval_share_same_implicit_step() -> None:
    args = ["dt", "prior", "target", "tau"]
    digest = "92223a7de3e9aa1528a60675d028f1f573d23b7b79d023c0d2bd0b3aba365fed"
    lung = replay("lung-recruitment", "1", args, digest, boundaries=(("dt", "0"),))
    caval = replay(
        "caval-share",
        "1",
        args,
        digest,
        boundaries=(("dt", "0"), ("target", "prior")),
    )
    assert lung == caval


def test_lung_patency_endpoints() -> None:
    replay(
        "lung-patency",
        "1",
        ["fraction", "patency", "residual"],
        "a31dacd3627d5cbeb9c951ce5975f5b389fedb5a5cfdd2f51844f97f739457ee",
        boundaries=(("fraction", "0"), ("fraction", "1")),
    )


def test_bed_grant_endpoints() -> None:
    replay(
        "bed-grant",
        "mL",
        ["available", "share"],
        "30b7482ea12ac055c0395bfbe607b2246da600db24c9b8dd3c9c8dc79438c6a8",
        boundaries=(("share", "0"), ("share", "1")),
    )


def test_cranial_water_change_without_one_pool() -> None:
    replay(
        "cranial-water",
        "mL",
        ["cellular", "initial", "interstitial"],
        "c2d5af66d649c76e2bed40bf36b18bddc954bf2a80601b86099183c99a9b2342",
        boundaries=(("cellular", "0"), ("interstitial", "0")),
    )


def test_renal_glucose_zero_and_complete_recovery() -> None:
    replay(
        "renal-glucose",
        "mmol",
        ["filtered", "recovered"],
        "04478e68f7fa2cbfd731411b7998e91c8489153ebff972f7564851b6235af9a7",
        boundaries=(("recovered", "0"), ("recovered", "filtered")),
    )


def test_lactate_recycling_carbon_equivalents() -> None:
    replay(
        "lactate-recycling",
        "mmol",
        ["fraction", "removed"],
        "d1a50d4c7f4fcaf8be11f11b75589ba79fbb64d772a3678cd6b1a2d86454ae38",
        boundaries=(("fraction", "0"), ("fraction", "1")),
    )


def test_hepatic_inlet_no_absorption_and_portal_only() -> None:
    replay(
        "hepatic-inlet",
        "mmol/L",
        ["absorbed", "arterial", "baseline", "portal"],
        "9927ed0ebac6c09ff7e35493413ba7c66f9cc034ba6bf5e7afb42d1172fa7409",
        boundaries=(("absorbed", "0"), ("arterial", "0")),
    )


def test_septal_shift_zero_gradient_and_gain_endpoints() -> None:
    replay(
        "septal-shift",
        "mL",
        ["gain", "gradient", "left", "right"],
        "654d866660e89d6279d6d0e42ee8e8e2fdb891308052f0ca35e7fa27b8d09a03",
        boundaries=(("gradient", "0"), ("gain", "0"), ("gain", "1")),
    )


def test_low_shear_viscosity_at_transition_and_rest() -> None:
    replay(
        "low-shear",
        "1",
        ["gain", "hematocrit", "shear", "threshold"],
        "35a94480ebbe7b87fd9f430358ab0bc3c4d0a877f7bc74d7617a15e722ee441b",
        boundaries=(("shear", "threshold"), ("shear", "0")),
    )


def test_two_state_derivations_share_formal_definition() -> None:
    exports = [
        replay(
            name,
            "1",
            ["dt", "entry", "prior", "recovery"],
            "9d738cc59803ebf18a1772534631eca1616864b340cd8b1f86ab84ffbdca24b4",
            boundaries=(("dt", "0"),),
        )
        for name in ("junction-state", "met-redox", "storage-retention")
    ]
    sealed = replay(
        "wound-seal",
        "1",
        ["dt", "entry", "prior", "recovery"],
        "c4aaf84ac342270658aac078696b475c164dd6bdf00544bf91d063e4023d9a72",
        boundaries=(("dt", "0"),),
    )
    assert all(export == sealed for export in exports)


def test_storage_retention_specializes_general_update_to_one_way_loss() -> None:
    task = json.loads((EXAMPLES / "storage-retention.json").read_text())
    report = derive(task)
    assert report["verification_status"] == "verified"
    equation = report["derived_expression"]
    assert isinstance(equation, str)
    engine = SymPyEngine()
    context = MathContext(assumptions={name: {} for name in task["given"]})
    general = engine.parse(equation.split("=")[1], context)
    assert general.is_valid
    retained = engine.substitute(general, {"entry": 0, "prior": 1}, context)
    assert engine.equals(retained, engine.parse("1/(1+dt*recovery)", context), context)


def test_amount_over_total_weight_shared_lean_distinct_units() -> None:
    dpg = replay(
        "recipient-dpg",
        "umol/g",
        ["amount", "base", "extra"],
        "a6e2b4d85bd5bcd6a22480ce36f43d734fd88f7b2eb111baf7fdafbda08294e0",
        boundaries=(("extra", "0"),),
    )
    phosphate = replay(
        "plasma-phosphate",
        "mmol/L",
        ["available", "final", "outflow"],
        "391d5148ccb729014f46e899f81dc147636869ae92e25e3c26faa45b44567cd9",
        boundaries=(("outflow", "0"),),
    )
    shared = replay(
        "shared-plasma",
        "umol",
        ["amount", "base", "extra"],
        "502a94b525d35538846a8a1af52e3f0518f9712836c30f24e97c09caa0e28055",
        boundaries=(("extra", "0"),),
    )
    vesicle = replay(
        "vesicle-retention",
        "nmol",
        ["amount", "base", "extra"],
        "0b7c6cd71fd391c4272b228f3a0baa3409d9d11cf44efea7e863032f116deab7",
        boundaries=(("extra", "0"),),
    )
    film = replay(
        "film-retention",
        "mL",
        ["amount", "base", "extra"],
        "5ef3bf2d452d4f8234f07ad93f30a40105fea7fd9a130cb32e96f0cd4635dacb",
        boundaries=(("extra", "0"),),
    )
    assert dpg == phosphate == shared == vesicle == film


def test_lidocaine_net_and_gate_share_fraction_with_distinct_inputs() -> None:
    unbound = replay(
        "unbound-lidocaine",
        "1",
        ["free", "kd"],
        "c14e62eade49880f67e0f165d23cef644c98558a668eea664d6916d6c2e1b66b",
        boundaries=(("free", "0"),),
    )
    available = replay(
        "net-availability",
        "1",
        ["free", "kd"],
        "c20ecef401d51b052c9d2dabdc36aa493f3ea90dbf6cde5aa54a0c42e052ae4e",
        boundaries=(("free", "0"),),
    )
    gate = replay(
        "gaba-gate",
        "1",
        ["free", "kd"],
        "c522d359685c57f91258093d7da6cc29b98cfcd7055ea05b118e98afabd487c8",
        boundaries=(("free", "0"),),
    )
    assert unbound == available == gate
    for name, unit in [
        ("unbound-lidocaine", "umol/L"),
        ("net-availability", "nmol/L"),
        ("gaba-gate", "1"),
    ]:
        given = json.loads((EXAMPLES / f"{name}.json").read_text())["given"]
        assert given["kd"] == given["free"] == unit


def test_receptor_response_with_no_reserve_and_full_signal() -> None:
    replay(
        "receptor-reserve",
        "1",
        ["reserve", "signal"],
        "3bcd97de60739b1baa82c50937c811215a8d01f34b7e1a4b83d148d2b455e7f5",
        boundaries=(("reserve", "0"), ("signal", "1")),
    )


def test_wet_volume_uses_absolute_temperatures() -> None:
    given = json.loads((EXAMPLES / "wet-volume.json").read_text())["given"]
    assert given["temperature"] == given["reference"] == "K"
    replay(
        "wet-volume",
        "mL",
        ["dry", "pressure", "reference", "standard", "temperature", "vapour"],
        "f1c9009fd93ee4cede66e030c343eee755ee4850d77cc0fb5845e7b3011ad748",
        boundaries=(("dry", "0"),),
    )


def test_capillary_coronary_and_bath_steps_use_dimensionless_exposure() -> None:
    for name, unit in [
        ("capillary-hydration", "mmol/L"),
        ("coronary-site", "umol/L"),
        ("bath-exchange", "K"),
    ]:
        given = json.loads((EXAMPLES / f"{name}.json").read_text())["given"]
        assert given["exposure"] == "1"
        assert given["prior"] == given["target"] == unit
    capillary = replay(
        "capillary-hydration",
        "mmol/L",
        ["exposure", "prior", "target"],
        "39eb1b010c01608b9a00051b7d4c572ad8d80a44e35cca8f7643571ab2eadc3b",
        boundaries=(("exposure", "0"),),
    )
    coronary = replay(
        "coronary-site",
        "umol/L",
        ["exposure", "prior", "target"],
        "b70a794f24ff5a33f7399f3f9d7849466c9274e53dd486369345f2d739362067",
        boundaries=(("exposure", "0"),),
    )
    bath = replay(
        "bath-exchange",
        "K",
        ["exposure", "prior", "target"],
        "1cb079045c6733a26b0cf6388406f865edd91f51ed067d94b3c785f302ccb81a",
        boundaries=(("exposure", "0"),),
    )
    assert capillary == coronary == bath


def test_fetal_saturation_pure_capacity_endpoints() -> None:
    replay(
        "fetal-saturation",
        "1",
        ["adult", "fetal", "share"],
        "1b8e004435f7407252c3ff988eee9e6fc562ad215bdb0ce2623818b0a74f04cf",
        boundaries=(("share", "0"), ("share", "1")),
    )


def test_perfused_exchange_same_equation_and_lean_distinct_units() -> None:
    args = ["blood", "capacity", "contact", "parcel", "tissue"]
    gas = replay(
        "organ-gas",
        "mL",
        args,
        "30c69c7b6853f24a9bc619c746ffeabcc4e75e66a346b6ae2afb948b51d9591c",
        boundaries=(("contact", "0"),),
    )
    drug = replay(
        "regional-pass",
        "mg",
        args,
        "e2be7f48a1348ca3f1b9cc938aa23cc6dffc13742a796a3808f2d2b33f3a68f7",
        boundaries=(("contact", "0"),),
    )
    material = replay(
        "membrane-sorption",
        "mg",
        args,
        "df9c368e435d0aa32a44abc5d38e506516209459728f69ad54b69370dd002993",
        boundaries=(("contact", "0"),),
    )
    assert gas == drug == material
    gas_spec, drug_spec, material_spec = [
        json.loads((EXAMPLES / f"{name}.json").read_text())
        for name in ("organ-gas", "regional-pass", "membrane-sorption")
    ]
    for key in ("base_formulas", "assumptions", "unknowns"):
        assert gas_spec[key] == drug_spec[key] == material_spec[key]
    assert [gas_spec["given"][key] for key in args] == ["mL", "mL", "1", "mL", "mL"]
    assert [drug_spec["given"][key] for key in args] == ["mg", "L", "1", "L", "mg"]
    assert [material_spec["given"][key] for key in args] == ["mg", "mL", "1", "mL", "mg"]


def test_nonnegative_drive_transfers_reuse_same_equation() -> None:
    metabolic = replay(
        "saturable-pass",
        "mg",
        ["available", "drive", "load"],
        "b021620452c6e8ffe40ff2397b848e43f350c2da8f64b8afce348721e22aacba",
        boundaries=(("drive", "0"),),
    )
    inventory_tasks = ("subcutaneous-release", "hme-release")
    depot, hme = [
        replay(
            name,
            "mg",
            ["available", "drive", "load"],
            "ceee09e2d3134a849b89bfb7392c4c17ec4a1e3a34ee0f2d9dcf3c5bc6d5ac0c",
            boundaries=(("drive", "0"),),
        )
        for name in inventory_tasks
    ]
    assert (
        len(
            {
                canonical_sha256(json.loads((EXAMPLES / f"{name}.json").read_text()))
                for name in inventory_tasks
            }
        )
        == 2
    )
    spill = replay(
        "apl-spill",
        "mL",
        ["available", "drive", "load"],
        "764b01539fd0ad9acb36a57e8ce49ddcdc81930ce7f4bb268a7a32387b4c8bd6",
        boundaries=(("drive", "0"),),
    )
    activated = replay(
        "calcium-activation",
        "nmol",
        ["available", "drive", "load"],
        "88e8a53f9d76f417ab68db228e9559fb048310b8f290b0cfdb898781888eb4a1",
        boundaries=(("drive", "0"),),
    )
    assert metabolic == depot == hme == spill == activated
    for name, unit in [
        ("saturable-pass", "mg"),
        ("subcutaneous-release", "1"),
        ("hme-release", "1"),
        ("calcium-activation", "1"),
        ("apl-spill", "1"),
    ]:
        given = json.loads((EXAMPLES / f"{name}.json").read_text())["given"]
        assert given["load"] == given["drive"] == unit


def test_phase_transfer_zero_reverse_exposure() -> None:
    replay(
        "phase-transfer",
        "umol",
        ["donor", "forward", "receiver", "reverse"],
        "b556ce72923542619d19db17381980dafc3fdcb6343498cd383b2f6ad7b6067a",
        boundaries=(("reverse", "0"),),
    )


def test_vapor_split_when_target_is_zero_or_matches_saturation() -> None:
    replay(
        "vapor-split",
        "1",
        ["saturation", "target"],
        "0c272ca05022dcfcd758fea76d28ddecc7c5cf129ada39c8f163514eebf3178b",
        boundaries=(("target", "0"),),
    )
    # Keep the published input intact while also checking the upper feasible target.
    task = json.loads((EXAMPLES / "vapor-split.json").read_text())
    task["acceptance"].append(
        {"kind": "boundary", "params": {"variable": "target", "at": "saturation", "expected": "1"}}
    )
    assert derive(task)["verification_status"] == "verified"


def test_optical_interpolation_reproduces_both_references() -> None:
    replay(
        "optical-span",
        "1",
        ["observed", "reference", "span", "zero"],
        "21d614fe541c7a07ad50d69f316ced40a90185758ccbd7a9413b1bd29062a8a9",
        boundaries=(("observed", "zero"), ("observed", "span")),
    )


def test_window_area_at_zero_drift() -> None:
    replay(
        "baseline-drift",
        "K*s",
        ["moment", "observed", "rate"],
        "8a647d35f3d64caad230603e4ce8359a85987fa8558f9509367f19321c197f79",
        boundaries=(("rate", "0"),),
    )


def test_signed_citrate_charge_at_zero_citrate() -> None:
    replay(
        "citrate-charge",
        "mmol/L",
        ["calcium", "citrate", "magnesium"],
        "1cdd17c24990bd8be8aed1d2572ed2d0dec3ad85fa1396c24e3a224afe816d82",
        boundaries=(("citrate", "0"),),
    )


def test_citrate_pairing_at_full_binding() -> None:
    replay(
        "citrate-pair",
        "mmol/L",
        ["paired", "total"],
        "096ba2324a983412439a7fa9db37afc051c1fb37750e88ed4e7b2762aa8e5c0e",
        boundaries=(("paired", "total"),),
    )


def test_wet_resistance_allows_bidirectional_flow() -> None:
    replay(
        "wet-resistance",
        "cmH2O",
        ["dry", "flow", "gain", "wet"],
        "79274e600d2ace145331bf8850074758db72c7b7333c73a4ef16eaff5b5d97b1",
        boundaries=(("flow", "0"),),
    )


def test_valve_flow_begins_at_zero_effective_head() -> None:
    replay(
        "valve-flow",
        "L/s",
        ["conductance", "head"],
        "5dbebc130c8e074a394dcb74189aa839a585857e813f5dba86f5f6156961a576",
        boundaries=(("head", "0"),),
    )


def test_junction_leak_signed_volume_balance() -> None:
    replay(
        "junction-leak",
        "L",
        ["leak", "patient", "stored"],
        "578b563dbd3efdc08953730754be02b4cc536e65d3ac2bfa61e6b3eccdf7b92f",
        boundaries=(("leak", "0"),),
    )


def test_phase_volume_at_both_density_limits() -> None:
    replay(
        "phase-volume",
        "mL",
        ["amount", "capacity", "liquid", "vapor"],
        "ce2ae2abdb85bb999792ee264e9867a7880cb354f332c59a08035d8b812cd131",
        boundaries=(("amount", "vapor*capacity"),),
    )
    task = json.loads((EXAMPLES / "phase-volume.json").read_text())
    task["acceptance"].append(
        {
            "kind": "boundary",
            "params": {"variable": "amount", "at": "liquid*capacity", "expected": "capacity"},
        }
    )
    assert derive(task)["verification_status"] == "verified"


def test_constant_flow_volume_with_zero_resistance() -> None:
    replay(
        "breath-load",
        "L",
        ["compliance", "duration", "pressure", "resistance"],
        "1ac7e55dce34ff690d8ac07b86fbc00359bb6f84143e3ec833c6956190094bf5",
        boundaries=(("resistance", "0"),),
    )


def test_vascular_gain_preserves_baseline_at_zero_gain() -> None:
    replay(
        "vascular-gain",
        "mmHg*min/L",
        ["baseline", "gain", "tone"],
        "b2b2ce9cbcd4c8c5430b9d7e3ab13f9ddbfab19a913304b251a975382e9a2c73",
        boundaries=(("gain", "0"),),
    )


def derived_rhs(engine: SymPyEngine, name: str) -> Expression:
    spec = json.loads((EXAMPLES / f"{name}.json").read_text())
    equation = derive(spec)["derived_expression"]
    assert isinstance(equation, str)
    context = MathContext(assumptions={key: {} for key in spec["given"]})
    result = engine.parse(equation.split("=")[1], context)
    assert result.is_valid
    return result


def test_oxygen_uptake_and_pooling_require_matched_regional_inputs() -> None:
    replay(
        "bed-uptake",
        "mL/s",
        ["capacity", "demand", "mismatch"],
        "e7d2c42269aa51f5c8bd33134c0078749f7aa36c56eeb5b2e3fbc1706d8adcb9",
        boundaries=(("mismatch", "0"),),
    )
    replay(
        "pooling-bias",
        "mL/s",
        ["local", "pooled"],
        "f1db01a6c69910982e864821ac8efa6eae2a211e28fc60caf954aa5ae32bbc42",
        boundaries=(("pooled", "local"),),
    )

    engine = SymPyEngine()

    uptake = derived_rhs(engine, "bed-uptake")
    # A zero mismatch is within the exported range but is wrong for D=3 and C=1.
    inconsistent = engine.substitute(uptake, {"demand": 3, "capacity": 1, "mismatch": 0})
    assert inconsistent.sympy_expr > 1

    beds = [(3, 1), (1, 3)]
    local = 0
    for demand, capacity in beds:
        inputs = {"demand": demand, "capacity": capacity, "mismatch": abs(demand - capacity)}
        actual = engine.substitute(uptake, inputs).sympy_expr
        assert actual == min(demand, capacity)
        local += actual
    pooled = min(sum(d for d, _ in beds), sum(c for _, c in beds))
    bias = engine.substitute(
        derived_rhs(engine, "pooling-bias"), {"local": local, "pooled": pooled}
    )
    assert bias.sympy_expr == 2


def test_bed_glucose_availability_with_no_plasma_transit() -> None:
    replay(
        "bed-glycolysis",
        "mmol",
        ["concentration", "extraction", "plasma"],
        "edef7a4aa99157077f0bd171ffc758d68d1a5d6f08dbea8dcc3d51e2a3fab587",
        boundaries=(("plasma", "0"),),
    )


def test_nonmuscle_demand_vanishes_at_full_muscle_share() -> None:
    replay(
        "muscle-share",
        "1",
        ["muscle", "others", "weight"],
        "31ae02c25baf99a545a9ea85a1b5416c5e373d0b54fb79e46ad49cf60f28795f",
        boundaries=(("muscle", "1"),),
    )


def test_heme_settlement_reuses_only_the_signed_atp_storage_identity() -> None:
    atp = replay(
        "atp-recovery",
        "mmol",
        ["glycolytic", "hydrolysis", "oxidative"],
        "ddd608c30bd9eaa5b06a57a289920d0597528a19f25f54b5cea84aa7e5fb998c",
        boundaries=(("hydrolysis", "0"),),
    )
    assert atp == replay(
        "heme-settlement",
        "mmol",
        ["mixed", "pumped", "transported"],
        "3800991011164ac593746b6927a4987ede990038a642639d15e8d76279e26564",
        boundaries=(("pumped", "0"),),
    )


def test_unserved_recovery_is_not_new_oxygen_debt() -> None:
    replay(
        "bed-recovery",
        "mL",
        ["deferred", "request", "uptake"],
        "0771047465a754b1431c10ca1674be46f9e0e016421ffd7db3599c52d476019d",
        boundaries=(("deferred", "0"),),
    )
    task = json.loads((EXAMPLES / "bed-recovery.json").read_text())
    task["acceptance"].append(
        {
            "kind": "boundary",
            "params": {"variable": "deferred", "at": "request-uptake", "expected": "0"},
        }
    )
    assert derive(task)["verification_status"] == "verified"


def test_pressure_pair_reuses_route_identity_with_distinct_units() -> None:
    exports = []
    for name, unit, digest in [
        (
            "route-residual",
            "mL",
            "328730001d38a4530ba5d3f3a5454addf091e181d6219ffece891353ecd365da",
        ),
        (
            "shock-pressure-pair",
            "mmHg",
            "d23413c19b6ae1fcfb52ff876cbc48a3fef7a2dc6153c602960302cbe5a9218c",
        ),
    ]:
        task = json.loads((EXAMPLES / f"{name}.json").read_text())
        assert task["given"] == {"common": unit, "contrast": unit}
        exports.append(
            replay(name, unit, ["common", "contrast"], digest, boundaries=(("common", "0"),))
        )
    assert exports[0] == exports[1]


def test_route_residual_detects_equal_and_opposite_errors() -> None:
    engine = SymPyEngine()
    worst = derived_rhs(engine, "route-residual")
    for arterial, venous in [(0, 0), (3, -3), (-2, 4), (1, 2), (-3, -4)]:
        inputs = {"common": abs(arterial + venous), "contrast": abs(arterial - venous)}
        actual = engine.substitute(worst, inputs).sympy_expr
        assert actual == max(abs(arterial), abs(venous))
        assert (actual == 0) == (arterial == venous == 0)


def test_shared_carrier_retains_fraction_guard_after_cancellation() -> None:
    replay(
        "carrier-share",
        "mmol",
        ["draw", "fraction", "stock", "volume"],
        "7c2adcbc28a227378e5da70e0ee202109979d6921113fd1a57e3b3d0f5f40615",
        boundaries=(("draw", "0"),),
    )
    task = json.loads((EXAMPLES / "carrier-share.json").read_text())
    task["acceptance"].append(
        {"kind": "boundary", "params": {"variable": "draw", "at": "volume", "expected": "stock"}}
    )
    report = derive(task)
    assert report["verification_status"] == "verified"
    formal = report["formal"]
    assert isinstance(formal, dict)
    assert [">", ["input", "fraction"], ["int", 0]] in formal["model"]["requires"]


def test_mixing_order_signed_difference_from_opening_concentration() -> None:
    replay(
        "mixing-order",
        "mmol",
        ["draw", "incoming", "inlet", "opening", "volume"],
        "acdc4dcda7dffc2144362a98281fe85eff466d92df228bf485739ccb4259063b",
        boundaries=(("inlet", "0"),),
    )
    engine = SymPyEngine()
    difference = derived_rhs(engine, "mixing-order")
    for incoming in (0, 2, 4):
        inputs = {"volume": 3, "inlet": 1, "draw": 2, "opening": 2, "incoming": incoming}
        excess = engine.substitute(difference, inputs).sympy_expr
        mixed = (3 * 2 + incoming) / 4
        assert float(excess) == 2 * mixed - 2 * 2


def test_bypass_reference_shift_and_variable_core_capacity() -> None:
    replay(
        "bypass-enthalpy",
        "J",
        ["core", "datum", "gain", "inlet", "loss"],
        "6617f116a706f4c6996f6086813b0947caa286b07ba7d6fc4a9e9abc2c211f50",
        boundaries=(("loss", "0"),),
    )
    replay(
        "core-capacity",
        "K",
        ["capacity", "core", "gain", "inlet", "loss", "other"],
        "9f2c0ed54e66c0cfbc51fa57bda5fcbccdf3f6d915bf6685e86f109e3d846f32",
        boundaries=(("gain", "0"),),
    )
    engine = SymPyEngine()
    enthalpy = derived_rhs(engine, "bypass-enthalpy")
    increment = derived_rhs(engine, "core-capacity")
    for gain, loss, other in [(3, 1, -5), (1, 3, 2), (2, 2, 0), (0, 2, 0)]:
        inputs = {"core": 310, "inlet": 305, "gain": gain, "loss": loss}
        initial = 10
        final = initial + gain - loss
        rise = engine.substitute(
            increment, {**inputs, "capacity": initial, "other": other}
        ).sympy_expr
        if gain == 0 and other == 0:
            assert rise == 0
        net = []
        for datum in (290, 300):
            heat = engine.substitute(enthalpy, {**inputs, "datum": datum}).sympy_expr
            assert final * (310 + rise - datum) == initial * (310 - datum) + heat + other
            net.append(heat)
        assert net[1] - net[0] == (loss - gain) * 10


def test_implicit_anion_exchange_needs_the_actual_discriminant_root() -> None:
    replay(
        "anion-exchange",
        "mmol/L",
        ["a", "b", "cell", "discroot", "g", "inside", "outside", "plasma"],
        "25867cb688bb6ea708c2a98a5b2cf404fc2722f6b82330ba17891561b3431d92",
        boundaries=(("g", "0"),),
    )
    engine = SymPyEngine()
    flux = derived_rhs(engine, "anion-exchange")
    half = Rational(1, 2)
    for a, b, p, r, u, v in [
        (half, half, 0, 2, 2, 0),
        (half, 1, 0, 2, 2, 0),
        (1, half, 2, 0, 0, 2),
    ]:
        g = 1
        inputs = {"a": a, "b": b, "plasma": p, "cell": r, "outside": u, "inside": v, "g": g}
        s = p + r + b * u + a * v
        delta = (
            1 + 2 * g * s + g**2 * ((p + r - b * u - a * v) ** 2 + 4 * (a * r + b * p) * (u + v))
        )
        for root in (sqrt(delta), 1):
            j = simplify(engine.substitute(flux, {**inputs, "discroot": root}).sympy_expr)
            residual = simplify(j - g * ((r - b * j) * (u - j) - (p + a * j) * (v + j)))
            if root == 1:
                # A legal scalar input can still contradict the coupled exchange equation.
                assert residual != 0
            else:
                assert residual == 0
                assert min(r - b * j, u - j, p + a * j, v + j) >= 0
                assert simplify((u - j) + (v + j)) == u + v


def test_erythrocyte_residual_at_tissue_water_solution() -> None:
    replay(
        "erythrocyte-transit",
        "mOsm/L",
        ["alpha", "cell", "inside", "outside", "plasma", "pool", "prior", "trial", "water"],
        "b08cfcc39f61d587d82e611b247ad09257fcac98fa7ab9c2b4f00915a8fe1384",
        boundaries=(("alpha", "0"),),
    )
    engine = SymPyEngine()
    residual = derived_rhs(engine, "erythrocyte-transit")
    graph = (EXAMPLES.parent / "graph/tissue-water.jsonl").read_text().splitlines()
    transfer = json.loads(graph[2])
    equation = derive(transfer)["derived_expression"]
    assert isinstance(equation, str)
    context = MathContext(assumptions={key: {} for key in transfer["given"]})
    shift = engine.parse(equation.split("=")[1], context)
    assert shift.is_valid
    # Reference water in litres per litre of whole blood. W1 expects mL for each pool.
    p, r = Rational(3, 5), Rational(1, 5)
    water = p + r
    prior = Rational(1, 4)
    vi = r * (1 + prior * p / water)
    ve = p * (1 - prior * r / water)
    for alpha, ni, ne in [
        (0, 80, 160),
        (Rational(1, 2), 80, 160),
        (Rational(1, 2), 40, 200),
        (1, 80, 160),
    ]:
        inputs = {"alpha": alpha, "ni": ni, "ne": ne, "vi": 1000 * vi, "ve": 1000 * ve}
        delta = engine.substitute(shift, inputs).sympy_expr / 1000
        trial = prior + delta * water / (p * r)
        cell = 1 + trial * p / water
        plasma = 1 - trial * r / water
        assert cell > 0 and plasma > 0
        inside = ni / (r * cell)
        outside = ne / (p * plasma)
        values = {
            "alpha": alpha,
            "prior": prior,
            "trial": trial,
            "pool": ni + ne,
            "cell": cell,
            "plasma": plasma,
            "water": water,
            "inside": inside,
            "outside": outside,
        }
        assert engine.substitute(residual, values).sympy_expr == 0
        if alpha == 0:
            assert trial == prior
        elif alpha == 1:
            assert inside == outside
        else:
            assert delta * (inside - outside) > 0


def test_venous_cohorts_withdraw_before_inlet_across_steps() -> None:
    replay(
        "venous-cohorts",
        "mmol",
        ["earlier", "fresh", "kept", "opening"],
        "1153529539467b4d2bfae1beb93a1d76ac46bad0e730e185ed97e28bfeaf05b4",
        boundaries=(("kept", "0"),),
    )
    engine = SymPyEngine()
    step = derived_rhs(engine, "venous-cohorts")
    withdrawal = derived_rhs(engine, "carrier-share")
    initial = 6
    surviving = [initial]
    added = removed = 0
    # Each row gives the actual opening volume, withdrawal volume and fresh amount.
    # Only surviving cohorts participate in the withdrawal, including a full emptying.
    for volume, draw, fresh in [(3, 2, 4), (2, 1, 2), (1, 1, 5), (1, 0, 0)]:
        kept = 1 - Rational(draw, volume)
        inputs = {
            "opening": surviving[0],
            "earlier": sum(surviving[1:]),
            "fresh": fresh,
            "kept": kept,
        }
        remaining = engine.substitute(step, inputs).sympy_expr
        drawn = engine.substitute(
            withdrawal,
            {"stock": sum(surviving), "volume": volume, "draw": draw, "fraction": Rational(1, 2)},
        ).sympy_expr
        surviving = [stock * kept for stock in surviving] + [fresh]
        added += fresh
        removed += drawn
        assert remaining == sum(surviving)
        assert remaining + removed == initial + added
        assert min(surviving) >= 0
        if draw == volume:
            assert remaining == fresh


def test_same_draw_after_mixing_changes_venous_outlet() -> None:
    engine = SymPyEngine()
    first = engine.substitute(
        derived_rhs(engine, "venous-cohorts"),
        {"opening": 6, "earlier": 0, "fresh": 4, "kept": Rational(1, 3)},
    ).sympy_expr
    # With the same 2 L draw, admitting 1 L first changes the withdrawal fraction to 2/4.
    mixed_draw = engine.substitute(
        derived_rhs(engine, "carrier-share"),
        {"stock": 10, "volume": 4, "draw": 2, "fraction": Rational(1, 2)},
    ).sympy_expr
    excess = engine.substitute(
        derived_rhs(engine, "mixing-order"),
        {"volume": 3, "draw": 2, "inlet": 1, "opening": 2, "incoming": 4},
    ).sympy_expr
    assert first == 6
    assert 10 - mixed_draw == 5
    assert first - (10 - mixed_draw) == excess == 1


def test_base_excess_dilutes_both_hemoglobin_terms() -> None:
    replay(
        "base-excess",
        "mmol/L",
        ["beta", "bicarb", "cell", "fraction", "hb", "ph", "phref", "ratio", "reference", "slope"],
        "d0809cc0b043f0eee8ce742fb64295a902e99437ba2032d01028c1448c7c2233",
        boundaries=(("fraction", "0"),),
    )
    engine = SymPyEngine()
    excess = derived_rhs(engine, "base-excess")
    # Synthetic 37 °C sample using the Siggaard-Andersen Van Slyke convention.
    constants = {
        "cell": 21,
        "hb": 9,
        "reference": Rational("24.5"),
        "phref": Rational("7.40"),
        "beta": Rational("7.7"),
        "slope": Rational("2.3"),
        "ratio": Rational("0.57"),
    }
    for fraction in (Rational(0), Rational("0.33"), Rational(1)):
        inputs = {**constants, "fraction": fraction}
        reference = {**inputs, "ph": constants["phref"], "bicarb": constants["reference"]}
        assert engine.substitute(excess, reference).sympy_expr == 0
        sample = {**inputs, "ph": Rational("7.30"), "bicarb": Rational("22.5")}
        actual = engine.substitute(excess, sample).sympy_expr
        h = fraction * constants["hb"]
        scale = 1 - (1 - constants["ratio"]) * h / constants["cell"]
        buffer = constants["beta"] + constants["slope"] * h
        assert actual == scale * (-2 - buffer / 10)
        increased = {**sample, "bicarb": sample["bicarb"] + 1}
        assert engine.substitute(excess, increased).sympy_expr - actual == scale


def test_phosphate_charge_from_mixed_plasma_at_shared_hydrogen_level() -> None:
    replay(
        "phosphate-charge",
        "mmol/L",
        ["baseline", "current", "h", "kone", "kthree", "ktwo"],
        "9451f80cd3a4a65c23ee4122effbce6a23cd0da75e440e233dfa6982aefa1219",
        boundaries=(("current", "baseline"),),
    )
    engine = SymPyEngine()
    mixed = derived_rhs(engine, "plasma-phosphate")
    charge = derived_rhs(engine, "phosphate-charge")
    # Synthetic constants. Reconstruct species via the three adjacent equilibrium ratios.
    constants = {"kone": 24, "ktwo": 6, "kthree": 1}
    last_mean = 3
    for h in (1, 4, 12):
        ratios = [Rational(1)]
        for key in ("kone", "ktwo", "kthree"):
            ratios.append(ratios[-1] * constants[key] / h)
        fractions = [value / sum(ratios) for value in ratios]
        assert sum(fractions) == 1
        mean = sum(z * fraction for z, fraction in enumerate(fractions))
        assert 0 < mean < last_mean
        last_mean = mean
        for available in (0, 3, 6):
            inputs = {"available": available, "final": 2, "outflow": 1}
            current = engine.substitute(mixed, inputs).sympy_expr
            values = {**constants, "h": h, "baseline": 1, "current": current}
            extra = engine.substitute(charge, values).sympy_expr
            assert extra == (current - 1) * mean


def test_renal_filtration_follows_paired_blood_and_hemoglobin_delivery() -> None:
    replay(
        "renal-capacity",
        "mL",
        ["blood", "density", "hb", "limit", "share"],
        "90b4f8f57a5dddc8b3c270aaef8a491e4ef0b329876723719bad43b988a48711",
        boundaries=(("hb", "blood*density"),),
    )
    engine = SymPyEngine()
    supply = derived_rhs(engine, "renal-capacity")
    # Use the algebra of the minimum in mL here, not oxygen flow observations.
    minimum = derived_rhs(engine, "bed-uptake")
    excretion = derived_rhs(engine, "renal-water")
    density = Rational(1, 3)
    for blood, hb in [(0, 0), (12, 4), (12, 2), (12, 0)]:
        inputs = {
            "blood": blood,
            "hb": hb,
            "density": density,
            "share": Rational(1, 2),
            "limit": Rational(1, 3),
        }
        capacity = engine.substitute(supply, inputs).sympy_expr
        renal_plasma = inputs["share"] * (blood - hb / density)
        assert 0 <= capacity <= renal_plasma <= blood * inputs["share"]
        for requested in (0, 1, 3):
            demand = {
                "demand": requested,
                "capacity": capacity,
                "mismatch": abs(requested - capacity),
            }
            filtered = engine.substitute(minimum, demand).sympy_expr
            assert filtered == min(requested, capacity)
            for fraction in (0, Rational(1, 2), 1):
                urine = engine.substitute(excretion, {"filtered": filtered, "fraction": fraction})
                assert 0 <= urine.sympy_expr <= filtered <= renal_plasma
                assert urine.sympy_expr + fraction * filtered == filtered


def test_distal_potassium_replaces_sodium_without_another_chloride_draw() -> None:
    replay(
        "urinary-potassium",
        "mmol",
        ["bicarbonate", "chloride", "free", "paired", "potassium"],
        "affcf0f66e8a9fa0b41d2c5fc7f838638bb5434587cbde62e5305780a46eeec1",
        boundaries=(("potassium", "chloride"),),
    )
    engine = SymPyEngine()
    sodium = derived_rhs(engine, "urinary-potassium")
    # kcl is unabsorbed U. Reserve the entire filtered load L for this step.
    for kcl, nacl, filtered_k in [(0, 0, 0), (2, 0, 2), (2, 3, 4)]:
        chloride = kcl + nacl
        for request, supply, initial_k in [(0, 5, 9), (5, 0, 9), (5, 2, 5), (5, 5, 9)]:
            assert 0 <= kcl <= filtered_k <= initial_k
            stock_left = initial_k - filtered_k
            exchange = min(request, nacl, supply, stock_left)
            assert filtered_k + exchange <= initial_k
            potassium = kcl + exchange
            for bicarbonate, free, paired in [(0, 0, 0), (1, 2, 3)]:
                inputs = {
                    "chloride": chloride,
                    "potassium": potassium,
                    "bicarbonate": bicarbonate,
                    "free": free,
                    "paired": paired,
                }
                amount = engine.substitute(sodium, inputs).sympy_expr
                assert amount == nacl - exchange + bicarbonate + 3 * free + paired
                assert amount >= 0
                assert amount + potassium + 2 * paired == chloride + bicarbonate + 3 * (
                    free + paired
                )


def test_tissue_kcl_moves_paired_ions_toward_fixed_volume_equilibrium() -> None:
    replay(
        "tissue-kcl",
        "mmol",
        ["fraction", "innerCl", "innerK", "outerCl", "outerK", "weight"],
        "d31fd03db4f2ffc5212edb77c008b25487b95326e364824bca7826891205be4e",
        boundaries=(("fraction", "0"),),
    )
    engine = SymPyEngine()
    transfer = derived_rhs(engine, "tissue-kcl")
    for vi, ve in [(2, 1), (1, 3)]:
        weight = Rational(ve**2, vi**2 + ve**2)
        for a, b, c, d in [(8, 4, 0, 0), (0, 1, 5, 9), (2, 4, 1, 2), (1, 0, 0, 3)]:
            drive = weight * a * b - (1 - weight) * c * d
            for fraction in [0, Rational(1, 2), Rational(999, 1000)]:
                inputs = {
                    "innerK": a,
                    "innerCl": b,
                    "outerK": c,
                    "outerCl": d,
                    "weight": weight,
                    "fraction": fraction,
                }
                moved = engine.substitute(transfer, inputs).sympy_expr
                swapped = {
                    "innerK": c,
                    "innerCl": d,
                    "outerK": a,
                    "outerCl": b,
                    "weight": 1 - weight,
                    "fraction": fraction,
                }
                assert engine.substitute(transfer, swapped).sympy_expr == -moved
                assert -min(c, d) <= moved <= min(a, b)
                ai, bi, ce, de = a - moved, b - moved, c + moved, d + moved
                assert (ai + ce, bi + de) == (a + c, b + d)
                assert (ai - bi, ce - de) == (a - b, c - d)
                assert (ai + bi, ce + de) == (a + b - 2 * moved, c + d + 2 * moved)
                after = weight * ai * bi - (1 - weight) * ce * de
                assert drive * after >= 0
                if fraction and drive:
                    assert abs(after) < abs(drive)
                else:
                    assert moved == 0


def test_renal_parent_total_concentration_can_rise_despite_excretion() -> None:
    replay(
        "renal-parent",
        "umol/mL",
        ["amount", "filtered", "free", "recovery", "urine", "volume"],
        "106c5958d46d304d8089ec2622ad57a0ac4a05cd4270f24836453dca9da20297",
        boundaries=(("amount", "0"),),
    )
    engine = SymPyEngine()
    change = derived_rhs(engine, "renal-parent")
    withdrawal = derived_rhs(engine, "carrier-share")
    excretion = derived_rhs(engine, "renal-solute")
    volume = 10
    half = Rational(1, 2)
    # Keep the filtered drug load fixed while changing the water loss across the threshold.
    for filtered, free, recovery, urine in [
        (8, half, half, 1),
        (8, half, half, 2),
        (8, half, half, 3),
        (0, 1, 0, 0),
        (8, 1, 1, 0),
        (8, 0, 0, 8),
        (10, 1, 0, 9),
    ]:
        for amount in [0, 7]:
            # P4 and R1 use mmol and L for this plasma-only withdrawal.
            carrier = {
                "stock": Rational(amount * free, 1000),
                "volume": Rational(volume, 1000),
                "draw": Rational(filtered, 1000),
                "fraction": 1,
            }
            load = engine.substitute(withdrawal, carrier).sympy_expr
            renal = {"filtered": load, "fraction": recovery}
            loss = engine.substitute(excretion, renal).sympy_expr * 1000
            assert 0 <= loss <= load * 1000 <= amount * free <= amount
            assert loss + recovery * load * 1000 == load * 1000
            assert urine > 0 or loss == 0
            inputs = {
                "amount": amount,
                "filtered": filtered,
                "free": free,
                "recovery": recovery,
                "urine": urine,
                "volume": volume,
            }
            delta = engine.substitute(change, inputs).sympy_expr
            assert (Rational(amount, volume) + delta) * (volume - urine) + loss == amount
            threshold = filtered * free * (1 - recovery)
            if amount == 0 or urine == threshold:
                assert delta == 0
            else:
                assert delta * (urine - threshold) > 0


def test_endplate_voltage_can_recover_before_slow_availability() -> None:
    replay(
        "endplate-shift",
        "mV",
        ["gain", "opening", "slow", "span"],
        "9657fc26ace6e1c81bf5ee5d3ce6d82d74894876022f238d78f95d9db686de6c",
        boundaries=(("opening", "0"),),
    )
    engine = SymPyEngine()
    step = derived_rhs(engine, "junction-state")
    voltage = derived_rhs(engine, "endplate-shift")
    for span, gain, slow in [(0, 2, 0), (8, 0, 0), (8, 2, 1)]:
        inputs = {"span": span, "gain": gain, "slow": slow, "opening": 1}
        assert engine.substitute(voltage, inputs).sympy_expr == 0

    # Synthetic mV values. Only the current balance is part of the N5 export.
    rest, half, slope = -8, -6, 2
    baseline = 1 / (1 + exp(Rational(rest - half, slope)))
    span, gain = 8, 2
    prior, previous_shift = 0, span
    for opening in [Rational(1, 2), Rational(1, 2), 0, 0]:
        rates = {"prior": prior, "dt": 1, "entry": 2 * opening, "recovery": 1}
        slow = engine.substitute(step, rates).sympy_expr
        inputs = {"span": span, "gain": gain, "slow": slow, "opening": opening}
        shift = engine.substitute(voltage, inputs).sympy_expr
        assert 0 <= shift < span
        assert shift == gain * opening * (1 - slow) * (span - shift)
        fast = 1 / (1 + exp((rest + shift - half) / slope)) / baseline
        if opening:
            assert prior < slow < 1
            assert 0 < shift < previous_shift
            assert 0 < fast < 1
        else:
            assert 0 < slow < prior
            assert shift == 0 and fast == 1
            assert 0 < fast * (1 - slow) < 1
        prior, previous_shift = slow, shift


def test_divalent_metals_share_sites_and_free_levels_across_two_pools() -> None:
    replay(
        "divalent-sites",
        "mmol/L",
        ["calcium", "kc", "km", "magnesium", "total"],
        "5f3e6ee52aee3973820153d7d3f3d65a58e6c02b8a038a752aa3883baf84199b",
        boundaries=(("total", "0"),),
    )
    engine = SymPyEngine()
    sites = derived_rhs(engine, "divalent-sites")
    unpaired = derived_rhs(engine, "citrate-pair")
    # Synthetic (total, kc, km) in mmol/L for protein and citrate, respectively.
    protein, citrate = (3, 1, 2), (2, 4, 1)
    totals = {}
    for calcium, magnesium in [(0, 0), (1, 0), (0, 2), (1, 2), (2, 1), (3, 4)]:
        ca_total, mg_total = calcium, magnesium
        for total, kc, km in (protein, citrate):
            inputs = {
                "total": total,
                "kc": kc,
                "km": km,
                "calcium": calcium,
                "magnesium": magnesium,
            }
            vacant = engine.substitute(sites, inputs).sympy_expr
            bound_ca = vacant * calcium / kc
            bound_mg = vacant * magnesium / km
            assert min(vacant, bound_ca, bound_mg) >= 0
            assert vacant + bound_ca + bound_mg == total
            if (total, kc, km) == citrate and magnesium == 0:
                pair = {"total": total, "paired": bound_ca}
                assert vacant == engine.substitute(unpaired, pair).sympy_expr
            ca_total += bound_ca
            mg_total += bound_mg
        totals[calcium, magnesium] = ca_total, mg_total

    # Treat each synthetic point as an exact reference for the other candidates.
    for (c, m), (tc, tm) in totals.items():
        for (x, y), (tx, ty) in totals.items():
            residual = abs(tc - tx) + abs(tm - ty)
            assert abs(c - x) + abs(m - y) <= residual


def test_urinary_citrate_sodium_identifies_combined_pairs_and_bounds_each_metal() -> None:
    replay(
        "citrate-speciation",
        "mmol",
        ["citrate", "sodium"],
        "a49f3dce256589021a5c916e54fd18eaaae99a295de544a5f5d36e16d2339dcb",
        boundaries=(("sodium", "citrate"),),
    )
    engine = SymPyEngine()
    speciation = derived_rhs(engine, "citrate-speciation")
    excretion = derived_rhs(engine, "urinary-citrate")
    sodium = derived_rhs(engine, "urinary-potassium")
    free_load, ca_load, mg_load = 2, 3, 2
    # Synthetic total citrate, citrate-only sodium and attainable MgCit interval in mmol.
    for total, counterion, expected in [
        (0, 0, (0, 0)),
        (5, 5, (2, 2)),
        (2, 6, (0, 0)),
        (5, 7, (1, 2)),
        (2, 4, (0, 1)),
        (6, 6, None),
        (3, 9, None),
    ]:
        observed = {"citrate": total, "sodium": counterion}
        paired = engine.substitute(speciation, observed).sympy_expr
        free = total - paired
        low, high = max(0, paired - ca_load), min(paired, mg_load)
        if not 0 <= free <= free_load or low > high:
            assert expected is None
            continue
        assert (low, high) == expected
        # Both endpoints must reproduce the same observation from the same filtered loads.
        for mg in {low, high}:
            released = []
            for load, target in [(free_load, free), (ca_load, paired - mg), (mg_load, mg)]:
                recovery = 1 - Rational(target, load)
                assert 0 <= recovery <= 1
                inputs = {"filtered": load, "fraction": recovery}
                released.append(engine.substitute(excretion, inputs).sympy_expr)
            u, a, b = released
            assert (u, a, b) == (free, paired - mg, mg)
            assert u + a + b == total
            parcel = {"chloride": 0, "potassium": 0, "bicarbonate": 0, "free": u, "paired": a + b}
            assert engine.substitute(sodium, parcel).sympy_expr == counterion


def test_divalent_transfer_respects_shared_site_and_regional_budgets() -> None:
    replay(
        "divalent-transfer",
        "mmol",
        ["bound", "protein", "small", "stock"],
        "526ad7683dc27e23f58bc473dab5febdb2f59492ce8a86ebe884e686072277f6",
        boundaries=(("bound", "0"),),
    )
    engine = SymPyEngine()
    transfer = derived_rhs(engine, "divalent-transfer")
    sites = derived_rhs(engine, "divalent-sites")
    grant = derived_rhs(engine, "bed-grant")
    charge = derived_rhs(engine, "citrate-charge")
    # C10 supplies concentrations. Convert both pools to mmol in a synthetic 2 L donor.
    volume = 2
    calcium, magnesium = 1, 2
    pools = []
    for total, kc, km in [(3, 1, 2), (2, 4, 1)]:
        levels = {"total": total, "kc": kc, "km": km, "calcium": calcium, "magnesium": magnesium}
        vacant = engine.substitute(sites, levels).sympy_expr * volume
        pools.append((total * volume, vacant * calcium / kc, vacant * magnesium / km))
    (protein_sites, cp, mp), (citrate, cl, ml) = pools
    ca, mg = calcium * volume + cp + cl, magnesium * volume + mp + ml
    source = {
        "calcium": ca / volume,
        "magnesium": mg / volume,
        "citrate": Rational(citrate, volume),
    }
    initial_charge = engine.substitute(charge, source).sympy_expr * volume
    third = Rational(1, 3)
    ca_out = mg_out = 0
    for share, small, protein in [
        (0, 0, 0),
        (third, third, 0),
        (third, 0, third),
        (third, third, third),
    ]:
        region = {"available": volume * 1000, "share": share}
        cap = engine.substitute(grant, region).sympy_expr / (volume * 1000)
        assert 0 <= min(small, protein) <= max(small, protein) <= cap <= 1
        moved = []
        for stock, bound in [(ca, cp), (mg, mp), (ca, 0), (ca, ca)]:
            inputs = {"stock": stock, "bound": bound, "small": small, "protein": protein}
            amount = engine.substitute(transfer, inputs).sympy_expr
            assert 0 <= amount <= cap * stock
            assert amount - small * stock == (protein - small) * bound
            moved.append(amount)
        jca, jmg, unbound, fully_bound = moved
        assert unbound == small * ca and fully_bound == protein * ca
        assert protein * (cp + mp) <= protein * protein_sites
        assert small * (cl + ml) <= small * citrate
        partial_charge = 2 * (jca + jmg) - 3 * small * citrate
        assert partial_charge == small * initial_charge + 2 * (protein - small) * (cp + mp)
        ca_out += jca
        mg_out += jmg
    assert ca_out <= ca and mg_out <= mg


def test_heme_interpolation_is_distinct_from_oxygen_occupancy() -> None:
    replay(
        "heme-weight",
        "1",
        ["carboxy", "carbweight", "met", "metweight", "saturation"],
        "4537255c1fbaf4b4dbbd7b44966e7f1a6b56f900cd67f7699470cdb6b2c8fbec",
        boundaries=(("met", "0"),),
    )
    engine = SymPyEngine()
    heme = derived_rhs(engine, "heme-weight")
    # Reuse H3 only for the algebra of a convex combination.
    mix = derived_rhs(engine, "fetal-saturation")
    u, v = Rational(3, 4), Rational(1, 4)
    for c, m in [(0, 0), (1, 0), (0, 1), (u, v), (v, v)]:
        available = 1 - c - m
        blocked = 0
        if c + m:
            endpoints = {"adult": u, "fetal": v, "share": Rational(m, c + m)}
            blocked = engine.substitute(mix, endpoints).sympy_expr
        for s in [0, Rational(1, 3), 1]:
            inputs = {"carboxy": c, "met": m, "carbweight": u, "metweight": v, "saturation": s}
            weight = engine.substitute(heme, inputs).sympy_expr
            combined = {"adult": s, "fetal": blocked, "share": c + m}
            assert weight == engine.substitute(mix, combined).sympy_expr
            assert 0 <= weight <= 1
            for count in [0, 24]:
                oxy = count * available * s
                deoxy = count * available * (1 - s)
                assert oxy + deoxy + count * (c + m) == count
                assert count * weight - oxy == count * (c * u + m * v)
                if oxy + deoxy:
                    assert Rational(oxy, oxy + deoxy) == s
                else:
                    assert count == 0 or available == 0


def test_heme_endpoints_require_independent_site_fractions_for_linear_recovery() -> None:
    engine = SymPyEngine()
    heme = derived_rhs(engine, "heme-weight")
    known = {"u": Rational(3, 4), "v": Rational(1, 4)}
    rows, readings = {}, {}
    for label, a, b in [("first", 2, 1), ("scaled", 4, 2), ("swapped", 1, 2)]:
        c, m, s = Rational(a, 8), Rational(b, 8), Rational(1, 3)
        rows[label] = {"u": str(c), "v": str(m)}
        inputs = {
            "carboxy": c,
            "met": m,
            "carbweight": known["u"],
            "metweight": known["v"],
            "saturation": s,
        }
        readings[label] = engine.substitute(heme, inputs).sympy_expr - (1 - c - m) * s
    for target, value in known.items():
        result = design(
            {
                "variables": ["u", "v"],
                "observations": {"first": rows["first"], "scaled": rows["scaled"]},
                "target": {target: "1"},
                "candidates": {"swapped": rows["swapped"]},
            }
        )
        assert result["status"] == "additional_measurements"
        plan = result["plans"][0]
        assert plan["add"] == ["swapped"]
        assert sum(Rational(k) * readings[row] for row, k in plan["coefficients"].items()) == value


def test_redox_handoff_preserves_total_heme_and_excludes_carboxy_sites() -> None:
    replay(
        "heme-redox-share",
        "1",
        ["carboxy", "dt", "entry", "met", "recovery"],
        "821f5cb55266822ae0045745834e7ae1fe0d10169c7bfc1d147a1e4525846f8c",
        boundaries=(("dt", "0"),),
    )
    engine = SymPyEngine()
    relative_step = derived_rhs(engine, "met-redox")
    total_step = derived_rhs(engine, "heme-redox-share")
    heme = derived_rhs(engine, "heme-weight")
    total = 12
    saturation, u, v = Rational(1, 2), Rational(3, 4), Rational(1, 4)
    for carboxy, met in [(0, 0), (0, 12), (6, 3), (6, 6), (12, 0)]:
        c, m = Rational(carboxy, total), Rational(met, total)
        active = total - carboxy - met
        for dt, entry, recovery in [(0, 1, 1), (2, 1, 1), (3, 2, 0), (3, 0, 1)]:
            rates = {"dt": dt, "entry": entry, "recovery": recovery}
            current = engine.substitute(total_step, {**rates, "carboxy": c, "met": m}).sympy_expr
            assert 0 <= current <= 1 - c
            if c == 1:
                assert m == current == 0
            else:
                prior = m / (1 - c)
                relative = engine.substitute(relative_step, {**rates, "prior": prior}).sympy_expr
                assert (1 - c) * relative == current
            denominator = 1 + dt * (entry + recovery)
            oxidized = Rational(active * dt * entry, denominator)
            reduced = Rational(met * dt * recovery, denominator)
            assert 0 <= oxidized <= active and 0 <= reduced <= met
            assert total * current == met + oxidized - reduced
            remaining = active - oxidized + reduced
            assert remaining + carboxy + total * current == total
            inputs = {
                "saturation": saturation,
                "carboxy": c,
                "met": current,
                "carbweight": u,
                "metweight": v,
            }
            weight = engine.substitute(heme, inputs).sympy_expr
            assert total * weight == remaining * saturation + carboxy * u + total * current * v

    # Same initial sample, two denominator errors with opposite biases.
    rates = {"dt": 2, "entry": 1, "recovery": 1}
    c, m = Rational(1, 2), Rational(1, 4)
    correct = engine.substitute(total_step, {**rates, "carboxy": c, "met": m}).sympy_expr
    wrong_pool = engine.substitute(relative_step, {**rates, "prior": m}).sympy_expr
    assert (1 - c) * correct == Rational(1, 8) < correct == m < wrong_pool == Rational(9, 20)


def test_heme_competition_requires_the_actual_root_and_keeps_co_separate() -> None:
    replay(
        "heme-competition",
        "mmol/L",
        ["discroot", "g", "sites", "total"],
        "1c52291d9e32939b096f26b9a60099c51d468f23f3ea00d9c9b806615f687aa7",
        boundaries=(("g", "0"),),
    )
    engine = SymPyEngine()
    binding = derived_rhs(engine, "heme-competition")
    exchange = derived_rhs(engine, "anion-exchange")
    heme = derived_rhs(engine, "heme-weight")
    for total, sites, g in [(0, 2, 1), (2, 0, 1), (2, 2, 0), (1, 1, 1), (1, 3, 2), (3, 1, 2)]:
        root = sqrt(1 + 2 * g * (total + sites) + g**2 * (total - sites) ** 2)
        inputs = {"sites": sites, "total": total, "g": g, "discroot": root}
        bound = simplify(engine.substitute(binding, inputs).sympy_expr)
        assert 0 <= bound <= min(total, sites)
        assert simplify(bound - g * (total - bound) * (sites - bound)) == 0
        if total and sites:
            assert simplify(bound / ((total - bound) * (sites - bound))) == g

        # Reuse the C6 root under a change of variables, with its own discriminant.
        a = Rational(1, 2 * (1 + g * sites))
        cell = (1 - a) * total
        delta = 1 + 4 * g * (cell + sites) + 4 * g**2 * ((cell - sites) ** 2 + 4 * a * cell * sites)
        mapped = {
            "a": a,
            "b": 1,
            "plasma": 0,
            "cell": cell,
            "outside": sites,
            "inside": 0,
            "g": 2 * g,
            "discroot": sqrt(delta),
        }
        assert simplify(engine.substitute(exchange, mapped).sympy_expr - bound) == 0

        # Synthetic dissolved and gas-space capacities and a fixed MetHb pool.
        dissolved, headspace = 1, 2
        pressure = (total - bound) / (dissolved + headspace)
        assert simplify(dissolved * pressure + headspace * pressure + bound) == total
        met, saturation = 1, Rational(2, 3)
        count = sites + met
        occupancy = {
            "carboxy": bound / count,
            "met": Rational(met, count),
            "saturation": saturation,
            "carbweight": 0,
            "metweight": 0,
        }
        oxy = engine.substitute(heme, occupancy).sympy_expr * count
        deoxy = (sites - bound) * (1 - saturation)
        assert simplify(oxy + deoxy + bound + met) == count

    # An admissible scalar and even a bounded output can fail mass action.
    wrong = {"sites": 1, "total": 1, "g": 1, "discroot": 1}
    candidate = engine.substitute(binding, wrong).sympy_expr
    assert candidate == Rational(1, 2)
    assert candidate != (1 - candidate) ** 2


def test_series_capacity_scales_both_paths_once_without_a_denominator_floor() -> None:
    replay(
        "series-capacity",
        "L/(min*Pa)",
        ["blood", "fraction", "membrane"],
        "40df9c1a6e1ea2795829a98927abe02333e997b71512b616bc2c1d3a4eca85ff",
        boundaries=(("fraction", "0"),),
    )
    engine = SymPyEngine()
    series = derived_rhs(engine, "series-capacity")
    removal = derived_rhs(engine, "saturable-pass")
    tiny = Rational(1, 10**9)
    for membrane, blood in [(0, 3), (4, 0), (4, 3), (tiny, tiny)]:
        for fraction in [0, Rational(1, 3), 1]:
            inputs = {"membrane": membrane, "blood": blood, "fraction": fraction}
            capacity = engine.substitute(series, inputs).sympy_expr
            assert 0 <= capacity <= fraction * min(membrane, blood)
            # Reuse only M2's rational identity. Its mass unit does not carry over.
            for load, drive in [(membrane, blood), (blood, membrane)]:
                if load > 0:
                    terms = {"available": load, "load": load, "drive": drive}
                    assert capacity == fraction * engine.substitute(removal, terms).sympy_expr
            # A closed pair has zero capacity outside the positive-sum export.
            d, b = fraction * membrane, fraction * blood
            scaled = {"membrane": d, "blood": b, "fraction": 1}
            direct = engine.substitute(series, scaled).sympy_expr if d + b > 0 else 0
            assert capacity == direct
            if d > 0 and b > 0:
                assert 1 / capacity == Rational(1, d) + Rational(1, b)
            else:
                assert capacity == 0

    epsilon = Rational(1, 10**8)
    inputs = {"membrane": tiny, "blood": tiny, "fraction": 1}
    exact = engine.substitute(series, inputs).sympy_expr
    floored = tiny * tiny / max(2 * tiny, epsilon)
    assert exact == 5 * tiny / 10
    assert floored == tiny / 10
    assert floored / exact == 2 * tiny / epsilon


def test_line_delivery_offset_tracks_inventory_across_supply_and_washout() -> None:
    replay(
        "delivery-offset",
        "mg",
        ["displaced", "opening", "supplied", "volume"],
        "cd0f33bf11277923ead0ace4220d4a56946bd9cd86034ba409733f9d6f21eb03",
        boundaries=(("supplied", "0"),),
    )
    engine = SymPyEngine()
    difference = derived_rhs(engine, "delivery-offset")
    withdrawal = derived_rhs(engine, "carrier-share")
    initial, volume = 4, 2
    for cap_estimate in (False, True):
        opening = initial
        cumulative = 0
        for supplied, displaced, direct in [(2, 1, 0), (6, 1, 2), (0, 5, 1), (0, 0, 0)]:
            inputs = {
                "opening": opening,
                "supplied": supplied,
                "volume": volume,
                "displaced": displaced,
            }
            offset = engine.substitute(difference, inputs).sympy_expr
            available = opening + supplied
            # P4 gives the withdrawn fraction of a unit stock after mixing.
            parcel = {
                "stock": 1,
                "fraction": 1,
                "volume": Rational(volume + displaced, 1000),
                "draw": Rational(displaced, 1000),
            }
            exact = available * engine.substitute(withdrawal, parcel).sympy_expr
            assert -supplied <= offset == exact - supplied <= opening
            assert offset * (volume + displaced) == displaced * opening - supplied * volume
            estimate = exact
            if supplied == 0 and displaced > 0:
                assert exact > 0
                if cap_estimate:
                    # Deliberately inject an overestimate to check the actual ledger.
                    estimate = available + 1
            delivered = min(estimate, available)
            if estimate > available:
                assert delivered == available and delivered - supplied != offset
            actual = (delivered + direct) - (supplied + direct)
            closing = available - delivered
            assert closing >= 0 and actual == opening - closing
            cumulative += actual
            assert cumulative == initial - closing
            opening = closing


def test_line_precipitate_balances_retained_solid_and_one_mixed_withdrawal() -> None:
    replay(
        "line-precipitate",
        "umol",
        ["displacement", "excess", "exposure"],
        "ad443dcf12249135981abe19531ddafc89ca2881a8ba25bf4d1ce078e10988ca",
        boundaries=(("exposure", "0"),),
    )
    engine = SymPyEngine()
    precipitate = derived_rhs(engine, "line-precipitate")
    removal = derived_rhs(engine, "saturable-pass")
    delivery = derived_rhs(engine, "delivery-offset")
    volume = 2
    for available, limit in [(0, 1), (3, 1), (3, 0)]:
        for exposure in [0, 1, 5]:
            previous = available
            for displaced in [0, 2, 4, 6]:
                d = Rational(displaced, volume)
                excess = max(available - (1 + d) * limit, 0)
                inputs = {"displacement": d, "excess": excess, "exposure": exposure}
                solid = engine.substitute(precipitate, inputs).sympy_expr
                # Use only the dimensionless ratios from unit-stock M2 and E.8 examples.
                terms = {"available": 1, "drive": exposure, "load": 1 + d}
                assert solid == excess * engine.substitute(removal, terms).sympy_expr
                assert 0 <= solid <= min(excess, previous)
                previous = solid
                line = {"opening": 1, "supplied": 0, "volume": volume, "displaced": displaced}
                outlet = (available - solid) * engine.substitute(delivery, line).sympy_expr
                dissolved = (available - solid) / (1 + d)
                assert outlet == d * dissolved
                assert solid == exposure * max(dissolved - limit, 0)
                assert dissolved + outlet + solid == available
                if excess > 0:
                    assert solid < excess
                    assert solid * (1 + d) / (excess - solid) == exposure
                else:
                    assert solid == 0
                if (available, limit, d, exposure) == (3, 1, 1, 1):
                    assert solid == Rational(1, 3)
                    assert dissolved == outlet == Rational(4, 3)


def test_competitive_inhibition_compares_two_passes_without_an_extra_debit() -> None:
    replay(
        "inhibition-loss",
        "mg",
        ["available", "drive", "extra", "load"],
        "d83b7cb6e575015350439262e1222ad484498637be8d5c69a381d60931036a57",
        boundaries=(("extra", "0"),),
    )
    engine = SymPyEngine()
    difference = derived_rhs(engine, "inhibition-loss")
    removal = derived_rhs(engine, "saturable-pass")
    for available, drive, km_mass, free in [
        (0, 1, 1, 1),
        (1, 0, 1, 1),
        (1, 1, 1, 1),
        (5, 3, 2, Rational(1, 2)),
    ]:
        load = km_mass + free * available
        inputs = {"available": available, "drive": drive, "load": load}
        baseline = engine.substitute(removal, inputs).sympy_expr
        previous = 0
        for unbound, ki in [(0, 1), (1, 2), (1, 1), (2, 2), (3, 1)]:
            extra = km_mass * Rational(unbound, ki)
            loss = engine.substitute(difference, {**inputs, "extra": extra}).sympy_expr
            treated = engine.substitute(removal, {**inputs, "load": load + extra}).sympy_expr
            assert 0 <= treated <= baseline <= available
            assert previous <= loss == baseline - treated <= baseline
            assert (loss == 0) == (available * drive * extra == 0)
            assert available - treated == (available - baseline) + loss
            if available == drive == km_mass == free == 1 and unbound == ki:
                assert baseline == Rational(1, 3)
                assert treated == Rational(1, 4)
            previous = loss

    # Even an exact positive ratio leaves the common scale unobserved.
    result = design(
        {
            "model": "positive_monomials",
            "variables": ["Iu", "Ki"],
            "observations": {"ratio": {"Iu": "1", "Ki": "-1"}},
            "target": {"Ki": "1"},
            "candidates": {"free_level": {"Iu": "1"}},
        }
    )
    assert result["log2_ratio"] == {"Iu": "1", "Ki": "1"}
    assert result["minimum_extra"] == 1


def test_intermediate_hydrolysis_preserves_two_structural_units_per_parent() -> None:
    replay(
        "intermediate-hydrolysis",
        "umol",
        ["acrylate", "esterase", "hofmann", "other", "parent", "secondary"],
        "41730940bdb93738aa2f2ad5534ae117a71b2655c0443707eb51a40fea751968",
        boundaries=(("esterase", "0"),),
    )
    engine = SymPyEngine()
    hydrolysis = derived_rhs(engine, "intermediate-hydrolysis")
    retention = derived_rhs(engine, "vesicle-retention")

    def exits(
        amount: int | Rational, first: int, second: int
    ) -> tuple[Rational, Rational, Rational]:
        # S3 takes nmol. Use the same implicit competing exits at each stage.
        terms = {"amount": amount * 1000, "base": 1, "extra": first + second}
        kept = engine.substitute(retention, terms).sympy_expr / 1000
        assert kept + first * kept + second * kept == amount
        return kept, first * kept, second * kept

    for parent, a, b, product in [(0, 2, 0, 0), (6, 0, 0, 0), (6, 2, 3, 1)]:
        for h, n in [(0, 1), (1, 0), (2, 1)]:
            # Neither downstream pathway can spend the parent pool again.
            remaining, formed, other = exits(parent, h, n)
            for e, x, y in [(0, 1, 2), (1, 0, 0), (3, 1, 2)]:
                inputs = {
                    "parent": parent,
                    "acrylate": a,
                    "hofmann": h,
                    "other": n,
                    "esterase": e,
                    "secondary": x,
                }
                moved = engine.substitute(hydrolysis, inputs).sympy_expr
                a_next, released, secondary = exits(a + formed, e, x)
                b_next, final, _ = exits(b + moved, y, 0)
                product_next = product + formed + secondary + final
                assert 0 <= moved == released <= a + formed
                assert (moved == 0) == (e == 0 or a + formed == 0)
                if h == 0 and a > 0 and e > 0:
                    assert formed == 0 and moved > 0
                opening = 2 * parent + a + b + product
                assert opening == 2 * (remaining + other) + a_next + b_next + product_next


def test_tubular_exchange_uses_the_unfiltered_donor_only_once() -> None:
    replay(
        "tubular-exchange",
        "umol",
        ["available", "backward", "filtered", "forward", "peritubular", "secreted", "urine"],
        "73065eb9e0789062b80c4e3da502b6131a43e95a222cd118d4c7a749bbe975e4",
        boundaries=(("forward", "0"),),
    )
    engine = SymPyEngine()
    outlet = derived_rhs(engine, "tubular-exchange")
    exchange = derived_rhs(engine, "phase-transfer")
    half = Rational(1, 2)
    for filtered, available, secreted, plasma, urine, forward in [
        (1, 1, half, 1, half, half),
        (0, 2, 2, 4, 1, 3),
        (2, 0, 0, 1, 2, 0),
        (0, 0, 0, 2, 1, 0),
        (1, 3, 1, 2, 1, 4),
    ]:
        donor = available - secreted
        receiver = filtered + secreted
        previous = filtered + available
        for backward in [0, half, 2]:
            inputs = {
                "peritubular": plasma,
                "urine": urine,
                "backward": backward,
                "forward": forward,
                "filtered": filtered,
                "available": available,
                "secreted": secreted,
            }
            excreted = engine.substitute(outlet, inputs).sympy_expr
            baseline = engine.substitute(outlet, {**inputs, "secreted": 0}).sympy_expr
            a, b = Rational(backward, urine), Rational(forward, plasma)
            phases = {"donor": donor, "receiver": receiver, "forward": b, "reverse": a}
            moved = engine.substitute(exchange, phases).sympy_expr
            assert -receiver <= moved <= donor
            assert excreted == receiver + moved
            assert excreted + (donor - moved) == filtered + available
            assert 0 <= excreted <= previous
            assert 0 <= excreted - baseline == secreted / (1 + a + b) <= secreted
            previous = excreted
            if secreted == half and backward == half:
                assert moved == -half
                assert excreted == filtered


def test_source_capacity_needs_a_certified_radical_and_is_not_delivery() -> None:
    replay(
        "source-capacity",
        "L/min",
        ["droop", "head", "radical"],
        "834594c87201809fbaa75fd03df6c16a090550fe25f045717b1993ebb7b30a74",
        boundaries=(("head", "0"),),
    )
    engine = SymPyEngine()
    capacity = derived_rhs(engine, "source-capacity")
    droop = 2
    for restriction in (0, 1, Rational(1, 3)):
        previous = -1
        for head in (0, 1, 3, 8):
            radical = sqrt(droop**2 + 4 * restriction * head)
            inputs = {"head": head, "droop": droop, "radical": radical}
            limit = simplify(engine.substitute(capacity, inputs).sympy_expr)
            assert previous < limit <= Rational(head, droop)
            assert simplify(droop * limit + restriction * limit**2) == head
            if restriction == 0:
                assert limit == Rational(head, droop)
            if head == 0:
                assert limit == 0
            previous = limit

    # For H = 8, r = 2 and k = 1, a positive but incorrect root exceeds the budget.
    wrong = {"head": 8, "droop": droop, "radical": 2}
    candidate = engine.substitute(capacity, wrong).sympy_expr
    assert droop * candidate + candidate**2 > 8
    limit = engine.substitute(capacity, {**wrong, "radical": sqrt(droop**2 + 4 * 8)}).sympy_expr
    assert limit == 2

    # Convert L STPD/min to mL STPD for a single 3-second interval.
    scale = Rational(1000 * 3, 60)
    for demand, usable, expected in [(150, 150, 100), (50, 150, 50), (150, 25, 25), (150, 0, 0)]:
        delivered = min(demand, usable, limit * scale)
        assert delivered == expected
        flow = delivered / scale
        drop = droop * flow + flow**2
        assert 0 <= drop <= 8
        assert (drop == 8) == (flow == limit)


def test_labelled_share_is_not_the_actual_fresh_mixture_margin() -> None:
    replay(
        "source-margin",
        "mL",
        ["air", "direct", "first", "fraction", "second", "swap", "target", "vapour"],
        "47669545c0a97275379ab5d3d830ca215f932ea9e8d7938763fb4b39f403ec98",
        boundaries=(("swap", "0"),),
    )
    engine = SymPyEngine()
    margin = derived_rhs(engine, "source-margin")
    fraction = Rational(1, 3)
    for first, offered, target in [
        (0, 3, Rational(1, 2)),
        (2, 3, Rational(2, 3)),
        (2, 1, Rational(1, 2)),
        (2, 3, Rational(1)),
    ]:
        second = min(offered, first * (1 - target) / target)
        labelled = first - target * (first + second)
        assert 0 <= second <= offered and labelled >= 0
        assert second == offered or labelled == 0
        for swap in (0, 1):
            oxygen, other = (second, first) if swap else (first, second)
            assert min(oxygen, other) >= 0 and oxygen + other == first + second
            for air, direct, vapour in [(0, 0, 0), (0, 0, 1), (3, 2, 1)]:
                inputs = {
                    "first": first,
                    "second": second,
                    "swap": swap,
                    "air": air,
                    "fraction": fraction,
                    "direct": direct,
                    "vapour": vapour,
                    "target": target,
                }
                actual = engine.substitute(margin, inputs).sympy_expr
                total = first + second + air + direct + vapour
                oxygen_total = oxygen + direct + fraction * air
                assert actual == oxygen_total - target * total
                assert (
                    actual
                    == labelled
                    + swap * (second - first)
                    + (fraction - target) * air
                    + (1 - target) * direct
                    - target * vapour
                )
                if total == 0:
                    assert actual == 0  # No fraction is defined for an empty parcel.
                else:
                    assert (actual >= 0) == (oxygen_total / total >= target)
                if first == 2 and second == 1 and labelled == 0 and air == direct == 0:
                    assert (actual < 0) == bool(swap or vapour)


def test_pressure_pair_detects_cancellation_at_two_prespecified_times() -> None:
    engine = SymPyEngine()
    worst = derived_rhs(engine, "shock-pressure-pair")
    # Synthetic arm A minus arm B at the same two times, in mmHg.
    for arm_a, arm_b in [
        ((80, 82), (80, 82)),
        ((84, 76), (80, 80)),
        ((78, 82), (80, 78)),
        ((81, 81), (80, 80)),
        ((76, 79), (80, 80)),
    ]:
        a, v = (left - right for left, right in zip(arm_a, arm_b, strict=True))
        inputs = {"common": abs(a + v), "contrast": abs(a - v)}
        actual = engine.substitute(worst, inputs).sympy_expr
        assert actual == max(abs(a), abs(v))
        for tolerance in [0, 1, 3, 4]:
            assert (actual <= tolerance) == (abs(a) <= tolerance and abs(v) <= tolerance)
        if a == -v and a != 0:
            assert Rational(a + v, 2) == 0 and actual == 4


def test_heme_contact_reconstructs_physical_stores_from_effective_competition() -> None:
    replay(
        "heme-contact",
        "mmol/L",
        ["capacity", "contact", "gas", "pressure"],
        "28cb611a5bc7807671afddb17c489ac8ecdd60c1292fa6d9470ea90bfa0ad86e",
        boundaries=(("contact", "0"),),
    )
    engine = SymPyEngine()
    competition = derived_rhs(engine, "heme-competition")
    transfer = derived_rhs(engine, "heme-contact")
    # Synthetic normalized quantities with M*S/Po = 1. The first two samples
    # have identical end binding and blood-side CO pressure but opposite transfers.
    readings = []
    for blood, gas, liquid, capacity, contact, sites in [
        (0, 5, 1, 1, 1, 2),
        (Rational(5, 2), 0, 1, 1, 1, 2),
        (2, 4, 1, 1, 0, 2),
        (2, 1, 1, 1, 1, 2),
        (2, 1, 1, 1, 3, 2),
        (0, 0, 1, 1, 2, 2),
        (1, 4, 2, 3, 2, 0),
    ]:
        alpha = Rational(contact, capacity + contact)
        effective = blood + alpha * gas
        combined = liquid + alpha * capacity
        g = 1 / combined
        root = sqrt(1 + 2 * g * (effective + sites) + g**2 * (effective - sites) ** 2)
        sample = {"sites": sites, "total": effective, "g": g, "discroot": root}
        bound = engine.substitute(competition, sample).sympy_expr
        pressure = (effective - bound) / combined
        inputs = {"gas": gas, "capacity": capacity, "contact": contact, "pressure": pressure}
        moved = engine.substitute(transfer, inputs).sympy_expr
        effective_gas = alpha * capacity * pressure
        gas_end = (1 - alpha) * gas + effective_gas
        blood_end = liquid * pressure + bound
        assert -blood <= moved <= gas
        assert gas_end == gas - moved and blood_end == blood + moved
        assert gas_end + blood_end == gas + blood
        assert bound == pressure * (sites - bound)
        gap = gas_end / capacity - pressure
        assert moved == contact * gap
        if gap:
            assert moved / gap == contact
        else:
            assert moved == 0
        if contact == 0:
            assert gas_end == gas and blood_end == blood
        readings.append((bound, pressure, moved, effective_gas, gas_end))

    half = Rational(1, 2)
    assert readings[:2] == [(1, 1, 2, half, 3), (1, 1, -half, half, half)]
    assert readings[3] == (1, 1, 0, half, 1)
    assert readings[4] == (1, 1, 0, Rational(3, 4), 1)


def test_heme_sensitivity_matches_local_and_finite_changes_at_the_m8_root() -> None:
    replay(
        "heme-sensitivity",
        "mmol/L",
        ["bound", "free", "g", "vacant"],
        "a65696a8e417689adbaea210663be5e188795082d1545cb197938b012d50c4d4",
        boundaries=(("bound", "0"),),
    )
    engine = SymPyEngine()
    competition = derived_rhs(engine, "heme-competition")
    contact = derived_rhs(engine, "heme-contact")
    sensitivity = derived_rhs(engine, "heme-sensitivity")
    affinity = Symbol("affinity", nonnegative=True)
    # Unit liquid, headspace and contact capacities, hence alpha = 1/2.
    for blood, gas, sites, levels in [
        (0, 5, 2, [0, Rational(2, 3), 3]),
        (0, 2, 1, [0, 2, 10**6 * (10**6 - 1)]),
        (0, 2, 0, [0, 1]),
        (0, 0, 2, [0, 1]),
    ]:
        total = blood + Rational(gas, 2)
        disc = sqrt(1 + 2 * affinity * (total + sites) + affinity**2 * (total - sites) ** 2)
        inputs = {"total": total, "sites": sites, "g": affinity, "discroot": disc}
        root = engine.substitute(competition, inputs).sympy_expr
        derivative = root.diff(affinity)
        previous_g = previous_x = 0
        for g in levels:
            x = simplify(root.subs(affinity, g))
            free, vacant = total - x, sites - x
            pressure = free / Rational(3, 2)
            parcel = {"gas": gas, "capacity": 1, "contact": 1, "pressure": pressure}
            moved = engine.substitute(contact, parcel).sympy_expr
            assert simplify(blood + moved - pressure - x) == 0
            sample = {"bound": x, "free": free, "vacant": vacant, "g": g}
            response = simplify(engine.substitute(sensitivity, sample).sympy_expr)
            assert simplify(1 + g * (free + vacant) - disc.subs(affinity, g)) == 0
            assert 0 <= response <= min(x, free, vacant)
            assert simplify(response - g * derivative.subs(affinity, g)) == 0
            if g == 0:
                assert response == 0 and derivative.subs(affinity, 0) == total * sites
            if g > previous_g:
                scale = 1 + g * (free + sites - previous_x)
                secant = (x - previous_x) * scale
                assert (
                    simplify(
                        secant - (g - previous_g) * (total - previous_x) * (sites - previous_x)
                    )
                    == 0
                )
            previous_g, previous_x = g, x
            trial = Rational(min(total, sites), 2)
            residual = trial - g * (total - trial) * (sites - trial)
            assert abs(trial - x) <= abs(residual)
            # Conditional saturation 1/2. Only oxygen tension varies.
            for slope in [0, Rational(1, 4), 1]:
                oxygen_slope = (vacant - response) * slope + response / 2
                assert oxygen_slope >= 0


def test_heme_redistribution_is_signed_local_and_weighted_by_final_volume() -> None:
    replay(
        "heme-redistribution",
        "mmol/L",
        ["after", "before", "bound", "free", "g"],
        "bf94a3a62f7b1011d2a1d0da4143f72f89a13f04a8c3d3b573f4a69a08ed01e3",
        boundaries=(("g", "0"),),
    )
    engine = SymPyEngine()
    competition = derived_rhs(engine, "heme-competition")
    sensitivity = derived_rhs(engine, "heme-sensitivity")
    redistribution = derived_rhs(engine, "heme-redistribution")
    changes = []
    for bound, free, before, g in [
        (0, 2, 2, 1),
        (1, 1, 1, 1),
        (2, 0, 0, 1),
        (1, 0, 2, 0),
        (0, 1, 3, 1),
        (0, 0, 0, 1),
    ]:
        total, sites = bound + free, bound + before
        disc = sqrt(1 + 2 * g * (total + sites) + g**2 * (total - sites) ** 2)
        sample = {"total": total, "sites": sites, "g": g, "discroot": disc}
        final = simplify(engine.substitute(competition, sample).sympy_expr)
        after = sites - final
        endpoint = {"bound": final, "free": total - final, "vacant": after, "g": g}
        response = engine.substitute(sensitivity, endpoint).sympy_expr
        assert simplify(response * disc - final) == 0
        inputs = {"bound": bound, "free": free, "before": before, "after": after, "g": g}
        change = simplify(engine.substitute(redistribution, inputs).sympy_expr)
        assert -bound <= change <= min(free, before)
        assert bound + change == final and before - change == after
        assert final + (free - change) == total and final + after == sites
        drive = g * free * before - bound
        assert (drive == change == 0) or drive * change > 0
        if g == 0:
            assert change == -bound
        changes.append(change)

    assert changes[:3] == [1, 0, -1]
    # Convert mmol/L to mmol using each pool's final litres, then to g Hb equivalents.
    sites_per_gram = Rational(1, 2)
    for volumes, expected in [((1, 1, 1), 0), ((2, 1, 1), 1)]:
        amounts = [v * d for v, d in zip(volumes, changes[:3], strict=True)]
        uptake = sum(max(0, n) for n in amounts)
        release = sum(max(0, -n) for n in amounts)
        assert uptake > 0 and release > 0 and uptake - release == expected
        assert sum(n / sites_per_gram for n in amounts) == expected / sites_per_gram

    # A nonnegative but inconsistent terminal vacancy can overdraw the donor.
    wrong = {"bound": 0, "free": 1, "before": 3, "after": 0, "g": 1}
    assert engine.substitute(redistribution, wrong).sympy_expr == Rational(3, 2) > wrong["free"]


def test_heme_perfusion_uses_only_exposed_volume_and_reconciles_each_form() -> None:
    replay(
        "heme-perfusion",
        "mmol",
        ["bound", "dissolved", "free", "occupied", "shunt", "volume"],
        "0403624d80cd42184317fe8c9593a38013b3d43041fded5989fcfe8f42e7c5ab",
        boundaries=(("shunt", "1"),),
    )
    engine = SymPyEngine()
    perfusion = derived_rhs(engine, "heme-perfusion")
    contact = derived_rhs(engine, "heme-contact")
    series = derived_rhs(engine, "series-capacity")
    # No exposed blood means no outlet specimen or volume normalization.
    for boundary in ({"volume": 0}, {"shunt": 1}):
        assert simplify(engine.substitute(perfusion, boundary).sympy_expr) == 0

    # Reuse M9's synthetic endpoint with unit blood solubility and two sites.
    half = Rational(1, 2)
    occupied = dissolved = pressure = 1
    for volume, shunt in [(2, half), (1, 0), (1, half), (3, Rational(1, 3))]:
        exposed = volume * (1 - shunt)
        for bound, free, load, conductance in [
            (0, 0, 5, 1),
            (2, half, 0, 1),
            (0, 2, 1, 1),
            (2, 0, 4, 0),
        ]:
            gas, capacity, membrane = exposed * load, exposed, exposed * conductance
            normalized = {
                "gas": Rational(gas, exposed),
                "capacity": Rational(capacity, exposed),
                "contact": Rational(membrane, exposed),
                "pressure": pressure,
            }
            inputs = {
                "volume": volume,
                "shunt": shunt,
                "bound": bound,
                "free": free,
                "occupied": occupied,
                "dissolved": dissolved,
            }
            uptake = engine.substitute(perfusion, inputs).sympy_expr
            assert uptake == exposed * engine.substitute(contact, normalized).sympy_expr
            binding = exposed * (occupied - bound)
            solution = exposed * (dissolved - free)
            assert uptake == binding + solution
            bypass = volume * shunt * (bound + free)
            mixed = bypass + exposed * (occupied + dissolved)
            assert mixed == volume * (bound + free) + uptake
            assert -exposed * (bound + free) <= uptake <= gas
            chamber = (gas - uptake) / capacity
            assert uptake == membrane * (chamber - pressure)
            # Reuse A4's real identity on two capacities in the same units.
            pair = {"membrane": membrane, "blood": capacity, "fraction": 1}
            effective = engine.substitute(series, pair).sympy_expr
            assert uptake == effective * (Rational(gas, capacity) - pressure)
            if load == 1:
                assert binding == -solution > 0 and uptake == 0
            if volume == 2 and load == 5:
                assert uptake == 2
                assert volume * (occupied + dissolved - bound - free) == 4


def test_heme_settlement_checks_the_recipient_even_when_the_four_stores_balance() -> None:
    engine = SymPyEngine()
    contact = derived_rhs(engine, "heme-contact")
    perfusion = derived_rhs(engine, "heme-perfusion")
    settlement = derived_rhs(engine, "heme-settlement")

    # A -> V -> Z -> A. Each edge carries half a pool per step. No Hb.
    volume, half = Rational(1, 10), Rational(1, 2)
    start = (0, 0, Rational(1, 5))
    stages = [start]
    for elapsed in (half, half, 1):
        a, v, z = stages[-1]
        increments = (z - a, a - v, v - z)
        stages.append(tuple(q + elapsed * half * d for q, d in zip(start, increments, strict=True)))
    assert all(min(stage) >= 0 and sum(stage) == sum(start) for stage in stages)
    drained, returned, pumped = (
        half * (k1 + 2 * k2 + 2 * k3 + k4) / 6 for k1, k2, k3, k4 in zip(*stages, strict=True)
    )
    assert (pumped, drained, returned) == tuple(Rational(n, 1920) for n in (152, 35, 5))
    transported = start[0] + pumped - drained
    venous, central = start[1] + drained - returned, start[2] + returned - pumped
    assert min(transported, venous, central) >= 0

    # Initially empty chamber. Unit solubility makes dissolved concentration
    # numerically equal to terminal blood pressure for these synthetic samples.
    capacity = Rational(3, 4)
    for mixed in (Rational(32, 1920), drained, pumped):
        pressure = mixed / volume
        gas_end = pumped - mixed
        membrane = gas_end / (pressure - gas_end / capacity)
        assert min(mixed, membrane, gas_end) >= 0
        chamber = {
            "gas": 0,
            "capacity": capacity / volume,
            "contact": membrane / volume,
            "pressure": pressure,
        }
        parcel = {
            "volume": volume,
            "shunt": 0,
            "bound": 0,
            "free": pumped / volume,
            "occupied": 0,
            "dissolved": pressure,
        }
        uptake = engine.substitute(perfusion, parcel).sympy_expr
        assert uptake == volume * engine.substitute(contact, chamber).sympy_expr == -gas_end
        stock = {"mixed": mixed, "pumped": pumped, "transported": transported}
        candidate = engine.substitute(settlement, stock).sympy_expr
        assert candidate == transported + uptake == start[0] + mixed - drained
        assert candidate + venous + central + gas_end == sum(start)
        assert (candidate >= 0) == (pumped <= transported + mixed) == (drained <= start[0] + mixed)
        if mixed < drained:
            assert membrane == capacity and pressure == Rational(1, 6)
            assert candidate == Rational(-3, 1920) < 0
        elif mixed == drained:
            assert candidate == 0
        else:
            assert membrane == 0 and candidate == transported


def test_nitrogen_balance_recovers_flow_from_four_dry_gas_receipts() -> None:
    replay(
        "nitrogen-balance",
        "mL",
        ["ending", "expired", "fraction", "opening"],
        "8dcd7b4aa2b1e5727fd7895259b4cf2a73adb257e074022303cbe49fdc8e8799",
        boundaries=(("fraction", "1"),),
    )
    engine = SymPyEngine()
    admitted = derived_rhs(engine, "nitrogen-balance")
    withdrawal = derived_rhs(engine, "carrier-share")
    # Nitrogen first. All four synthetic components share one dry volume basis.
    stocks = (2, 1, Rational(1, 2), Rational(1, 2))
    total = sum(stocks)
    for volume, fraction in [
        (0, Rational(1, 4)),
        (4 * log(2), Rational(1, 4)),
        (8 * log(2), Rational(1, 2)),
        (4 * log(2), 0),
    ]:
        flushed = total * (1 - exp(-volume / total))
        assert 0 <= flushed <= min(total, volume)
        fractions = (fraction, Rational(1, 4), Rational(1, 4), Rational(1, 2) - fraction)
        expired, ending = [], []
        for stock, share in zip(stocks, fractions, strict=True):
            # CarrierShare with a homogeneous donor, applied to the opening stock.
            donor = {"stock": stock, "fraction": 1, "volume": total, "draw": flushed}
            old = engine.substitute(withdrawal, donor).sympy_expr
            out = old + (volume - flushed) * share
            left = stock - old + flushed * share
            assert min(out, left) >= 0
            assert simplify(out + left - stock - volume * share) == 0
            expired.append(out)
            ending.append(left)
        assert simplify(sum(expired) - volume) == 0 and sum(ending) == total
        if not volume:
            assert not any(expired) and tuple(ending) == stocks
        if not fraction:
            assert ending[0] + expired[0] == stocks[0]
            continue
        inputs = {
            "opening": stocks[0],
            "ending": ending[0],
            "expired": expired[0],
            "fraction": fraction,
        }
        recovered = engine.substitute(admitted, inputs).sympy_expr
        assert simplify(recovered - volume) == 0
        if stocks[0] == ending[0]:
            assert simplify(expired[0] / fraction - volume) == 0
        else:
            assert flushed == 2 and ending[0] == Rational(3, 2)
            assert expired[0] == Rational(1, 2) + log(2)
            assert simplify(expired[0] / fraction - volume) == 2


def test_nitrogen_balance_is_singular_without_inlet_nitrogen() -> None:
    engine = SymPyEngine()
    admitted = derived_rhs(engine, "nitrogen-balance")
    task = json.loads((EXAMPLES / "nitrogen-balance.json").read_text())
    lhs, rhs = task["base_formulas"][0].split("=")
    residual = engine.parse(
        f"({lhs}) - ({rhs})",
        MathContext(assumptions={key: {} for key in [*task["given"], "admitted"]}),
    )
    assert residual.is_valid
    # At f=0 the balance loses its dependence on volume, even if inconsistent.
    zero = {"opening": 2, "ending": 1, "expired": 1, "fraction": 0}
    assert engine.substitute(residual, zero).sympy_expr == 0
    assert engine.substitute(residual, {**zero, "expired": 2}).sympy_expr == -1

    tiny = Rational(1, 10**12)
    receipt = {**zero, "fraction": tiny, "expired": 1 + tiny}
    assert engine.substitute(residual, {**receipt, "admitted": 1}).sympy_expr == 0
    assert engine.substitute(admitted, receipt).sympy_expr == 1
    perturbed = {**receipt, "expired": 1 + 2 * tiny}
    assert engine.substitute(admitted, perturbed).sympy_expr == 2

    # A single final fraction cannot represent two different inlet mixtures.
    delivered = 1 * Rational(1, 4) + 3 * Rational(1, 2)
    aggregate = {"opening": 2, "ending": 2, "expired": delivered}
    assert engine.substitute(admitted, {**aggregate, "fraction": Rational(1, 2)}).sympy_expr != 4
    assert engine.substitute(admitted, {**aggregate, "fraction": delivered / 4}).sympy_expr == 4


def test_variant_oxygen_uses_one_pressure_and_distinct_capacity_weights() -> None:
    replay(
        "variant-oxygen",
        "mL",
        [
            "adult",
            "fetal",
            "pressure",
            "sat_a",
            "sat_f",
            "sat_s",
            "solubility",
            "soluble",
            "volume",
        ],
        "3c80cbb1d1d900a5dad878f36a2d1cd603bffc472e36b45e16307a9b1406268d",
        boundaries=(("soluble", "0"),),
    )
    engine = SymPyEngine()
    oxygen = derived_rhs(engine, "variant-oxygen")
    mix = derived_rhs(engine, "fetal-saturation")
    volume, alpha = 100, Rational(1, 40000)
    # Synthetic Adair partitions. Each curve sees the same physical pressure.
    p = Symbol("p")
    materials = [(80, Rational(3, 2)), (80, Rational(1, 2)), (40, Rational(1, 3))]
    partitions = [(1 + p / (base * scale)) ** 4 for base, scale in materials]
    curves = [simplify(p * z.diff(p) / (4 * z)) for z in partitions]
    readings = {pressure: [s.subs(p, pressure) for s in curves] for pressure in (0, 40, 80)}
    assert readings[40] == [Rational(1, 4), Rational(1, 2), Rational(3, 4)]
    names = ["adult", "fetal", "soluble"]
    bound = {}
    one_gram_each = (1, Rational(5, 4), Rational(3, 2))
    for capacities in (one_gram_each, (1, 2, 1), (2, 0, 2), (2, 1, 0), (0, 0, 0)):
        capacity = sum(capacities)
        totals = {}
        for pressure, (a, f, s) in readings.items():
            sample = {
                **dict(zip(names, capacities, strict=True)),
                "sat_a": a,
                "sat_f": f,
                "sat_s": s,
                "pressure": pressure,
                "volume": volume,
                "solubility": alpha,
            }
            total = engine.substitute(oxygen, sample).sympy_expr
            dissolved = volume * alpha * pressure
            assert dissolved <= total <= dissolved + capacity
            totals[pressure] = total
            bound[capacities, pressure] = total - dissolved
            if not capacity:
                assert total == dissolved
            elif not capacities[2]:
                pair = {"adult": a, "fetal": f, "share": Rational(capacities[1], capacity)}
                assert total == dissolved + capacity * engine.substitute(mix, pair).sympy_expr
        assert totals[0] == 0
        assert 40 * volume * alpha <= totals[80] - totals[40]

    assert bound[one_gram_each, 40] == 2
    assert bound[one_gram_each, 40] / sum(one_gram_each) == Rational(8, 15)
    assert sum(readings[40]) / 3 == Rational(1, 2)
    # Equal total capacity and bound oxygen do not identify the three stocks.
    assert bound[(1, 2, 1), 40] == bound[(2, 0, 2), 40] == 2
    assert bound[(1, 2, 1), 80] != bound[(2, 0, 2), 80]
    rows = {t: dict(zip(names, map(str, readings[t]), strict=True)) for t in (40, 80)}
    result = design(
        {
            "variables": names,
            "observations": {"capacity": dict.fromkeys(names, "1"), "first": rows[40]},
            "target": {"fetal": "1"},
            "candidates": {"repeat": rows[40], "second": rows[80]},
        }
    )
    assert result["rank"] == 2 and result["status"] == "additional_measurements"
    assert [plan["add"] for plan in result["plans"]] == [["second"]]
    values = {"capacity": sum(one_gram_each), "first": 2, "second": bound[one_gram_each, 80]}
    weights = result["plans"][0]["coefficients"]
    assert (
        sum(Rational(weight) * values[key] for key, weight in weights.items()) == one_gram_each[1]
    )


def test_thermal_carbamate_pure_sites_have_independent_temperature_slopes() -> None:
    replay(
        "thermal-carbamate",
        "1",
        ["c_a", "c_b", "d_a", "d_b", "h_a", "h_b", "z_a", "z_b"],
        "7d47824e99a44e231294928f300313a415848ed58731f71d3f66131d88a4ff8a",
        boundaries=(("z_b", "1/2"),),
    )
    engine = SymPyEngine()
    ratio = derived_rhs(engine, "thermal-carbamate")
    mix = derived_rhs(engine, "fetal-saturation")
    half, third, quarter = Rational(1, 2), Rational(1, 3), Rational(1, 4)
    # Independent synthetic calibrations at 27 and 37 C. Only z, a, c share a site.
    oxy = ((half, quarter, quarter, third), (quarter, half, quarter, third))
    deoxy = ((quarter, quarter, half, Rational(1, 5)), (third, third, third, half))

    def recover(h: int, d: int, row: tuple[Rational, ...]) -> tuple[Rational, ...]:
        z, a, c, u = row
        assert z + a + c == 1 and min(z, a, c) > 0 and 0 < u < 1
        return h * z / a, h * c / (d * z), h * (1 - u) / u

    for (first, second), start, end, midpoint in [
        (oxy, (80, 20, 80), (40, 40, 160), (40, 20, 80)),
        (deoxy, (40, 80, 160), (80, 40, 80), (40, 40, 80)),
    ]:
        ka, kc, kb = recover(40, 1, first)
        assert (ka, kc, kb) == start
        assert recover(80, 2, second) == end
        for low, high, held in zip(start, end, midpoint, strict=True):
            slope = log(Rational(high, low)) / (10 * log(10))
            assert simplify(slope - log(Rational(low, high)) / (-10 * log(10))) == 0
            assert high * exp(log(10) * slope * (32 - 37)) == held * sqrt(2)

        a = {"h": 40, "d": 1, "c": first[2], "z": first[0]}
        b = {"h": 80, "d": 2, "c": second[2], "z": second[0]}
        inputs = {f"{k}_{t}": value for t, row in (("a", a), ("b", b)) for k, value in row.items()}
        measured = engine.substitute(ratio, inputs).sympy_expr
        assert measured == end[1] / kc
        swapped = {f"{k}_{t}": value for t, row in (("a", b), ("b", a)) for k, value in row.items()}
        assert engine.substitute(ratio, swapped).sympy_expr == 1 / measured
        for key, scale in [("h", Rational(1, 10**9)), ("d", Rational(1, 1000))]:
            converted = {**inputs, f"{key}_a": a[key] * scale, f"{key}_b": b[key] * scale}
            assert engine.substitute(ratio, converted).sympy_expr == measured

    # Swapping one pair of endpoint labels preserves every observed half-mixture
    # while reversing the inferred oxy carbamate ratio.
    for x, y in zip(oxy[0], deoxy[0], strict=True):
        direct = engine.substitute(mix, {"adult": x, "fetal": y, "share": half})
        reverse = engine.substitute(mix, {"adult": y, "fetal": x, "share": half})
        assert direct.sympy_expr == reverse.sympy_expr
    assert oxy[0][2] == oxy[1][2]
    oxy_end = recover(80, 2, oxy[1])[1]
    assert oxy_end / recover(40, 1, oxy[0])[1] == 2
    assert oxy_end / recover(40, 1, deoxy[0])[1] == half


def test_thermal_carbamate_zero_donor_and_unobservable_slope() -> None:
    task = json.loads((EXAMPLES / "thermal-carbamate.json").read_text())
    for t in ("a", "b"):
        for field in ("h", "d", "c", "z"):
            assert f"{field}_{t} > 0" in task["assumptions"]
        assert f"c_{t} + z_{t} <= 1" in task["assumptions"]
    # Evaluate the undivided site equation, never a ratio at a missing population.
    k, h, d, c, z = (Symbol(name) for name in ("k", "h", "d", "c", "z"))
    residual = h * c - k * d * z
    assert residual.subs({d: 0, c: 0}) == 0
    assert residual.subs({d: 0, c: Rational(1, 4), h: 40}) == 10
    assert residual.subs({z: 0, c: Rational(1, 4), h: 40}) == 10
    assert residual.subs({d: 1, z: Rational(1, 2), c: 0}) == -k / 2
    slope, gap = Symbol("slope"), Symbol("gap")
    assert exp(log(10) * slope * gap).subs(gap, 0) == 1
