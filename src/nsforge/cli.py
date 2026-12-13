"""Local JSON interface for agents with shell access. No MCP session required."""

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from nsforge import __version__
from nsforge.application.batch import batch, brief, compare_history, inspect, unique_fields
from nsforge.application.derive import derive
from nsforge.application.routes import COMMANDS, MODES, inventory
from nsforge.domain.strict_provenance import canonical_sha256

_MAX_BYTES = 65536


def main() -> int:
    parser = argparse.ArgumentParser(description="JSON stdin, 64 KiB per job. Batch accepts JSONL.")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument(
        "command",
        choices=("batch", "graph", "inspect", "derive", "proof-search", "engines", *COMMANDS),
    )
    parser.add_argument(
        "--source",
        type=Path,
        action="append",
        help="proof-search only, repeat for local Lean trees, .lean files or catalog TSVs",
    )
    parser.add_argument(
        "--store", type=Path, help="new local SQLite path for batch or existing path for inspect"
    )
    parser.add_argument("--row", type=int, help="inspect a 1-based row instead of the summary")
    parser.add_argument("--engine", choices=MODES, help="batch derivation mode")
    parser.add_argument("--after", type=int, help="page unique issues after this row, start with 0")
    parser.add_argument(
        "--against",
        type=Path,
        help="compare with an earlier store or inspect JSON of the same workload",
    )
    parser.add_argument(
        "--reuse",
        type=Path,
        help="graph only, reuse unchanged accepted rows in a trusted earlier graph",
    )
    parser.add_argument(
        "--schedule", action="store_true", help="inspect graph operations and guards"
    )
    args = parser.parse_args()
    try:
        if args.source and args.command != "proof-search":
            raise ValueError("--source requires proof-search")
        if args.reuse and args.command != "graph":
            raise ValueError("--reuse requires graph")
        selectors = int(args.schedule) + sum(
            v is not None for v in (args.row, args.against, args.after)
        )
        if selectors > 1 or (selectors and args.command != "inspect"):
            raise ValueError(
                "choose at most one of --row, --after, --schedule or --against with inspect"
            )
        if args.engine and args.command not in ("batch", "graph"):
            raise ValueError("--engine requires batch or graph")
        if args.command in ("inspect", "batch", "graph"):
            if not args.store:
                raise ValueError("--store is required")
            if args.command == "inspect":
                if args.against:
                    delta = compare_history(args.against, args.store)
                    print(json.dumps(delta))
                    return int(delta["decisions_changed"])
                print(
                    json.dumps(
                        inspect(args.store, args.row, after=args.after, schedule=args.schedule),
                        ensure_ascii=False,
                    )
                )
                return 0
            summary = batch(
                sys.stdin.buffer,
                args.store,
                args.engine or "auto",
                linked=args.command == "graph",
                reuse=args.reuse,
            )
            print(json.dumps(brief(summary), separators=(",", ":")))
            return int(summary["attention"] > 0)
        if args.store:
            raise ValueError("--store requires batch, graph or inspect")
        if args.command == "engines":
            print(json.dumps(inventory(), separators=(",", ":")))
            return 0
        raw = sys.stdin.buffer.read(_MAX_BYTES + 1)
        if len(raw) > _MAX_BYTES:
            raise ValueError("input exceeds 64 KiB")
        spec = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
        if not isinstance(spec, dict):
            raise ValueError("expected a JSON object")
        json.dumps(spec, allow_nan=False)
        digest = canonical_sha256(spec)
        if args.command == "derive":
            result = derive(spec)
        elif args.command == "proof-search":
            from nsforge_discovery.search import search_proofs

            result = search_proofs(spec, args.source or [])
        else:
            result = COMMANDS[args.command].solve(spec)
        print(
            json.dumps({"version": __version__, "input_digest": digest, **result}, allow_nan=False)
        )
    except (ValueError, RecursionError, OSError, sqlite3.Error) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    return int(args.command == "derive" and result["verification_status"] != "verified")


if __name__ == "__main__":
    sys.exit(main())
