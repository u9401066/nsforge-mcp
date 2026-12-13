# Verify a derivation

Send one JSON object on stdin to `nsforge derive`. Adapt this example to the user's equations. Use an independent check such as a known boundary or reference, and state its source. Do not claim the model is empirically valid from a symbolic check.

```json
{"name":"relative_clearance","goal":"Solve for the clearance ratio","given":{"q":"rate ratio","v":"volume ratio"},"unknowns":["r"],"assumptions":["q>0","v>0"],"base_formulas":["q = r/v"],"acceptance":[{"kind":"equivalence","params":{"reference":"q*v"}}]}
```

Inspect `formal` on derive or task_run. An unchecked export contains a real arithmetic tree and Lean definitions. Inspect common_scale before fitting. An invariant output may conceal an absolute scale. Check feasibility and independent observations. Check the argument order, units and every guard, then search for prior proofs. Never interpret a model hash or symbolic acceptance as a checked theorem. Only hand a reviewed, pinned model to a numerical backend.

Report the derived expression, checks, input digest and verification_status. Exit 1 means verification did not pass. Exit 2 means an invalid request. Never execute generated code.
