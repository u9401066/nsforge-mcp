"""Read-only discovery of possible prior work. Never execute or elaborate Lean."""

import argparse
import csv
import hashlib
import heapq
import io
import json
import os
import re
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any


# JSON-only digests match nsforge.domain.strict_provenance without importing
# the scientific stack into a standalone plugin.
def canonical_sha256(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode()
    ).hexdigest()


# Retrieval hints only. These are related search terms, never equivalent claims.
_FAMILIES = (
    (
        "two compartment",
        "twoComp",
        "biexp",
        "biexponential",
        "雙指數",
        "雙室",
        "兩室",
        "二室",
        "兩房室",
        "二房室",
    ),
    ("one compartment", "oneComp", "monoexp", "單室", "單房室"),
    ("positive predictive value", "ppv", "陽性預測值"),
    ("pulse pressure variation", "ppv", "脈壓變異率"),
)


def _key(text: str) -> str:
    return re.sub(r"[ _-]", "", text.casefold())


def _expand(terms: object) -> list[str]:
    if not isinstance(terms, list) or not 1 <= len(terms) <= 12:
        raise ValueError("terms must be an array of 1 to 12 nonempty strings")
    if any(
        not isinstance(t, str)
        or not 1 <= len(t) <= 80
        or not (_key(t).isalnum() or _QUALIFIED.fullmatch(t))
        for t in terms
    ):
        raise ValueError("use short name fragments or dot-separated Lean identifiers")
    keys = {_key(t) for t in terms}
    expanded = list(terms)
    for family in _FAMILIES:
        if keys.intersection(map(_key, family)):
            expanded.extend(family)
    return list(dict.fromkeys(expanded))


# This is a source locator. Section variables, local notation and elaborated types
# have to be checked at the declaration site before a caller can reuse a result.
_DECL = re.compile(
    r"^[ \t]*(?:@\[[^\n]*\][ \t]*)?(?:(?:private|public|protected|nonrec)\s+)*"
    r"(?:theorem|lemma)\s+(?P<name>[\w'.]+)",
    re.MULTILINE,
)
_COMMENT = re.compile(r'/-|--|"(?:[^"\\]|\\.)*"')
_BLOCK = re.compile(r"/-|-/")
_DELIMITER = re.compile(r":=|[(){}\[\]⦃⦄:]")
_IDENT = r"[^\W\d][\w']*"
_QUALIFIED = re.compile(rf"(?:{_IDENT}\.)+{_IDENT}")
_SCOPE = re.compile(
    r"^[ \t]*(?:(?:public|private|noncomputable|meta)[ \t]+)*(namespace|section|end)"
    r"(?:[ \t]+([\w'.]+))?[ \t]*\r?$",
    re.MULTILINE,
)
_TOKEN = re.compile(rf"\??{_IDENT}|[0-9]+|\S")
_MAX_FILE = 8 * 1024 * 1024
_MAX_HEADER = 4096


def _mask(text: str) -> str:
    """Hide comments (including nested ones) and strings, retaining line offsets."""
    parts = []
    pos = 0
    while match := _COMMENT.search(text, pos):
        start, end = match.span()
        if match[0] == "--":
            end = text.find("\n", end)
            if end < 0:
                end = len(text)
        elif match[0] == "/-":
            depth = 1
            for marker in _BLOCK.finditer(text, end):
                depth += 1 if marker[0] == "/-" else -1
                if depth == 0:
                    end = marker.end()
                    break
            else:
                end = len(text)
        parts.append(text[pos:start])
        parts.append(re.sub(r"[^\n]+", lambda m: " " * len(m[0]), text[start:end]))
        pos = end
    return "".join(parts) + text[pos:]


def _header(text: str, start: int, stop: int) -> tuple[str, str] | None:
    """Split explicit binders and conclusion at the outer colon, ignoring defaults."""
    depth = 0
    colon = None
    for mark in _DELIMITER.finditer(text, start, min(stop, start + _MAX_HEADER)):
        if mark[0] in "({[⦃":
            depth += 1
        elif mark[0] in ")}]⦄":
            depth -= 1
        elif depth == 0:
            if mark[0] == ":=":
                if colon is None:
                    return None
                return text[start:colon].strip(), text[colon + 1 : mark.start()].strip()
            if colon is None:
                colon = mark.start()
    return None


