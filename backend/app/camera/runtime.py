"""Camera manager singleton.

Holds the global :class:`CameraManager` instance after lifespan startup so
HTTP/WS handlers can interact with it without passing references around.
"""

from __future__ import annotations

from typing import Optional

from app.camera.manager import CameraManager

camera_manager: Optional[CameraManager] = None


def set_camera_manager(m: CameraManager | None) -> None:
    global camera_manager
    camera_manager = m
