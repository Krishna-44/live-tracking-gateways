"""Camera registry: maps camera channels to factory zones + homography.

Cameras have a ``channel`` (CAM-GATE-NORTH, …) that's stable across the system.
Each camera covers a rectangular floor region; we store an affine "world
transform" per camera so pixel coordinates from detected fiducials can be
mapped to factory (x, y) metres without solving full intrinsics.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CameraConfig:
    channel: str
    zone: str
    rtsp_url: str | None
    floor_x: float
    floor_y: float
    floor_w: float
    floor_h: float
    pixel_w: int = 1280
    pixel_h: int = 720

    def pixel_to_world(self, px: float, py: float) -> tuple[float, float]:
        wx = self.floor_x + (px / max(1, self.pixel_w)) * self.floor_w
        wy = self.floor_y + (py / max(1, self.pixel_h)) * self.floor_h
        return wx, wy


CAMERA_REGISTRY: tuple[CameraConfig, ...] = (
    CameraConfig("CAM-GATE-NORTH", "Loading", None, 0, 0, 20, 20),
    CameraConfig("CAM-DISPATCH-WEST", "Dispatch", None, 40, 20, 20, 20),
    CameraConfig("CAM-WAREHOUSE-EAST", "Warehouse", None, 20, 20, 20, 20),
)


_BY_CHANNEL: dict[str, CameraConfig] = {c.channel: c for c in CAMERA_REGISTRY}


def by_channel(ch: str) -> CameraConfig | None:
    return _BY_CHANNEL.get(ch)


def by_zone(zone: str) -> CameraConfig | None:
    for c in CAMERA_REGISTRY:
        if c.zone == zone:
            return c
    return None


def all_cameras() -> list[CameraConfig]:
    return list(CAMERA_REGISTRY)