def _bindings(pattern: list[str], goal: str) -> dict[str, str] | None:
    tokens = _TOKEN.findall(goal)
    if len(tokens) != len(pattern):
        return None
    bindings: dict[str, str] = {}
    for key, token in zip(pattern, tokens, strict=True):
        if key.startswith("?"):
            if not re.fullmatch(_IDENT, token) or bindings.setdefault(key, token) != token:
                return None
        elif key != token:
            return None
    return bindings


def _lean(text: str, stats: dict[str, int], shorts: set[str]) -> Iterator[dict[str, Any]]:
    text = _mask(text)
    declarations = list(_DECL.finditer(text))
    scopes: list[tuple[str, str]] = []
    line, pos = 1, 0
    for i, decl in enumerate(declarations):
        line += text.count("\n", pos, decl.start())
        stop = declarations[i + 1].start() if i + 1 < len(declarations) else len(text)
        header = _header(text, decl.end(), stop)
        if not header or not header[1]:
            stats["unparsed_headers"] += 1
            header = None
        entry: dict[str, Any] = {
            "name": decl["name"],
            "line": line,
            "binders": header[0] if header else None,
            "goal": header[1] if header else None,
        }
        # Textual scope is useful for ranking but cannot establish a Lean namespace.
        if shorts:
            for scope in _SCOPE.finditer(text, pos, decl.start()):
                kind, label = scope.groups()
                if kind != "end":
                    scopes.append((kind, label or ""))
                elif scopes and (not label or label == scopes[-1][1]):
                    scopes.pop()
                else:
                    scopes.clear()
            if decl["name"].casefold() in shorts:
                entry["namespace_hint"] = ".".join(n for k, n in scopes if k == "namespace") or None
                entry["namespace_verified"] = False
        pos = decl.start()
        yield entry


def _catalog(text: str) -> Iterator[dict[str, Any]]:
    reader = csv.reader(io.StringIO(text), delimiter="\t", strict=True)
    if next(reader, []) != ["topic", "module", "line", "name", "status", "axioms"]:
        raise ValueError("expected a proof catalog TSV header")
    for row in reader:
        if len(row) != 6 or not all(row[:5]) or not row[2].isdigit() or int(row[2]) < 1:
            raise ValueError(f"invalid catalog row at line {reader.line_num}")
        topic, module, line, name, status, axioms = row
        yield {
            "module": module,
            "line": int(line),
            "name": name,
            "topic": topic,
            "catalog_status": status,
            "catalog_axioms": axioms,
        }


def _raise_walk_error(error: OSError) -> None:
    raise error


def _files(root: Path) -> Iterator[Path]:
    if root.is_symlink():
        raise ValueError("select a source directly, not a symlink")
    if root.is_file() and root.suffix in {".lean", ".tsv"}:
        yield root
        return
    if not root.is_dir():
        raise ValueError(f"expected a Lean source tree, .lean file or .tsv catalog: {root}")
    for folder, dirs, files in os.walk(root, onerror=_raise_walk_error):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for file in sorted(files):
            path = Path(folder) / file
            if path.suffix == ".lean" and not path.is_symlink() and path.is_file():
                yield path


