# NSForge for agents

The development checkout includes one [portable skill](../plugins/nsforge/skills/nsforge/SKILL.md), Codex and Claude Code manifests, a local CLI, and the existing MCP server. The plugin supports [streamed JSONL jobs, compact replies, local history comparisons and two-compartment PK](batch-and-pk.md). It includes offline Lean discovery and an [optional standalone Cortex solver](cas-backends.md). Install the CLI separately for strict verification and other commands. The published 0.4.0 wheel predates this interface.

## Architecture and workflow

**Which tools does the host invoke separately?**

```mermaid
flowchart LR
    N1["Agent"] --> N2["Portable skill"] --> N3["CLI"]
    N1 --> N4["MCP server"]
    N3 --> N5["Local computation"]
    N4 --> N5
    N3 --> N6["design · exact ranges and inverse maps"]
    N1 --> N7["Optional Lean Bridge"]
    N7 --> N8["find_reuse · candidates"]
    N7 --> N9["Local Lean · compare or check"]
```

**How should the host review a batch and handle a proof gap?**

```mermaid
flowchart LR
    N1["Submit JSONL"] --> N2["Read summary"] --> N3["Inspect unresolved rows"]
    N3 -->|Missing data| N4["Request observations"]
    N3 -->|Formal gap| N5{"Reusable result?"}
    N5 -->|Candidates| N6["Compare types and verify scope"]
    N5 -->|Uncovered claim| N7["Plan obligations and retain open guards"]
```

### Example output

Relative clearance resolves to r = q·v. The reference check passes while the Lean export remains unchecked.

![Relative clearance resolves to r = q·v](screenshots/derive.png)

The three bolus rows yield one completed result and two reviews. Exit code 1 signals unresolved rows.

![The three bolus rows yield one completed result and two reviews](screenshots/batch.png)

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

To screen repeated quadratic or linear residuals, use [relation_families](measurement-design.md) with explicit roles and contexts. A match only covers the supplied terms.

Use [`nsforge design`](measurement-design.md) for exact linear or strictly positive monomial identifiability. Save the reconstruction coefficients or an invisible state difference and every smallest candidate set. For actual linear readings with fixed coefficients, `linear_bands` returns feasible endpoint states with sharp rational bounds, an unbounded direction or a conflicting weighted sum. For sums of positive parts with one shared parameter per term, `hinge_sum` computes sharp extrema over a Cartesian product of bounded intervals. Use [`affine_product_sum`](measurement-design.md) for a weighted sum of products of two affine factors sharing the same coordinate within each term. A vertex can give a stricter witness than either boundary. These modes require fixed coefficients. Replay both witnesses on the original terms before reporting a range. For capped transfers over independent initial stocks use `ordered_transfers`. For staged splitting of the remaining flow use `serial_mixture`. Verify the observation is inside the output range before applying a one-variable inverse.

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

## Reuse a workflow for a new domain

Keep the problem file, measurement conditions, counterexamples and acceptance cases with the model that uses them. Pass one JSON object to the installed CLI on stdin. Save the input hash, command, backend versions, assumptions, witnesses and limits with that experiment. A new subject area can reuse the same solver without changing this plugin. When a solver cannot express a problem or returns an incorrect result, reduce it to a small reproducible example before changing the tool.

## Search for prior proofs

