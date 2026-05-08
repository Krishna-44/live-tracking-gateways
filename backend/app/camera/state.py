"""Holds the latest camera detection per cart for the Localizer to fuse with.

Detections come in via the camera manager (frame analysis) or from MQTT/HTTP
ingestion of an external CV service.  We keep them in a small in-memory map
keyed by ``cart_id`` with the timestamp so :class:`Localizer` can reject stale
fixes (default 1.5 s) without ever touching the database.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

from app.camera.fusion import FusedPosition


@dataclass
class CameraFix:
    cart_id: str
    cam_x: float
    cam_y: float
    confidence: float
    camera_channel: str | None = None
    tag_id: int | None = None
    ts: float = field(default_factory=time.time)


_fixes: dict[str, CameraFix] = {}
_lock = asyncio.Lock()


async def push_fix(fix: CameraFix) -> None:
    async with _lock:
        _fixes[fix.cart_id] = fix


def latest_fix(cart_id: str, *, max_age_s: float = 1.5) -> CameraFix | None:
    f = _fixes.get(cart_id)
    if f is None:
        return None
    if (time.time() - f.ts) > max_age_s:
        return None
    return f


def all_active(*, max_age_s: float = 1.5) -> dict[str, CameraFix]:
    cutoff = time.time() - max_age_s
    return {k: v for k, v in list(_fixes.items()) if v.ts >= cutoff}


def clear(cart_id: str | None = None) -> None:
    if cart_id is None:
        _fixes.clear()
    else:
        _fixes.pop(cart_id, None)


__all__ = ["CameraFix", "FusedPosition", "push_fix", "latest_fix", "all_active", "clear"]
