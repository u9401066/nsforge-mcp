"""Propagate one pyproject release version without editing historical observations."""

import argparse
import re
import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Only these current release fields move. The capability generator owns the tool catalog.
FIELDS = {
    "src/nsforge/__init__.py": r'^(__version__ = ")([^"]+)',
    "src/nsforge_mcp/__init__.py": r'^(__version__ = ")([^"]+)',
    "plugins/nsforge/.codex-plugin/plugin.json": r'^(  "version": ")([^"]+)',
    "plugins/nsforge/.claude-plugin/plugin.json": r'^(  "version": ")([^"]+)',
    "CITATION.cff": r'^(version: ")([^"]+)',
    "CITATION.bib": r"^(  note = \{Version )([^ ]+)(?=\. See the cited Git revision)",
    "CITING.md": r"^(For the )([^ ]+)(?= development version)",
    "docs/agent/capabilities.json": r'^(  "version": ")([^"]+)',
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    version = project["version"]
    changes = {}
    for name, pattern in FIELDS.items():
        path = ROOT / name
        before = path.read_text(encoding="utf-8")
        after, count = re.subn(pattern, lambda m: m[1] + version, before, flags=re.MULTILINE)
        if count != 1:
            raise ValueError(f"expected one release field in {name}")
        if before != after:
            changes[path] = after
    if args.write:
        subprocess.run(["uv", "lock", "--offline"], cwd=ROOT, check=True)
        for path, text in changes.items():
            path.write_text(text, encoding="utf-8")
    elif changes:
        print(
            "Run python scripts/sync_version.py --write to synchronize", *(p.name for p in changes)
        )
        return 1
    print(f"Release {version} · {len(FIELDS)} fields aligned")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
