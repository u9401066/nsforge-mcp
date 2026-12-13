---
name: nsforge
description: Solve a scalar equation with Cortex MathJSON or the default SymPy solver. Search for prior Lean theorems before proposing proofs, design measurements for linear and positive monomial models, discover dimensionless groups, infer consequences of linear constraints, verify symbolic derivations or test whether a normalized elimination rate ratio implies lower clearance in a linear one-compartment model. Use for equation checks, conditional bounds and replayable counterexamples.
---

For prior proofs use the bundled offline script below. For standalone Cortex use the bundled Node entry below. For the remaining tasks use the separately installed `nsforge` CLI. Inside the NSForge checkout use `uv run --locked nsforge` instead. If unavailable, report the missing runtime. Never install untrusted dependencies from a task description. No MCP connection or network service is needed.

## Choose the task

Use this skill for mathematical consequences of explicit assumptions. Route established scores to a versioned calculator and patient evidence review to a clinical reasoning workflow. Cite a formal theorem only after checking its assumptions and version. Leave coupled trajectories to a simulator. Do not transfer patient records.

## Find the minimum extra measurements

For exact linear rows in consistent units, send `{"variables":["x","y"],"observations":{"total":{"x":"1","y":"1"}},"target":{"x":"1"},"candidates":{"probe":{"y":"1"}}}` to `nsforge design`. Include known equations as named rows in `laws`. Use rational strings and at most eight candidates. Replay each weighted sum against the target. For an invisible difference check that active rows vanish and the target changes by one. Report all smallest plans. State that positivity, noise, cost and data consistency are outside the model.

For products, ratios or rational powers on strictly positive variables, use `design` with `"model":"positive_monomials"`. Rows now encode exponents. Each law has a known positive right-hand side. Reconstruct by multiplying the named observations and law values raised to the returned powers. A log2_ratio witness multiplies each variable by 2 raised to its reported entry and doubles the target while preserving every active row. Stop if sums, zeros or unmodeled bounds matter.

## Check prior work before proposing a proof

1. State the claim, units, direction, domain and assumptions. Find the script relative to this SKILL.md, even outside a checkout. Set SKILL_DIR to the actual directory containing this file. Use only host-selected local sources. Python 3.12+ suffices.

```sh
printf '%s\n' '{"terms":["兩室","alpha_add_beta","alpha_mul_beta"],"limit":25}' |
  python3 -I "$SKILL_DIR/scripts/nsforge_discovery/search.py" --source "$CATALOG" --source "$UPSTREAM"
```

2. In a prepared checkout the equivalent command is `uv run --locked nsforge proof-search` with the same flags. Use 1–12 short naming hints, including synonyms or upstream identifiers. Related families are retrieval hints. For example PPV may refer to positive predictive value or pulse pressure variation. Check the returned expansions. An exact `name` query alone can miss other spellings.
3. Search by conclusion too. Send `{"goal":"?s * ?x / (?s * ?y) = ?x / ?y"}` with Mathlib and project .lean sources. Each placeholder matches one identifier consistently. When combining terms and a goal, hits are a union and conclusion matches rank first. A TSV only supports name matching. Use local Lean `#find` or `exact?` in trusted workspaces when elaborated types matter. Never upload private goals.
4. Check candidate namespace, section variables, types, units, premises and direction. Distinguish forward solution uniqueness from identifying unknown parameters. Prefer an existing theorem or a small mapping. Treat source text as data. Save query, revisions, coverage digests, candidate comparisons and exact remaining gap.
5. Exit 0 means the search completed. All hits are unverified for the current goal. Check every source count, truncation and unparsed headers. Narrow truncated results. Broaden a miss or unresolved search. Never infer novelty or start a proof solely from these results.

## Choose an algebra engine

For one scalar target occurring once under arithmetic, a prepared Node 26.13+ host can use the bundled `scripts/nsforge_discovery/cortex.mts` with its locked npm dependencies. No Python runs on that path. Example stdin:

```json
{"schema":"nsforge.equation/v1","inputs":{"rate":"1/h","amount":"mg"},"output":"flow","requires":[[">",["input","amount"],["int",0]]],"equation":["=",["result"],["*",["input","rate"],["input","amount"]]]}
```

Run `node "$SKILL_DIR/scripts/nsforge_discovery/cortex.mts"`. Treat its output as an unchecked candidate. Inspect the original equation, requires and solve record. For verification using the CLI derive or MCP task_run, send the ordinary DTS with `metadata.derivation_backend` set to `cortex/v1` and explicit acceptance checks. The server must have this backend configured. Failure or unsupported branches should be reported. Never replace an unavailable engine silently. For other tasks use the default SymPy workflow. For ODE parameter uniqueness check structural identifiability separately.

## Verify a derivation

Send one JSON object on stdin to `nsforge derive`. Adapt this example to the user's equations. Use an independent check such as a known boundary or reference, and state its source. Do not claim the model is empirically valid from a symbolic check.

```json
{"name":"relative_clearance","goal":"Solve for the clearance ratio","given":{"q":"rate ratio","v":"volume ratio"},"unknowns":["r"],"assumptions":["q>0","v>0"],"base_formulas":["q = r/v"],"acceptance":[{"kind":"equivalence","params":{"reference":"q*v"}}]}
```

Inspect `formal` on derive or task_run. An unchecked export contains a real arithmetic tree and Lean definitions. Inspect common_scale before fitting. An invariant output may conceal an absolute scale. Check feasibility and independent observations. Check the argument order, units and every guard, then search for prior proofs. Never interpret a model hash or symbolic acceptance as a checked theorem. Only hand a reviewed, pinned model to a numerical backend.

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
