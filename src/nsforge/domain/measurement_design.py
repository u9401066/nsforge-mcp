"""Exact identifiability and conditional ranges of simple observables.

For linear and positive monomial models, rows act on differences between
two states with the same known offsets.
A target in the row span has a reconstruction certificate. Otherwise a vector
in the null space changes the target without changing any measured value.
"""

import re
from fractions import Fraction
from itertools import combinations, product
from typing import Any

type Vector = tuple[Fraction, ...]
type Rows = dict[str, Vector]
type Basis = dict[int, tuple[Vector, Vector]]


def _name(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch("[a-zA-Z][a-zA-Z0-9_]{0,47}", value):
        raise ValueError("use identifiers of 1 to 48 ASCII letters, digits or underscores")
    return value


def _coefficient(value: object) -> Fraction:
    if not isinstance(value, str) or not re.fullmatch(
        r"-?[0-9]{1,12}(?:\.[0-9]{1,12}|/[1-9][0-9]{0,11})?", value
    ):
        raise ValueError("use exact decimal or rational strings, up to 12 digits per part")
    return Fraction(value)


def _row(raw: object, variables: list[str]) -> Vector:
    if not isinstance(raw, dict) or not raw.keys() <= set(variables):
        raise ValueError("expected a row over declared variables")
    row = tuple(_coefficient(raw.get(v, "0")) for v in variables)
    if not any(row):
        raise ValueError("rows must be nonzero")
    return row


def _rows(raw: object, variables: list[str], limit: int) -> Rows:
    if not isinstance(raw, dict) or len(raw) > limit:
        raise ValueError(f"expected at most {limit} named rows")
    return {_name(k): _row(raw[k], variables) for k in sorted(raw)}


def _subtract(x: Vector, scale: Fraction, y: Vector) -> Vector:
    return tuple(a - scale * b for a, b in zip(x, y, strict=True))


def _reduce(row: Vector, weights: Vector, basis: Basis) -> tuple[Vector, Vector]:
    for pivot, (vector, coefficients) in sorted(basis.items()):
        scale = row[pivot]
        if scale:
            row = _subtract(row, scale, vector)
            if weights:
                weights = _subtract(weights, scale, coefficients)
    return row, weights


def _extend(basis: Basis, row: Vector, unit: Vector) -> Vector | None:
    """Insert a pivot or return a zero-row combination with the new row at +1."""
    row, weights = _reduce(row, unit, basis)
    for pivot, value in enumerate(row):
        if value:
            basis[pivot] = tuple(x / value for x in row), tuple(x / value for x in weights)
            return None
    return weights


def _dot(x: Vector, y: Vector) -> Fraction:
    return sum((a * b for a, b in zip(x, y, strict=True)), Fraction(0))


def _replay(rows: Rows, weights: Vector, expected: Vector) -> dict[str, str]:
    # Replay against original columns independently of the elimination order.
    reconstructed = tuple(_dot(weights, col) for col in zip(*rows.values(), strict=True))
    if reconstructed != expected:
        raise ArithmeticError("invalid row-span certificate")
    return {name: str(w) for name, w in zip(rows, weights, strict=True) if w}


def _certificate(basis: Basis, target: Vector, rows: Rows) -> dict[str, str] | None:
    residual, negative = _reduce(target, (Fraction(0),) * len(rows), basis)
    if any(residual):
        return None
    weights = tuple(-x for x in negative)
    return _replay(rows, weights, target)


def _witness(basis: Basis, target: Vector, active: Rows, variables: list[str]) -> dict[str, str]:
    residual, _ = _reduce(target, (), basis)
    free = next(i for i, x in enumerate(residual) if x)
    delta = [Fraction(0)] * len(target)
    delta[free] = 1 / residual[free]
    for pivot, (row, _) in sorted(basis.items(), reverse=True):
        delta[pivot] = -_dot(row, tuple(delta))
    direction = tuple(delta)
    if _dot(target, direction) != 1 or any(_dot(row, direction) for row in active.values()):
        raise ArithmeticError("invalid null-space witness")
    return {name: str(x) for name, x in zip(variables, direction, strict=True)}


type Band = tuple[Fraction | None, Fraction | None]
type Limits = dict[str, Band]


def _band(raw: object) -> Band:
    if not isinstance(raw, list) or len(raw) != 2:
        raise ValueError("supply [low, high], with at most one missing endpoint")
    lo, hi = (None if x is None else _coefficient(x) for x in raw)
    if lo is None and hi is None:
        raise ValueError("omit a completely unobserved row")
    if lo is not None and hi is not None and lo > hi:
        raise ValueError("reversed interval")
    return lo, hi


def _contains(interval: Band, x: Fraction) -> bool:
    low, high = interval
    return (low is None or low <= x) and (high is None or x <= high)


def _support(weights: dict[str, str], limits: Limits) -> Band:
    """Extrema over the row box. A missing endpoint represents infinity on its own side."""
    lo: Fraction | None = Fraction(0)
    hi: Fraction | None = Fraction(0)
    for name, raw in weights.items():
        a, b = limits[name]
        w = Fraction(raw)
        low, high = (a, b) if w > 0 else (b, a)
        lo = None if lo is None or low is None else lo + w * low
        hi = None if hi is None or high is None else hi + w * high
    return lo, hi


def _vertex(basis: Basis, rhs: Vector, size: int) -> Vector:
    # Set free coordinates to zero. Every coset of the common null space
    # has a representative in this slice, including rank-deficient problems.
    point = [Fraction(0)] * size
    for pivot, (row, weights) in sorted(basis.items(), reverse=True):
        point[pivot] = _dot(weights, rhs) - _dot(row, tuple(point))
    return tuple(point)


def _rays(
    basis: Basis, names: tuple[str, ...], rows: Rows, limits: Limits, target: Vector
) -> dict[str, Vector]:
    """In the observable slice a pointed recession cone has extreme rays.

    A rank r ray fixes r-1 independent rows. Extend those to a basis
    and move the remaining one-sided row one unit into its open side.
    Check every original constraint, then normalize the target change.
    """
    rays: dict[str, Vector] = {}
    for moving in names:
        lo, hi = limits[moving]
        if lo is not None and hi is not None:
            continue
        step = Fraction(1 if hi is None else -1)
        direction = _vertex(
            basis, tuple(step if k == moving else Fraction(0) for k in rows), len(target)
        )
        change = _dot(target, direction)
        if not change:
            continue
        for key, row in rows.items():
            d = _dot(row, direction)
            left, right = limits[key]
            if (left is not None and d < 0) or (right is not None and d > 0):
                break
        else:
            rays["max" if change > 0 else "min"] = tuple(x / abs(change) for x in direction)
    return rays


def _bands(spec: dict[str, Any], variables: list[str], target: Vector) -> dict[str, object]:
    """Sharp target range for small intersections of rational slabs and half-spaces.

    Search vertices and recession rays of the observable slice. Accept a finite
    endpoint only when a feasible point *and* a signed combination of input
    rows prove the same value. An inconsistent row box has a separating
    vector in the left null space. A minimal such dependency occurs among
    the fundamental circuits of the enumerated bases.
    """
    if set(spec) != {"model", "variables", "target", "observations", "intervals"}:
        raise ValueError("linear_bands requires observations and intervals, no design options")
    # At most C(8,5)*2^5 = 1792 corners (also attained at rank 6).
    if len(variables) > 6:
        raise ValueError("linear_bands supports at most six variables")
    rows = _rows(spec["observations"], variables, 8)
    raw = spec["intervals"]
    if not isinstance(raw, dict) or rows.keys() != raw.keys():
        raise ValueError("observation and interval names must match exactly")
    limits = {key: _band(raw[key]) for key in rows}
    units = {name: tuple(Fraction(j == i) for j in range(len(rows))) for i, name in enumerate(rows)}
    full: Basis = {}
    for name, row in rows.items():
        _extend(full, row, units[name])
    rank = len(full)
    common = {"model": "linear_bands", "rank": rank, "unobserved_dimension": len(variables) - rank}
    # The two LP bounds are independent. A basis supporting an optimum
    # need not be the first basis exposing that vertex in a degenerate box.
    primal: dict[str, tuple[Fraction, Vector]] = {}
    dual: dict[str, tuple[Fraction, dict[str, str]]] = {}
    rays: dict[str, Vector] = {}
    zero = (Fraction(0),) * len(variables)
    for names in combinations(rows, rank):
        basis: Basis = {}
        if any(_extend(basis, rows[k], units[k]) is not None for k in names):
            continue
        for key in sorted(rows.keys() - set(names)):
            relation = _extend(basis, rows[key], units[key])
            if relation is None:
                raise ArithmeticError("unexpected rank change")
            weights = _replay(rows, relation, zero)
            a, b = _support(weights, limits)
            if (a is not None and a > 0) or (b is not None and b < 0):
                return {
                    **common,
                    "status": "inconsistent",
                    "zero_sum": weights,
                    "required_interval": [None if x is None else str(x) for x in (a, b)],
                }
        cert = _certificate(basis, target, rows)
        if cert is not None:
            lower, upper = _support(cert, limits)
            if lower is not None and ("min" not in dual or lower > dual["min"][0]):
                dual["min"] = lower, cert
            if upper is not None and ("max" not in dual or upper < dual["max"][0]):
                dual["max"] = upper, cert
            rays.update(_rays(basis, names, rows, limits, target))
        edges = [
            tuple(x for x in dict.fromkeys(limits[k]) if x is not None)
            if k in names
            else (Fraction(0),)
            for k in rows
        ]
        for rhs in product(*edges):
            point = _vertex(basis, rhs, len(variables))
            if not all(_contains(limits[k], _dot(v, point)) for k, v in rows.items()):
                continue
            if cert is None:
                return {
                    **common,
                    "status": "unbounded",
                    "point": dict(zip(variables, map(str, point), strict=True)),
                    "invisible_delta": _witness(full, target, rows, variables),
                }
            value = _dot(target, point)
            if "min" not in primal or value < primal["min"][0]:
                primal["min"] = value, point
            if "max" not in primal or value > primal["max"][0]:
                primal["max"] = value, point

    if not primal:
        raise ArithmeticError("no feasibility or separation certificate")
    endpoints: dict[str, object] = {}
    for side, (value, point) in primal.items():
        if side in rays:
            if side in dual:
                raise ArithmeticError("finite certificate conflicts with feasible ray")
            endpoints[side] = {
                "value": None,
                "point": dict(zip(variables, map(str, point), strict=True)),
                "ray": dict(zip(variables, map(str, rays[side]), strict=True)),
            }
            continue
        if side not in dual:
            raise ArithmeticError("missing endpoint certificate")
        support, coefficients = dual[side]
        if support != value:
            raise ArithmeticError("inconsistent primal and dual certificates")
        endpoints[side] = {
            "value": str(value),
            "point": dict(zip(variables, map(str, point), strict=True)),
            "coefficients": coefficients,
        }
    status = "identified" if primal["min"][0] == primal["max"][0] else "bounded"
    if rays:
        status = (
            "unbounded"
            if len(rays) == 2
            else ("lower_bounded" if "max" in rays else "upper_bounded")
        )
    return {**common, "status": status, **endpoints}


def _hinge_coordinate(terms: list[Vector], lo: Fraction, hi: Fraction) -> tuple[Fraction, Fraction]:
    """Find an argmin and an argmax of sum(max(0, a+b*x)) over [lo,hi]."""
    # The right slope increases by |b| at -a/b. Start *after* all events
    # at lo, then stop at the first nonnegative slope or the right edge.
    zero = Fraction(0)
    slope = zero
    jumps: dict[Fraction, Fraction] = {}
    for a, b in terms:
        y = a + b * lo
        if y > 0 or (y == 0 and b > 0):
            slope += b
        if b and lo < (root := -a / b) < hi:
            jumps[root] = jumps.get(root, zero) + abs(b)
    x = lo
    if slope < 0:
        x = hi
        for root in sorted(jumps):
            slope += jumps[root]
            if slope >= 0:
                x = root
                break

    # Independently replay the one-sided optimality conditions at x.
    left = right = zero
    for a, b in terms:
        y = a + b * x
        if y > 0 or (y == 0 and b < 0):
            left += b
        if y > 0 or (y == 0 and b > 0):
            right += b
    if (lo < x and left > 0) or (x < hi and right < 0):
        raise ArithmeticError("invalid hinge minimum")

    def value(v: Fraction) -> Fraction:
        return sum((max(zero, a + b * v) for a, b in terms), zero)

    # A convex function on a bounded interval attains a maximum at an endpoint.
    return x, lo if value(lo) >= value(hi) else hi


def _product_coordinate(
    terms: list[Vector], lo: Fraction, hi: Fraction
) -> tuple[Fraction, Fraction]:
    """Extremize the whole sum, never the individual factors or individual products."""
    linear = quadratic = Fraction(0)
    for weight, a, b, c, d in terms:
        linear += weight * (a * d + b * c)
        quadratic += weight * b * d
    candidates = [lo, hi]
    if quadratic and lo < (turn := -linear / (2 * quadratic)) < hi:
        candidates.append(turn)

    # The omitted constant does not affect ordering. Ties keep the lower endpoint.
    def score(x: Fraction) -> Fraction:
        return x * (linear + quadratic * x)

    return min(candidates, key=score), max(candidates, key=score)


def _bounded_string(value: Fraction) -> str:
    # Unrelated rational denominators can exceed the runtime's decimal
    # conversion limit, including in an interior witness with a small value.
    if max(value.numerator.bit_length(), value.denominator.bit_length()) > 12000:
        raise ValueError("exact box result exceeds 12000 bits")
    return str(value)


def _box_sum(spec: dict[str, Any], variables: list[str]) -> dict[str, object]:
    """The full product of the intervals is feasible. A repeated name denotes one value."""
    model = spec["model"]
    affine = model == "affine_product_sum"
    if set(spec) != {"model", "variables", "intervals", "target"}:
        raise ValueError(f"{model} accepts a box and target only")
    lows, highs = _finite_box(spec["intervals"], variables, model)
    rows = spec["target"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 1024:
        raise ValueError("supply 1 to 1024 target rows")
    groups: dict[str, list[Vector]] = {v: [] for v in variables}
    for row in rows:
        if (
            not isinstance(row, list)
            or len(row) != (6 if affine else 3)
            or _name(row[0]) not in groups
        ):
            fields = "variable, weight, a, b, c, d" if affine else "variable, offset, slope"
            raise ValueError(f"expected [{fields}] over declared variables")
        groups[row[0]].append(tuple(_coefficient(x) for x in row[1:]))
    lower: dict[str, Fraction] = {}
    upper: dict[str, Fraction] = {}
    extrema = _product_coordinate if affine else _hinge_coordinate
    for v, terms in groups.items():
        lower[v], upper[v] = extrema(terms, lows[v], highs[v])

    def endpoint(point: dict[str, Fraction]) -> dict[str, object]:
        witness = {v: _bounded_string(x) for v, x in point.items()}
        # Replay the original expressions rather than the aggregated coefficients.
        total = Fraction(0)
        for v, x in point.items():
            if affine:
                for weight, a, b, c, d in groups[v]:
                    total += weight * (a + b * x) * (c + d * x)
            else:
                for a, b in groups[v]:
                    total += max(Fraction(0), a + b * x)
        return {"value": _bounded_string(total), "witness": witness}

    return _ordered_endpoints(model, endpoint(lower), endpoint(upper))


def _finite_box(
    raw: object, variables: list[str], model: str
) -> tuple[dict[str, Fraction], dict[str, Fraction]]:
    if not isinstance(raw, dict) or raw.keys() != set(variables):
        raise ValueError("supply one interval per declared variable")
    low, high = {}, {}
    for name in variables:
        lo, hi = _band(raw[name])
        if lo is None or hi is None:
            raise ValueError(f"{model} requires finite endpoints")
        low[name], high[name] = lo, hi
    return low, high


def _ordered_transfers(spec: dict[str, Any], variables: list[str]) -> dict[str, object]:
    """A fixed directed request splits x into min(x,q) and max(x-q,0).

    Both are monotone in x for fixed q >= 0. Composition and a nonnegative
    readout preserve this order. The box admits both extreme points.
    """
    low, high = _finite_box(spec.get("intervals"), variables, "ordered_transfers")
    if min(low.values()) < 0:
        raise ValueError("initial stocks must be nonnegative")
    target = _row(spec["target"], variables)
    if min(target) < 0:
        raise ValueError("readout weights must be nonnegative")
    raw = spec.get("moves")
    if not isinstance(raw, list) or not 1 <= len(raw) <= 128:
        raise ValueError("supply 1 to 128 ordered moves")
    moves = []
    for row in raw:
        if not isinstance(row, list) or len(row) != 3:
            raise ValueError("expected [source, destination, request]")
        src, dst = _name(row[0]), _name(row[1])
        if src == dst or src not in low or dst not in low:
            raise ValueError("each move needs two distinct declared stocks")
        moves.append((src, dst, max(Fraction(0), _coefficient(row[2]))))

    def endpoint(point: dict[str, Fraction]) -> dict[str, object]:
        stocks = point.copy()
        delivered = []
        for src, dst, request in moves:
            amount = min(stocks[src], request)
            stocks[src] -= amount
            stocks[dst] += amount
            delivered.append(_bounded_string(amount))
        if min(stocks.values()) < 0 or sum(stocks.values()) != sum(point.values()):
            raise ArithmeticError("invalid transfer ledger")
        return {
            "value": _bounded_string(_dot(target, tuple(stocks[v] for v in variables))),
            "witness": {v: str(x) for v, x in point.items()},
            "moved": delivered,
            "final": {v: _bounded_string(x) for v, x in stocks.items()},
        }

    return _ordered_endpoints("ordered_transfers", endpoint(low), endpoint(high))


def _ordered_endpoints(
    model: str, lower: dict[str, object], upper: dict[str, object]
) -> dict[str, object]:
    return {
        "model": model,
        "status": "identified" if lower["value"] == upper["value"] else "bounded",
        "lower": lower,
        "upper": upper,
    }


def _serial_mixture(spec: dict[str, Any], variables: list[str]) -> dict[str, object]:
    """Split only the residual flow at each stage. All diverted paths share one value."""
    low, high = _finite_box(spec.get("intervals"), variables, "serial_mixture")
    if min(low.values()) < 0 or max(high.values()) > 1:
        raise ValueError("fractions must lie in [0,1]")
    raw = spec["target"]
    if not isinstance(raw, dict) or set(raw) != {"through", "bypass"}:
        raise ValueError("supply fixed through and bypass values")
    through, bypass = _coefficient(raw["through"]), _coefficient(raw["bypass"])

    def endpoint(point: dict[str, Fraction]) -> tuple[Fraction, dict[str, object]]:
        residual = Fraction(1)
        diverted = Fraction(0)
        for fraction in point.values():
            diverted += residual * fraction
            residual *= 1 - fraction
        value = through * residual + bypass * diverted
        if residual + diverted != 1 or value != through - (through - bypass) * diverted:
            raise ArithmeticError("invalid mixture ledger")
        return value, {
            "value": _bounded_string(value),
            "witness": {v: str(x) for v, x in point.items()},
            "bypass_fraction": _bounded_string(diverted),
        }

    first, a = endpoint(low)
    last, b = endpoint(high)
    lower, upper = (b, a) if first > last else (a, b)
    report = _ordered_endpoints("serial_mixture", lower, upper)
    varying = [v for v in variables if low[v] != high[v]]
    if len(varying) == 1:
        v = varying[0]
        # Recover x = offset + slope * value only when the contrast survives.
        if first == last:
            report["inverse"] = {"variable": v, "status": "unidentifiable"}
        else:
            slope = (high[v] - low[v]) / (last - first)
            report["inverse"] = {
                "variable": v,
                "status": "unique_on_range",
                "offset": _bounded_string(low[v] - slope * first),
                "slope": _bounded_string(slope),
            }
    return report


def _relation_families(spec: dict[str, Any]) -> dict[str, object]:
    """Compare declared polynomial residuals, up to a nonzero constant factor."""
    relations = spec.get("relations")
    if (
        set(spec) != {"model", "relations"}
        or not isinstance(relations, dict)
        or not 1 <= len(relations) <= 128
    ):
        raise ValueError("provide 1 to 128 named relations")
    groups: dict[tuple[tuple[tuple[str, ...], str], ...], dict[str, list[str]]] = {}
    for key in sorted(relations):
        name = _name(key)
        item = relations[key]
        if not isinstance(item, dict) or set(item) != {"context", "terms"}:
            raise ValueError("provide context and terms")
        context = _name(item["context"])
        terms = item["terms"]
        if not isinstance(terms, list) or not 1 <= len(terms) <= 32:
            raise ValueError("provide 1 to 32 terms")
        residual: dict[tuple[str, ...], Fraction] = {}
        for term in terms:
            if not isinstance(term, list) or not 1 <= len(term) <= 3:
                raise ValueError("each term needs a coefficient and zero to two factors")
            factors = tuple(sorted(_name(f) for f in term[1:]))
            residual[factors] = residual.get(factors, Fraction(0)) + _coefficient(term[0])
        row = sorted((k, v) for k, v in residual.items() if v)
        if not row or not row[-1][0]:
            raise ValueError("a constant residual is not a relation")
        signature = tuple((k, str(v / row[0][1])) for k, v in row)
        groups.setdefault(signature, {}).setdefault(context, []).append(name)
    return {
        "model": "relation_families",
        "comparison": "declared_roles_up_to_nonzero_rational_scale",
        "families": [
            {
                "terms": [[value, *factors] for factors, value in signature],
                "by_context": contexts,
            }
            for signature, contexts in sorted(groups.items())
        ],
    }


def design(spec: dict[str, Any]) -> dict[str, object]:
    """Find minimal additional measurements or bound a target from interval data."""
    # On the full positive orthant log2 is a bijection. Exponents become
    # linear rows and a unit log difference doubles the target exactly.
    model = spec.get("model", "linear_state_differences")
    if model == "relation_families":
        return _relation_families(spec)
    if model not in (
        "linear_state_differences",
        "positive_monomials",
        "linear_bands",
        "hinge_sum",
        "affine_product_sum",
        "ordered_transfers",
        "serial_mixture",
    ):
        raise ValueError(
            "expected linear_state_differences, positive_monomials, linear_bands, hinge_sum, affine_product_sum, ordered_transfers, serial_mixture or relation_families"
        )
    options = {"model", "laws", "observations", "candidates", "include_dependencies"}
    if model == "linear_bands":
        options = {"model", "observations", "intervals"}
    elif model == "ordered_transfers":
        options = {"model", "intervals", "moves"}
    elif model in ("hinge_sum", "affine_product_sum", "serial_mixture"):
        options = {"model", "intervals"}
    required = {"variables", "target"}
    if not required <= spec.keys() <= required | options:
        raise ValueError("expected variables, target and optional design fields")
    include = spec.get("include_dependencies", False)
    if not isinstance(include, bool):
        raise ValueError("include_dependencies must be a boolean")
    raw = spec["variables"]
    if not isinstance(raw, list) or not 1 <= len(raw) <= 24:
        raise ValueError("provide 1 to 24 variables")
    variables = [_name(v) for v in raw]
    if len(set(variables)) != len(variables):
        raise ValueError("duplicate variable")
    if model == "ordered_transfers":
        return _ordered_transfers(spec, variables)
    if model == "serial_mixture":
        return _serial_mixture(spec, variables)
    if model in ("hinge_sum", "affine_product_sum"):
        return _box_sum(spec, variables)
    target = _row(spec["target"], variables)
    if model == "linear_bands":
        return _bands(spec, variables, target)
    laws = _rows(spec.get("laws", {}), variables, 24)
    observations = _rows(spec.get("observations", {}), variables, 24)
    candidates = _rows(spec.get("candidates", {}), variables, 8)
    active = laws | observations
    rows = active | candidates
    if len(rows) != len(laws) + len(observations) + len(candidates):
        raise ValueError("row names must be unique across all three groups")
    units = {k: tuple(Fraction(i == j) for j in range(len(rows))) for i, k in enumerate(rows)}
    base: Basis = {}
    independent: list[str] = []
    relations: dict[str, dict[str, str]] = {}
    for name, row in active.items():
        dependency = _extend(base, row, units[name])
        if include:
            if dependency is None:
                independent.append(name)
            else:
                # Elimination uses only prior pivots. Each relation has its own
                # distinct non-pivot row, so these form a left-nullspace basis.
                relations[name] = _replay(rows, dependency, (Fraction(0),) * len(variables))
    result: dict[str, object] = {
        "model": model,
        "rank": len(base),
        "unobserved_dimension": len(variables) - len(base),
    }
    multiplicative = model == "positive_monomials"
    if include:
        result["dependencies"] = {
            "independent": independent,
            "identity": "unit_product" if multiplicative else "zero_sum",
            "relations": relations,
        }
    if multiplicative:
        result["domain"] = "strictly_positive"
        result["target_ratio_for_witness"] = "2"
    checked = 0
    for size in range(len(candidates) + 1):
        plans = []
        for names in combinations(candidates, size):
            checked += 1
            trial = base.copy()
            for name in names:
                _extend(trial, candidates[name], units[name])
            coefficients = _certificate(trial, target, rows)
            if coefficients is not None:
                key = "powers" if multiplicative else "coefficients"
                plans.append({"add": list(names), key: coefficients})
        if plans:
            return {
                **result,
                "status": "identified" if not size else "additional_measurements",
                "minimum_extra": size,
                "plans": plans,
                "subsets_checked": checked,
            }
        if size == 0:
            result["log2_ratio" if multiplicative else "invisible_delta"] = _witness(
                base, target, active, variables
            )
    # The last combination includes every candidate, even for an empty pool.
    return {
        **result,
        "status": "insufficient_candidates",
        "minimum_extra": None,
        "plans": [],
        "subsets_checked": checked,
        ("log2_ratio_even_with_all" if multiplicative else "delta_even_with_all"): _witness(
            trial, target, rows, variables
        ),
    }
