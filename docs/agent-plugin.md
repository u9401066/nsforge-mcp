# NSForge for agents

The development checkout includes one [portable skill](../plugins/nsforge/skills/nsforge/SKILL.md), Codex and Claude Code manifests, a local CLI, and the existing MCP server. The plugin supports [streamed JSONL jobs, compact replies, local history comparisons and two-compartment PK](batch-and-pk.md). It includes offline Lean discovery and an [optional standalone Cortex solver](cas-backends.md). Install the CLI separately for strict verification and other commands. The published 0.4.0 wheel predates this interface.

## Select the smallest workflow

Use `nsforge engines` for local prerequisites. For a connected set with explicitly declared external inputs and output units, see [linked formulas](formula-graph.md). Run `nsforge graph --store first.sqlite3 < examples/graph/clearance.jsonl`. Use `--reuse first.sqlite3` with a new output path for a revised file. Check the original assumptions even if two outputs share an expression. See [adapter maintenance](adapter-maintenance.md) for backend contracts and version updates.

## Start with a file

Run `nsforge batch --store run.sqlite3 < examples/batch/bolus.jsonl` once. This example exits 1 because rows 2 and 3 need another observation. Page issues with `nsforge inspect --store run.sqlite3 --after 0`. Read one full result with `--row 2`. For previously computed generic-input classifications, pass `"source":"recorded"` to `pk-ode`. See [the guide](batch-and-pk.md) for fresh Julia runs. This local workflow keeps raw reports out of the conversation. The MCP catalog is unchanged.

## Local setup

Run from a trusted checkout with Python 3.12 or 3.13 and uv. For development, run `uv sync --locked --extra dev` and use `uv run --locked nsforge`. For a CLI available outside the checkout, run `uv tool install .` and put the uv tool bin directory on the host's PATH. The latter resolves dependencies from wheel metadata. Keep the checkout and use the locked command for exact dependency replay.

Choose the integration your host supports.

| Host | Setup from the repo root |
| --- | --- |
| Codex CLI with plugin support | Run `codex plugin marketplace add "$PWD"` followed by `codex plugin add nsforge@nsforge-tools` and start a fresh session. |
| Claude Code | Run `claude --plugin-dir "$PWD/plugins/nsforge"` and invoke `/nsforge:nsforge`. |
| Agent Skills compatible | Copy the complete `plugins/nsforge/skills/nsforge/` directory into the host's skills directory. |
| Other shell agents or CI | Pass the JSON below to the CLI. |
| MCP clients | Use `nsforge-mcp` as before. The CLI adds no MCP tools. |

The Python distribution still installs the MCP SDK. The CLI needs no running server, authentication or network after installation. It uses an in-memory store. Save both request and response for replay. Use MCP's strict workflow for persistent evidence and resources.

## Design measurements

Use [`nsforge design`](measurement-design.md) for exact linear or strictly positive monomial identifiability. Save the reconstruction coefficients or an invisible state difference and every smallest candidate set.

## Verify a derivation

```sh
uv run --locked nsforge derive <<'JSON'
{"name":"relative_clearance","goal":"Solve for relative clearance","given":{"q":"rate ratio","v":"volume ratio"},"unknowns":["r"],"assumptions":["q>0","v>0"],"base_formulas":["q = r/v"],"acceptance":[{"kind":"equivalence","params":{"reference":"q*v"}}]}
JSON
```

An equivalence check only verifies agreement with the supplied reference. Require independent justification of the equations and reference. The response includes `derived_expression`, `verification_status`, checks and provenance. The CLI never executes generated code. Use an external process time limit for expensive symbolic tasks.

## Check a conditional claim

```sh
uv run --locked nsforge clearance <<'JSON'
{"rate_ratio":"0.8","volume_ratio":["1","1.4"]}
JSON
```

This synthetic example concerns a linear one-compartment model. Each ratio compares the same pair of conditions. The elimination rate constant ratio is fixed. The distribution volume ratio is known only within an inclusive interval. Supply positive decimal strings, at most 32 digits on either side of the decimal point, without scientific notation. Results use exact rational strings.

| Volume ratio bounds | Clearance ratio bounds | Claim that clearance strictly decreased |
| --- | --- | --- |
| 1 to 1.2 | 4/5 to 24/25 | supported |
| 1 to 1.4 | 4/5 to 28/25 | underdetermined |
| 1.25 to 1.25 | 1 to 1 | refuted |

Each endpoint gives the same rate ratio when its clearance ratio is divided by its volume ratio. Equality refutes a strict decrease at that point. The endpoints suffice because clearance is increasing in volume at a fixed positive rate ratio. These conclusions are conditional on the inputs. No clinical measurements, empirical validation, dosing recommendations or arbitrary model search are involved.

Each invocation takes one UTF-8 JSON object up to 64 KiB on stdin. Exit 0 indicates a verified derivation, completed conditional analysis or completed search. Inspect `claim_status` even on success. Exit 1 signals an unverified derivation and exit 2 rejected input. The SHA-256 digest identifies the canonical input. It does not authenticate external evidence.

## Two other routes to a derivation

Use `uv tool install '.[inference]'` for a standalone CLI with the optional Z3 backend. In this checkout use `uv run --locked --extra inference nsforge infer`. See the [skill](../plugins/nsforge/skills/nsforge/SKILL.md) for executable JSON examples of both routes.

- **Discover** with `nsforge groups`. Supply a `units` object with 1–24 quantities. Use multiplicative unit names with `*` or `/`, for example `L/min`, `1/h`, `L`. Convert offsets to absolute units first. Pint's Buckingham π procedure returns exponent maps for dimensionless products. Each product is checked by reconstructing units. The basis need not be unique. Convert numerical inputs to consistent units separately.
- **Infer** with `nsforge infer`. Supply 1–64 named linear constraints over at most 32 real variables and one claim. Each row contains a `terms` coefficient map, `op` from `< <= = >= >`, and `rhs`. Use signed decimal strings. Positivity and bounds must be explicit. The solver accepts no raw code or SMT text. It has a three-second timeout per polarity.

| Claim feasible | Negation feasible | Verdict |
|---|---|---|
| yes | yes | underdetermined |
| yes | no | supported |
| no | yes | refuted |
| no | no | inconsistent |

A timeout or other undecided solver response yields `unknown`. Exit 0 means the analysis returned a verdict. Inspect the status. Each feasible branch includes an exact rational assignment replayed with Python Fraction. An infeasible branch returns the names of sufficient constraints, potentially redundant, conditional on that branch. This is solver evidence, not a Lean certificate. The CLI does not verify the mapping from clinical observations to constraints.

**Example workflow.** Start with the units of clearance, volume and rate. Dimensional analysis suggests a dimensionless product. Choose a justified model before imposing an equation. Encode the measured rate ratio as a fixed coefficient, and test whether a clearance decrease follows. Change the allowed volume interval and rerun. Compare the conclusion with `nsforge clearance`, which uses a separate exact interval calculation. An unknown rate multiplied by an unknown volume would be nonlinear and lies outside this backend.

### Can two right-censored results be ordered?

Run `uv run --locked --extra inference nsforge infer < examples/infer/censored-order.json`.
The [synthetic example](../examples/infer/censored-order.json) compares two durations measured in seconds by the same method. A timeout supplies a lower bound only when the report states one. A failed measurement supplies no such bound.

| First result | Second result | Verdict for `b > a` | Reason |
|---|---|---|---|
| `a > 20` | `b > 30` | underdetermined | Both (21, 31) and (40, 31) fit. |
| `a = 30` | `b > 30` | supported | The lower bound excludes a tie. |
| `a = 30` | `b >= 30` | underdetermined | Equality is possible. |
| `a = 20` | `b = 10` | refuted | The second duration is shorter. |
| `a > 20` | `b > 30` and `b <= 30` | inconsistent | No duration satisfies both bounds. |

The solver can return different rational witnesses. Check each pair against the reported bounds and the corresponding side of the claim.

### Did recovery follow the end of delivery?

Run `uv run --locked --extra inference nsforge infer < examples/infer/recovery-window.json`.
The [synthetic example](../examples/infer/recovery-window.json) assumes one negative-to-positive transition under a fixed assessment protocol. A valid negative at 60.125 seconds and a positive at 61 seconds place the transition `t` in `(60.125, 61]`. The last step with positive delivery followed by a complete zero step places the stop `s` in `[60, 60.25]` on the same clock.

The difference `t − s` lies in `(−0.125, 1]` seconds. Both `(t, s) = (60.2, 60.25)` and `(61, 60.1)` fit, so `t > s` is `underdetermined`. Change the lower bound to `t > 60.25` and the claim is `supported`. With `t >= 60.25`, a tie is possible. This analysis cannot establish a single transition or a causal effect from the observations alone.

### Does a response below the detection limit imply a zero ratio?

Run `uv run --locked --extra inference nsforge infer < examples/infer/twitch-limit.json`.
The [synthetic example](../examples/infer/twitch-limit.json) uses two valid responses on one calibrated EMG channel. The first amplitude is exactly 2 mV. The fourth amplitude `v`, in mV, is only known to satisfy `0 <= v < 0.2`. The ratio `r = T4/T1` therefore satisfies `2r = v`.

Both `(v, r) = (0, 0)` and `(2/15, 1/15)` fit. The claim `r = 0` is `underdetermined`. Report the bound `0 <= r < 0.1`. If the instrument reports `v <= 0.2`, the ratio can equal 0.1. This linear example requires a known positive first amplitude. An invalid stimulus supplies no detection bound.

### Can one ventricular load predict pressure at another volume?

Run `uv run --locked --extra inference nsforge infer < examples/infer/ventricular-load.json`.
The [synthetic example](../examples/infer/ventricular-load.json) fixes the chamber, contractile state and measurement method. End-systolic transmural pressure follows `P = e max(V − V₀, 0)`, with `0.05 ≤ e ≤ 20` mmHg/mL and `−150 ≤ V₀ ≤ 300` mL. An exact 80 mmHg at 50 mL implies `V₀ < 50` mL. At 50 mL and above, the solver can use `P = eV + b` with `b = −eV₀`.

At 60 mL the claim `p = 100` mmHg is `underdetermined`. Both `(e, b) = (2, −20)` and `(2.1, −25)` fit the first load, predicting 100 and 101 mmHg respectively. Repeating that exact load adds no constraint. Adding an independent 120 mmHg at 70 mL supports the claim. Keep the actual 60 mL reading separate for validation. The calculation assumes exact observations within the positive-pressure branch.

### Does total caval flow identify both branch conductances?

Run `uv run --locked --extra inference nsforge infer < examples/infer/caval-conductance.json`.
The [synthetic example](../examples/infer/caval-conductance.json) assumes a common upstream pressure, known effective pressure drops and no dynamic redistribution. Upper and lower conductances `u` and `l` stay positive and fixed, with a sum between 0.1 and 10 L/(min·mmHg).

At drops of (6, 3) mmHg, the total flow gives `6u + 3l = 4.5` L/min. At (4, 3) mmHg, `q = 4u + 3l`. Both `(u, l) = (1/2, 1/2)` and `(5/8, 1/4)` fit the first observation, predicting 3.5 and 3.25 L/min respectively. The claim `q = 3.5` is `underdetermined`. Halving both drops and the observed flow adds no information. An independent 6 L/min at (6, 6) mmHg supports the claim. Reserve the measured flow at (4, 3) for validation.

### How much oxygen did the muscle consume?

Run `uv run --locked --extra inference nsforge infer < examples/infer/regional-oxygen.json`.
The [synthetic example](../examples/infer/regional-oxygen.json) uses mL of O₂ at STPD over one interval. Net respiratory input is 30, total oxygen stores increase by 4 and there are no other external transfers. Muscle consumption `m` and all other consumption `o` therefore satisfy `m + o = 26`. The total store change already includes the signed change `d` in muscle stores.

An independent measurement of net oxygen transfer into muscle gives `m + d = 6`. Both `(m, o, d) = (5, 21, 1)` and `(4, 22, 2)` fit, so `m = 5` is `underdetermined`. Measuring `d = 1` supports the claim. With a release of one unit (`d = −1`), consumption is 7. A model that assumes constant local stores supplies no independent evidence for `d = 0`.

### Can local heat and stable ATP stores identify oxidative synthesis?

Run `uv run --locked --extra inference nsforge infer < examples/infer/muscle-turnover.json`.
The [synthetic interval](../examples/infer/muscle-turnover.json) counts actual hydrolysis H, oxidative synthesis O and glycolytic synthesis G in mmol ATP. The [net change](../examples/formal/atp-recovery.json) is n = O + G − H = 0 with H = 1/4. At a fixed respiratory quotient and yield, let c be respiratory heat per mmol of oxidative synthesis divided by stored energy E per mmol ATP. With no clipping, local heat satisfies Q/E = cO + G − n = H + (c−1)O.

At c = 1, (O, G) = (1/16, 3/16) and (3/16, 1/16) both give Q/E = 1/4 mmol. The claim O ≤ 1/8 is underdetermined. Measuring G or actual local oxygen uptake with a known yield resolves the split. At c = 2, known H and Q/E = 3/8 give O = 1/8. If H is unknown, heat alone can still leave multiple solutions.

The [exact checks](../tests/test_muscle_turnover_inference.py) also enforce ATP, ADP and phosphate limits and show how opposite errors in two magnesium complexes cancel. Each binding equation needs its own check using free ligand concentrations. These assumptions concern a single local interval and do not establish whole-body heat attribution.

### Does total oxygen delivery establish a site's minimum average rate?

Run `uv run --locked --extra inference nsforge infer < examples/infer/oxygen-window.json`.
In this [synthetic window](../examples/infer/oxygen-window.json), one site receives `a` and all other sites receive `b` mL of O₂ at STPD over the same 0.25 s. Count each delivery once. Both amounts are nonnegative and `a + b = 5`. The site's average delivery rate is `q = 240a` mL/min.

The claim `q ≥ 240` is `underdetermined`. A site amount of 1 meets the synthetic threshold exactly. An amount of 239/240 gives 239 mL/min and a window shortfall of 1/240 mL. Measure the site's delivery over the complete window to resolve the claim. Uptake cannot substitute for delivery, and the average cannot establish instantaneous adequacy or clinical injury.

### Can latent heat loss identify airway water loss?

Run `uv run --locked --extra inference nsforge infer < examples/infer/evaporation-volume.json`.
In this [synthetic interval](../examples/infer/evaporation-volume.json), skin loss `s` and net airway loss `a` are nonnegative masses of pure water in mg. With latent heat 2.42 J/mg and water density 1000 mg/mL, losing 24.2 J to evaporation fixes the total loss at 10 mg or 0.01 mL. Exclude sensible heat and sweat.

Replace the claim with `{"terms":{"a":"1"},"op":"=","rhs":"4"}`. Both `(s,a) = (6,4)` and `(11/2,9/2)` fit, so the split is `underdetermined`. If humidification needs 7 mg and a heat and moisture exchanger (HME) actually returns 3 mg, the airway supplies 4 mg. Another 2 mg captured on expiration enters the device store. Charging that capture to the body again would give 0.012 mL, contradicting the [shared mass balance](../tests/test_evaporation_volume.py).

### Does the same latent heat imply the same sodium loss?

Run `uv run --locked --extra inference nsforge infer < examples/infer/sweat-loss.json`.
In this [synthetic 0.25 s window](../examples/infer/sweat-loss.json), the airway loses 4 mg, basal skin evaporation contributes 2 mg and 4 mg of sweat evaporates. The latent heat stays at 24.2 J. Up to 8 mg of sweat water `s` leaves the donor, including runoff `r = s − 4`. At 1000 mg/mL, total water loss `v` spans 0.010 to 0.014 mL. Count the salts in all secreted sweat, including any residue after evaporation.

With supplied Na, K and Cl concentrations of 50, 5 and 55 mmol/L of sweat water, the claim that sodium loss exceeds 0.3 µmol is `underdetermined`. Independent total losses of 10, 12 and 14 mg imply 0.2, 0.3 and 0.4 µmol of sodium respectively. Both 9 and 15 mg contradict the model. [Exact checks](../tests/test_sweat_loss.py) cover charge balance and concentration changes before cell exchange. The model excludes skin storage, other ions and sensible heat carried by liquid water.

### How much sensible heat leaves with liquid sweat?

Run `uv run --locked --extra inference nsforge infer < examples/infer/runoff-enthalpy.json`.
In the [sweat balance](../examples/infer/sweat-loss.json), 12 mg of total water loss leaves 2 mg of liquid runoff after 10 mg evaporate. A supplied specific heat of 4000 J/(kg K) gives a capacity loss L of 8 mJ/K. Relative to 30 °C, [outlets from 32 to 34 °C](../examples/infer/runoff-enthalpy.json) export 16 to 32 mJ. The claim that export exceeds 24 mJ is `underdetermined`. Exactly 33 °C gives equality.

For a synthetic store at T with capacity C > L, outlet x and existing heat increment Q, the [exact checks](../tests/test_runoff_enthalpy.py) reuse H7 and H8 below. The temperature change is `(Q + L(T − x))/(C − L)`. Carry the reduced capacity forward. Charge latent heat only for evaporation in Q. Changing the common temperature reference shifts both stored and exported heat while preserving the final temperature.

### Can the first and last readings locate peak sweat secretion?

Run `uv run --locked --extra inference nsforge infer < examples/infer/sweat-peak.json`.
The [four complete 0.25 s windows](../examples/infer/sweat-peak.json) contain 16 mg in total, including 2 mg in each end window. The peak window average ranges from 24 to 48 mg/s. For a tie such as `(2,6,6,2)`, report the earliest peak window, starting at 0.25 s.

The claim that the second window exceeds 8 mg is `underdetermined`. With `(2,0,12,2)` only the third exceeds 8 mg. To check whether any crossing is forced, cap both interior windows at 8 mg and test feasibility. The [exact examples](../tests/test_sweat_peak.py) also preserve total evaporation, runoff and sweat salt export under different peak timings. Recovering an instantaneous peak would require finer observations.

