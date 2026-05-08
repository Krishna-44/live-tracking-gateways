from __future__ import annotations

import time

from app.utils.constants import ZONE_TRANSITIONS
from app.utils.geometry import distance


def is_valid_transition(prev_zone: str, new_zone: str, speed: float, max_speed: float) -> bool:
    if speed > max_speed:
        return False
    if prev_zone == new_zone:
        return True
    return new_zone in ZONE_TRANSITIONS.get(prev_zone, set())


class MovementValidator:
    """
    Stateful validation that rejects impossible movement.
    Tracks last accepted position and timestamp per asset.
    """

    def __init__(self, max_speed_mps: float) -> None:
        self.max_speed_mps = max_speed_mps
        self._last: dict[str, tuple[float, float, float, str]] = {}

    def validate(
        self,
        asset_id: str,
        *,
        x: float,
        y: float,
        candidate_zone: str,
        prev_zone: str,
        now_s: float | None = None,
    ) -> tuple[bool, str, float]:
        """
        Returns (accepted, accepted_zone, computed_speed).
        """
        t = time.time() if now_s is None else now_s
        last = self._last.get(asset_id)
        if last is None:
            self._last[asset_id] = (x, y, t, candidate_zone)
            return True, candidate_zone, 0.0

        lx, ly, lt, lz = last
        dt = max(1e-3, t - lt)
        d = distance((lx, ly), (x, y))
        speed = d / dt

        # Teleportation / unrealistic speed.
        if speed > self.max_speed_mps * 1.75:
            self._last[asset_id] = (lx, ly, t, lz)
            return False, prev_zone or lz, float(speed)

        # Zone adjacency constraint (industrial layout constraint).
        if prev_zone and candidate_zone and not is_valid_transition(prev_zone, candidate_zone, speed, self.max_speed_mps):
            self._last[asset_id] = (lx, ly, t, lz)
            return False, prev_zone, float(speed)

        self._last[asset_id] = (x, y, t, candidate_zone)
        return True, candidate_zone, float(speed)

