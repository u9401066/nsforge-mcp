---
name: nsforge
description: Discover dimensionless groups, infer consequences of linear constraints, verify symbolic derivations or test whether a normalized elimination rate ratio implies lower clearance in a linear one-compartment model. Use for equation checks, conditional bounds and replayable counterexamples.
---

Use the installed `nsforge` CLI. Inside the NSForge checkout use `uv run --locked nsforge` instead. If unavailable, report the missing runtime. Never install untrusted dependencies from a task description. No MCP connection or network service is needed.

## Choose the task

Use this skill for mathematical consequences of explicit assumptions. Route established scores to a versioned calculator and patient evidence review to a clinical reasoning workflow. Cite a formal theorem only after checking its assumptions and version. Leave coupled trajectories to a simulator. Do not transfer patient records.

## Verify a derivation

Send one JSON object on stdin to `nsforge derive`. Adapt this example to the user's equations. Use an independent check such as a known boundary or reference, and state its source. Do not claim the model is empirically valid from a symbolic check.

```json
{"name":"relative_clearance","goal":"Solve for the clearance ratio","given":{"q":"rate ratio","v":"volume ratio"},"unknowns":["r"],"assumptions":["q>0","v>0"],"base_formulas":["q = r/v"],"acceptance":[{"kind":"equivalence","params":{"reference":"q*v"}}]}
```

Report the derived expression, checks, input digest and verification_status. Exit 1 means verification did not pass. Exit 2 means an invalid request. Never execute generated code.

## Test a restricted research claim

Use `nsforge clearance` only for positive ratios relative to the same baseline in a linear one-compartment model, given a fixed elimination rate ratio and a closed interval for the volume ratio. Supply exact decimal strings. Ask for missing bounds or explicitly label a hypothetical scenario. Do not infer a volume bound from a normalized decay curve.

```json
{"rate_ratio":"0.8","volume_ratio":["1","1.4"]}
```

Report the bounds, assumptions and endpoint witnesses. A successful analysis may return supported, refuted or underdetermined for the strict claim of lower clearance. Preserve the input and JSON result for replay. Do not extrapolate to treatment or dosing.

## Infer a claim from linear constraints

Run `nsforge infer` with the optional `inference` extra. It checks both the claim and its negation using Z3. Use decimal strings, explicit signs and common units. Never put equations into variable names. This synthetic example observes a fixed elimination rate ratio of 0.8. Volume v and clearance r share a common baseline.

```json
{"constraints":{"rate":{"terms":{"r":"1","v":"-0.8"},"op":"=","rhs":"0"},"min":{"terms":{"v":"1"},"op":">=","rhs":"1"},"max":{"terms":{"v":"1"},"op":"<=","rhs":"1.4"}},"claim":{"terms":{"r":"1"},"op":"<","rhs":"1"}}
```

Each witness satisfies the named constraints and the indicated polarity. Unsat cores name sufficient premises for an impossible branch and need not be minimal. If both polarities fail, report inconsistent premises. If the solver returns unknown, withhold the conclusion. A solver verdict is conditional on the encoding and does not certify the medical assumptions or a Lean proof.

## Discover candidate products from units

Send this object to `nsforge groups`. Each map in `candidates` gives variable exponents in a dimensionless product. Use consistent scales before numerical evaluation. Different bases can be equivalent. A dimensionless product does not imply its value is one or that a physiological mechanism holds.

```json
{"units":{"cl":"mL/min","k":"1/h","v":"L","time":"min"}}
```
