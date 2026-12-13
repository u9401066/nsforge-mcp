# Positive linear two-compartment PK

Use `nsforge pk` with `{"schema":"nsforge.pk/v1","model":"two_compartment_iv","observation":"absolute_known_dose"}`. Alternatives are absolute_unknown_dose or normalized_known_dose. Assumes instantaneous central input, an empty peripheral compartment, known time zero, constant positive parameters and an exact continuous central curve. Read unidentified, per-target plans and log2_ratio witnesses. Read the [measurement design](measurements.md) reference for reconstruction.

For a generic exciting input and generic initial states use `nsforge pk-ode` with `{"schema":"nsforge.pk-ode/v1","forcing":"known_input"}`. Alternatives are unknown_input_scale and unit_gain. For prior observations add `"source":"recorded"` to read an archived result with matching script and lock hashes. Label it as recorded. A fresh computation requires the locked Julia project. Standalone command from SKILL_DIR:

```sh
d=scripts/nsforge_discovery/julia
julia --startup-file=no --project="$d" "$d/identify.jl" known_input
```

Do not transfer generic input conclusions to a single bolus or noisy data. State parameters, forcing, output, scope, algorithm probability and limitations. A structural classification gives no guarantee on clinical use or estimation accuracy.
