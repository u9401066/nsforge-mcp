# Test a restricted research claim

Use `nsforge clearance` only for positive ratios relative to the same baseline in a linear one-compartment model, given a fixed elimination rate ratio and a closed interval for the volume ratio. Supply exact decimal strings. Ask for missing bounds or explicitly label a hypothetical scenario. Do not infer a volume bound from a normalized decay curve.

```json
{"rate_ratio":"0.8","volume_ratio":["1","1.4"]}
```

Report the bounds, assumptions and endpoint witnesses. A successful analysis may return supported, refuted or underdetermined for the strict claim of lower clearance. Preserve the input and JSON result for replay. Do not extrapolate to treatment or dosing.