### Which region could supply a full loss window?

Run `uv run --locked --extra inference nsforge infer < examples/infer/regional-evaporation.json`.
The [synthetic example](../examples/infer/regional-evaporation.json) fixes 10 µL of evaporation and 2 µL of runoff. Total sodium, potassium and chloride losses are 300, 30 and 330 nmol. Two of four regions have no available potassium. For the other two, the linear relaxation allows splits at this window’s composite ratio of 5/2 nmol potassium per µL lost. The claim that skin supplies more than 6 µL remains open.

A fixed single donor must supply all 12 µL. Test each assignment separately. With 20 nmol available in each candidate region, a 6/6 µL split passes the linear constraints but neither assignment works. Reserve the minimum water inventory and concurrent returns before testing the local balance. Fresh filtration cannot cover a shortfall in opening stock.

The [exact checks](../tests/test_regional_evaporation.py) reuse the [filtration budget](../examples/formal/bed-grant.json) and [cell water exchange](../examples/graph/tissue-water.jsonl). A 12 µL fall in regional water can also arise from movement into cells. Measure the region before that movement or subtract the independently known signed cell uptake.

### Can total lactate removal identify first-pass routing?

Run `uv run --locked --extra inference nsforge infer < examples/infer/portal-lactate.json`.
The [synthetic window](../examples/infer/portal-lactate.json) combines 3 mL of portal plasma with 1 mL of arterial plasma at a common baseline of 1 mmol/L. Up to 2 µmol of newly generated local lactate can enter through the portal branch. This amount D is already part of total production. Removing 3 µmol fixes the extraction fraction at `3/(4+D)` for these units.

Routing 0 or 2 µmol gives the same total removal and different hepatic venous concentrations of ¼ and ¾ mmol/L. Measuring portal concentration distinguishes them. The [exact checks](../tests/test_portal_lactate.py) verify the nonlinear extraction step separately from linear inference, including blood loss, local production limits, zero flow and recycling of removed lactate exactly once.

### When does a Figge charge balance determine phosphate?

Run `uv run --locked --extra inference nsforge infer < examples/infer/figge-phosphate.json`.
The [synthetic 37 °C example](../examples/infer/figge-phosphate.json) fixes pH at 7.10, PaCO₂ at 50 mmHg, albumin at 40 g/L and SID4 (Na + K − Cl − lactate) at 38 mEq/L. Bicarbonate and albumin contribute 15.35 and 9.692 mEq/L. For phosphate `p` in mmol/L and residual anion charge `x` in mEq/L, the remaining balance is `1.7249p + x = 12.958`.

The synthetic claim `p > 1.5` is underdetermined. Independent values of `x` at 11.2331, 9.5082 and 10.37065 give 1, 2 and 1.5 mmol/L respectively. At 13 mEq/L there is no solution in [0,15]. [Exact checks](../tests/test_figge_phosphate.py) show why adding ionized calcium and magnesium to SID requires changing the residual basis too. Deriving `x` from the same phosphate result only checks arithmetic. Record both specimens’ collection and result times and keep the target out of any independent prediction.

### Do total phosphate and its charge verify all three dissociations?

Run `uv run --locked --extra inference nsforge infer < examples/infer/phosphate.json`.
The [synthetic sample](../examples/infer/phosphate.json) contains H₃PO₄, H₂PO₄⁻, HPO₄²⁻ and PO₄³⁻ in that order. Their concentrations `x0…x3` total 3.89185435188 mmol/L. The absolute negative charge `x1 + 2x2 + 3x3` is 6.56373305564 mEq/L. This differs from the [charge change relative to a reference](../examples/formal/phosphate-charge.json). Fix free hydrogen at 100 nmol/L and the three apparent dissociation constants at 12200000, 219 and 0.00166 nmol/L.

The middle equality `219x1 = 100x2` is underdetermined. Adding `0.00001 × (1, −1, −1, 1)` mmol/L to the equilibrium vector preserves both totals while violating all three equalities. [Exact checks](../tests/test_phosphate_inference.py) show how two distinct species measurements complete the balances. If all three equilibria are assumed, total phosphate alone fixes the four species at these constants and hydrogen level. This exercise excludes binding and activity corrections.

### Can blood volume and hemoglobin loss identify the exit?

Run `uv run --locked --extra inference nsforge infer < examples/infer/blood-partition.json`.
The [synthetic example](../examples/infer/blood-partition.json) fixes a 30 mL loss from circulation and 3 g of hemoglobin at a uniform 0.1 g/mL. Both measurements constrain the sum of external loss `e` and transfer to the pericardial space `p`. The pairs `(21, 9)` and `(20, 10)` mL give opposite answers to `e > 20`.

Measure the transfer directly or use `p = closing volume − opening volume + drainage` for a space with no other flows. Drainage leaves that space only. In [two synthetic beats](../tests/test_blood_partition.py), the same 15 mL plasma loss and final factor concentration of 2/3 unit/mL allow losses of 35/3 or 15 units under different replacement histories. Multiply each plasma withdrawal by its contemporaneous concentration before summing.

### Does total input determine the amount of factor delivered?

Run `uv run --locked --extra inference nsforge infer < examples/infer/product-partition.json`.
The [synthetic input example](../examples/infer/product-partition.json) combines clear fluid and a blood product in 10 mL. Hemoglobin input of 34/25 g at 34/100 g per mL of red cells fixes the red cell volume at 4 mL. Only the product supernatant carries the factor, at 2 nmol/mL. For product volume `v`, the input is `f = 2(v − 4)` nmol.

The claim `f > 6` is underdetermined. Measuring 4, 7 or 10 mL of product gives 0, 6 or 12 nmol respectively. A reading of 11 mL contradicts the total. The amount remaining in circulation also depends on the opening inventory and subsequent transfers.

### Does the last urine concentration represent the collection window?

Run `uv run --locked --extra inference nsforge infer < examples/infer/urine-window.json`.
In the [synthetic example](../examples/infer/urine-window.json), each 0.25 s interval contributes 0.25 mL. Solute amounts `a` and `b` in mmol satisfy `1 ≤ 80a ≤ 3` and `40b = 1`. The last concentration is 100 mmol/L. Whether the pooled concentration exceeds it is underdetermined. Measuring `80a` as 1, 2 or 3 gives 75, 100 or 125 mmol/L respectively.

For volumes `u` and `v` in mL, divide total amount by total volume to get `1000(a + b)/(u + v)` mmol/L. A dry window has no concentration. A dry final interval leaves the comparison undefined. [Exact checks](../tests/test_urine_window.py) cover unequal volumes, water alone, and errors that cancel in the charge balance or across intervals. Check each solute and transfer separately. Other flows can also change plasma stores.

### Can endpoint inventories distinguish two capture pathways?

Run `uv run --locked --extra inference nsforge infer < examples/infer/inhibition-extents.json`.
In this [closed synthetic interval](../examples/infer/inhibition-extents.json), `on` binds H and A into HA. Either free A (`native`) or HA (`cat`, releasing H) captures Xa into AX. With no dissociation or neutralization, unchanged HA and a 1 nmol increase in AX give `on = cat` and `native + cat = 1`. Whether `cat > 1/2` nmol remains underdetermined.

[Exact checks](../tests/test_inhibition_extents.py) reproduce all eight endpoint amounts with three different sets of rates over one explicit 0.25 s step. With dissociation, the same endpoints constrain `on − off = cat`. Even measuring `on = 1` leaves the answer open until the reverse transfer is constrained. The comparison covers model equivalents in one discrete step. Continuous kinetics and patient-specific rates require independent data.

### Do pressure and volume identify spherical interfaces?

Run `uv run --locked --extra inference nsforge infer < examples/infer/interface-pressure.json`.
The [synthetic setup](../examples/infer/interface-pressure.json) assumes one uniform gas–liquid interface per sphere. Static hemisphere force balance gives Pr = 2000γ with gas-minus-liquid pressure P in Pa, radius r in µm and tension γ in mN/m. At P₁ = 200 Pa and 50 ≤ r₁ ≤ 200, hold γ fixed on an independent interface of radius 100 µm. The linear problem gives 100 ≤ P₂ ≤ 400 Pa and leaves P₂ > 200 undecided.

The [exact checks](../tests/test_interface_pressure.py) separately impose N equal spheres with M = Nr₁³ = 8,000,000 µm³. Their total volume is 4πM/3 µm³. At P₂ = 100, 200 and 400 Pa the counts are 64, 8 and 1. A reading of 300 Pa passes the linear constraints but requires 64/27 spheres, so it fails the integer check. If tension changes, the second pressure need not identify the first radius. The calculation provides no airway opening threshold.

### Does the pressure drop determine the Reynolds number?

Run both synthetic checks from the project root.

```sh
uv run --locked --extra inference nsforge infer < examples/infer/airway-reynolds.json
uv run --locked --extra inference nsforge infer < examples/infer/airway-viscosity.json
```

A 4 × 12 mm rectangular section has area 48 mm² and hydraulic diameter 6 mm. For signed local flow `q` in L/s, use density `ρ` in kg/m³ and dynamic viscosity `u` in µPa·s at the same conditions. At `q = 1/2`, the synthetic Rohrer law `2q + 4|q|q` gives 2 cmH₂O. With `u = 20`, `Re = 3125ρ`. Density from 4/5 to 8/5 leaves `Re > 3750` underdetermined.

With positive `u` from 15 to 25, the same comparison reduces to `50ρ − 3u > 0`. At `ρ = 6/5`, viscosities 19, 20 and 21 give values above, at and below the reference. [Exact SI checks](../tests/test_airway_reynolds.py) also show how reversing flow with different directional coefficients can change the pressure-drop magnitude at equal Re. Use actual flow at the section. The synthetic reference does not classify flow regimes or justify an additional pressure loss.

### Can equal gas volumes carry different amounts of oxygen?

Run `uv run --locked --extra inference nsforge infer < examples/infer/bidirectional-gas.json`.
In the [synthetic two-gas example](../examples/infer/bidirectional-gas.json), one port sends `d` and receives `r` mL BTPS in a single window. Both volumes are equal and in [0, 100]. With oxygen fractions 2/5 outbound and 3/10 returning, and a synthetic conversion factor of 4/5 mL STPD per mL BTPS, net outbound oxygen is `q = (8d − 6r)/25` mL STPD.

The claim `q > 4` is underdetermined. Outbound readings of 25, 50 and 75 mL BTPS give 2, 4 and 6 mL STPD respectively. A reading of 101 contradicts the range. [Exact checks](../tests/test_bidirectional_gas.py) show how the other gas offsets the oxygen transfer and why equal meter errors can cancel in a net balance. Retain both directions. Transfer at one port alone cannot establish uptake.

### Do dry fractions determine simultaneous partial pressures?

Run `uv run --locked --extra inference nsforge infer < examples/infer/carrier-pressure.json`.
The [synthetic example](../examples/infer/carrier-pressure.json) uses dry fractions 0.02 and 0.4 at 760 mmHg with water vapour at 47 mmHg. Both model pressures use the remaining 713 mmHg and the same occupancy `k = D / max(D,H)`, with dry amount D and a positive equivalent volume floor H on one basis. Their ratio is 20 for positive D. At zero D the fractions and ratio are undefined.

The first pressure is 14.26 mmHg at full occupancy and 7.13 mmHg at half occupancy. The strict 14 mmHg threshold remains open without more data. Multiplying by ambient pressure alone gives a different index of 15.2 mmHg. The [exact checks](../tests/test_carrier_pressure.py) separate these conventions and show why a reference needs its own pressure and humidity basis. The calculation does not establish clinical additivity.

### Can one named bed supply a closed cavity?

Run `uv run --locked --extra inference nsforge infer < examples/infer/cavity-perfusion.json`.
In this [synthetic window](../examples/infer/cavity-perfusion.json), tissue uses 80 of 100 mL of blood. A 20 mL request is `underdetermined` because the designated bed might carry only 19.5 mL. A 30 mL request exceeds even the aggregate remainder. Measure the designated flow over the same window.

The [exact checks](../tests/test_cavity_perfusion.py) also use a 15 mL bed with a 10 mL request. Its unused 5 mL and another 5 mL return unchanged. Count the 10 mL of perfusion once across gases. For each species in mL STPD, check uptake against its incoming load and release against local opening stock. A simultaneous release elsewhere cannot fund an uptake. Zero net transfer alone cannot establish zero flow.

### What can a point on an isobole tell us about interaction?

Run `uv run --locked --extra inference nsforge infer < examples/infer/stimulus-isobole.json`.
An isobole connects points with the same response for one endpoint. The [dimensionless example](../examples/infer/stimulus-isobole.json) fixes the drive `u = x + y + αxy = 1`, coordinate `x = 1/2` and synthetic range `0 ≤ α ≤ 40`. Writing `b = αy` gives `2y + b = 1` with `0 ≤ b ≤ 40y`. Thus `1/42 ≤ y ≤ 1/2`, so each witness recovers `α = b/y`.

The claim `4y ≤ 1` is underdetermined. Fixing α at 0, 2, 4 or 40 gives y of 1/2, 1/4, 1/6 or 1/42 respectively. A reading of 1/50 would require α = 48. [Exact checks](../tests/test_stimulus_isobole.py) also show why neither axis identifies α. Compare drives within the same normalization. Rounded probabilities can agree at distinct drives.

### Can one decay reading identify the response time constant?

Run `uv run --locked --extra inference nsforge infer < examples/infer/response-turnover.json`.
The [synthetic example](../examples/infer/response-turnover.json) uses the [backward Euler update](../examples/formal/lung-recruitment.json) `z′ = (τz + h f)/(τ + h)`. Set the target fraction `f = 0` for two steps of `h = 1/4` s. With `z₁ = 1/4` and unknown initial fraction `z₀`, write `y = τz₀`. For positive τ, `0 ≤ y ≤ τ` captures exactly the feasible initial states. The first reading gives `16y − 4τ = 1` and leaves `τ ≥ 1/2` s underdetermined.

For the same τ, `(1/4 − z₂)τ = z₂/4`. Readings of 1/8, 3/16 and 1/6 imply 1/4, 3/4 and 1/2 s respectively. Another 1/4 is inconsistent. [Exact checks](../tests/test_response_turnover.py) also reject 1/20 because it requires `z₀ = 5/4`. The example assumes direct observations of the internal fraction. Blood pressure alone cannot supply them. Stopping an infusion does not establish a zero target.

### Can saturated hand force identify activation?

Run `uv run --locked --extra inference nsforge infer < examples/infer/hand-activation.json`.
The [synthetic example](../examples/infer/hand-activation.json) pairs normalized force `min(1, 2a)` and evoked EMG voltage `2 clamp((a − 1/4)/(3/4 − 1/4), 0, 1)` mV from one stimulus. Full force tells us only that activation `a ≥ 1/2`. An independent calibration condition `1/4 ≤ a ≤ 3/4` permits the linear relation `e = 4a − 1`.

The claim `8a ≥ 5` is underdetermined. Adding `e < 1.5` mV refutes it. With `e ≤ 1.5`, equality remains possible, so the claim stays open. Exact readings of 1.5 and 0.5 mV respectively support the claim and contradict the premises. [Exact checks](../tests/test_hand_activation.py) include the upper plateau, where activations 3/4 and 1 both give full force and 2 mV. This example assumes an ideal calibration and makes no clinical threshold or recovery claim.

### Does equal plasma exchange leave the solute inventory unchanged?

Run `uv run --locked --extra inference nsforge infer < examples/infer/plasma-exchange.json`.
The [synthetic chamber](../examples/infer/plasma-exchange.json) starts with 200 mL of whole blood and exchanges 100 mL each way. At a uniform hematocrit of 1/2, the initial plasma volume is 0.1 L and each transfer carries 0.05 L of plasma. Unequal hematocrits would require separate carrier volumes.

For one passive solute, the patient supplies `c = 4` mmol/L of plasma. The chamber starts at `p ≥ 0` mmol/L. Withdrawal `w = 0.05c` and [mixed return](../examples/formal/carrier-share.json) `r = (0.1p + w)/3` are in mmol. The patient's net gain `d = r − w` is zero only for a matched prime. Without `p`, the claim is `underdetermined`.

At `p = 1, 4, 7`, [exact checks](../tests/test_plasma_exchange.py) give `d = −1/10, 0, 1/10` mmol respectively. At `p = 1`, mixing before the draw returns 1/10 mmol, but drawing first would return 1/20. The [order difference](../examples/formal/mixing-order.json) is positive even though the patient loses solute. Count only the actual transfer.

### Can two exchanges hide a change in the middle?

Run `uv run --locked --extra inference nsforge infer < examples/infer/plasma-window.json`.
This [synthetic window](../examples/infer/plasma-window.json) starts with 4 mmol in 100 mL of mobile plasma. The two chambers hold M and 6 − M mmol in 50 and 100 mL of plasma respectively, with 2 ≤ M ≤ 5. Each exchanges 25 mL in both directions. The first mixes before returning fluid. The second returns its opening mixture and draws from the updated mobile pool.

The mobile amount ends at 4 mmol for every first gain t = (M − 2)/3 mmol. Measuring the intermediate amount 4 + t distinguishes the cases, including equality at 4.5 mmol. Reusing the opening concentration for the second draw gives 4 + t/4 mmol at the end while the combined total still closes. The [exact checks](../tests/test_plasma_window_inference.py) replay [carrier share](../examples/formal/carrier-share.json) and [mixing order](../examples/formal/mixing-order.json) with uniform plasma fraction 1/2. They also model rejection and retry as a reference rule. Software that posts the transfers needs its own rollback tests.

### Does unchanged NaOH imply zero heat release?

Run `uv run --locked --extra inference nsforge infer < examples/infer/absorber-heat.json`.
The [synthetic wet absorber](../examples/infer/absorber-heat.json) starts with 2 mmol available CO₂, 4 mmol NaOH, 2 mmol Ca(OH)₂ and 1 mmol Na₂CO₃. In one interval, capture (`x` mmol) consumes CO₂ and twice as much NaOH, forming equal amounts of Na₂CO₃ and water. Regeneration (`y` mmol) then converts Na₂CO₃ and Ca(OH)₂ into CaCO₃ and twice as much NaOH.

