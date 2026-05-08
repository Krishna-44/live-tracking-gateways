"""Camera ↔ BLE sensor fusion.

The fusion layer takes the BLE-derived position (from the localization engine)
and any visual detections from the camera covering the cart's current zone,
weights them by their confidence, and produces a refined (x, y) plus a fused
confidence score.

Visual detection is treated as ground truth when its confidence is high — a
fiducial tag locked to a cart yields ~10 cm accuracy versus ~1–3 m for BLE.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.camera.detectors import FiducialDetection
from app.camera.registry import CameraConfig


@dataclass(frozen=True)
class FusedPosition:
    x: float
    y: float
    confidence: float
    source: str
    camera_channel: str | None = None
    tag_id: int | None = None


def fuse(
    *,
    ble_x: float,
    ble_y: float,
    ble_confidence: float,
    detection: FiducialDetection | None,
    camera: CameraConfig | None,
) -> FusedPosition:
    """Blend BLE and camera positions.

    With no camera detection the BLE position passes through unchanged. With a
    detection we compute a confidence-weighted convex combination, biased to
    snap closer to the camera when its confidence is high.
    """
    if detection is None or camera is None:
        return FusedPosition(ble_x, ble_y, ble_confidence, "ble")

    cam_x, cam_y = camera.pixel_to_world(detection.cx, detection.cy)
    return fuse_world(
        ble_x=ble_x,
        ble_y=ble_y,
        ble_confidence=ble_confidence,
        cam_x=cam_x,
        cam_y=cam_y,
        cam_confidence=detection.confidence,
        camera_channel=camera.channel,
        tag_id=detection.tag_id,
    )


def fuse_world(
    *,
    ble_x: float,
    ble_y: float,
    ble_confidence: float,
    cam_x: float | None,
    cam_y: float | None,
    cam_confidence: float | None,
    camera_channel: str | None = None,
    tag_id: int | None = None,
    ble_only_fallback: bool = True,
) -> FusedPosition:
    """Pure-world variant of :func:`fuse` used by the localizer.

    The localizer doesn't have a `FiducialDetection` object — only the
    pre-projected world coordinates from a recent camera fix. This entry point
    handles the same weighting logic without re-projecting.
    """
    if cam_x is None or cam_y is None or cam_confidence is None:
        if ble_only_fallback:
            return FusedPosition(ble_x, ble_y, ble_confidence, "ble")
        raise ValueError("cam_* required when ble_only_fallback=False")

    cam_conf = max(0.05, min(0.99, cam_confidence))
    if cam_conf >= 0.92:
        w = 0.92
    elif cam_conf >= 0.85:
        w = 0.78
    elif cam_conf >= 0.7:
        w = 0.6
    elif cam_conf >= 0.5:
        w = 0.4
    else:
        w = 0.2
    fx = w * cam_x + (1 - w) * ble_x
    fy = w * cam_y + (1 - w) * ble_y
    fused_conf = round(min(0.99, max(ble_confidence, cam_conf, 0.5 * (cam_conf + ble_confidence))), 3)
    source = "camera" if cam_conf >= 0.9 else "fused"
    return FusedPosition(
        x=round(float(fx), 2),
        y=round(float(fy), 2),
        confidence=fused_conf,
        source=source,
        camera_channel=camera_channel,
        tag_id=tag_id,
    )
