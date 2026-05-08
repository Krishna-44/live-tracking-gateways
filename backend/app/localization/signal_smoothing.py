from __future__ import annotations

from collections import deque

import numpy as np


class SignalSmoother:
    def __init__(self, size: int = 9, ema_alpha: float = 0.25) -> None:
        self.size = size
        self.ema_alpha = ema_alpha
        self.values: dict[tuple[str, str], deque[float]] = {}
        self._ema: dict[tuple[str, str], float] = {}

    def push(self, cart_id: str, gateway_id: str, rssi: float) -> None:
        key = (cart_id, gateway_id)
        if key not in self.values:
            self.values[key] = deque(maxlen=self.size)
        self.values[key].append(rssi)

        prev = self._ema.get(key)
        self._ema[key] = rssi if prev is None else (self.ema_alpha * rssi + (1 - self.ema_alpha) * prev)

    def stats(self, cart_id: str, gateway_id: str) -> tuple[float, float, float, int, bool]:
        """
        Returns (rssi_smoothed, variance, stability_score, sample_count, is_outlier_latest).

        - rssi_smoothed: EMA of median-clipped values.
        - variance: variance of the inlier window.
        - stability_score: 0..1 (1 = very stable).
        - is_outlier_latest: True if last sample is a MAD outlier.
        """
        key = (cart_id, gateway_id)
        window = list(self.values.get(key, []))
        if not window:
            return -100.0, 50.0, 0.0, 0, False

        arr = np.asarray(window, dtype=float)
        med = float(np.median(arr))
        mad = float(np.median(np.abs(arr - med))) or 1.0
        z = np.abs(arr - med) / (1.4826 * mad)
        inliers = arr[z < 3.5]
        if inliers.size < 3:
            inliers = arr
        last_is_outlier = bool(z[-1] >= 3.5)

        # Median provides robustness; EMA provides continuity.
        inlier_med = float(np.median(inliers))
        prev = self._ema.get(key)
        smoothed = inlier_med if prev is None else (self.ema_alpha * inlier_med + (1 - self.ema_alpha) * prev)
        self._ema[key] = smoothed

        var = float(np.var(inliers)) if inliers.size else 50.0
        stability = float(np.clip(1.0 / (1.0 + var / 25.0), 0.0, 1.0))
        return smoothed, var, stability, int(arr.size), last_is_outlier