Unchanged NaOH gives `x = y`. With synthetic heat coefficients of 3 and 2 J/mmol, `q = 3x + 2y` can be zero or positive. Measuring a **1 mmol increase** in CaCO₃ fixes both extents at 1 mmol and the heat release at 5 J. A 3 mmol increase contradicts the available calcium hydroxide. The [exact checks](../tests/test_absorber_heat.py) cover these material balances. The constraints alone cannot establish which extents a finite contact time permits or predict a device temperature.

### Can charge distinguish calcium citrate from magnesium citrate?

Run `uv run --locked --extra inference nsforge infer < examples/infer/citrate-pairs.json`.
In this [synthetic equilibrium sample](../examples/infer/citrate-pairs.json), total calcium, magnesium and citrate are each 1 mmol/L. There are no protein binding sites. Free citrate `l = 1/2` leaves `a + b = 1/2` mmol/L in CaCit⁻ and MgCit⁻. With free metals `c` and `m`, their [partial charge balance](../examples/formal/citrate-charge.json) gives `q = 2c + 2m − 3l − a − b = 1` mEq/L.

The claim `a = 1/6` is `underdetermined`. Both `(a,b) = (1/6,1/3)` and `(1/3,1/6)` fit. The [exact checks](../tests/test_citrate_pairs.py) recover different conditional dissociation constants `(lc/a,lm/b)` of (5/2,1) and (1,5/2) mmol/L. Measuring free calcium in the same sample distinguishes them at 5/6 and 2/3 mmol/L respectively. These alternatives assume unknown affinities. The charge calculation covers only the listed species and counts each complex once.

### Can a correct free protein concentration hide swapped complexes?

Run `uv run --locked --extra inference nsforge infer < examples/infer/protein.json`.
In this [synthetic sample](../examples/infer/protein.json), each ligand totals 6 µmol/L. Of 8 µmol/L protein sites, 2 are free. At this fixed free concentration the two mass-action residuals are linear. With dissociation constants of 1 and 4 µmol/L, they are `pa − 2a` and `4pb − 2b` in (µmol/L)², where `a,b` are free and `pa,pb` are bound. Swapping the bound concentrations from (4, 2) to (2, 4) and adjusting the free ligands preserves every inventory and the free-site root, but changes the residuals from (0, 0) to (−6, 12).

The [exact checks](../tests/test_protein_inference.py) show that bounding both absolute residuals by 1/8 gives the sharp interval `191/48 ≤ pa ≤ 193/48` µmol/L. Checking A alone allows a deviation of 1/24 µmol/L from 4. The tighter B bound transfers to A because `pa + pb = 6`. These synthetic bounds apply only at the specified free-site concentration.

### Do two acetylcholine inventories identify the dominant exit?

Run `uv run --locked --extra inference nsforge infer < examples/infer/cleft.json`.
In this [synthetic pulse](../examples/infer/cleft.json), the releasable pool falls from 64 to 60 pmol without refill. The cleft starts empty and ends with 2 pmol. Release transfers 4 pmol between pools, so hydrolysis H and escape E together remove 2 pmol. Clearing only the empty cleft before release cannot explain this loss.

The [exact checks](../tests/test_cleft_inference.py) find that `H > E` is underdetermined. Measuring H as 0 or 1 pmol refutes it, 2 supports it and 3 contradicts the inventories. Without the refill measurement, even release is undetermined. Separately assume constant post-pulse exit rates ln(2) and 3 ln(2) per second. Over ¼ second they remove ½ and 1½ pmol respectively. Swapping the rates preserves the cleft trajectory and reverses the dominant exit. These rates are synthetic. The linear solver checks only the balance equations and supplied ratios.

### Do saturation and a local pressure slope identify five oxygen states?

Run `uv run --locked --extra inference nsforge infer < examples/infer/adair.json`.
The [synthetic example](../examples/infer/adair.json) gives the first four raw moments, including normalization, as 1, 2, 5 and 14. Here xⱼ is the fraction carrying j oxygen molecules. All feasible vectors are `[(1,4,6,4,1) + t(1,−4,6,−4,1)]/16` for −1 ≤ t ≤ 1. The claim x₂ = 3/8 is underdetermined. Given all four moments, measuring any one fraction fixes the other four.

At effective pressure p = 64 mmHg the synthetic Adair weights wⱼ = binom(4,j)·(p/64)ʲ give t = 0. With fixed material coefficients, saturation S = mean(j)/4 and p·dS/dp = variance(j)/4. An alternative material giving t = 1/2 has the same S and local slope there. At 32 mmHg their saturations differ, 1/3 versus 53/163. The [exact checks](../tests/test_adair_inference.py) reuse the [oxygen balance](../examples/formal/variant-oxygen.json) to count dissolved oxygen once.

For 8 functional sites in equivalent units, the five tetramer amounts are yⱼ = 2xⱼ. At 64 mmHg, imposing |j·yⱼ − (5−j)·yⱼ₋₁| ≤ 1/8 for j = 1…4 gives the sharp bound 23 ≤ 192y₄ ≤ 25. These limits assume the four supplied moments and the first material's ratios. They are synthetic checks with externally fixed pressure, without a closed oxygen inventory or clinical thresholds.

### Can functional oxygen capacity locate blocked haemoglobin?

Run `uv run --locked --extra inference nsforge infer < examples/infer/variant-blockade.json`.
The [synthetic sample](../examples/infer/variant-blockade.json) has three rows of 1 g Hb equivalent each, with functional amounts ½, ½ and 1 g. Assume each blocked amount belongs exclusively to CO or Met. Both labels total ½ g. The first row can carry 0 to ½ g of CO, so the claim that it exceeds ¼ g is underdetermined. Measuring Met in the second row resolves it.

For blocked row amounts Bᵢ, total B and total CO C, the sharp individual bounds are `max(0, C + Bᵢ − B) ≤ Cᵢ ≤ min(C, Bᵢ)`. Check all margins together before accepting an allocation. When B is zero all entries vanish. The [exact checks](../tests/test_variant_blockade.py) reuse the [oxygen balance](../examples/formal/variant-oxygen.json) after converting functional mass to oxygen capacity. At fixed material curves, swapping the labels leaves the entire oxygen curve unchanged. Row names are synthetic identifiers and cannot establish preparation identity.

### Can mixed carbamate readings distinguish two oxygenation states?

Run `uv run --locked --extra inference nsforge infer < examples/infer/carbamate.json`.
The [synthetic sample](../examples/infer/carbamate.json) holds H = 40 nmol/L and dissolved CO₂ D = 1 mmol/L in cell water. In each state, half the terminal amines are neutral. The rest are protonated or carbamated, each fraction at least 1/8. An independent proton site is half occupied. At [mixing weight](../examples/formal/heme-weight.json) W = 1/2 the two measured fractions both average 1/4. W gives the oxy contribution to this mixture and can differ from oxygen occupancy.

Repeating the same mixture leaves `carbDeoxy > carbOxy` underdetermined. At W = 1/4, readings of 3/16, 1/4 and 5/16 imply deoxy fractions of 1/8, 1/4 and 3/8 respectively, provided temperature, H, D and the two preparations remain fixed. A pure endpoint also suffices. The determinant W₂ − W₁ shrinks near equal weights, amplifying measurement errors.

The [exact checks](../tests/test_carbamate_inference.py) distinguish a swapped allocation that hides opposite site errors from genuine equilibria with different [site constants](../examples/formal/thermal-carbamate.json). With 8 mmol of sites per litre of whole blood, all three half-mixtures give 2 mmol/L of carbamate carbon and a contribution of −4 mEq/L to the negative-charge balance. These totals cannot establish either endpoint's equilibrium.

### Do four inventories determine five transfers?

Run `uv run --locked --extra inference nsforge infer < examples/infer/hydrolysis.json`.
This [synthetic pool](../examples/infer/hydrolysis.json) starts with 12 µmol of parent and no products. After one window it contains 4 µmol of parent, 1 each of acrylate and alcohol, and 6 of laudanosine. Hofmann conversion and other parent removal each account for 4 µmol. If J µmol of acrylate hydrolyses to alcohol, secondary exits X and Y are 3 − J and J − 1 µmol. The nonnegative balances allow 1 ≤ J ≤ 3. Even counting two structural units per parent leaves X > Y undetermined. An independent J measurement settles the question, with equality at J = 2.

The [exact replay](../tests/test_hydrolysis_inference.py) uses the [implicit hydrolysis formula](../examples/formal/intermediate-hydrolysis.json). Each transfer equals its dimensionless load times its donor’s closing amount. Set both parent loads to 1 and the three intermediate loads to e, 3 − e and e − 1. Values e = 3/2 and 5/2 reverse the ordering while preserving all four inventories. With unchanged loads, no further input and one backward Euler step per equal window, alcohol after the second window is 7/12 + 1/e µmol, respectively 5/4 or 59/60. Inferring a load from a transfer requires a positive closing donor amount. This example assumes fixed material, pH and temperature and excludes other product losses.

### Do enzyme and parent inventories determine capture?

Run `uv run --locked --extra inference nsforge infer < examples/infer/esterase-cycle.json`.
The [synthetic preparation](../examples/infer/esterase-cycle.json) starts with 1 µmol each of available enzyme E, free parent N and intact complex C, with no modified enzyme M or cumulative conversion P. Each half-step permits dissociation, conversion and restoration from its opening pools. A single capture B occurs between them. Restoration returns enzyme only. E+C+M and N+C+P stay fixed.

The final (E, N, C, M, P) is (113/128, 7/8, 1, 15/128, 1/8) µmol. The assumed bounds on complex losses allow 9/20 ≤ B ≤ 7/12 µmol. Measuring total dissociation resolves B by adding 1/8 µmol. A linear witness alone cannot establish that both halves used the same rates.

The [exact checks](../tests/test_esterase_cycle_inference.py) reuse the [finite-pool root](../examples/formal/heme-competition.json) after converting µmol to mmol/L in 1 L. With equal rates across the two halves, a common complex survival fraction q gives B = 1/q − q in µmol for this preparation. Values q = 3/4 and 4/5 produce the same inventories with opposite answers to B > 1/2 µmol. Measuring C before capture distinguishes them. These are local, closed preparations with an initial complex.

### Can all pairwise measurements verify receptor equilibrium?

Run `uv run --locked --extra inference nsforge infer < examples/infer/gaba-states.json`.
The [synthetic table](../examples/infer/gaba-states.json) groups receptors by open or shut conformation (o, s), bound GABA count (0, 1, 2) and one mutually exclusive site (empty e, midazolam m, flumazenil f). Free concentrations and dissociation constants are all 1 µM, with equal conformation weights before binding. Two equivalent GABA sites give multiplicities (1, 2, 1). The equilibrium fractions are those multiplicities divided by 24.

All pairwise margins together leave four degrees of freedom. Fixing o1m, o1f and o0e to their equilibrium fractions still leaves one. In units of 1/24, add t to o0m and o2f and subtract t from o0f and o2m. Reverse these changes for the shut states. Any −1 ≤ t ≤ 1 preserves all the readings. Measuring any one of these eight cells determines t. The other ten cells convey no additional information.

The [exact checks](../tests/test_gaba_states_inference.py) show that t = 1/2 preserves positive fractions and open probability 1/2 while violating GABA binding, modulator binding and conformation ratios. They also replay the [two-weight gate](../examples/formal/gaba-gate.json) with unequal affinities and zero free ligand limits. The 33 cross products test conditional equilibrium only, without estimating rates or receptor abundance.

### Can a single transfer identify two phase parameters?

Run `uv run --locked --extra inference nsforge infer < examples/infer/phase-window.json`.
The [synthetic example](../examples/infer/phase-window.json) starts with 4 µmol in water and none in oil. Both phases are closed. Water volume V = 1/2 L, oil volume W = 1/4 L and the free neutral fraction f = 1/2 stay fixed. For flow Q in L/min, step h = 1 s and partition coefficient K > 0, set d = Qh/60, a = df/V, b = d/(KW). The [net transfer](../examples/formal/phase-transfer.json) is J = αA − βB, where A and B are the opening amounts and (α, β) = (a, b)/(1+a+b).

The first transfer of 1 µmol fixes α = 1/4. Under the assumed range 1 ≤ 12β ≤ 5, the next transfer can be anywhere from 1/3 to 2/3 µmol. The strict claim J₂ > 1/2 µmol is underdetermined. Measuring J₂ = 1/2 µmol gives Q = 30 L/min and K = 4. If f is unknown, Q = 15, K = 2 and f = 1 give the same entire sequence.

The [exact checks](../tests/test_phase_window_inference.py) also cover reverse transfer, scaling and the zero-transfer equilibrium where the ratio J₂/J₁ is undefined. An absent oil phase requires B = J = 0 before dividing by W. The model describes physical redistribution only.

### Does zero net binding rule out a release and rebinding cycle?

Run `uv run --locked --extra inference nsforge infer < examples/infer/sodium-cycle.json`.
In this [synthetic channel step](../examples/infer/sodium-cycle.json), resting and high-affinity states each start with 1/4 µmol free sites and 1/4 µmol bound sites. Both gating targets are 1/2. The step and relaxation time are each 1/4 s. Opposite [gate transfers](../examples/formal/phase-transfer.json) of 1/16 µmol cancel on each chain. These directional amounts describe one discrete step.

With unknown rates, both states can release and rebind the same amount t. The imposed range 1/16 ≤ t ≤ 1/8 µmol leaves total release > 3/16 µmol underdetermined, with equality at t = 3/32. The [exact checks](../tests/test_sodium_cycle_inference.py) use the [saturable fraction](../examples/formal/saturable-pass.json) with dimensionless loads and count the shared drug supply once.

At equal affinities, charged fraction 1/2 and volume 1/100 L, start with 1 µmol free drug. Repeat on an independently prepared sample with the same initial site amounts and rates, changing only the initial free drug to zero. Released drug remains available. Per-state net binding in µmol is then −t/(1 + 2t + 8t²), using numerical amounts in µmol. This falls strictly from −2/37 to −1/11 on the stated interval, so the second measurement distinguishes the candidates under these assumptions.

### Can identical μ receptor fractions hide different recycling?

Run `uv run --locked --extra inference nsforge infer < examples/infer/mor-cycle.json`.
The [synthetic example](../examples/infer/mor-cycle.json) starts with all sites competent. After 1/4 s, the competent, uncoupled surface and internalized fractions are (100, 10, 1)/111. In units of 1/111 of the population, uncoupling is known to be 12. Resensitization, internalization and recycling can then be 1 − t, 1 + t and t for any assumed 0 ≤ t ≤ 1/4. The claim 11t > 1 remains open. Measuring any one of these three transfers resolves it.

The [exact checks](../tests/test_mor_cycle_inference.py) use an implicit update that permits newly received sites to move again within the step. They reuse a [two-state limit](../examples/formal/junction-state.json) and a [retention ratio](../examples/formal/vesicle-retention.json). Holding the same preparation at zero ligand for another 1/4 s gives the same competent fraction 10/11 for t = 0 and t = 7/37. Either of the other two fractions distinguishes the candidates under these assumptions. The linear input covers only the first step. The example makes no prediction of analgesia or tolerance.

### Can three normalized site measurements hide a swap?

Run `uv run --locked --extra inference nsforge infer < examples/infer/held-sites.json`.
The [synthetic panel](../examples/infer/held-sites.json) uses three independent preparations. Central and vascular α₂ sites have fixed free dexmedetomidine concentrations. NET has fixed free atomoxetine. The respective pairs of free concentration X and effective constant K are (12, 4), (4, 4), (4, 12) in nmol/L. Each row uses the [single-site vacancy formula](../examples/formal/net-availability.json) f = K/(K + X), with occupancy p = 1 − f.

If only the row sums, total occupancy sum and summed residual are checked, reported occupancies can be (3/4 + t, 1/2, 1/4 − t) for −3/4 ≤ t ≤ 1/4. Swapping the outer rows gives Kp − Xf residuals of −8, 0, +8 nmol/L. Checking either outer row separately detects the swap. The vascular reading alone adds no information. The sums serve only as diagnostics across separate samples.

The [exact checks](../tests/test_held_sites_inference.py) distinguish these incomplete checks from the unique per-row equilibrium. At X = 0 every positive K gives an empty site. Treating an inhibition constant as K requires independent justification. Static fractions do not establish kinetic rates, drug consumption or neural effects.

### Can the first NMDA endpoint identify both transition rates?

Run `uv run --locked --extra inference nsforge infer < examples/infer/nmda-cycle.json`.
The [synthetic example](../examples/infer/nmda-cycle.json) starts half closed and half open. Free ligand concentration stays fixed. Each 1/4 s step applies a gate half-step, an open ↔ blocked-open exchange, then a second gate half-step. Both gates use rates 4 ln 2 per second in each direction. All four states share one population.

The first endpoint (closed, open, blocked-open, trapped-closed) = (15, 13, 3, 1)/32 fixes forward probability f = 1/4. Every reverse probability g in the assumed interval [1/4, 1/2] fits. In the next step under unchanged conditions, the increase z in the sum of both blocked fractions satisfies 64z = 27f − 5g. Its range [17/256, 22/256] straddles the strict threshold 19/256. Measuring z identifies g. A repeated observation of the first endpoint adds no information.

The [exact checks](../tests/test_nmda_cycle_inference.py) recover finite rates for nonnegative probabilities with f + g < 1 and a known positive duration. Transition probabilities describe endpoints. Microscopic jump counts and electrical current require separate treatment.

## Search for prior proofs

