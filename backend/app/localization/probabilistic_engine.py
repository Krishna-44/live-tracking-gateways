import math


def zone_probabilities(scores: dict[str, float], *, temperature: float = 8.0) -> dict[str, float]:
    if not scores:
        return {}
    # Numerically stable softmax; RSSI is negative so shift by max.
    mx = max(scores.values())
    ex = {k: math.exp((v - mx) / max(1e-6, temperature)) for k, v in scores.items()}
    s = sum(ex.values()) or 1.0
    return {k: v / s for k, v in ex.items()}