def search_proofs(spec: dict[str, Any], sources: list[Path]) -> dict[str, object]:
    """Search explicit local inputs. A miss never authorizes starting a new proof."""
    if not sources or len(sources) > 16:
        raise ValueError("provide 1 to 16 local --source paths")
    fields = set(spec) - {"limit"}
    if fields not in ({"goal"}, {"name"}, {"terms"}, {"terms", "goal"}):
        raise ValueError("use name, goal, or terms with an optional goal")
    expanded = _expand(spec["terms"]) if "terms" in fields else []
    query = spec.get("name", spec.get("goal", ""))
    if fields != {"terms"} and (
        not isinstance(query, str) or not query.strip() or len(query) > 1024
    ):
        raise ValueError("expected 1 to 1024 characters of search text")
    limit = spec.get("limit", 10)
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError("limit must be an integer from 1 to 50")
    name = query.strip().casefold() if "name" in spec else ""
    qualified = {t.casefold(): t for t in reversed(expanded) if "." in t}
    # A source can declare `bar` inside `namespace A.B` or `B.bar` inside `A`.
    # Only reconstruct textual scopes for names that could complete a query.
    shorts = {q[i + 1 :] for q in qualified for i, c in enumerate(q) if c == "."}
    if _QUALIFIED.fullmatch(name):
        shorts.add(name.rsplit(".", 1)[-1])
    pattern = [] if name else _TOKEN.findall(query)
    hints = {_key(t): t for t in reversed(expanded) if "." not in t}
    if "?" in pattern:
        raise ValueError("use ?x to match a single identifier")
    coverage: list[dict[str, object]] = []
    total = 0

    def matches() -> Iterator[tuple[int, int, int, dict[str, Any]]]:
        nonlocal total
        for index, root in enumerate(sources):
            ranks: dict[int, int] = {}
            stats = {"files": 0, "entries": 0, "unparsed_headers": 0, "matches": 0}
            snapshot = hashlib.sha256()
            for path in _files(root):
                with path.open("rb") as f:
                    data = f.read(_MAX_FILE + 1)
                if len(data) > _MAX_FILE:
                    raise ValueError(f"source exceeds 8 MiB: {path}")
                digest = hashlib.sha256(data).hexdigest()
                snapshot.update(canonical_sha256([str(path.relative_to(root)), digest]).encode())
                stats["files"] += 1
                text = data.decode("utf-8-sig")
                if path.suffix == ".tsv":
                    if not (name or expanded):
                        raise ValueError(
                            "TSV catalogs contain names only, use .lean sources for goal"
                        )
                    entries = _catalog(text)
                else:
                    entries = _lean(text, stats, shorts)
                for entry in entries:
                    stats["entries"] += 1
                    rank = 0
                    if name:
                        label = entry["name"].casefold()
                        if name in {label, label.rsplit(".", 1)[-1]}:
                            entry["match"] = "name"
                        elif "namespace_hint" in entry:
                            scope = (entry["namespace_hint"] or "").casefold()
                            rank = 1 if f"{scope}.{label}" == name else 3
                            entry["match"] = "namespace_hint" if rank == 1 else "unqualified_hint"
                        elif name in label:
                            entry["match"] = "partial_name"
                            rank = 2
                        else:
                            continue
                    else:
                        label = _key(entry["name"])
                        matched = [term for k, term in hints.items() if k in label]
                        # Keep dots and underscores significant for qualified terms.
                        literal = entry["name"].casefold()
                        scope = (entry.get("namespace_hint") or "").casefold()
                        whole = [
                            qualified[k] for k in (literal, f"{scope}.{literal}") if k in qualified
                        ]
                        if expanded:
                            entry["matched_terms"] = whole + matched
                        bindings = (
                            _bindings(pattern, entry["goal"])
                            if pattern and entry.get("goal")
                            else None
                        )
                        if bindings is not None:
                            entry["match"] = "goal_pattern" if bindings else "goal_tokens"
                            entry["bindings"] = bindings
                        elif whole:
                            entry["match"] = "qualified_term"
                            rank = 1
                        elif matched:
                            entry["match"] = "related_name"
                            rank = 2 if qualified else 1
                        else:
                            continue
                    stats["matches"] += 1
                    total += 1
                    entry.update(source=str(path), source_sha256=digest)
                    # Interleave equally ranked hits from different source roots.
                    ranks[rank] = ranks.get(rank, 0) + 1
                    yield rank, ranks[rank] if expanded else total, index, entry
            if not stats["entries"]:
                raise ValueError(f"no searchable declarations in {root}")
            coverage.append({"source": str(root), "sha256": snapshot.hexdigest(), **stats})

    try:
        hits = heapq.nsmallest(limit, matches())
    except (OSError, csv.Error) as exc:
        raise ValueError(f"cannot search source: {exc}") from exc
    partial = any(row["unparsed_headers"] for row in coverage)
    miss = "incomplete" if partial else "no_match_in_scope"
    return {
        "query": spec,
        "expanded_terms": expanded,
        "search_status": "candidates_found" if hits else miss,
        "unparsed_headers_present": partial,
        "verification_status": "unverified",
        "next_step": "narrow_search"
        if total > limit
        else ("review_types_and_assumptions" if hits else "broaden_search"),
        "new_proof_authorized": False,
        "coverage": coverage,
        "total_matches": total,
        "truncated": total > limit,
        "candidates": [entry for _, _, _, entry in hits],
    }


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate JSON field")
    return dict(pairs)


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only prior proof discovery (JSON on stdin)")
    parser.add_argument("--source", action="append", type=Path, required=True)
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read(65537)
        if len(raw) > 65536:
            raise ValueError("input exceeds 64 KiB")
        spec = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
        if not isinstance(spec, dict):
            raise ValueError("expected a JSON object")
        result = search_proofs(spec, args.source)
        print(json.dumps({"input_digest": canonical_sha256(spec), **result}, allow_nan=False))
    except (ValueError, RecursionError) as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
