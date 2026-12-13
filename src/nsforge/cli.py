"""Local JSON interface for agents with shell access. No MCP session required."""

import argparse
import json
import sys
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from typing import Any

from nsforge import __version__
from nsforge.application.strict_run import StrictRunService
from nsforge.domain.clearance import analyze_clearance
from nsforge.domain.measurement_design import design
from nsforge.domain.strict_provenance import canonical_sha256
from nsforge.domain.task_spec import DerivationTaskSpec, validate_strict_task_spec
from nsforge.infrastructure.cortex import select_isolator
from nsforge.infrastructure.linear_inference import infer
from nsforge.infrastructure.sqlite_run_store import SqliteRunStore
from nsforge.infrastructure.sympy_engine import SymPyEngine
from nsforge.infrastructure.verifier import BasicVerifier

_MAX_BYTES = 65536


def derive(spec: dict[str, Any]) -> dict[str, object]:
    """Run the same strict workflow as the server, using an ephemeral local store."""
    issues = validate_strict_task_spec(spec)
    if issues:
        raise ValueError(json.dumps(issues))
    with closing(SqliteRunStore(":memory:")) as store:
        execution = StrictRunService(store, tenant_id="local", profile="workflow").execute_task(
            DerivationTaskSpec.from_dict(spec),
            spec_payload=spec,
            engine=SymPyEngine(),
            isolator=select_isolator(spec),
            verifier=BasicVerifier(),
        )
    result = execution.result
    return {
        "verification_status": execution.verification_status,
        "derived_expression": result.derived_expression,
        "formal": execution.formal,
        **result.backend_receipt,
        "checks": [asdict(check) for check in result.acceptance],
        "provenance": [asdict(entry) for entry in result.provenance.entries],
    }


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate JSON field")
    return fields


def main() -> int:
    parser = argparse.ArgumentParser(description="Read one JSON object from stdin (max 64 KiB).")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument(
        "command", choices=("derive", "clearance", "infer", "groups", "proof-search", "design")
    )
    parser.add_argument(
        "--source",
        type=Path,
        action="append",
        help="proof-search only, repeat for local Lean trees, .lean files or catalog TSVs",
    )
    args = parser.parse_args()
    try:
        if args.source and args.command != "proof-search":
            raise ValueError("--source requires proof-search")
        raw = sys.stdin.buffer.read(_MAX_BYTES + 1)
        if len(raw) > _MAX_BYTES:
            raise ValueError("input exceeds 64 KiB")
        spec = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_fields)
        if not isinstance(spec, dict):
            raise ValueError("expected a JSON object")
        json.dumps(spec, allow_nan=False)
        digest = canonical_sha256(spec)
        if args.command == "derive":
            result = derive(spec)
        elif args.command == "design":
            result = design(spec)
        elif args.command == "proof-search":
            from nsforge_discovery.search import search_proofs

            result = search_proofs(spec, args.source or [])
        elif args.command == "groups":
            from nsforge.infrastructure.dimension_groups import groups

            result = groups(spec)
        elif args.command == "infer":
            result = infer(spec)
        else:
            result = analyze_clearance(spec)
        print(
            json.dumps({"version": __version__, "input_digest": digest, **result}, allow_nan=False)
        )
    except (ValueError, RecursionError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    return int(args.command == "derive" and result["verification_status"] != "verified")


if __name__ == "__main__":
    sys.exit(main())
