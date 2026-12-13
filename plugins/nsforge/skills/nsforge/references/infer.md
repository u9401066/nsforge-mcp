# Infer a claim from linear constraints

Run `nsforge infer` with the optional `inference` extra. It checks both the claim and its negation using Z3. Use decimal strings, explicit signs and common units. Never put equations into variable names. This synthetic example observes a fixed elimination rate ratio of 0.8. Volume v and clearance r share a common baseline.

```json
{"constraints":{"rate":{"terms":{"r":"1","v":"-0.8"},"op":"=","rhs":"0"},"min":{"terms":{"v":"1"},"op":">=","rhs":"1"},"max":{"terms":{"v":"1"},"op":"<=","rhs":"1.4"}},"claim":{"terms":{"r":"1"},"op":"<","rhs":"1"}}
```

Each witness satisfies the named constraints and the indicated polarity. Unsat cores name sufficient premises for an impossible branch and need not be minimal. If both polarities fail, report inconsistent premises. If the solver returns unknown, withhold the conclusion. A solver verdict is conditional on the encoding and does not certify the medical assumptions or a Lean proof.
