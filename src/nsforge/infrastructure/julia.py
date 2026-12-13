"""Fixed Julia ODE adapter. Its generic input assumptions differ from a bolus."""

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import nsforge_discovery
from nsforge.domain.strict_provenance import content_sha256

PROJECT = Path(nsforge_discovery.__file__).with_name("julia")
MODES = ("known_input", "unknown_input_scale", "unit_gain")


def identify_ode(spec: dict[str, Any]) -> dict[str, Any]:
    source = spec.get("source", "compute")
    if (
        not {"schema", "forcing"} <= spec.keys() <= {"schema", "forcing", "source"}
        or spec["schema"] != "nsforge.pk-ode/v1"
        or spec["forcing"] not in MODES
        or source not in ("recorded", "compute")
    ):
        raise ValueError("expected nsforge.pk-ode/v1 and a supported forcing and source")
    script = PROJECT / "identify.jl"
    manifest = PROJECT / "Manifest.toml"
    mode = spec["forcing"]
    pins = {
        "script_sha256": content_sha256(script.read_bytes()),
        "manifest_sha256": content_sha256(manifest.read_bytes()),
    }
    if source == "recorded":
        report = json.loads((PROJECT / "observed.json").read_bytes())[mode]
        if any(report.get(key) != value for key, value in pins.items()):
            raise ValueError("stale Julia observation. Recompute under the reviewed lock")
    else:
        report = _compute(script, mode)
    names = {"CL", "Q", "Vc", "Vp"}
    if mode == "unknown_input_scale":
        names.add("D")
    if (
        not isinstance(report, dict)
        or report.get("schema") != spec["schema"]
        or report.get("forcing") != mode
        or report.get("formal") != "unchecked"
        or report.get("solver") != "StructuralIdentifiability.jl 0.6.1"
        or report.get("prob_threshold") != 0.99
        or report.get("seed") != 42
        or not isinstance(report.get("parameters"), dict)
        or set(report["parameters"]) != names
        or any(
            x not in ("globally", "locally", "nonidentifiable")
            for x in report["parameters"].values()
        )
    ):
        raise ValueError("unexpected Julia ODE reply")
    return {**report, **pins, "source": source}


def _compute(script: Path, mode: str) -> dict[str, Any]:
    julia = shutil.which("julia")
    if not julia:
        raise ValueError("install Julia 1.12.7 and instantiate the bundled project")
    try:
        proc = subprocess.run(
            [
                julia,
                "--startup-file=no",
                "--history-file=no",
                f"--project={PROJECT}",
                str(script),
                mode,
            ],
            capture_output=True,
            check=True,
            timeout=240,
            env={
                **os.environ,
                "JULIA_LOAD_PATH": os.pathsep.join(("@", "@stdlib")),
                "JULIA_PKG_OFFLINE": "true",
            },
        )
        report = json.loads(proc.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise ValueError(
            "Julia ODE failed or exceeded 240s. Check the locked project and precompile first."
        ) from exc
    return report
