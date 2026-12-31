# Find the minimum extra measurements

To check if one instrument could distinguish several predictions on a shared scale, use the `linear_bands` example `examples/design/shared-reading.json`. For each prediction p require r+e ≥ p and r−e ≤ p for one common report r and nonnegative half-width e. Minimize e. At equality overlap remains possible. Record units, temporal support, shared errors and actual device limits separately.

For exact linear rows in consistent units, send `{"variables":["x","y"],"observations":{"total":{"x":"1","y":"1"}},"target":{"x":"1"},"candidates":{"probe":{"y":"1"}}}` to `nsforge design`. Include known equations as named rows in `laws`. Use rational strings and at most eight candidates. Replay each weighted sum against the target. For an invisible difference check that active rows vanish and the target changes by one. Report all smallest plans. State that positivity, noise, cost and data consistency are outside the model.

For products, ratios or rational powers on strictly positive variables, use `design` with `"model":"positive_monomials"`. Rows now encode exponents. Each law has a known positive right-hand side. Reconstruct by multiplying the named observations and law values raised to the returned powers. A log2_ratio witness multiplies each variable by 2 raised to its reported entry and doubles the target while preserving every active row. Stop if sums, zeros or unmodeled bounds matter.

Request `"include_dependencies":true` only to audit redundant channels. Each `dependencies.relations` row must annihilate every input column. Apply its weights to current readings and law values after removing known offsets or factors. Expect a zero weighted sum (`zero_sum`) or a unit product of powers (`unit_product`). Candidates are excluded. Passing these identities cannot rule out common offsets or consistently mislabeled sensors.

For actual interval readings use `nsforge design` with `{"model":"linear_bands","variables":["x","y"],"observations":{"sum":{"x":"1","y":"1"},"second":{"y":"1"}},"intervals":{"sum":["4","6"],"second":["2","2"]},"target":{"x":"1"}}`. Supply at most six variables and eight bands. One endpoint may be `null` per row for a one-sided observation. Omit wholly unobserved rows. Use one variable for a shared bias, and equal endpoints for an exact row. Only fixed rational coefficients are supported. Replay each endpoint's `point` and signed `coefficients`. Distinguish `bounded` from `identified`. For `lower_bounded` or `upper_bounded` keep the certified finite end. For each infinite end replay its `point` and `ray` against every original inequality. For `unbounded` check both rays or the common `invisible_delta`. Full row-space rank alone cannot establish uniqueness. For `inconsistent` check that `zero_sum` cancels every column while its required interval excludes zero. Bounds express feasibility under the stated constraints. No probability model is implied.

For a sum of positive parts over a full product of closed finite intervals, use `hinge_sum` with `variables`, `intervals` and `target`. Each row `[name,a,b]` contributes `max(0,a+b*x_name)`. Submit exact strings in compatible units. Reuse names across time. Check both `lower.witness` and `upper.witness` against all original rows. Minima may lie inside an interval. An identified sum does not imply a unique parameter. Reject feedback-dependent coefficients or coupled domains unless justified separately.

For a sum of products, use `affine_product_sum` with the same full finite box. Each row `[name,w,a,b,c,d]` contributes `w*(a+b*x)*(c+d*x)` for one shared coordinate named by `name`. Normalize weights beforehand for time averages. The solver combines all rows for each coordinate before checking the boundaries and any interior vertex. Replay both reported witnesses. Never split a repeated coordinate or infer constancy from equal endpoints. Cross-coordinate products and extra constraints are outside this model.

Use `ordered_transfers` with independent nonnegative initial `intervals`, 1–128 ordered `moves` of [source, destination, signed fixed request] and a nonnegative `target` row over final stocks. Only positive demand moves stock, capped at the live source. Replay `moved` and `final`. Recheck both initial witnesses against any shared budget before claiming attainability.

Use `serial_mixture` with one variable per residual split, each interval in [0,1], and fixed `target.through` and `target.bypass` values on a common linear scale. Each stage acts on the remaining flow. Only when `inverse.status` is `unique_on_range`, check that the observed value lies inside the reported range and apply `offset + slope * value`. A fixed mixture can leave a hidden fraction unidentified.

**Which input describes the problem?**

```mermaid
flowchart LR
    A["Exact structure"] --> B["Linear rows or positive monomials"]
    C["Measured intervals"] --> D["linear_bands"]
    E["Shared bias"] --> D
    F["Sum of positive parts on a box"] --> G["hinge_sum"]
    H["Paired affine factors on a box"] --> I["affine_product_sum"]
    J["Capped requests on shared stocks"] --> K["ordered_transfers"]
    L["Residual splits"] --> M["serial_mixture"]
```

**When may an agent report a value?**

```mermaid
flowchart LR
    A["Check consistency"] --> B["Replay endpoints"]
    A --> C["Report conflict or invisible direction"]
    B --> D["Report the interval or unique value"]
```
