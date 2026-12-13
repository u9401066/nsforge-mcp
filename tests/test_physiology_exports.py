"""Keep independent synthetic physiology tasks aligned with their formal handoff."""

import json
from pathlib import Path

from nsforge.application.derive import derive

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
    solute = replay(
        "renal-solute",
        "mmol",
        args,
        "7b2a127c000972d09af8d68d866ac5ff31548daee03e9cfed247400c28846650",
        boundaries=(("fraction", "0"), ("fraction", "1")),
    )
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
    assert water == solute == flow == resistance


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


def test_breath_rate_requested_volume() -> None:
    replay(
        "breath-rate",
        "1/min",
        ["target", "volume"],
        "f6041c29485bd9c14bf2ce0d3e482e2d9931fc0e66e52a8a3079028fae3a98af",
        boundaries=(("target", "0"),),
    )


def test_chemical_recruitment() -> None:
    replay(
        "chemo-reserve",
        "1/min",
        ["reserve", "stimulus"],
        "4481cb8704e152151c0f3f749098e3166b94a4fda40c674558b73a3f5eb753ae",
        boundaries=(("stimulus", "0"),),
    )


def test_lung_recruitment_implicit_step() -> None:
    replay(
        "lung-recruitment",
        "1",
        ["dt", "prior", "target", "tau"],
        "92223a7de3e9aa1528a60675d028f1f573d23b7b79d023c0d2bd0b3aba365fed",
        boundaries=(("dt", "0"),),
    )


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
