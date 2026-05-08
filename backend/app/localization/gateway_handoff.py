"""Gateway weighting and overlap-aware best-gateway selection.

Industrial sites typically deploy overlapping BLE gateways for redundancy. A
naive "max RSSI" handoff ping-pongs between two gateways with similar signal,
producing visible flapping. This module:

* Weights each gateway by smoothed RSSI **and** sample stability.
* Applies a hysteresis margin against the previously-assigned gateway to
  damp ping-ponging.
* Returns ``(best_gateway_id, weights)`` for downstream confidence scoring.
"""

from __future__ import annotations

from typing import Iterable


def best_gateway(scores: dict[str, float]) -> str:
    return max(scores.items(), key=lambda kv: kv[1])[0] if scores else "UNKNOWN"


def weighted_gateway(
    *,
    smoothed: dict[str, float],
    stability: dict[str, float],
    sample_count: dict[str, int],
    previous: str | None,
    hysteresis_db: float = 3.0,
) -> tuple[str, dict[str, float]]:
    """Pick the dominant gateway with hysteresis to suppress overlap flap.

    A gateway must beat the previous winner by at least ``hysteresis_db`` dB
    (after stability weighting) to take over.
    """
    if not smoothed:
        return "UNKNOWN", {}

    weights: dict[str, float] = {}
    for gw, rssi in smoothed.items():
        st = stability.get(gw, 0.5)
        n = sample_count.get(gw, 1)
        warmup = min(1.0, n / 5.0)
        weights[gw] = rssi + 6.0 * st * warmup

    ranked = sorted(weights.items(), key=lambda kv: kv[1], reverse=True)
    leader_id, leader_w = ranked[0]
    if previous and previous in weights:
        prev_w = weights[previous]
        if leader_id != previous and (leader_w - prev_w) < hysteresis_db:
            leader_id = previous
    return leader_id, weights


def overlap_pairs(scores: dict[str, float], *, db_window: float = 4.0) -> list[tuple[str, str]]:
    """Return gateway pairs whose RSSI is within ``db_window`` dB.

    Useful for analytics dashboards (visualize coverage overlap)."""
    items = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    pairs: list[tuple[str, str]] = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if abs(items[i][1] - items[j][1]) <= db_window:
                pairs.append((items[i][0], items[j][0]))
    return pairs


def normalise_weights(weights: dict[str, float]) -> dict[str, float]:
    if not weights:
        return {}
    mn = min(weights.values())
    shifted = {k: v - mn + 1e-3 for k, v in weights.items()}
    s = sum(shifted.values()) or 1.0
    return {k: v / s for k, v in shifted.items()}


def gateways_above(scores: Iterable[tuple[str, float]], *, threshold: float) -> list[str]:
    return [gw for gw, v in scores if v >= threshold]
