"""Exact conditional bounds for a normalized linear one-compartment model."""

import re
from fractions import Fraction


def _ratio(value: object) -> Fraction:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,32}(?:\.[0-9]{1,32})?", value):
        raise ValueError("expected a decimal string with at most 32 digits on either side")
    ratio = Fraction(value)
    if ratio <= 0:
        raise ValueError("ratios must be positive")
    return ratio


def analyze_clearance(spec: dict[str, object]) -> dict[str, object]:
    """Decide CL/CL_ref < 1 on a closed volume interval at fixed k/k_ref.

    For positive q = k/k_ref and v = V/V_ref, r = CL/CL_ref = q*v
    increases strictly in v. Both bounds are attained. This argument does
    not transfer to arbitrary PK models or establish the supplied bounds.
    """
    if set(spec) != {"rate_ratio", "volume_ratio"}:
        raise ValueError("expected exactly rate_ratio and volume_ratio")
    q = _ratio(spec["rate_ratio"])
    bounds = spec["volume_ratio"]
    if not isinstance(bounds, list) or len(bounds) != 2:
        raise ValueError("volume_ratio must be a two-element closed interval")
    low, high = map(_ratio, bounds)
    if low > high:
        raise ValueError("volume_ratio interval is reversed")

    if q * high < 1:
        status = "supported"
    elif q * low >= 1:
        status = "refuted"
    else:
        status = "underdetermined"

    return {
        "model": "linear_one_compartment_normalized_v1",
        "claim": "clearance_ratio < 1",
        "claim_status": status,
        "rate_ratio": str(q),
        "volume_ratio_at_equality": str(1 / q),
        "endpoints": [{"volume_ratio": str(v), "clearance_ratio": str(q * v)} for v in (low, high)],
        "scope": "Conditional on supplied ratios and a common baseline. Research use only.",
    }
