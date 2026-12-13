"""Host-owned subprocess adapter. No caller-provided executable or program text."""

import json
import os
import shutil
import subprocess
from pathlib import Path
from threading import Timer
from typing import Any

import nsforge_discovery
from nsforge.domain.strict_provenance import content_sha256

SCRIPT = Path(nsforge_discovery.__file__).with_name("cortex.mts")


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
        if not isinstance(report, dict):
            raise ValueError("invalid Cortex response")
        if "error" in report:
            raise ValueError(report["error"])
        return report

    def request(self, task: dict[str, Any]) -> dict[str, Any]:
        try:
            report = self._request(task)
        except (OSError, json.JSONDecodeError) as exc:
            self.close()
            raise ValueError("cortex/v1 unavailable or invalid reply") from exc
        return {**report, "source": content_sha256(SCRIPT.read_bytes())}

    def metrics(self) -> dict[str, int]:
        return {"node_starts": self.starts}

    @staticmethod
    def prerequisites() -> dict[str, Any]:
        return {
            "node": bool(shutil.which("node")),
            "cortex_local": (
                SCRIPT.parent / "node_modules/@cortex-js/compute-engine/package.json"
            ).is_file(),
        }

    @staticmethod
    def versions() -> dict[str, str]:
        versions: dict[str, str] = {}
        versions["cortex"] = json.loads(SCRIPT.with_name("package.json").read_bytes())[
            "dependencies"
        ]["@cortex-js/compute-engine"]
        versions["cortex_adapter_sha256"] = content_sha256(SCRIPT.read_bytes())
        versions["node_lock_sha256"] = content_sha256(
            SCRIPT.with_name("package-lock.json").read_bytes()
        )
        node = shutil.which("node")
        if node:
            try:
                versions["node"] = (
                    subprocess.check_output(
                        [node, "--version"],
                        timeout=5,
                        env={k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR") if k in os.environ},
                    )
                    .decode()
                    .strip()
                )
            except (OSError, subprocess.SubprocessError):
                versions["node"] = "unknown"
        return versions
