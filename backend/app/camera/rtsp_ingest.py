"""RTSP frame ingestion service.

Wraps OpenCV ``VideoCapture`` so each camera channel runs on its own asyncio
task. Frames are JPEG-encoded and exposed via :meth:`latest_frame` so the
HTTP/WebSocket layer can stream them without blocking the detection pipeline.

When OpenCV is not installed (lightweight deploys), ``RtspIngest`` no-ops and
returns ``None`` from :meth:`latest_frame` — the camera placeholder loop in
``main.py`` will continue broadcasting metadata-only updates.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass

from app.camera.registry import CameraConfig

log = logging.getLogger(__name__)

try:
    import cv2  # type: ignore
    import numpy as np  # type: ignore
    _HAS_CV2 = True
except Exception:
    cv2 = None
    np = None
    _HAS_CV2 = False


@dataclass
class FrameSnapshot:
    channel: str
    timestamp: float
    width: int
    height: int
    jpeg: bytes
    raw: object | None


class RtspIngest:
    def __init__(self, cameras: list[CameraConfig], *, fps: float = 8.0, jpeg_quality: int = 70) -> None:
        self.cameras = cameras
        self.fps = max(1.0, fps)
        self.jpeg_quality = jpeg_quality
        self._latest: dict[str, FrameSnapshot] = {}
        self._lock = asyncio.Lock()

    @property
    def channels(self) -> list[str]:
        return [c.channel for c in self.cameras]

    async def latest_frame(self, channel: str) -> FrameSnapshot | None:
        async with self._lock:
            return self._latest.get(channel)

    async def run(self, stop_event: asyncio.Event) -> None:
        if not _HAS_CV2:
            log.info("OpenCV not available; RTSP ingest disabled")
            await stop_event.wait()
            return
        if not self.cameras:
            await stop_event.wait()
            return
        tasks = [asyncio.create_task(self._capture_loop(c, stop_event)) for c in self.cameras]
        try:
            await asyncio.gather(*tasks)
        except asyncio.CancelledError:
            for t in tasks:
                t.cancel()
            raise

    async def _capture_loop(self, cfg: CameraConfig, stop_event: asyncio.Event) -> None:
        if not cfg.rtsp_url:
            await stop_event.wait()
            return
        delay = 1.0 / self.fps
        while not stop_event.is_set():
            cap = cv2.VideoCapture(cfg.rtsp_url, cv2.CAP_FFMPEG)
            try:
                while not stop_event.is_set():
                    ok, frame = await asyncio.to_thread(cap.read)
                    if not ok or frame is None:
                        await asyncio.sleep(0.5)
                        break
                    snap = await asyncio.to_thread(self._encode, cfg, frame)
                    if snap is not None:
                        async with self._lock:
                            self._latest[cfg.channel] = snap
                    await asyncio.sleep(delay)
            finally:
                try:
                    cap.release()
                except Exception:
                    pass
            await asyncio.sleep(1.0)

    def _encode(self, cfg: CameraConfig, frame: object) -> FrameSnapshot | None:
        try:
            h, w = frame.shape[:2]  # type: ignore
            ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, int(self.jpeg_quality)])
            if not ok:
                return None
            return FrameSnapshot(cfg.channel, time.time(), int(w), int(h), bytes(buf), frame)
        except Exception:
            return None
