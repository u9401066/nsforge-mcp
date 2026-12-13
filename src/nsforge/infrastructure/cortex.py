"""Host-owned subprocess adapter. No caller-provided executable or program text."""

import json
import os
import shutil
import subprocess
from pathlib import Path
from threading import Timer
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
    from contextlib import closing

    with closing(CortexSession()) as session:
        return session.solve(spec)


class CortexSession:
    """One bounded, serial worker per local invocation. Never shared across tenants."""

    def __init__(self) -> None:
        self.proc: subprocess.Popen[bytes] | None = None
        self.calls = 0
        self.starts = 0

    def close(self) -> None:
        if self.proc is not None:
            proc, self.proc = self.proc, None
            with proc:
                proc.kill()

    def _request(self, task: dict[str, Any]) -> dict[str, Any]:
        line = json.dumps(task, ensure_ascii=False, separators=(",", ":")).encode()
        if len(line) > 65536:
            raise ValueError("equation exceeds 64 KiB")
        if self.calls >= 256:
            self.close()
        if self.proc is None:
            node = shutil.which("node")
            if not node or not SCRIPT.is_file():
                raise ValueError("cortex/v1 requires Node 26.13+ and locked Cortex dependencies")
            self.proc = subprocess.Popen(
                [node, "--max-old-space-size=256", str(SCRIPT), "--worker"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env={k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR") if k in os.environ},
            )
            self.starts += 1
            self.calls = 0
        proc = self.proc
        assert proc.stdin and proc.stdout
        deadline = Timer(5, proc.kill)
        deadline.start()
        try:
            self.calls += 1
            proc.stdin.write(line + b"\n")
            proc.stdin.flush()
            raw = proc.stdout.readline(262145)
            if not raw.endswith(b"\n") or len(raw) > 262144:
                self.close()
                raise ValueError("Cortex unavailable, timed out or exceeded output limit")
            report = json.loads(raw)
        finally:
            deadline.cancel()
            deadline.join()
        if "error" in report:
            raise ValueError(report["error"])
        return report

    def solve(self, spec: DerivationTaskSpec) -> tuple[str, dict[str, Any]]:
        task = equation_task(spec)
        if not spec.acceptance:
            raise ValueError("cortex/v1 in task_run requires an explicit acceptance check")
        try:
            report = self._request(task)
        except (OSError, json.JSONDecodeError) as exc:
            self.close()
            raise ValueError("cortex/v1 unavailable or invalid reply") from exc
        return _checked(spec, task, report)


def _checked(
    spec: DerivationTaskSpec, task: dict[str, Any], report: dict[str, Any]
) -> tuple[str, dict[str, Any]]:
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