The [public Lean Bridge catalog](https://github.com/u9401066/nsforge-lean4-bridge/blob/main/docs/proofs.tsv) is a starting point. For reproducible discovery use a locally reviewed checkout pinned to the cited commit. Set CATALOG to its docs/proofs.tsv. Check upstream hypotheses before reusing a declaration.

### Codex field report and regression case

A local Codex CLI install exposed the skill but no executable on PATH. Set
`SKILL_DIR` to the directory containing the installed SKILL.md. Run from any directory
with Python 3.12+ and a trusted local file, without uv, MCP or a site package.

```sh
printf '%s\n' '{"terms":["two compartment"]}' |
  python3 -I "$SKILL_DIR/scripts/nsforge_discovery/search.py" --source "$UPSTREAM"
```

On [this upstream file](https://github.com/mark-hallam/stoodfast-lean/blob/7b1c15a06b9442f39abb4b79c4e30c23312b3252/Stoodfast/Medicine/TwoCompartment.lean),
literal name searches for “two compartment”, “biexp” and “twoComp” gave 0, 2 and 4 hits.
The terms query finds all six, including both the solution and uniqueness declarations.
Neither answers the inverse parameter question on its own. This is one fixed case.
Record future feedback as a minimal anonymized query, source commit, missed or misleading
candidate, expected next action and focused regression test. Keep private inputs local.

### Query choices

Use `proof-search` before proposing a formalization. It reads local text and never invokes Lean, builds dependencies, runs proof scripts or contacts a service. Choose local source paths explicitly. The shell variables below refer to a catalog TSV, the Mathlib source directory and a project source directory respectively.

```sh
printf '%s\n' '{"name":"scale_invariance"}' |
  uv run --locked nsforge proof-search --source "$CATALOG"

printf '%s\n' '{"goal":"?s * ?x / (?s * ?y) = ?x / ?y"}' |
  uv run --locked nsforge proof-search --source "$MATHLIB" --source "$PROJECT_LEAN"
```

The example searches for a common scale cancelling in a ratio. In [Mathlib v4.28.0](https://github.com/leanprover-community/mathlib4/blob/8f9d9cff6bd728b17a24e163c9402775d9e6a365/Mathlib/Algebra/GroupWithZero/Units/Basic.lean#L408), `mul_div_mul_left` uses a nonzero scale. A positive real scale supplies this condition. Another candidate in a Euclidean domain requires divisibility. Inspect the domain and the local section variables before choosing a result. The ratio identity alone says nothing about whether the measurements follow that model.

- Choose `name`, `goal`, or `terms` with an optional goal. Terms are 1–12 fragments of up to 80 characters. Spaces, ASCII hyphens, underscores and case are ignored. Small explicit families expand two-compartment, one-compartment and ambiguous PPV names. Inspect `expanded_terms` and per-hit `matched_terms`. Supply project-specific terms for other concepts. No embeddings or remote search. A family is not an assertion of semantic equivalence. A goal adds alternatives and ranks first. Equal-ranked term hits are interleaved by source. Inspect each source count even on a hit.
- Literal `name` and `goal` take up to 1,024 characters. `name` searches case-insensitive substrings, ranking complete names first. Source names are as written, so search by short name for declarations inside namespaces. `goal` matches the whole conclusion with whitespace ignored between tokens. A repeated placeholder such as `?s` must match the same identifier. Constants, parentheses, operators and operand order matter. Use `limit` from 1 to 50 (default 10). If `truncated`, narrow the source or query.
- Repeat `--source` for up to 16 non-overlapping inputs. A directory searches ordinary `.lean` files recursively, omitting hidden subdirectories and symlinks. Point directly at the dependency source tree when it lives under a hidden build directory. A single `.lean` file is also accepted. UTF-8 files may be up to 8 MiB each. Name searches also accept a TSV with fields `topic`, `module`, `line`, `name`, `status`, `axioms` in this order. Catalog line numbers refer to the original declaration. Catalog status is reported as supplied.
- Save the source revision, query and output for comparison. `input_digest` covers the JSON query. Each coverage digest covers relative filenames and file hashes in deterministic traversal order. Each candidate includes the source hash. For a TSV this identifies the catalog itself.
- The scanner recognizes common `theorem` and `lemma` headers up to 4,096 characters ending at an outer `:=`. It cannot resolve notation, surrounding section assumptions, generated declarations, private visibility, implicit types or semantic equivalence. It does not inspect proof validity. Even a declaration containing `sorry` can appear. Names with unparsed headers remain searchable with null binders and goal. The unparsed count only includes recognized declaration starts.
- A hit requests manual review of the declaration and all premises. A miss yields `no_match_in_scope` or `incomplete` if recognized headers were skipped. Missing, empty or malformed inputs fail with exit 2. In all cases preserve unresolved gaps, check other names and equivalent formulations, and avoid claiming a new result based on this search alone.

## Lean 與數值後端共用的推導結果

用 `nsforge derive < examples/formal/ppv.json` 重播[脈壓變異率](../examples/formal/ppv.json)。CLI 與 MCP 的 `task_run` 共用 `formal`。輸入是兩個同單位脈壓，輸出 ppv 採百分數。範例的等價驗算與原式來自同一定義，只能檢查代數。

- `blocked` 表示未通過符號驗收。`unsupported` 表示無法完整編碼。首版支援單一實數方程、一個目標、整數常數、四則運算、1 到 8 的整數次方（輸入使用 **）、一元 exp 與簡單比較條件。多式、修改分支及未支援語法不移交。
- `unchecked` 附上 `nsforge.real/v1` 前序運算樹、原式代入後的等式與前提，包括原式與結果所有分母非零。依 `arguments` 順序綁定 Lean 的 x0、x1 等實數。`given` 標記由使用者提供，Lean 未檢查單位。模型摘要採 UTF-8、鍵排序、無多餘空白的 JSON SHA-256，另保留輸入摘要、產生版本與 Lean 原文。摘要只辨識內容。
- 先搜尋現有定理，再核對 `admissible` 下的 `satisfies`，另證需求性質。記錄定理、原始碼、工具鏈及公理。沒有證明唯一解或可識別性時不可推論兩者。禁止直接執行外來字串。
- 數值實作只接受審查過的運算樹、單位與有效範圍。更改參數角色、求值精度或離散方法須另驗。模型參數的校準和外部效度由下游實驗記錄。

### 獨立的生理問題

以 `nsforge derive < examples/formal/renal-water.json` 重播，其餘各題替換檔名即可。每題單獨記錄完整版本 SHA、`input_digest`、`formal.model_sha256` 與 `formal.lean`。[選測](../tests/test_physiology_exports.py) 固定參數順序、單位、模型摘要及驗收項目。以下均為合成模型的代數檢查，尚需獨立驗證生理假設、參數及實作。

| 題目與輸入順序 | 推導與邊界 | 適用範圍與反例 |
|---|---|---|
| R1 [水量](../examples/formal/renal-water.json)與[溶質量](../examples/formal/renal-solute.json)，filtered ≥ 0，fraction ∈ [0, 1] | 單步排出量 excreted = filtered × (1 − fraction)。重吸收比例為 0 時全排，為 1 時不排 | 只計濾過和重吸收。相同濾過量可有不同排出量。兩題共用實數定義，但水用 mL、溶質用 mmol，重吸收比例須分別指定。另核對濾過量不超過可用量 |
| T1 [熱稀釋](../examples/formal/thermal-bias.json)，area > 0，tail ≥ 0，皆為 K·s | 固定正分子下，截窗反算值相對完整值的偏差 bias = tail / area。尾面積為 0 時無偏差 | 以兩個面積倒數的相對差驗算。截窗面積相同仍可有不同尾面積。基線漂移或負尾面積需要另建模型 |
| O1 [氧欠量](../examples/formal/oxygen-balance.json)，credit、deficit、prior 皆非負，單位為 mL 氧，credit ≤ prior | 本步結餘 remaining = prior + deficit − credit。未償還時直接累加 | 僅抵銷舊欠量。超額抵銷即使結餘非負也違反前提。抵銷量須另外提供，不能由結餘推斷器官損傷 |
| V1 [呼吸頻率](../examples/formal/breath-rate.json)，target ≥ 0（mL/min），volume > 0（mL） | rate = target / volume（1/min）。目標為 0 時頻率為 0 | 每次潮氣量固定。若肌力受限或頻率截頂，實際分鐘通氣量可能低於目標 |
| S1 [化學刺激下的心率儲備](../examples/formal/chemo-reserve.json)，reserve ≥ 0（1/min），stimulus ≥ 0（無因次） | extra = reserve × stimulus / (1 + stimulus)。零刺激時增量為 0 | 僅描述正向增量。若刺激可為負，分母可能為零，模型不適用 |
| N1 [接合處慢狀態](../examples/formal/junction-state.json)，dt ≥ 0（秒），entry、recovery ≥ 0（每秒），prior ∈ [0, 1] | slow = (prior + dt × entry) / (1 + dt × (entry + recovery))。零步長保留舊值 | 兩態轉移採隱式單步更新。步內速率固定，模型沒有辨識或校準這些速率 |
| L1 [肺區開放比例](../examples/formal/lung-recruitment.json)，dt ≥ 0（秒），prior、target ∈ [0, 1]，tau > 0（秒） | 隱式鬆弛 current = (dt × target + prior × tau) / (dt + tau)。零步長保留原比例 | 每一步使用固定目標和時間常數。改用舊值計算右側差距會變成顯式更新，步長大時可能超過目標 |
| L2 [肺區血管通暢度](../examples/formal/lung-patency.json)，fraction、patency、residual ∈ [0, 1] | effective = patency × (residual + (1 − residual) × fraction)。完全塌陷時保留 patency × residual，完全開放時回到 patency | 若原通暢度為零，開放也不恢復傳導。模型未包含壓差、實際灌流與氧合 |
| D1 [供氣分流](../examples/formal/supply-split.json)，available ≥ 0（L/s），fraction ∈ [0, 1] | retained = available × (1 − fraction)。比例為 0 時全保留，為 1 時不保留 | 在限壓前先扣未供比例，再以剩下的流量扣逸散比例。兩者分開記帳。所得流量仍可能高於實際送達量 |
| W2 [區域濾出上限](../examples/formal/bed-grant.json)，available ≥ 0（mL），share ∈ [0, 1] | budget = available × share。比例為 0 時上限為零，為 1 時可動用全量 | 每一區共用同一時刻的可用量。兩區若都分到全量會重複計算，須另驗各區份額總和不超過一。實際濾出量仍受局部條件限制 |
| S2 [血管阻力降幅](../examples/formal/shock-resistance.json)，baseline ≥ 0（mmHg·min/L），fraction ∈ [0, 1] | resistance = baseline × (1 − fraction)。降幅為 0 時維持基礎值，為 1 時阻力歸零 | 若下游要除以阻力，必須再要求正值。模型未從血壓推定阻力、通透性或休克原因 |
| C1 [腦區血管外水量變化](../examples/formal/cranial-water.json)，cellular、initial、interstitial 皆非負（mL） | change = cellular + interstitial − initial。分別令細胞水與間質水為零，檢查剩餘水量減去初始總量 | 合計低於初始值時變化量為負。只在兩池間移水不改變合計。顱內壓、腦脊液和血管容積須另外建模 |
| R2 [腎臟排糖](../examples/formal/renal-glucose.json)，0 ≤ recovered ≤ filtered（mmol） | excreted = filtered − recovered。未回收時全排，完全回收時排出零 | 以回收量為輸入。若另設回收容量，先取容量與濾糖量中的較小值。下游須排除無尿卻有糖外流的狀態 |
| G1 [乳酸回收](../examples/formal/lactate-recycling.json)，fraction ∈ [0, 1]，removed ≥ 0（mmol） | glucose = fraction × removed / 2（mmol）。回收比例為零時無新增葡萄糖，為一時每兩份乳酸換一份葡萄糖 | 只分配已扣除的乳酸，避免重複扣帳。碳當量不含轉化能耗，也無法決定實際回收比例 |
| H1 [入肝混合](../examples/formal/hepatic-inlet.json)，absorbed ≥ 0（mmol），arterial ≥ 0（L），baseline ≥ 0（mmol/L），portal > 0（L） | inlet = baseline + absorbed / (arterial + portal)。無吸收時維持基準，動脈體積為零時只按門脈體積稀釋 | 兩路血漿基準相同，門脈只加一筆吸收量。總體積相同時混合濃度無法區分兩路比例。門脈斷流不在適用域 |
| H2 [胰島素首渡](../examples/formal/insulin-pass.json)，available ≥ 0（mU），fraction ∈ [0, 1] | retained = available × (1 − fraction)。零清除時全數保留，完全清除時沒有留存量 | 僅扣除內源性門脈胰島素的首次肝清除。靜脈注入量或已扣首渡的全身淨值不可再扣 |
| V2 [下腔靜脈區份額](../examples/formal/caval-share.json)，dt ≥ 0（秒），prior、target ∈ [0, 1]，tau > 0（秒） | 沿用 L1 的隱式鬆弛更新。步長為零或目標等於原值時，份額不變 | 目標來自外部靜水平衡模型，未校準姿勢影響或時間常數 |
| V2 [上腔靜脈區應力容積](../examples/formal/caval-volume.json)，available ≥ 0（mL），fraction ∈ [0, 1] | 令 fraction 為當步下腔區份額，upper = available × (1 − fraction)。份額為零時全歸上腔區，為一時歸零 | 兩區共用當步總量。當總量為零，任何份額都得到零，不能反推分配比例 |
| V3 [室間隔位移](../examples/formal/septal-shift.json)，gain ∈ [0, 1]，gradient 為右減左壓差（mmHg），left、right 皆正（mL/mmHg） | shift = gain × gradient / (1/right + 1/left)。零壓差或零增益時為零，增益為一時採完整壓差 | 正值使右側平衡容積增加、左側減少。仍須按可用容積截斷。此位移不涉及跨隔血流 |
| V4 [低剪切黏度](../examples/formal/low-shear.json)，gain ≥ 0，hematocrit ∈ [0, 1]，0 ≤ shear ≤ threshold（每秒），threshold > 0 | ratio = 1 + gain × hematocrit × (1 − shear / threshold)。靜止時為 1 + gain × hematocrit，交界處為一 | 僅供低剪切段使用。超出交界值直接外推可能低於一。交界值與增益需另行估計 |
| E1 [心室活化頻率](../examples/formal/ventricular-frequency.json)，count ≥ 0，window > 0（秒） | rate = count / window（每秒）。窗內無活化時為零 | 僅計已完成時間窗內的成功事件。事件計數須由下游保證為整數，頻率不代表實際射血 |
| M1 [變性血紅素氧化還原](../examples/formal/met-redox.json)，dt ≥ 0（秒），entry、recovery ≥ 0（每秒），prior ∈ [0, 1] | 沿用 N1 的隱式兩態更新，以氧化率為進入、還原率為離開。零步長維持原分率 | 以扣除 COHb 後的血紅素為分母。分母為零時跳過。分率不可直接當成全部血紅素中的占比 |
| P1 [保存期留存比例](../examples/formal/storage-retention.json)，dt ≥ 0（保存秒數），entry = 0，prior = 1，recovery ≥ 0（每秒） | 將這組特例條件代入 N1，得到 1 / (1 + dt × recovery)。零秒時留存比例為一 | 可流失鉀和 2,3-DPG 應分別指定損失率。單次依保存總時長求值，切成多步相乘可能得到不同結果 |
| D2 [受者的 2,3-DPG](../examples/formal/recipient-dpg.json)，amount ≥ 0（µmol），base > 0、extra ≥ 0（g Hb） | level = amount / (base + extra)，單位 µmol/g Hb。無新增 Hb 時為 amount / base | amount 已含失血後留存與輸入的 2,3-DPG，分母為留存與輸入的 Hb 質量。不能直接相加兩個來源的每克含量 |
| P2 [血漿磷酸鹽](../examples/formal/plasma-phosphate.json)，available ≥ 0（mmol），final > 0、outflow ≥ 0（L） | level = available / (final + outflow)，單位 mmol/L。無流出時為 available / final | available 包含本步輸入。終末體積與流出等效體積共用混合濃度。已經從可用量扣除的損失不可再計入 outflow |
| L3 [利多卡因游離分率](../examples/formal/unbound-lidocaine.json)，free ≥ 0、kd > 0（µmol/L） | level = kd / (free + kd)。競爭後無空位時，游離分率為一 | kd 是解離常數，free 是尚未被占用的結合位點濃度。需另行求解位點競爭，不能由此推估毒性 |
| A2 [濕氣體積](../examples/formal/wet-volume.json)，dry ≥ 0（mL），pressure > vapour ≥ 0、standard > 0（mmHg），reference、temperature 皆為正的絕對溫度（K） | wet = dry × (temperature / reference) × standard / (pressure − vapour)。乾氣體積為零時輸出零 | 固定乾氣物質量。標準及樣本溫度均以 K 代入，不能直接使用攝氏度。水汽分壓須另給，沒有假定飽和 |
| C2 [毛細血管內水合](../examples/formal/capillary-hydration.json)，exposure ≥ 0，prior、target 皆非負（mmol/L） | current = (prior + exposure × target) / (1 + exposure)。零接觸時保留入口的碳酸氫根濃度 | 接觸量 exposure 是催化速率（每秒）乘接觸時間（秒），無因次。單步採用當下目標，未驗證兩相迭代收斂 |
| R3 [尿中碳酸氫根](../examples/formal/urinary-bicarbonate.json)，filtered ≥ 0（mmol），fraction ∈ [0, 1] | excreted = filtered × (1 − fraction)。零回收時全排，完全回收時無排出 | 假設排出等莫耳量的鈉。下游須另核對鈉存量、電荷與碳收支，公式未包含尿銨或可滴定酸 |
| G2 [器官氣體交換](../examples/formal/organ-gas.json)，blood、tissue 為非負標準乾氣量（mL STPD），capacity > 0、parcel ≥ 0（mL），contact ∈ [0, 1] | uptake 是血液交給組織的有號氣量。零接觸時無交換 | 設 contact = 1 使用完全接觸的特例。血量和組織等效血量雖同為 mL，不能與標準乾氣量相加 |
| P3 [肺區首過交換](../examples/formal/regional-pass.json)，blood、tissue 為非負母藥量（mg），capacity > 0、parcel ≥ 0（L），contact ∈ [0, 1] | uptake 為有號母藥轉移量（mg）。零接觸時無交換 | 採用 PS / (PS + Q) 時，通透性與表面積乘積 PS、流量 Q 須同單位且合計為正。負值代表組織釋回母藥，沒有發生代謝 |
| M2 [單次通過的飽和代謝](../examples/formal/saturable-pass.json)，available ≥ 0、drive ≥ 0、load > 0，皆為 mg | metabolized = available × drive / (load + drive)。零驅動時無代謝 | 單步內固定飽和分母。需另驗代謝產物與未歸屬部分的母藥當量、參數及步長敏感性 |
| K1 [皮下釋出](../examples/formal/subcutaneous-release.json)，available ≥ 0（mg），drive ≥ 0、load > 0（無因次） | released = available × drive / (load + drive)。零驅動時不釋出 | 皮下儲庫應用固定 load = 1，drive 為通透性接觸量。釋出後進入全身的比例需另給。未估計局部吸收參數 |
| N2 [共用血漿](../examples/formal/shared-plasma.json)，amount ≥ 0（µmol），base > 0、extra ≥ 0（無因次） | level = amount / (base + extra)。反向權重為零時得到 amount / base | 聯立兩段交換時固定 base = 1。level 為一次更新後的血漿存量（µmol）。兩段都使用這個值回算，避免各自動用全部血漿 |
| L4 [兩相轉移](../examples/formal/phase-transfer.json)，donor、receiver 皆非負（µmol），forward、reverse 為非負無因次接觸量 | transfer = (forward × donor − reverse × receiver) / (1 + forward + reverse)。逆向係數為零時只剩單向釋出 | 正值由供體移至受體，負值反向。油相不存在時直接停用交換，避免除以零。N2 相鄰段間的直接交換也可套用此式 |
| N3 [去甲腎上腺素轉運體可用率](../examples/formal/net-availability.json)，free ≥ 0、kd > 0（nmol/L） | level = kd / (kd + free)。無抑制劑時為一 | free 是游離 atomoxetine 濃度，kd 在此代入抑制常數 Ki。只描述可用轉運體比例，不能直接用這個比例扣減去甲腎上腺素存量 |
| S3 [囊泡留存量](../examples/formal/vesicle-retention.json)，amount ≥ 0（nmol），base > 0、extra ≥ 0（無因次） | level = amount / (base + extra)。固定 base = 1 時，沒有出口作用就保留原量 | extra 是動員與直接外排兩個速率各乘步長後的和。兩筆移出量都按本步更新後的同一留存量計算，分別進入胞質和突觸間隙 |
| R4 [受體儲備](../examples/formal/receptor-reserve.json)，reserve ≥ 0、signal ∈ [0, 1]，皆無因次 | response = signal × (1 + reserve) / (1 + reserve × signal)。零儲備時回傳原訊號，訊號為一時反應為一 | signal 使用受體占據率經內在效能加權後的值。儲備大小、配體競爭及受體密度須獨立求得 |
| V5 [蒸氣分流](../examples/formal/vapor-split.json)，0 < saturation < 1，0 ≤ target ≤ saturation，皆無因次 | split = target × (1 − saturation) / (saturation × (1 − target))。目標為零時不分流，目標等於飽和分率時全分流 | 目標為沖洗前的乾氣出口分率。假設載氣流量正且液量足夠。若目標高於飽和分率，這個分流模型無法達標 |
| A3 [限壓閥排氣](../examples/formal/apl-spill.json)，available ≥ 0（mL STPD），drive ≥ 0、load > 0（無因次） | released = available × drive / (load + drive)。驅動為零時不排氣 | 固定 load = 1，以導通係數乘步長再除以正順應性得到 drive。只把超過開啟閾值的乾氣量列入 available |
| F3 [水膜留存](../examples/formal/film-retention.json)，amount ≥ 0（mL），base > 0、extra ≥ 0（無因次） | level = amount / (base + extra)。固定 base = 1，排水率為零時保留所有額外液量 | 先加反應產水，再取超出基礎水膜的液量。extra 是排水率乘步長。基礎水膜不參與排水，無法模擬乾涸 |
| G3 [GABA 通道開放分率](../examples/formal/gaba-gate.json)，free ≥ 0、kd > 0，皆無因次 | level = kd / (free + kd)。閉態權重為零時分率為一 | 在此 kd 代表開態權重，free 代表閉態權重。比較閉態權重的影響時要固定開態權重。無法直接推得離子電流或鎮靜程度 |
| C3 [冠脈灌流效應室](../examples/formal/coronary-site.json)，exposure ≥ 0，prior、target 皆非負（µmol/L） | current = (prior + exposure × target) / (1 + exposure)。零灌流時保留原濃度 | target 為血漿中游離利多卡因濃度。接觸量為冠脈流量（L/min）乘步長（min）再除以正的有效容積（L）。效應室更新不額外扣除母藥 |
| H3 [成人與胎兒型血紅素混合飽和度](../examples/formal/fetal-saturation.json)，adult、fetal、share ∈ [0, 1] | mixed = (1 − share) × adult + share × fetal。兩個純組分端點分別回傳 adult 和 fetal | 兩個飽和度須在同一氧分壓取得。share 是 HbF 的功能性攜氧容量占比。未校準氧解離曲線或反算誤差 |
| I1 [光學雙點校正](../examples/formal/optical-span.json)，0 ≤ zero ≤ observed ≤ span，zero < span，0 < reference ≤ 1 | fraction = reference × (observed − zero) / (span − zero)。兩端分別回傳零與標準氣乾分率 | zero、observed、span 均為吸光度，reference 是獨立已知的乾氣分率。只允許區間內插，未驗證感測器線性或交叉干擾 |
| H4 [熱濕交換器釋水](../examples/formal/hme-release.json)，available ≥ 0（mg），drive ≥ 0、load > 0（無因次） | released = available × drive / (load + drive)。零驅動時不釋水 | 固定 load = 1，drive 為吸氣量除以正有效交換容積。僅計算額外蓄水中可蒸發的上限，實際釋水還受濕度需求限制 |
| T2 [溫降基線漂移](../examples/formal/baseline-drift.json)，moment ≥ 0（s²），observed（K·s）與 rate（K/s）可正可負 | corrected = observed − rate × moment。漂移率為零時保留原面積 | 線性漂移疊加在量測溫降上，moment 為各取樣右端時間乘該段時長再加總。反算前需另查校正後面積為正。此步未補上 T1 的窗外尾面積 |
| M3 [膜材吸附](../examples/formal/membrane-sorption.json)，blood、tissue 皆非負（mg），capacity > 0、parcel ≥ 0（mL），contact ∈ [0, 1] | 沿用 G2 的有號交換。零接觸時不轉移，正值移入材料，負值釋回血液 | tissue 在此代表材料內藥量。吸附只改變存放位置，不能直接當成消除。容量為等效容積，未指定飽和質量 |
| H5 [浴槽熱交換](../examples/formal/bath-exchange.json)，exposure ≥ 0，prior、target 皆非負（K） | current = (prior + exposure × target) / (1 + exposure)。零接觸保留原溫度 | 第一次以熱容量比混合入口和膜內血液。第二次以浴槽溫度為目標，接觸量為熱導乘時間再除以混合熱容量。單步界未驗證累積能量平衡 |
| X1 [凝血因子 X 活化](../examples/formal/calcium-activation.json)，available ≥ 0（nmol），drive ≥ 0、load > 0（無因次） | activated = available × drive / (load + drive)。零驅動時沒有新增 Xa | 固定 load = 1 和當步游離鈣訊號，drive 為活化速率乘步長。此式未計鈣消耗或 Xa 抑制 |
| W3 [傷口封閉比例](../examples/formal/wound-seal.json)，dt ≥ 0（秒），entry、recovery ≥ 0（每秒），prior ∈ [0, 1] | 沿用 N1 的隱式兩態式，零步長保留原比例 | entry 是封閉形成率，recovery 是再開啟率。比例本身不能推得纖維蛋白量或實際失血量 |
| C4 [檸檬酸鹽電荷](../examples/formal/citrate-charge.json)，calcium、citrate、magnesium 為非負總濃度（mmol/L） | charge = 2 × (calcium + magnesium) − 3 × citrate。無檸檬酸鹽時只剩兩種二價陽離子的貢獻 | 以固定價態 +2、−3、+2 計算有號的 mmol 基本電荷/L。若按總量計算，不可再加一次 CaCit⁻ 的電荷。未含其他離子、質子化或 pH 預測 |
| C5 [檸檬酸鈣配對](../examples/formal/citrate-pair.json)，0 ≤ paired ≤ total（mmol/L） | unpaired = total − paired。全部配對時未配對量為零 | 一比一配對量由外部給定。移出複合物時，鈣與檸檬酸鹽必須扣除相同莫耳量。仍需獨立核對可用鈣與結合條件 |
| R5 [尿中檸檬酸鹽](../examples/formal/urinary-citrate.json)，filtered ≥ 0（mmol），fraction ∈ [0, 1] | excreted = filtered × (1 − fraction)。零回收時全排，完全回收時無排出 | 未配對 Cit、CaCit 與 MgCit 各自提供濾過量及回收比例。共同的鈉、水量與各自供體需要另外檢查。腎外清除另計 |
| H6 [含水氣路阻力](../examples/formal/wet-resistance.json)，dry ≥ 0（cmH₂O·s/L），flow 為有向流率（L/s），gain ≥ 0，wet ∈ [0, 1] | drop = dry × (1 + gain × wet) × flow（cmH₂O）。零流量時壓降為零 | 使用步首含水比例。流向反轉時壓降也反向。此式未描述冷凝、傳熱或含水量如何改變 |
| V6 [閥口流量](../examples/formal/valve-flow.json)，conductance ≥ 0（L/(s·cmH₂O)），head ≥ 0（cmH₂O） | flow = conductance × head（L/s）。有效壓差為零時無正向流量 | 先扣除開啟閾值並取非負壓差。此式給出截頂前流量，未驗證流量上限、回流或耦合壓力求解 |
| D3 [接點外漏](../examples/formal/junction-leak.json)，leak ≥ 0，patient 與 stored 可正可負，皆為 L | machine = patient + stored + leak。外漏為零時仍保留儲量變化 | 機器端流入及進入病人的位移取正，stored 是期末減期初。三者須用同一時段及體積基準，無法據此反推各氣體組成 |
| N4 [兩相液體容積](../examples/formal/phase-volume.json)，capacity > 0（mL），liquid > vapor > 0（mmol/mL），amount 介於 vapor × capacity 和 liquid × capacity（mmol） | filled = (amount − capacity × vapor) / (liquid − vapor)。下界為零，上界為總容積 | 假設定溫、定容及兩相密度固定。全液端只作數學極限，不能推算安全充填量。低於下界時須另用單氣相模型 |
| V7 [恆流吸氣容積](../examples/formal/breath-load.json)，compliance > 0（L/cmH₂O），duration > 0（秒），pressure ≥ 0（cmH₂O），resistance ≥ 0（cmH₂O·s/L） | volume = compliance × duration × pressure / (duration + resistance × compliance)。零阻力時為順應性乘可用壓力 | 單室恆流吸氣末的容積上限。未涵蓋恆壓波形，也不能直接推得肺泡通氣量 |
| S4 [血管阻力增益](../examples/formal/vascular-gain.json)，baseline > 0（mmHg·min/L），gain ≥ 0，tone ∈ [0, 1] | adjusted = baseline × (1 + gain × tone)。零增益時回到基準阻力 | 對本步尚未放大的基準值套用一次延遲後張力。若反覆套在上一步已放大的阻力會累積偏差。S2 的降幅另計 |
| O2 [局部氧攝取](../examples/formal/bed-uptake.json)，需求 demand、可提取供應 capacity 皆非負，0 ≤ mismatch ≤ demand + capacity，均為 mL STPD/s | uptake = (demand + capacity − mismatch) / 2。差距為零時回傳兩者平均 | **外加條件為 `mismatch = abs(demand - capacity)`**。呼叫端必須核對才能把結果解讀成兩者最小值。匯出的範圍條件無法保證這項關係 |
| O3 [合併高估量](../examples/formal/pooling-bias.json)，0 ≤ local ≤ pooled（mL STPD/s） | bias = pooled − local。兩者相等時偏差為零 | local 為同一積分級所有獨立區域各自攝取量的合計，pooled 為總需求與總可提取供應的較小者。不可用時間平均值或氧債替代 |
| G4 [區域可提取葡萄糖](../examples/formal/bed-glycolysis.json)，concentration ≥ 0（mmol/L），extraction ∈ [0, 1]，plasma ≥ 0（L） | available = concentration × extraction × plasma（mmol）。無血漿通過時為零 | plasma 為該次過床的血漿體積。結果只給可用上限，實際消耗還要核對共用來源與局部需求，不能由此估算胞內存量 |
| M4 [肌肉需求分配](../examples/formal/muscle-share.json)，muscle ∈ [0, 1]，0 ≤ weight ≤ others，others > 0，均無因次 | 非肌肉區域的 fraction = (1 − muscle) × weight / others。肌肉份額為一時，其他區域皆為零 | 呼叫端須以所有非肌肉區域的權重總和作為共同的 others，才能保證各區與肌肉份額合計為一。需求份額不代表實測灌流 |
| M5 [ATP 淨儲存變化](../examples/formal/atp-recovery.json)，glycolytic、hydrolysis、oxidative 皆非負（mmol ATP） | stored = oxidative + glycolytic − hydrolysis。零水解時為兩路再生量之和，水解超過再生量時為負 | 僅計已實際交付的單步轉移。要限制回補不得超過原缺額，需另驗兩路再生總量不超過當步水解加原缺額。未從此式推估轉化效率或產熱 |
| O4 [新增氧缺額](../examples/formal/bed-recovery.json)，deferred、request、uptake 皆非負，uptake + deferred ≤ request，均為 mL STPD | fresh = request − uptake − deferred。若全部未供量來自重複回補請求，新增缺額為零 | request 包含本步回補請求 R，且 0 ≤ R ≤ request。先供應當期需求，呼叫端另取 deferred = min(R, request − uptake)。未用的供應能力不能抵銷舊欠量 |
| O5 [動靜脈路由殘差](../examples/formal/route-residual.json)，common、contrast 均非負（mL STPD） | worst = (common + contrast) / 2。總量相符時仍有 contrast / 2 的最大單庫誤差 | 對同一氣體、同一已完成時步，各庫以期末量減期初量，加預期抽出量、減預期回流量，得到有號誤差 a、v。預期路由須由拓撲獨立指定 |
| P4 [均勻載體抽取](../examples/formal/carrier-share.json)，stock ≥ 0（mmol），0 < fraction ≤ 1，volume > 0 且 0 ≤ draw ≤ volume（L） | exported = stock × draw / volume。零抽取時為零，完整排空時等於原存量 | 只在腔內與抽出血液具有相同正血漿分率時才可約去 fraction。即使簡式中沒有此符號，仍須核對分率及混勻條件 |
| P5 [混合順序差](../examples/formal/mixing-order.json)，volume > 0，inlet ≥ 0，0 ≤ draw ≤ volume + inlet（L），incoming、opening 皆非負（mmol/L 全血） | excess = draw × inlet × (incoming − opening) / (volume + inlet)。無入口時差額為零 | 先混勻再抽出的量減去按期初濃度計算的量。draw 超過原體積時，後者僅為比較基準。差額不可再入帳一次 |
| H7 [體外循環的跨界焓變](../examples/formal/bypass-enthalpy.json)，core、datum、inlet 皆正（K），gain、loss 皆非負（J/K） | net = gain × (inlet − datum) − loss × (core − datum)，單位 J。無抽取時只剩回流項 | gain、loss 是當步實際回流和抽取所帶的熱容量。兩端必須共用溫度基準。若基準增加 s，net 改變 (loss − gain) × s |
| H8 [核心熱容量變化](../examples/formal/core-capacity.json)，capacity > loss ≥ 0，gain ≥ 0（J/K），core、inlet 皆正（K），other 為有號熱量（J） | rise = (other + gain × (inlet − core)) / (capacity + gain − loss)，單位 K。僅抽血且沒有其他熱交換時，溫度不變 | 期末熱容量作分母。other 僅計體外循環以外的淨熱量，不能再加入 H7 的 net。需另核對混合前提與量測 |
| C6 [碳酸氫根與氯交換](../examples/formal/anion-exchange.json)，0 < a,b ≤ 1，g ≥ 0（L/mmol），discroot ≥ 1，四庫非負（mmol/L 全血） | flux = 2g(RU − PV) / (1 + gS + discroot)。零交換時為零。正值代表細胞向血漿釋出碳酸氫根，等量氯反向進入細胞 | P、R 為僅水合時的血漿及細胞碳酸氫根，U、V 為交換前的血漿及細胞氯。a、b 分別為血漿及細胞的水合權重，均為 1 / (1 + 該相水合接觸量) |

C6 的單式輸入需另核對判別式。令 S = P + R + bU + aV，Δ = 1 + 2gS + g²[(P + R − bU − aV)² + 4(aR + bP)(U + V)]，呼叫端須提供正根 discroot = √Δ。[合成反例](../tests/test_physiology_exports.py) 取 a = b = 1/2，P = V = 0，R = U = 2，g = 1。若只檢查 discroot ≥ 1，代入 1 會得到 8/5，無法滿足兩相交換式。代入正根 4 時通量為 1 mmol/L 全血。此算例不驗證跨步的血氣平衡或水量變化。
| W4 [紅血球過床水交換](../examples/formal/erythrocyte-transit.json)，alpha ∈ [0, 1]，cell、plasma、water、inside、outside 及 pool 皆正 | defect = (1 − alpha) × pool × (trial − prior) − alpha × water × cell × plasma × (inside − outside)，單位 mOsm/L 全血。零接觸時殘差為零要求出口座標等於入口座標 | 呼叫端須由同一候選出口提供兩相水量、滲透濃度及總量。只驗算候選殘差，未證明水合、氣體與滲透物聯立解的存在或唯一性 |
| C7 [靜脈庫分批留存](../examples/formal/venous-cohorts.json)，earlier、fresh、opening 皆非負（mmol），kept ∈ [0, 1] | remaining = kept × (opening + earlier) + fresh。完全抽空後只剩本列流入量 | opening 是原始來源的剩餘量，earlier 是之前流入批次的剩餘量合計。先在步初混勻庫抽取，才加入 fresh。只適用相同時序的被動物質 |
| C8 [Van Slyke 鹼剩餘](../examples/formal/base-excess.json)，37 °C 血漿碳酸氫根 bicarb ≥ 0，0 ≤ hb ≤ cell，cell > 0（mmol/L），0 < ratio ≤ 1，fraction ∈ [0,1] | 令 h = fraction × hb，F = 1 − (1 − ratio) × h / cell。excess = F × (bicarb − reference + (beta + slope × h) × (ph − phref))。參考點歸零 | hb 採全血總 Hb 的鐵位點濃度，cell 採紅血球內相同基準。須另驗採樣溫度與檢體來源。只輸出報告量，不回寫血液存量 |
| P6 [無機磷酸鹽電荷差](../examples/formal/phosphate-charge.json)，baseline、current 皆非負（mmol/L），h、kone、kthree、ktwo 皆正（nmol/L） | extra = z × (current − baseline)，單位為 mmol 負電荷當量/L。總濃度相等時歸零，濃度降低時為負 | 兩側共用同一候選氫離子濃度 h，避免重複計入基準緩衝。P2 的混合濃度可作 current。此式不求 pH，也未驗證活度、溫度校正或結合 |
| R6 [腎濾過供應上限](../examples/formal/renal-capacity.json)，blood ≥ 0（mL），density > 0（g/mL），0 ≤ hb ≤ blood × density（g），limit、share ∈ [0,1] | capacity = limit × share × (blood − hb / density)。全為紅血球或無血流時上限為零 | 以同一步實際通過的全血量及其中全部 Hb 質量計算。density 是換算至 g/mL 的 MCHC。腎份額及濾過上限分率須獨立提供，未推得個人的腎調節能力 |
| R7 [尿鉀與共同氯量](../examples/formal/urinary-potassium.json)，bicarbonate、chloride、free、paired、potassium 均為同一步實際排出量（mmol），皆非負且 potassium ≤ chloride | sodium = chloride − potassium + bicarbonate + 3 × free + paired。鉀量等於氯量時，碳酸氫根與檸檬酸鹽仍可能帶走鈉 | free 是未配對的三價檸檬酸根，paired 是一比一配鈣或配鎂後的單價陰離子總量。按固定價態記帳。鈉鉀交換共用原有氯量，不重複扣氯 |
| C9 [組織 KCl 同向轉運](../examples/formal/tissue-kcl.json)，細胞內鉀、氯量 a、b 與間質鉀、氯量 c、d 均為非負 mmol，N = a + b + c + d > 0。r = weight ∈ [0,1]，α = fraction ∈ [0,1) | D = r × a × b − (1 − r) × c × d，transfer = α × D / N（mmol）。正值代表兩種離子各從細胞移至間質相同的量，負值代表反向 | 固定細胞與間質體積 Vi、Ve > 0，r = Ve² / (Vi² + Ve²)。四庫全空時由呼叫端直接回傳零，避免除以零 |
| R8 [濾過後的血漿母藥總濃度變化](../examples/formal/renal-parent.json)，母藥量 M ≥ 0（μmol），血漿量 V、濾過量 F、實際尿水量 W 均為 mL，0 ≤ W ≤ F ≤ V 且 W < V。游離比例 f、回收率 r ∈ [0,1] | 尿排母藥量 U = M × f × F × (1 − r) / V。Δ = (M − U) / (V − W) − M / V（μmol/mL）。M = 0 時 Δ = 0 | 只計單步濾過與回收，不含分泌。f 取自步前血漿的游離比例，不能用電中性分子比例代替。W = 0 時尿濃度無定義，呼叫端需排除無水卻有尿排母藥的組合 |
| N5 [運動終板穩態電位移](../examples/formal/endplate-shift.json)，span = Erev − Vrest ≥ 0（mV），電導比 gain ≥ 0，有效開放比例 opening 與慢不可用比例 slow 均在 [0,1] | 令 w = gain × opening × (1 − slow)，由電流平衡 shift = w × (span − shift) 得 shift = span × w / (1 + w)（mV）。在開放比例及電導比固定時，慢不可用比例升高不會增加電位移 | 開放比例由外部提供。不可直接把實驗 EC50 當作單一結合位點的 Kd。此式只描述局部穩態電位 |
| C10 [鈣鎂競爭共用位點](../examples/formal/divalent-sites.json)，位點總濃度 T、游離鈣 c、游離鎂 m 均非負，條件解離常數 Kc、Km 皆為正，單位均為 mmol/L | 未占用位點 f = T / (1 + c/Kc + m/Km)。結合鈣為 f × c/Kc，結合鎂為 f × m/Km。三者合計為 T | 每個位點最多結合一個離子。輸入 c、m 必須是游離濃度。輸出 free 指空位濃度，不能當作游離金屬濃度 |
| R9 [尿檸檬酸鹽配對量](../examples/formal/citrate-speciation.json)，同一步檸檬酸鹽排出總量 T ≥ 0，專屬配鈉量 S 滿足 T ≤ S ≤ 3T（mmol） | CaCit⁻ 與 MgCit⁻ 排出量合計 P = (3T − S) / 2。S = T 時全部配對，S = 3T 時全為 Cit³⁻ | 沿用 R5 分別計算三種形態的排出量，R7 只計該筆檸檬酸鹽的配鈉量。不能以整份尿鈉代入 S。假設價態固定，無管腔再平衡或分泌 |
| C11 [微血管鈣鎂轉移](../examples/formal/divalent-transfer.json)，單一金屬總量 X、蛋白結合量 B 均為 mmol，0 ≤ B ≤ X。小分子、蛋白路徑實際抽取分率 i、p ∈ [0,1] | 轉移量 J = i × (X − B) + p × B。游離與檸檬酸鹽配對部分同走小分子路徑。若 i = p，轉移量為 i × X | 每個方向各用其供體。當 i、p 均不超過區域份額 g 時，J ≤ g × X。共用供體的各路徑須一起核對預算，淋巴與回吸不能各自取用全量 |
| M6 [血基質非氧結合權重](../examples/formal/heme-weight.json)，COHb、MetHb 占全部血基質位點的分率 c、m ≥ 0 且 c + m ≤ 1。可用位點的氧飽和度 S 及異常位點端點權重 u、v 均在 [0,1] | 令 r = 1 − c − m，插值權重 Y = rS + cu + mv。固定 c、m、u、v 時，Y 隨 S 的變化量為 r × ΔS。全阻斷時 Y 與 S 無關 | Y 只用於氨基甲酸及質子結合插值。給定總位點量 N，結合氧占用 NrS 個位點，若用 NY 會多計 N(cu + mv)。溶解氧另計一次 |
| M7 [氧化還原後的 MetHb 總占比](../examples/formal/heme-redox-share.json)，同一血池輸運後總 Hb 當量 H > 0，COHb、MetHb 占總量分率 c、m ≥ 0 且 c + m ≤ 1。步長 t（秒）、氧化率 a、還原率 b（每秒）皆非負 | 固定 H 與 COHb，m′ = (m + ta × (1 − c)) / (1 + t × (a + b))。c < 1 時以 m / (1 − c) 作 M1 的 prior，將結果乘以 1 − c 即得 m′ | c = 1 時跳過 M1，m 和 m′ 都為零。M6 直接使用 c 與 m′。各血池分別更新，速率須另行提供 |
| M8 [單一檢體的 CO 競爭結合](../examples/formal/heme-competition.json)，總 CO 濃度 T、扣除 MetHb 後的位點濃度 A 均為非負 mmol/L 全血，g ≥ 0（L/mmol） | 結合 CO 濃度 x = 2gTA / (1 + g(T + A) + D)。呼叫端須核對無因次正根 D = √(1 + 2g(T + A) + g²(T − A)²) | 固定 CO 總量及氧張力 PO₂ > 0。未結合 CO 的容量 κ > 0 包含溶解與定容氣室兩部分。條件氧合程度 S ∈ [0,1] 與親和比 M ≥ 0 外給，g = MS / (κ PO₂)。此式不處理零氧張力 |
| A4 [氣體串聯傳輸能力](../examples/formal/series-capacity.json)，膜側導通量 D、血側導通量 B = θ × Vc 均非負且 D + B > 0。兩側共用交換比例 f ∈ [0,1] | K = f × D × B / (D + B)，介於 0 與 f × min(D,B) 之間。D、B、K 皆以同一氣體體積基準的 L/(min·Pa) 表示 | [Roughton–Forster 串聯阻力模型](https://doi.org/10.1152/jappl.1957.11.2.290)另加共同縮放假設。將兩側導通量各乘 f，等同只將 K 的未縮放值乘一次 f。f 與血流份額不同，勿再據此縮減灌流或毛細血管容積 |
| E.8 [管路實送差額](../examples/formal/delivery-offset.json)，期初管存 A、本步供應 I 均為非負 mg。固定管路體積 V > 0、排液量 D ≥ 0，單位 mL | 先均混再排液，出口交付量 O = D(A + I)/(V + D)。實送差額 δ = O − I = (DA − IV)/(V + D)，介於 −I 與 A 之間 | 僅供離線重播。停止供應後若仍有排液與庫存，出口仍會交付。直接注入繞過管路，在兩邊加上相同的直接注入量不改變差額 |
| E.11 [管路留置固相增量](../examples/formal/line-precipitate.json)，期初溶解量加本步輸入為 A，原管路體積 V > 0 的可溶上限為 H。排液比例 d = D / V，接觸量 h = k Δt，均非負 | 呼叫端先算混合後超額 E = max(A − (1 + d)H, 0)，再求固相增量 P = hE / (1 + d + h)。A、H、E、P 均為 μmol | 固相留在管內。從 A − P 只抽取一次，期末溶解量 X′ = (A − P) / (1 + d)，出口量為 dX′。固定 A、H、h 時增加 d 不會增加 P。若同時改變輸入量，須重新計算 |
| E4 [競爭抑制造成的單步移除差額](../examples/formal/inhibition-loss.json)，同一步可用母藥量 A、驅動量 G、額外負荷 J 均非負，基礎負荷 L > 0，皆為 mg | 基準移除量 R₀ = AG/(L + G)，受抑制時 Rᵢ = AG/(L + G + J)。差額 Δ = R₀ − Rᵢ = AGJ/((L + G)(L + G + J))。固定 A、G、L 時，Δ 隨 J 增加而不減 | 兩組分別沿用 M2。Δ 只作對照，不從母藥庫另外扣除。競爭作用本身不消耗抑制劑。任一 A、G、J 為零時差額為零 |
| E5 [中間體單步水解](../examples/formal/intermediate-hydrolysis.json)，P 為期初母體加本步實際輸入，A 為期初中間體，均為非負 μmol。母體兩出口的暴露 h、n 和中間體兩出口的暴露 e、x 都是非負無因次量 | 本步新增中間體 H = hP/(1 + h + n)，水解量 J = e(A + H)/(1 + e + x)。e 為零時不水解。即使 h 為零，只要 A、e 都為正仍有水解 | 採單步後向 Euler，兩出口共用同一期末留存量。水解只取用中間體，固定 P、h、n 時，改變 e 不會改變母體留存量或 H |
| R10 [腎小管雙向交換](../examples/formal/tubular-exchange.json)，已濾過量 H、未濾過血漿的可用游離量 B 與分泌量 J 均為非負 μmol，J ≤ B。血側與尿側體積 P、W 皆為正，正向與反向接觸體積 p、u 非負，均為 mL | 令 b = p/P、a = u/W，最後尿排量 U = [H + J + b(H + B)] / (1 + a + b)。固定其他條件，分泌使尿排量增加 J / (1 + a + b)。增加反向接觸量不會提高 U | 僅 U 離開系統。分泌與被動交換共用 B，不得再扣一次 J。接觸體積由外部提供。未電離比例與蛋白游離分率須分開。無尿或缺少血側載體時不可套用此式 |
| J.1 [理想氣源的供應上限](../examples/formal/source-capacity.json)，可用壓頭 H ≥ 0（mmHg），線性壓降係數 r > 0、二次阻力係數 k ≥ 0，分別以 mmHg/(L/min)、mmHg/(L/min)² 表示 | 流量上限 q = 2H/(r + D)，以 L STPD/min 表示。呼叫端須核對 D = √(r² + 4kH)，才能用 H = rq + kq²。零壓頭時 q = 0，k = 0 時 q = H/r | 匯出式只要求 D > 0，未輸入 k。實送流量 x 會受需求與可用存量限制，0 ≤ x ≤ q，故 rx + kx² ≤ H。此式限於合成氣源，未校準實機 |
| J.11 [合成混合氣的氧量餘差](../examples/formal/source-margin.json)，兩個標示端實送 x、y，空氣 A、直接氧量 F、另加蒸氣 E，皆為非負 mL STPD。空氣氧分率 f ∈ [0,1]，比較基準 θ ∈ (0,1] | T = x + y + A + F + E，實際餘量 G = x + s(y − x) + F + fA − θT。T > 0 時，G ≥ 0 等價於本筆混合氣的氧分率至少為 θ。T = 0 時分率無定義 | 匯出式允許 s ∈ [0,1]。若代表兩種離散物種映射，呼叫端只接受 s = 0 或 1。x、y 為供應與存量限制後的實送量。此式未描述下游儲氣或人體吸入 |
| S5 [兩時點平均動脈壓差](../examples/formal/shock-pressure-pair.json)，在事先指定的兩個時點，以相同方向計算兩組的有號壓差 a、v（mmHg） | common = abs(a + v)，contrast = abs(a − v)。worst = (common + contrast) / 2 = max(abs(a), abs(v))。兩刻都符合預設容差 ε ≥ 0，等價於 worst ≤ ε | 沿用 O5 的實數恆等式。S5 的輸入和輸出均為 mmHg，O5 為 mL，兩者的模型摘要不同。這個比較不涵蓋整段時間，也無法由此推論灌流或病因 |
| M9 [有限氣室與單一檢體接觸](../examples/formal/heme-contact.json)，步首血中 CO 總量 T、氣室 CO 量 G 均按每 L 全血的 mmol 計。血相溶解容量 B、氣室容量 K 皆為正，接觸量 λ 非負，單位 mmol/(L·mmHg) | 令 α = λ/(K + λ)。將 T + αG 與 B + αK 作為 M8 的有效總量與容量，求步末血側游離 CO 分壓 p（mmHg）。M9 的有號入血量 J = α(G − Kp)，單位 mmol/L | 血中末量為 Bp 加上 M8 的結合量，實際氣室末量 G′ = (1 − α)G + αKp。兩者分別為 T + J、G − J。只有末壓差 G′/K − p 非零，才能用 J 除以此壓差反推 λ |
| M10 [血基質競爭結合的局部響應](../examples/formal/heme-sensitivity.json)，取同一 M8 根 x、有效游離量 F = Q − x、空位 U = A − x（mmol/L）及 g ≥ 0（L/mmol） | 固定 M9 有效總量 Q 和可用位點 A，L = x / [1 + g(F + U)]（mmol/L）。g > 0 時 L 表示 x 對 log(g/g₀) 的局部響應，g₀ 為同單位正參考值 | 呼叫端須核對 x = gFU，才能使用 0 ≤ L ≤ min(x,F,U)。F 包含有效氣室項。g = 0 時 L 以連續延拓取零，不能取零的對數，此時 x 對 g 的右導數仍可非零 |
| M11 [輸運後的 CO 重分配](../examples/formal/heme-redistribution.json)，反應前已結合 CO 量 B、溶解 CO 量 F、未被 CO 占用的可用位點 U，以及反應後的空位 U′ 都按每 L 全血的 mmol 計。條件係數 g ≥ 0（L/mmol） | 令 Q = B + F、A = B + U，從同一平衡狀態的 M8 可行根 x 求 U′ = A − x。淨結合量 δ = (gFU − B) / [1 + g(F + U′)]。g = 0 時 δ = −B | 僅作池內重分配。B、F、U 分別變為 B + δ、F − δ、U − δ。須先核對末空位，才有 −B ≤ δ ≤ min(F,U)。例如 B = 0、F = 1、U = 3、g = 1，誤傳 U′ = 0 會得 δ = 3/2，超過溶解庫 |
| M12 [單一血批與有限氣室](../examples/formal/heme-perfusion.json)，分流前血量 V（L）、旁路比例 s ∈ [0,1]。入口結合與溶解 CO 濃度為 B、F，接觸支出口為 x、d，均為 mmol/L | 只有 v = V(1 − s) 通過接觸支。整批淨入血量 J = v(x − B) + v(d − F)，單位 mmol。旁路保留原組成。零流或全旁路直接取 J = 0，無需出口樣本 | v > 0 時，以氣室初量 G（mmol）、容量 K 與整步接觸量 D（mmol/mmHg）各除以 v 代入 M9，再乘 v 得 J。核對 −v(B + F) ≤ J ≤ G、氣室末量 G − J。對同單位的 K、D 可沿用 A4 的實數式 KD/(K + D) |
| M13 [輸運後的接收池結算](../examples/formal/heme-settlement.json)，T 是已含泵入量 P 的動脈庫，M 是同一批接觸後混回旁路的實量。三者皆為非負 mmol | 候選餘量 R = T + M − P。與 [M5](../examples/formal/atp-recovery.json) 的 Lean 匯出逐字相同，M、P、T 依序對應 glycolytic、hydrolysis、oxidative。只重用有號等式 | 若開步量 Q、排出量 L 滿足 T = Q + P − L，則 R ≥ 0 等價於 L ≤ Q + M。任一形態的候選量為負就拒絕整步。不得截斷成零或重計氣室交換 |
| M14 [暫態氮平衡](../examples/formal/nitrogen-balance.json)，B、A 為期初和期末氮量，E 為實際呼出的氮量，單位均為 mL STPD。假設氮無其他去向，入口氮分率 f 固定 | 由 B + Vf = E + A 反推吸入乾氣總量 V = (E + A − B)/f。須滿足 0 < f ≤ 1、E + A ≥ B。只有 A = B 時才可直接使用 E/f | f = 0 時仍可正向計算。若 B = E + A，單靠氮平衡無法辨識 V，否則無解。f 很小時以未除以 f 的收支式核對實際進出量。分段改變組成時應逐段累計 Vᵢ fᵢ |
| M15 [同一氧張力下三種可溶血紅素的總氧量](../examples/formal/variant-oxygen.json)，HbA、HbF、未聚合 HbS 的功能容量 A、F、S 各以 mL O₂ STPD 計，a、f、s 為同一 P（mmHg）下的飽和分率 | Q = αVP + Aa + Ff + Ss。V 為血液體積（mL），α 為每 mL 血液每 mmHg 的溶解氧量。兩者皆正，溶解氧只計一次，故 αVP ≤ Q ≤ αVP + A + F + S | S = 0 時重用 H3 的雙材料加權。若容量全為零，Q = αVP，功能飽和度無定義。呼叫端須確認三個分率來自同一 P，公式本身無法判定材料曲線 |
| T3 [同一純態端胺的雙溫校準](../examples/formal/thermal-carbamate.json)，H = 10^(9 − 細胞 pH)（nmol/L 細胞水），D 為同相溶解 CO₂（mmol/L）。中性、質子化與 carbamate 分率 z、a、c 合計為 1 | 在同一配位端點，Kc = Hc/(Dz)，r = Kc₂/Kc₁。兩溫 H、D、c、z 皆正，且各溫 c + z ≤ 1。分別對 H 或 D 做相同比例的單位換算不改變 r。互換兩溫得到 1/r | 若溫差不為零，log₁₀Kc 的溫度斜率為 ln(r)/[ln(10)(T₂ − T₁)]。D = c = 0 無法識別 Kc，D = 0 且 c > 0 則矛盾。反推 Ka = Hz/a 另需 a > 0。另一個獨立質子位點的占有率 0 < u < 1，Kb = H(1 − u)/u |

T3 的[合成選測](../tests/test_physiology_exports.py)分開校準氧合和去氧製備。27 與 37 °C 的 (H,D) 依序為 (40,1)、(80,2)。氧合端 c 都是 1/4，z 卻從 1/2 變為 1/4，Kc 因而從 20 變成 40。去氧端 Kc 從 80 變成 40。兩端等權混合後，交換其中一溫的端點標籤不會改變混合讀值，卻會改變各自的斜率。兩份混合血氣讀值不足以代替獨立純態校準。32 °C 的檢查只驗證已指定的指數模型，未使用人體資料。

M15 的[合成選測](../tests/test_physiology_exports.py)以三個人工配分函數 Z = (1 + P/(br))⁴，在 P = 40 取到 a = 1/4、f = 1/2、s = 3/4。每型各 1 g，容量依序為 1、5/4、3/2 mL O₂，結合量共 2 mL，容量加權飽和度為 8/15，按等質量平均卻得到 1/2。另兩組容量 (1,2,1) 和 (2,0,2) 在該點都有相同總容量與結合量。固定這三條曲線且已知總容量時，[量測設計](measurement-design.md)確認再取 P = 80 可區別兩組並還原 HbF 容量，重複原點則無法區別。此例未校準臨床曲線，也未模擬 HbS 聚合、CO 親和力或動態酸鹼反應。

M14 的[合成選測](../tests/test_physiology_exports.py)將四種乾氣視為均勻混合。步初乾氣總量 D = 4，等量流入、流出 V = 4 ln(2)，排出的舊氣量 x = D(1 − exp(−V/D)) = 2。取 B = 2、f = 1/4，則 A = 3/2、E = 1/2 + ln(2)。忽略庫存變化會多報 2 mL。此處的 Haldane 轉換只檢查乾氣氮收支，未涵蓋氮溶解、多區交換或血液氧合對二氧化碳攜帶的影響。

M13 的[合成反例](../tests/test_physiology_exports.py)以精確分數核對一次三池 RK4 輸運。各階段皆非負，P = 152/1920、T = 117/1920 mmol。沿用 M9 和 M12，接觸後 M = 32/1920 mmol，氣室取得 120/1920 mmol，合計守恆。動脈庫卻只剩 −3/1920 mmol，因為本步已排走 35/1920 mmol。此項檢查只判斷單步替換能否成立，未驗證積分收斂。

M12 的[合成選測](../tests/test_physiology_exports.py)取 V = 2、s = 1/2、B = F = 0、x = d = 1。氣室初量 G = 5、K = D = 1，末血側分壓 1 mmHg，末氣側分壓 3 mmHg。只有 1 L 接觸，淨入血 2 mmol，誤用整批血量會得到 4 mmol。另一例 B = 0、F = 2、x = d = 1，結合增加與溶解減少相抵，淨交換為零。此式核對單批收支，出口須由同一接觸條件求得。它未驗證跨步輸運或臨床效度。

M11 的[合成選測](../tests/test_physiology_exports.py)對照 M8 正根與 M10 的局部響應。取 Q = A = 2、g = 1，三池的 B 分別為 0、1、2，最後結合量皆為 1，淨變化依序為 +1、0、−1 mmol/L。即使三池等體積而總變化相消，各池仍須逐筆入帳。每池用輸運後的體積 V（L）乘 δ 換成 mmol，再除以正的位點換算係數（mmol/g），得到 COHb 的克當量變化。功能性 Hb 同量反向變化，總 Hb 保持不變。此反應步不含外部氣體交換。

M10 的[合成選測](../tests/test_physiology_exports.py)用 M8 正根的符號微分和兩個親和係數下的有限差式交叉核對，包含兩庫接近耗盡的情形。固定酸鹼條件、二氧化碳張力及材料參數，只改變正氧張力 P。若條件飽和度 S 對 log(P/P₀) 的斜率 s 非負，結合氧 US 的相應斜率 (U − L)s + SL 也非負。這項條件式只檢查單一方向，無法保證多變量聯立解的唯一性或數值收斂。

M9 的[合成選測](../tests/test_physiology_exports.py)固定體積、氧張力、二氧化碳張力及酸鹼條件，僅封閉 CO 收支。取正規化的 B = K = λ = 1、可用位點 A = 2、親和比乘條件氧合程度再除以氧張力為 1。步首 (T, G) 為 (0, 5) 或 (5/2, 0) 時，兩者的步末結合量與 p 都為 1，入血量卻分別為 2、−1/2。M8 的有效氣室項 αKp 都是 1/2，實際氣室末量分別為 3、1/2。僅憑步末結合量無法判定轉移方向。此式未聯立氧、碳與電荷收支，亦未模擬呼吸輸運。

S5 的[合成選測](../tests/test_physiology_exports.py)逐字核對兩份 Lean 匯出，並分別檢查單位。若兩組的平均動脈壓依序為 (84, 76) 與 (80, 80) mmHg，兩刻有號壓差的平均為零，但兩刻的絕對壓差都是 4 mmHg。設定 3 mmHg 容差時，僅比較平均值會誤判為符合條件。

J.11 的[合成選測](../tests/test_physiology_exports.py)取 y = min(y₀, x(1 − θ)/θ)，使標示餘量 x − θ(x + y) 非負，並保留未用的供應量。令 x = 2、y = 1、θ = 2/3，其餘量為零時，標示餘量為零。若 s = 1，實際餘量為 −1 mL。即使 s = 0，另加 1 mL 蒸氣也會使實際餘量成為 −2/3 mL。這兩個反例只核對合成物種與體積收支。

J.1 的[合成選測](../tests/test_physiology_exports.py)取 H = 8、r = 2、k = 1。若誤傳 D = 2，所得 q = 4 會超出壓頭預算。正根 D = 6 對應 q = 2 L STPD/min，3 秒最多送出 100 mL STPD。若存量充足但只需 50 mL，實送流量為 1 L STPD/min，壓降只有 3 mmHg。以此實送量當作上限回推壓降係數會得到錯誤的校準條件。

R10 的[合成選測](../tests/test_physiology_exports.py)沿用 L4，分泌後以 B − J、H + J 作為兩側庫存。當 H = B = 1 μmol、J = 1/2 μmol，P = 1 mL、W = p = u = 1/2 mL，淨被動轉移為 −1/2 μmol，恰好抵銷分泌。即使尿排量等於濾過量，也無法認定分泌量為零。此式僅核對單步收支，未推算尿液酸鹼度或人體清除率。

E5 的[合成選測](../tests/test_physiology_exports.py)沿用 S3 的競爭出口公式，逐次處理母體、第一中間體及第二中間體。母體每單位攜帶兩個追蹤單元，產生 H 時各有一個進入第一中間體和累計產物。J 轉入第二中間體，兩種中間體的其餘流出計入累計產物。另一路離開的完整母體仍按兩個單元記帳。這項收支只追蹤指定結構單元，未核對全部原子、電荷、溫度或 pH 對速率的影響。

E4 的[合成選測](../tests/test_physiology_exports.py)使用步前游離抑制劑濃度 Iu，與步末濃度及總濃度分開。給定體積 C > 0、正質量濃度 Km、母藥游離分率 f 及與 Iu 同單位的正競爭常數 Ki，取 L = Km × C + fA、J = Km × C × Iu/Ki。當 Iu = Ki，表觀 Km 加倍。取 A = G = Km × C = 1 mg、f = 1，移除量由 1/3 mg 降為 1/4 mg，未減半。Iu 與 Ki 同乘任意正數都不影響 J。[nsforge design](measurement-design.md) 以正值比例核對此限制，若另知 Iu 才可從該比例反推 Ki。單步差額無法預測跨步累積、酵素誘導或臨床交互作用。

E.11 的[合成選測](../tests/test_physiology_exports.py)沿用 M2 與 E.8 的無因次比例，核對固相、溶解量及出口量之和為 A。當 A = 3H 且 d = h = 1，固相增量為 H/3，期末溶解量與出口量各為 4H/3。只有 E > 0 且 0 ≤ P < E 時才能用 P(1 + d)/(E − P) 反推 h。E = 0 時任何有限 h 都給出零增量。這是理想水性探針的離線模型，混合液 pH、溫度、溶解度及速率都需外給，無法判定製劑相容性、再溶解或堵塞。

E.8 的[合成選測](../tests/test_physiology_exports.py)沿用 P4 的抽取比例核對理想出口量。若實作把非負估計量限制在 A + I 以內，應以實際入帳的出口量更新管存與差額。逐步累加的差額等於最初管存減去最後管存。比較濃度時，命令與實送兩組須沿用同一動力學及時間格，目標讀值另列。目標為零時不可用它作相對誤差的分母。此式未驗證控制器、濃度積分或個人用藥。

A4 的[合成選測](../tests/test_physiology_exports.py)沿用 M2 的代數形式驗算兩側上界。只有 f、D、B 都為正時才可取阻力倒數。單側閉合時 K = 0，若兩側都閉合，呼叫端直接回傳零。若把正分母 D + B 強制提高至下限 ε，當 0 < D + B < ε 且 K > 0，所得值只剩原值的 (D + B) / ε。取 D = B = 10⁻⁹、f = 1、ε = 10⁻⁸，正確的 K 為 5 × 10⁻¹⁰，套用下限後只剩 10⁻¹⁰。此例核對精確有理數，未評估浮點誤差或人體參數。

M8 的匯出前提只限制 discroot ≥ 1，等價驗收並未證明輸入為正確的 D。[合成反例](../tests/test_physiology_exports.py)取 T = A = 1、g = 1。若傳入 1，雖然輸出 x = 1/2 仍在庫存範圍內，卻不滿足 x = g(T − x)(A − x)。測例另以正根對照 C6 的變數代換，分開核對氣室、溶解與結合 CO，並以 M6 的兩個異常位點權重都設為零核對氧合占用量。這個平衡模型固定 pH、二氧化碳張力與溫度，未涵蓋肺部交換或人體動力學。

M7 的[合成選測](../tests/test_physiology_exports.py)分別核對氧化與還原量的供體上限，再將更新後的位點量與 M6 的插值權重對照。例如 COHb 占一半、MetHb 占四分之一，氧化與還原率均為每秒 1，步長 2 秒。M1 在非 COHb 中得到 1/2，M7 在全部 Hb 中得到 1/4。若誤用全部 Hb 的 1/4 作 M1 初值並直接採用輸出，會得到 9/20。若對 M7 結果重複乘以非 COHb 比例，則會低估為 1/8。

M6 的[合成選測](../tests/test_physiology_exports.py)沿用 H3 的加權平均算法，依血基質位點分率計算。c + m = 0 時直接取 Y = S。N = 0 或 r = 0 時，無法從占用量回算功能性氧飽和度。若多份樣本共用固定 u、v，且各有 S、c、m 與 Y，可把 Y − rS 作為讀值，交由 [nsforge design](measurement-design.md) 核對可辨識性。兩份樣本的 (c,m) 成比例時，線性反解缺少獨立資訊。測例加入一份比例不同的樣本後才還原兩個合成權重。這些權重未經臨床校準。

C11 的[合成選測](../tests/test_physiology_exports.py)將 C10 的蛋白與檸檬酸鹽位點濃度乘以供體體積換成 mmol，鈣、鎂分別代入 C11。兩種金屬共用同一組抽取分率，這是額外的模型假設。測例沿用 W2 的區域份額與 C4 的固定價態，核對兩池位點上限、各區合計轉移量，以及兩路分率不同時的部分電荷變化。這裡只計鈣、鎂與檸檬酸鹽，無法判定整條微血管路徑是否電中性。

R9 的[合成選測](../tests/test_physiology_exports.py)以 U、A、B 表示同一步 Cit³⁻、CaCit⁻、MgCit⁻ 的濾過量。須先滿足 0 ≤ T − P ≤ U。MgCit⁻ 排出量 b 的可行區間為 max(0, P − A) ≤ b ≤ min(P, B)，CaCit⁻ 排出量為 P − b。區間為空代表收支不符，兩端相等時才有唯一拆分。例如，濾過量依序是 2、3、2 mmol，T = 5、S = 7 mmol 時，兩種複合物的排出量可以是 3、1 或 2、2 mmol。兩種拆分共用同一筆配對總量，不能重複動用各自的上限。

C10 的[合成選測](../tests/test_physiology_exports.py)對蛋白和檸檬酸鹽各呼叫一次同一公式，兩池共用游離鈣、鎂濃度，各有自己的位點總量與解離常數。沒有鎂時，檸檬酸鹽的空位量與 C5 一致。若已知的是兩種金屬的總濃度，須另解兩個收支方程。每種金屬的殘差為游離濃度加上兩池結合濃度，再減去給定總濃度。測例以精確有理數核對兩種游離濃度的絕對誤差之和不超過兩個殘差的絕對值之和。這項檢查無法保證數值求解收斂，也未校準人體的解離常數。

N5 的[合成選測](../tests/test_physiology_exports.py)先以 entry = k × opening 更新 N1，再用新慢態求電位移。測例另取 h(V) = 1 / (1 + exp((V − Vhalf) / slope))，slope > 0，計算快通道相對可用率 q = h(Vrest + shift) / h(Vrest)。激動劑洗出後，電位可回到基線且 q = 1，慢態仍讓 q × (1 − slow) 低於 1。快通道曲線未納入 N5 匯出式，這組合成數值無法預測人體肌力。

R8 的[合成選測](../tests/test_physiology_exports.py)將 μmol 和 mL 換成 mmol 和 L，沿用 P4 抽取游離母藥、R1 計算尿排量，再換回 μmol 核對收支。當 M > 0，比較 W 與 f × (1 − r) × F 即可判斷血漿總濃度的方向。尿水量大於此值時，即使母藥減少，濃度仍會升高。兩者相等時濃度不變，小於此值時濃度下降。此判準只適用於這個濾過子步。

C9 是教學用的鬆弛近似。可沿用[組織水交換](../examples/graph/tissue-water.jsonl)的 α = dt / (τ + dt)，轉運時間常數 τ 需另給。[合成選測](../tests/test_physiology_exports.py)核對供體上限、各離子總量、兩側各自的鉀氯量差，以及交換內外與體積後的反向轉運。固定體積的測例中，驅力 D 不跨過平衡。若接著移水，先將兩側理想滲透粒子量分別調整 −2 × transfer 與 +2 × transfer（mOsm），再用新體積重算權重與驅力。跨水步時不保證驅力持續減小。

R7 的[合成選測](../tests/test_physiology_exports.py) 先區分未回收的 KCl 和 NaCl。遠端交換取請求量、剩餘 NaCl、未濾過血漿能提供的鉀和扣除本步全部濾過鉀後的剩餘鉀庫四者中的最小值。若初始鉀庫為 M、全部濾過鉀為 L、未回收鉀為 U（0 ≤ U ≤ L ≤ M），則剩餘鉀庫為 M − L。已回收的 L − U 在同一步不能再用於分泌。每增加 1 mmol 鉀便減少 1 mmol 鈉。這些供體限制需由外部提供，匯出式只依已接受的排出量核對離子收支，未模擬轉運蛋白或腎臟調節。

R6 的 [合成選測](../tests/test_physiology_exports.py) 先將濾過需求和供應上限統一為單步 mL，借用 O2 的最小值恆等式，另取 mismatch 為兩者差的絕對值。所得實際濾過量再送入 R1 水量回收式。此處只重用 O2 的代數，未使用氧流率或假設固定的正常濾過分率。

P6 依 H₃PO₄、H₂PO₄⁻、HPO₄²⁻、PO₄³⁻ 的相對含量，對 0、1、2、3 取加權平均得到 z。化學次序為 K₁、K₂、K₃，Lean 匯出最後三個參數依序為 kone、kthree、ktwo。[合成選測](../tests/test_physiology_exports.py) 從相鄰物種的解離比 Kᵢ / h 逐級重建四個分率，核對分率總和、不同 h 下的平均電荷方向和 P2 輸入的正負電荷差。

C8 的[合成選測](../tests/test_physiology_exports.py) 依 [Siggaard-Andersen 的 Van Slyke 方程](https://siggaard-andersen.dk/OsaTextbook.htm#VSEqn) 取 cell = 21、reference = 24.5、beta = 7.7（mmol/L），slope = 2.3、ratio = 0.57、phref = 7.40。全血取 fraction = 1，標準量取 0.33，兩處 h 都須替換。零分率只作代數端點。原始輸入未固定常數，也未包含完全氧合修正。這些檢查未驗證檢體重建或臨床效度。

C7 在步初血量 V > 0、實際抽取量 D ∈ [0,V] 時用 kept = 1 − D/V。若 V = 0，僅允許 opening、earlier、D 都為零，取 kept = 1。每列結算後將原始來源與前期流入各乘 kept，再把 fresh 併入下一列的 earlier。本列新量只受後續抽取影響。相間轉移和反應另行入帳。

[跨步與次序驗算](../tests/test_physiology_exports.py) 以 P4 核對累積移出，以 P5 核對先後差異。起始 3 L 含 6 mmol，抽取 2 L 後再加入 1 L 含 4 mmol，留存 6 mmol。若先流入再混勻，抽出同樣 2 L 後只剩 5 mmol。兩者總帳都閉合，仍需核對時間順序。

W4 每升全血的參考血漿水 p 和細胞水 r 皆正，water = p + r。入口 prior 與出口 trial 使用同一座標。對座標 x，血漿水為 p × (1 − xr / water)，細胞水為 r × (1 + xp / water)。兩端水量都須為正。plasma 和 cell 是出口兩相水量各除以自己的參考水量。inside 和 outside 分別以每升細胞水及每升血漿水的 mOsm 計。pool = r × cell × inside + p × plasma × outside，以每升全血的 mOsm 計。

[回歸測例](../tests/test_physiology_exports.py) 將 [W1 的水轉移量](../examples/graph/tissue-water.jsonl) 由 mL 換回 L 再建構 W4 出口，檢查零接觸、雙向轉移和理想等滲端點。有限接觸時 alpha = t / (t + tau)，其中 t ≥ 0、tau > 0，皆用秒。

[熱帳選測](../tests/test_physiology_exports.py) 用同一組回流和抽取量，在兩個溫度基準下檢查期末焓等於期初焓加 net 與 other。抽取和回流量不相等時，單獨的 net 隨基準改變，核心溫差仍相同。

[順序差案例](../tests/test_physiology_exports.py) 採期初體積 3 L、濃度 2 mmol/L，流入 1 L 後抽出 2 L。入口濃度依序為 0、2 和 4 mmol/L 時，差額分別為 −1、0 和 1 mmol。P4 的共同血漿分率假設不會自動決定 P5 的取樣時序。

O5 的呼叫端要取 `common = abs(a + v)`、`contrast = abs(a - v)` 才能把 worst 解讀為兩庫絕對誤差的最大值。[合成案例](../tests/test_physiology_exports.py) 中，兩庫分別多出和少了 3 mL STPD，合計為零，最大單庫誤差仍為 3 mL STPD。這個指標無法單獨定位哪條路由出錯。

O4 逐區以同段體積記帳。若上游為 O2 的速率，先按相同區域和時段積分。M5 的回補量以 mmol ATP 計，沒有經驗證的轉換關係時，不可直接從氧欠量扣除。

[合成反例](../tests/test_physiology_exports.py) 令一區需求為 3、供應為 1，若誤填 mismatch = 0，公式會回傳 2，超過可用供應。正確設定差距後，該區只攝取 1。若另一區需求為 1、供應為 3，兩區個別攝取合計 2，先合併計算卻得 4，因而高估 2 mL STPD/s。

H6 和 V6 的等價參考式來自原定義，驗收只檢查代數和零點。流率轉為 D3 的位移前還需依相同時鐘積分，壓差或瞬時流率均不能直接填入體積欄位。

C5 與 R2 都以總量減去已分配量。C5 的 Lean 參數順序為 paired、total，對應 R2 的第二、第一參數。C5 的濃度須按實際轉移體積換算為物質量後，才可與 R5 的排泄量對照。

M3 和 P3 皆用 mg 計藥量，但前者容量用 mL，後者用 L。H5、X1、W3 分別重用 C2、M2、N1 的 Lean 定義。下游仍需核對各題的參數、單位及輸出名稱。

H4 和 K1 共用相同實數模型與單位，但 H4 的 mg 代表水量，K1 的 mg 代表藥量。兩題的 `formal.model_sha256` 相同，交接須再核對 `input_digest` 及物質名稱。

G3 與 L3、N3 共用 Lean 定義，但 G3 的兩個輸入是配分權重。C3 與 C2 共用隱式步進，分別以 µmol/L 和 mmol/L 記錄不同物質的濃度。重用實數證明時須分開檢查物理意義和單位。

A3 與 K1、M2 共用 Lean 定義。F3 與 D2、P2、N2、S3 共用另一份。A3 和 F3 都輸出 mL，但前者記標準乾氣量，後者記液態水體積，須分開核對。此處只檢查集總模型的單步代數，沒有實機流量、濃度或濕度校準。

N3 與 L3 的 Lean 定義相同，但 N3 採 nmol/L、L3 採 µmol/L，且抑制常數和解離常數的用途不同。S3 和 N2 的 Lean 定義也一致，兩者分別輸出 nmol 和 µmol。重用證明時保留各自的變數定義與模型摘要。

K1 和 M2 共用同一 Lean 定義。M2 的 load 和 drive 都以 mg 計，K1 則已正規化。N2 和 D2 也共用 Lean 定義，但 N2 的分母是權重，D2 的分母是 Hb 質量。K1 與 N2 的原始式均允許任意正分母基值，呼叫端需明示上述特例。L4 的隱式更新同時考慮兩側轉移後的存量，兩側須使用同一筆有號轉移量。

G2 與 P3 共用 `uptake = contact × (blood × capacity − tissue × parcel) / (capacity + contact × parcel)`。從通過的血液扣除 uptake，向組織加入同一量。沒有血液通過時須同時令 parcel 和 blood 為零。兩題的實數式及 Lean 定義逐字相同，模型的輸入單位不同。交接時分別保留 `input_digest` 與 `formal.model_sha256`。

D2 的 `amount, base, extra` 和 P2 的 `available, final, outflow` 共用逐字相同的 Lean 定義。下游必須核對兩者各自的單位及模型摘要。L3 可將同一比例式的三個位置依序代入 `kd, kd, free`。L3 自己的 Lean 匯出依序接收 `free, kd`，分率無量綱。

E1 與 V1 的 Lean 定義相同，事件每秒和呼吸每分鐘的語意及時間單位須分別核對。M1、P1 和 N1 共用同一實數模型。P1 的 JSON 保留通用方程及前提，並未強制固定初值和進入率。呼叫端必須明示上述兩個代入值才能使用保存期特例。[回歸測例](../tests/test_physiology_exports.py) 對照匯出並驗算代入式。

V2 的份額和 L1 的肺區開放比例共用完全相同的 `formal.model_sha256` 與 Lean 定義。兩者的問題、驗收條件及觀測量仍不同，交接時須另保留各自的 `input_digest`。

R1 的 `filtered`、`fraction`、`excreted` 依序對應 D1 和 H2 的 `available`、`fraction`、`retained`，以及 S2 的 `baseline`、`fraction`、`resistance`。V2 的容積式也可代入 `available`、`fraction`、`upper`。R3、R5 共用 R1 的溶質模型摘要，三題以輸入摘要區分。選測逐字比對八份 `formal.lean`，供下游共用按比例扣減的實數命題。流率、體積、物質量、阻力與胰島素效價各有獨立模型摘要，不能直接混算。

N1 保留輸出同時出現在兩邊的原始方程。SymPy 路徑在代換後檢查右側自由符號。若左側只有未知數，右側仍含同一符號，就交給求解器隔離未知數。[回歸測例](../tests/test_implicit_target.py) 檢查求解來源、等價、邊界和參數順序。這類隱式定義若沒有單一明確候選式，保留未決，避免任選分支。僅找到一個候選仍需檢查定義域和唯一性。

### 同一空位下的配體競爭

用 `nsforge derive < examples/formal/binding-vacancy.json` 求[步末空位](../examples/formal/binding-vacancy.json)。期初空位 F 和各占有 Bᵢ 皆非負，F + ΣBᵢ = 1。一步 h 秒內固定非負游離濃度，令 rᵢ = Cᵢ/Kdᵢ（同單位，Kdᵢ > 0），zᵢ = h·koffᵢ ≥ 0，aᵢ = zᵢ/(1+zᵢ)。由呼叫端提供 opening = F、released = ΣaᵢBᵢ、weight = Σaᵢrᵢ。解得 F′ = (F + released)/(1 + weight)。各 Bᵢ′ = Bᵢ − aᵢBᵢ + aᵢrᵢF′。後兩項合計為淨變化，不能據以推算實測單向通量或扣減配體庫。

用 `uv run --locked --extra inference nsforge infer < examples/infer/dual-binding.json` 以[雙配體原式](../examples/infer/dual-binding.json)核對。h = 1/4 秒、koff = (1,4) 每秒、r = (1,1)，從 (F,B₁,B₂) = (1/2,1/2,0) 得 (6/17,8/17,3/17)。若錯用期初空位，(1/4,1/2,1/4) 仍守恆，卻違反 Bᵢ′ − Bᵢ = zᵢ(rᵢF′ − Bᵢ′)。[合成選測](../tests/test_binding_vacancy.py)另將兩者各自放到起初全空的單配體系統，第一步占有分別為 1/6 與 1/3，平衡占有都為 1/2。平衡讀值無法辨識解離速率。

#### 已知總占有率能推知訊號嗎？

用 `uv run --locked --extra inference nsforge infer < examples/infer/competitive-signal.json` 重播[合成競爭案例](../examples/infer/competitive-signal.json)。沿用 h = 1/4 秒與 r = (1,1)，兩者解離率都設為每秒 4，效能分別為 1、0。期初占有 x + y = 1/2，步末占有 u + v 必為 5/8，訊號 u 是否等於 7/16 仍未定。補測 x = 1/2 時得到支持，x = 0 時 u = 3/16，x = 3/4 則與期初總量矛盾。

令 T 為總占有率，E 為效能加權占有率。本例每一步有 4T′ = T + 2，配比差 2E − T 每步減半，兩組訊號差從 1/4 降至第二步的 1/8。[異速對照](../tests/test_competitive_signal.py)改回上例的解離率後，兩組步末總量分別為 11/17 和 19/34，僅知期初總量已無法預測步末總量。這裡只檢驗固定外給游離濃度下的單一互斥位點，沒有推算下游受體反應。

### 複合物減少時，能判斷淨包合方向嗎？

用 `uv run --locked --extra inference nsforge infer < examples/infer/capture-clearance.json` 重播[封閉檢體](../examples/infer/capture-clearance.json)。一對一包合 A + B ⇌ AB，兩次平衡之間只清除游離 A、游離 B 與 AB，各清除量 a、b、c 都在 0 至 2/5 µmol。兩藥總量各從 2 降至 105/64 µmol，AB 從 1 降至 49/64 µmol。清除後重新平衡的淨包合量 n = c − 15/64 µmol，端點只把 n 限在 [−15/64, 8/64] µmol。

補測 c = 17/64 或 6/64 µmol，分別得到淨包合 2/64 或淨解離 9/64 µmol。c = 15/64 µmol 時 n = 0，c = 24/64 µmol 則超過各藥總損失。線性推論只處理給定端點的守恆。[分數選測](../tests/test_capture_clearance.py)另驗平衡、清除分率和尺度。以物質量計，游離量乘積等於 V·Kd 乘 AB 量，本例 V·Kd = 1 µmol。未估計微觀反應速率。

### 平均值相同，呼吸拮抗輸入就對齊了嗎？

用 `uv run --locked --extra inference nsforge infer < examples/infer/respiratory-shift.json` 重播[兩個等長合成時窗](../examples/infer/respiratory-shift.json)。x、y 為各窗效應室濃度除以 C50，a、b 為外給游離拮抗劑濃度除以 Ki，皆無因次。已知 x+y = 17 且位移後的輸入 x/(1+a) = y/(1+b) = 1，仍無法判定 a > b。補測 x = 16、1、17/2 時依序得到 a > b、a < b、a = b。x = 17 則要求 b = −1，與非負前提矛盾。

[分數選測](../tests/test_respiratory_shift.py)另固定 (x,y) = (16,1)。將 (a,b) = (15,0) 的來源窗對調後，位移後的輸入 q 變為 (16,1/16)，已違反逐窗觀測。單藥未截斷的 Hill 殘餘因子 `1/(1+q^(5/4))` 從 (1/2,1/2) 變成 (1/33,32/33)，平均仍為 1/2。須在 Hill 運算前逐窗核對輸入。這項反例無法推論完整呼吸控制器輸出或人體反應相同。

### 氧攝取達到上限，是否仍有未滿足的需求？

用 `uv run --locked --extra inference nsforge infer < examples/infer/basal-demand.json` 重播[單庫合成例](../examples/infer/basal-demand.json)。以 mL STPD O₂/min 計，基準需求 250 先扣除另行建模的休息肌肉成本 50。令 Q10 = 2、溫度較基準低 10 °C，溫度倍率為 1/2。給定麻醉深度下的剩餘比例 d 在 (0,1]。加入寒顫需求 20 和本步肌肉需求 80 後，總需求 D = (250−50)·d/2 + 20 + 80 = 100 + 100d。

[可提取上限](../examples/formal/bed-uptake.json)與實耗均為 150 時，只能確定 150 ≤ D ≤ 200。若另一獨立窗的需求相同且上限高於 200，補測實耗 150 可排除原窗的缺口，175 或 200 可確認缺口，149 或 201 則與前提矛盾。[分數測例](../tests/test_basal_demand.py)另驗實耗相同時，固定呼吸商下的有氧產熱相同。這無法判定完整熱平衡，也不能分開辨識溫度與深度兩個倍率。

### 等效阻力相同，各床供氧也相同嗎？

用 `uv run --locked --extra inference nsforge infer < examples/infer/parallel-beds.json` 重播[三床並聯例題](../examples/infer/parallel-beds.json)。設腦、冠脈、其餘床的基準分率 f = (1/8, 1/4, 5/8)，張力固定為 1。阻力倍率 r 對應導度 g = f/r，令 G = Σg，分率為 g/G。獨立的等阻條件給出 G = 1，單靠總流量不能推出這項前提。例題中的 (b,k,o) 是三床導度的 8 倍。

固定總流 6 L/min、步初動脈含氧 1/5 mL O₂/mL 血。r = (1,1,1) 或 (1/2,2,1) 的總供氧都是 1200 mL/min，但腦供氧分別為 150 和 300 mL/min。補測 k = 2 支持腦供氧為 150，k = 1 反駁，k = 3 與前提矛盾。[分數對照](../tests/test_parallel_beds.py)另驗所有阻力加倍時分率不變，以及零流時仍可由導度定義分率。供氧分配不代表組織實耗。

### 訓練前的共同縮放檢查

`formal.common_scale` 在所有輸入同乘一個正數的條件下，檢查輸出、代回原式與每個前提的齊次性。乘法加上次數、除法減去次數、`["pow", base, n]` 將次數乘 n，加減要求兩端同次。若無法確認前提在縮放下仍成立就回傳 `unknown`。整份輸入與結果最多接受 256 個待轉換節點。

- PPV 回傳 `invariant`，次數為 0。若有非零可行輸入且可共同縮放，單一輸出不能分辨兩個輸入的絕對尺度。已知獨立絕對壓力或額外界限時要重查。
- `homogeneous` 回報非零次數，並不保證能唯一估計所有參數。這是結構檢查，沒有處理量測噪音、樣本量、固定的外部輸入、可行集非空性或數值條件。結論仍須按模型獨立查證。

### 單室消除與指數函數

用 `nsforge derive < examples/formal/bolus.json` 重播[已知輸入質量的單室案例](../examples/formal/bolus.json)。正的 CL、V、M，時間 t ≥ 0。假設瞬時均勻混合、無背景量、無後續輸入、一階消除。從已積分的質量平衡式 M = C(t) V exp(CL t / V) 隔離濃度，並檢查 C(0) = M/V 與參考式等價。此處未用符號求解器解微分方程。外部驗證應另檢查導數、兩個不同時點的可識別性與有限精度梯度。

一元 `exp(x)` 對應 `["exp", x]` 和 `Real.exp`。不接受屬性存取、任意函式或關鍵字參數。輸入依序為 clearance (L/h)、mass (mg)、time (h)、volume (L)，指數無量綱，輸出 concentration (mg/L)。單位須由呼叫端核對。`common_scale` 並未固定時間與質量，回報 unknown。不能據此推斷能否擬合 CL、V。固定合成輸入用於數學檢查，無個人給藥用途。

### Ordered biexponential decay

Run `nsforge derive < examples/formal/biexponential.json`. The input isolates the
slow amplitude. The solver recovers concentration and checks the initial sum and
the [SSbiexp curve](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/SSbiexp.html)
with α = exp(lrc1) > β = exp(lrc2) > 0, positive amplitudes in mg/L and hours.
The order removes label swapping. Equal rates collapse to one exponential, so
two amplitudes cannot then be recovered separately. This is a macro curve.
It does not derive tissue transfer equations or identify a dose.
See [Kwan et al. (1976)](https://doi.org/10.1007/BF01063617) for the study
behind the R Indometh example. Carry the model hash, units, argument order and
predicates together. The Lean export remains unchecked until independently compiled.
