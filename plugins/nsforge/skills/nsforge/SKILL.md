---
name: nsforge
description: Derive and check equations, batch local formula files, find Lean precedents, analyze pharmacokinetic identifiability and design observations. Use for symbolic checks, conditional claims and counterexamples.
---

Use the installed `nsforge` CLI or `uv run --locked nsforge` in a trusted checkout. Read only the relevant reference. Never run input as code, install untrusted dependencies, pass patient records or infer clinical validity from a solver result.

## Start with the least output

Check `nsforge engines` for local prerequisites when needed. Use [graph](references/graph.md) only for linked equations with a shared symbol space and declared units.

For a reviewed JSONL file run `nsforge batch --store run.sqlite3 < jobs.jsonl` once. Keep reports local. Exit 0 means no flagged rows, 1 means inspect issues, 2 means invocation failure. Use `nsforge inspect --store run.sqlite3 --after 0` for a page of issues or `--row N` for one full record. Use a new path per run. See [routing, comparison and replay](references/batch.md).

## Single tasks

- [Verify a derivation](references/derive.md) with `derive` and explicit acceptance checks or [use standalone Cortex](references/cortex.md) with Node.
- [Analyze a two-compartment model](references/pk.md) with `pk` for a bolus or `pk-ode` for a generic waveform. State the observation assumptions.
- [Choose extra measurements](references/measurements.md) with `design`, [infer linear consequences](references/infer.md) with `infer`, [find dimensionless groups](references/groups.md) with `groups` or [check clearance direction](references/clearance.md) with `clearance`.
- [Search prior proofs](references/proofs.md) offline before proposing Lean work. Set SKILL_DIR to the directory of SKILL.md for bundled scripts. No theorem is certified by a search hit or an unchecked export.

Preserve contradictions, missing inputs and unresolved branches. Use separate workflows for scores, evidence review and simulation.
