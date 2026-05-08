"""2D constant-velocity Kalman filter for industrial RTLS.

State vector: ``[x, y, vx, vy]`` with measurement of position only.
Initial state seeds from the first observation so the filter does not produce
a phantom "teleport" speed before tracking converges.
"""

from __future__ import annotations

import numpy as np
from filterpy.kalman import KalmanFilter


class PositionKalman:
    def __init__(self) -> None:
        self.kf = KalmanFilter(dim_x=4, dim_z=2)
        self.kf.F = np.array(
            [[1, 0, 1, 0], [0, 1, 0, 1], [0, 0, 1, 0], [0, 0, 0, 1]], dtype=float
        )
        self.kf.H = np.array([[1, 0, 0, 0], [0, 1, 0, 0]], dtype=float)
        self.kf.R *= 2.0
        self.kf.Q *= 0.2
        self.kf.P *= 10
        self.kf.x = np.array([0, 0, 0, 0], dtype=float)
        self._seeded = False

    def update(self, x: float, y: float) -> tuple[float, float]:
        if not self._seeded:
            self.kf.x = np.array([float(x), float(y), 0.0, 0.0], dtype=float)
            self._seeded = True
            return float(x), float(y)
        self.kf.predict()
        self.kf.update(np.array([float(x), float(y)]))
        return float(self.kf.x[0]), float(self.kf.x[1])
