"""Dynamic confidence scoring.

Combines six independent signals into a 0..1 confidence:
* Signal quality (smoothed stability)
* Movement validity (path / speed / zone-graph reachability)
* RSSI variance (lower = better)
* Number of contributing gateways (multilateration support)
* Gateway weight concentration (Herfindahl-style)
* Recent multipath outlier rate
"""

from __future__ import annotations


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def confidence(
    signal_quality: float,
    transition_valid: bool,
    variance: float,
    *,
    contributing_gateways: int = 1,
    weight_concentration: float = 0.5,
    outlier_rate: float = 0.0,
) -> float:
    multilat = _clamp((contributing_gateways - 1) / 3.0)
    diversity = 1.0 - _clamp(weight_concentration)
    var_score = _clamp(1.0 - variance)
    outlier_pen = _clamp(1.0 - outlier_rate)

    base = (
        0.35 * _clamp(signal_quality)
        + 0.20 * (1.0 if transition_valid else 0.2)
        + 0.10 * var_score
        + 0.15 * multilat
        + 0.10 * diversity
        + 0.10 * outlier_pen
    )
    return round(_clamp(base, 0.05, 0.99), 3)