For formal review, the host may call [Lean Bridge](https://github.com/u9401066/nsforge-lean4-bridge/blob/main/docs/agent-plugin.md) separately. The [optional Lean check](../plugins/nsforge/skills/nsforge/references/proofs.md#optional-lean-check) gives the exact arguments. Keep the original NSForge derivation and symbolic check intact.

- **Find candidates.** Spell out pulse pressure variation to disambiguate PPV. Bridge's `find_reuse` accepts a concept and a typed signature with renamed variables. Check types, missing assumptions and unparsed headers before pursuing a hit.
- **Confirm direction.** Use `compare_theorems` on `PulseExport.solves_ppv` and `CRB.pulseVariation_bounds`. A projection of the bounds from the solution covers that conclusion under the original premises. For the full solution, verify and export the solution declaration itself.
- **Isolate gaps.** For an uncovered ratio bound, `decompose_obligation` can separate a positive-divisor guard from the cross-multiplied inequalities. Look for reusable leaves before requesting individual Lean checks. Track the remaining IDs and retain each result's scope. A leaf receipt covers only its own conditional proposition. Clinical applicability needs separate evidence.

The [public Lean Bridge catalog](https://github.com/u9401066/nsforge-lean4-bridge/blob/main/docs/proofs.tsv) is a starting point. For reproducible discovery use a locally reviewed checkout pinned to the cited commit. Set CATALOG to its docs/proofs.tsv. Check upstream hypotheses before reusing a declaration.

If the local catalogs and Mathlib leave a mathematical premise unresolved, [Lean Bridge tracks openai/math](https://github.com/u9401066/nsforge-lean4-bridge/blob/main/docs/openai-math.md) as an optional research source. From the Bridge root, explicitly run `python3 scripts/openai_math.py fetch` to cache the pinned metadata outside the checkout. Search manuscript titles and declaration names offline with `python3 scripts/openai_math.py find Crouzeix --limit 3`. The query stays local. Maintainers can compare upstream revisions with `python3 scripts/openai_math.py check` without changing the pin.

Manuscripts and Lean declarations are separate discovery leads. Confirm their relationship and review the relevant upstream file at the recorded commit before passing its local path to `proof-search --source`. Record any unresolved assumptions and require a separate Lean check before claiming verification. NSForge has no runtime dependency on this collection.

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

### Checking a qualified name

<!-- demo -->

Set `MATHLIB` to the local `Mathlib` directory at [revision fc4f59e](https://github.com/leanprover-community/mathlib4/blob/fc4f59e577feb1a4956671bc04ac18aaaf8cd842/Mathlib/Analysis/Real/Sqrt.lean#L377). The [earlier scanner](https://github.com/u9401066/nsforge-mcp/commit/b136e49d81618d1a308fe6949c50d6aaf3a23b6d) missed `Real.sqrt_div` and `Real.sqrt_mul_self` because the file declares short names inside `namespace Real`. Each query now finds two possible declarations. Check the types before reuse.

```sh
printf '%s\n' '{"name":"Real.sqrt_div"}' |
  nsforge proof-search --source "$MATHLIB/Analysis/Real/Sqrt.lean" |
  jq -c '.verification_status,.candidates[]|if type=="object" then
    [.line,.name,.namespace_hint,.match,.namespace_verified] else . end'
```

![The scanner ranks the real square-root lemma above a distinct lemma on nonnegative reals](screenshots/proof-namespace.png)

The columns show the line, written name, inferred namespace, match kind and namespace verification flag. Line 377 assumes a nonnegative numerator in ℝ. Line 90 works in ℝ≥0. Both flags remain false. The [regression cases](../tests/test_proof_search.py) cover ambiguity, comments, nested scopes and priority of full names.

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
- Literal `name` and `goal` take up to 1,024 characters. `name` searches case-insensitive substrings, ranking complete names first. For a qualified name, the scanner also checks short declarations in Lean files. Simple `namespace`, `section` and `end` lines help rank a matching `namespace_hint` ahead of partial names. Other same-name hits appear last as `unqualified_hint`. Both are lexical clues. Confirm the full name with Lean in a trusted checkout. TSV catalogs retain literal matching. `goal` matches the whole conclusion with whitespace ignored between tokens. A repeated placeholder such as `?s` must match the same identifier. Constants, parentheses, operators and operand order matter. Use `limit` from 1 to 50 (default 10). If `truncated`, narrow the source or query.
- Repeat `--source` for up to 16 non-overlapping inputs. A directory searches ordinary `.lean` files recursively, omitting hidden subdirectories and symlinks. Point directly at the dependency source tree when it lives under a hidden build directory. A single `.lean` file is also accepted. UTF-8 files may be up to 8 MiB each. Name searches also accept a TSV with fields `topic`, `module`, `line`, `name`, `status`, `axioms` in this order. Catalog line numbers refer to the original declaration. Catalog status is reported as supplied.
- Save the source revision, query and output for comparison. `input_digest` covers the JSON query. Each coverage digest covers relative filenames and file hashes in deterministic traversal order. Each candidate includes the source hash. For a TSV this identifies the catalog itself.
- The scanner recognizes common `theorem` and `lemma` headers up to 4,096 characters ending at an outer `:=`. It cannot resolve notation, surrounding section assumptions, generated declarations, private visibility, implicit types or semantic equivalence. It does not inspect proof validity. Even a declaration containing `sorry` can appear. Names with unparsed headers remain searchable with null binders and goal. The unparsed count only includes recognized declaration starts.
- A hit requests manual review of the declaration and all premises. A miss yields `no_match_in_scope` or `incomplete` if recognized headers were skipped. Missing, empty or malformed inputs fail with exit 2. In all cases preserve unresolved gaps, check other names and equivalent formulations, and avoid claiming a new result based on this search alone.

## Lean 與數值後端共用的推導結果

用 `nsforge derive < examples/formal/ppv.json` 重播[脈壓變異率](../examples/formal/ppv.json)。CLI 與 MCP 的 `task_run` 共用 `formal`。輸入是兩個同單位脈壓，輸出 ppv 採百分數。範例的等價驗算與原式來自同一定義，只能檢查代數。

- `blocked` 表示未通過符號驗收。`unsupported` 表示無法完整編碼。首版支援單一實數方程、一個目標、整數常數、四則運算、1 到 8 的整數次方（輸入使用 **）、一元 exp 與簡單比較條件。多式、修改分支及未支援語法不移交。
- `unchecked` 附上 `nsforge.real/v1` 前序運算樹、原式代入後的等式與前提，包括原式與結果所有分母非零。依 `arguments` 位置綁定 Lean 的 x0、x1 等實數。每個定義把未使用的參數標為 `_x0` 等，包含無前提的 `True` 與消去後的常數。位置和參數數量保持一致。模型摘要不涵蓋 Lean 原始碼，審閱時須另比對匯出文字。`given` 標記由使用者提供，Lean 未檢查單位。模型摘要採 UTF-8、鍵排序、無多餘空白的 JSON SHA-256，另保留輸入摘要、產生版本與 Lean 原文。摘要只辨識內容。
- 先搜尋現有定理，再核對 `admissible` 下的 `satisfies`，另證需求性質。記錄定理、原始碼、工具鏈及公理。沒有證明唯一解或可識別性時不可推論兩者。禁止直接執行外來字串。
- 數值實作只接受審查過的運算樹、單位與有效範圍。更改參數角色、求值精度或離散方法須另驗。模型參數的校準和外部效度由下游實驗記錄。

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
