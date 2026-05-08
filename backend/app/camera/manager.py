"""Camera manager.

Glues the RTSP ingestor, fiducial detectors, and BLE fusion layer together,
and emits two websocket channels:

* ``camera_update`` — high-level status: which channel is active, last
  detection, fusion-ready flag (also broadcast by the placeholder loop).
* ``camera_detection`` — every accepted fiducial detection: cart_id (when
  known), tag_id, world coordinates, confidence, channel.

Frames themselves are exposed via the HTTP endpoint
``GET /camera/{channel}/snapshot`` so clients can pull JPEGs without
overloading the websocket. The frontend can show this as an `<img>` source
that polls every second.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Awaitable, Callable

from app.camera.detectors import AprilTagDetector, ArucoDetector, FiducialDetection, detect_all
from app.camera.registry import CameraConfig, all_cameras, by_channel
from app.camera.rtsp_ingest import RtspIngest
from app.camera.state import CameraFix, push_fix
from app.websocket.broadcaster import broadcast_camera_detection, broadcast_camera_update

log = logging.getLogger(__name__)


CartLookup = Callable[[int], Awaitable[str | None]]


class CameraManager:
    def __init__(self, cameras: list[CameraConfig] | None = None, *, fps: float = 6.0) -> None:
        self.cameras = cameras or all_cameras()
        self.ingest = RtspIngest(self.cameras, fps=fps)
        self.april = AprilTagDetector()
        self.aruco = ArucoDetector()
        self._last_detection_per_channel: dict[str, FiducialDetection] = {}
        self._tag_to_cart: dict[int, str] = {}
        self._reconnect_requested: set[str] = set()

    async def request_reconnect(self, channel: str) -> None:
        self._reconnect_requested.add(channel)

    def map_tag(self, tag_id: int, cart_id: str) -> None:
        self._tag_to_cart[int(tag_id)] = cart_id

    def cart_for_tag(self, tag_id: int) -> str | None:
        return self._tag_to_cart.get(int(tag_id))

    async def latest_frame_jpeg(self, channel: str) -> bytes | None:
        snap = await self.ingest.latest_frame(channel)
        return snap.jpeg if snap else None

    def last_detection(self, channel: str) -> FiducialDetection | None:
        return self._last_detection_per_channel.get(channel)

    async def run(self, stop_event: asyncio.Event) -> None:
        ingest_task = asyncio.create_task(self.ingest.run(stop_event))
        detect_task = asyncio.create_task(self._detection_loop(stop_event))
        try:
            await asyncio.gather(ingest_task, detect_task)
        except asyncio.CancelledError:
            ingest_task.cancel()
            detect_task.cancel()
            raise

    async def _detection_loop(self, stop_event: asyncio.Event) -> None:
        period = 1.0 / max(1.0, self.ingest.fps)
        detectors = [self.april, self.aruco]
        active_channel: str | None = None
        while not stop_event.is_set():
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=period)
            except asyncio.TimeoutError:
                pass
            if stop_event.is_set():
                break
            best_for_channel: dict[str, FiducialDetection] = {}
            for cfg in self.cameras:
                snap = await self.ingest.latest_frame(cfg.channel)
                if snap is None:
                    continue
                detections = detect_all(detectors, snap.raw)
                if not detections:
                    continue
                detections.sort(key=lambda d: d.confidence, reverse=True)
                top = detections[0]
                best_for_channel[cfg.channel] = top
                self._last_detection_per_channel[cfg.channel] = top
                cart_id = self._tag_to_cart.get(top.tag_id)
                wx, wy = cfg.pixel_to_world(top.cx, top.cy)
                if cart_id:
                    await push_fix(
                        CameraFix(
                            cart_id=cart_id,
                            cam_x=float(wx),
                            cam_y=float(wy),
                            confidence=float(top.confidence),
                            camera_channel=cfg.channel,
                            tag_id=int(top.tag_id),
                            ts=time.time(),
                        )
                    )
                await broadcast_camera_detection(
                    {
                        "channel": cfg.channel,
                        "zone": cfg.zone,
                        "tag_family": top.family,
                        "tag_id": top.tag_id,
                        "cart_id": cart_id,
                        "x": round(wx, 2),
                        "y": round(wy, 2),
                        "confidence": round(top.confidence, 3),
                        "ts": time.time(),
                    }
                )

            if best_for_channel:
                channel = max(best_for_channel.items(), key=lambda kv: kv[1].confidence)[0]
                if channel != active_channel:
                    active_channel = channel
                cfg = by_channel(channel)
                top = best_for_channel[channel]
                await broadcast_camera_update(
                    {
                        "channel": channel,
                        "zone": cfg.zone if cfg else None,
                        "status": "tracking",
                        "fusion_ready": True,
                        "tag_id": top.tag_id,
                        "confidence": round(top.confidence, 3),
                        "message": f"{top.family} #{top.tag_id} locked",
                    }
                )
