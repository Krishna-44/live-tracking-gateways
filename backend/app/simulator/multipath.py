"""Industrial multipath / fading model for BLE RSSI generation.

In real factories metal racks, machinery and walls produce:
* Multipath fading (rapid 6–12 dB swings)
* Slow shadowing as carts pass behind dense equipment
* Bursty packet loss during occlusion
* Antenna polarization mismatches (small constant offsets)

This module provides a deterministic-but-pseudo-random instability sample
keyed by ``(cart_id, gateway_id)`` so successive simulator ticks see
auto-correlated fades rather than white noise.
"""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass


@dataclass
class _MultipathState:
    fade_phase: float
    fade_freq: float
    shadow_offset: float
    shadow_drift: float
    last_packet_loss_until: float = 0.0


_states: dict[tuple[str, str], _MultipathState] = {}


def _state(cart_id: str, gateway_id: str) -> _MultipathState:
    key = (cart_id, gateway_id)
    s = _states.get(key)
    if s is None:
        rng = random.Random(hash(key) & 0xFFFFFFFF)
        s = _MultipathState(
            fade_phase=rng.uniform(0, 2 * math.pi),
            fade_freq=rng.uniform(0.18, 0.55),
            shadow_offset=rng.uniform(-3.0, 3.0),
            shadow_drift=rng.uniform(-1.5, 1.5),
        )
        _states[key] = s
    return s


def multipath_sample(cart_id: str, gateway_id: str) -> tuple[float, bool]:
    """Return ``(rssi_offset_db, packet_lost)`` for this tick."""
    s = _state(cart_id, gateway_id)
    t = time.time()

    fade = 6.0 * math.sin(2 * math.pi * s.fade_freq * t + s.fade_phase)
    shadow = s.shadow_offset + s.shadow_drift * math.sin(t / 60.0)
    spike = 0.0
    if random.random() < 0.04:
        spike = random.uniform(-9.0, -4.0)

    if t < s.last_packet_loss_until:
        return fade + shadow + spike, True
    if random.random() < 0.015:
        s.last_packet_loss_until = t + random.uniform(0.4, 1.2)
        return fade + shadow + spike, True

    return fade + shadow + spike, False
