# Linked scalar tasks

Start a trusted JSONL file with `{"schema":"nsforge.graph/v1","inputs":{"mass":"mg","volume":"L"}}`. Append one [scalar DTS](derive.md) per line. Declare all inputs in given, one output in unknowns and its unit as metadata.output_unit. Names must connect to a root or a unique producer. Units must match exactly. Preserve assumptions and independent acceptance checks.

```sh
nsforge graph --store first.sqlite3 < jobs.jsonl
nsforge graph --reuse first.sqlite3 --store next.sqlite3 < revised.jsonl
nsforge inspect --store next.sqlite3 --after 0
```

Read only flagged rows with --row N, counting from the first task after the header. Reuse only operator-selected trusted stores. A failed upstream task blocks its dependents. When a downstream tool needs a full shared arithmetic schedule, use `nsforge inspect --store next.sqlite3 --schedule`. Check ancestors and each output's own requires before consuming a value. Identical expressions may have different domains. The schedule is unchecked. No clinical or formal approval follows from linking.
