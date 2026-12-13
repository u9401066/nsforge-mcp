"""Host-owned subprocess adapter. No caller-provided executable or program text."""

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import nsforge_discovery
from nsforge.application.task_orchestrator import Isolator
from nsforge.domain.formal_export import candidate_model, equation_task
from nsforge.domain.strict_provenance import canonical_sha256, content_sha256
from nsforge.domain.task_spec import DerivationTaskSpec

SCRIPT = Path(nsforge_discovery.__file__).with_name("cortex.mts")


def select_isolator(spec: dict[str, Any]) -> Isolator | None:
    backend = spec.get("metadata", {}).get("derivation_backend", "sympy")
    if backend == "sympy":
        return None
    if backend != "cortex/v1":
        raise ValueError("unknown derivation_backend")
    return isolate


def isolate(spec: DerivationTaskSpec) -> tuple[str, dict[str, Any]]:
    task = equation_task(spec)
    if not spec.acceptance:
        raise ValueError("cortex/v1 in task_run requires an explicit acceptance check")
    node = shutil.which("node")
    if not node or not SCRIPT.is_file():
        raise ValueError(
            "cortex/v1 requires Node 26.13+ and locked Cortex dependencies and the packaged cortex.mts"
        )
    try:
        proc = subprocess.run(
            [node, str(SCRIPT)],
            input=json.dumps(task, ensure_ascii=False).encode(),
            capture_output=True,
            timeout=5,
            env={k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR") if k in os.environ},
        )
        report = json.loads(proc.stdout)
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        raise ValueError(
            "cortex/v1 unavailable, requires Node 26.13+ and locked Cortex dependencies"
        ) from exc
    if proc.returncode:
        raise ValueError(report.get("error", "isolation failed"))
    derived = report["derived_expression"]
    # Check lossless transport before the separate acceptance oracles run.
    expected = candidate_model(spec, derived)
    if (
        report["input_digest"] != canonical_sha256(task)
        or report["backend"] != "cortex/v1"
        or expected != report["formal"]["model"]
        or canonical_sha256(expected) != report["formal"]["model_sha256"]
    ):
        raise ValueError("isolation result does not round-trip through real/v1")
    return derived, {
        "backend": report["backend"],
        "source": content_sha256(SCRIPT.read_bytes()),
        "input_digest": report["input_digest"],
        "steps": report["steps"],
        "model_sha256": canonical_sha256(expected),
    }
