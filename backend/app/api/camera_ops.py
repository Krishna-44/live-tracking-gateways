"""Camera operational endpoints: discovery, health, test, MJPEG streaming.

These endpoints sit alongside the provisioning CRUD (``/admin/cameras``) and
expose the *operational* surface the dashboard talks to:

* ``/camera/list``               — operational list including online/offline state
* ``/camera/discover``           — ONVIF-style discovery (best-effort; no-op when no SSDP)
* ``/camera/health``             — per-channel health/diagnostics summary
* ``/camera/test-stream``        — validate a candidate RTSP URL works
* ``/camera/{ch}/reconnect``     — force RTSP reconnect on a single channel
* ``/camera/{ch}/snapshot``      — already exists in main.py
* ``/camera/{ch}/stream``        — MJPEG multipart stream
"""

from __future__ import annotations

import asyncio
import logging
import socket
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.database.models_extra import CameraRecord

log = logging.getLogger(__name__)

router = APIRouter(prefix="/camera", tags=["camera-ops"])


def _record_to_status(r: CameraRecord) -> dict:
    age = None
    if r.last_frame_at:
        age = (datetime.now(timezone.utc) - r.last_frame_at).total_seconds()
    return {
        "channel": r.channel,
        "name": r.name,
        "zone": r.zone,
        "ip_address": r.ip_address,
        "rtsp_configured": bool(r.rtsp_url),
        "enabled": r.enabled,
        "online": r.online,
        "last_frame_age_s": age,
        "last_error": r.last_error,
    }


@router.get("/list")
async def camera_list(db: AsyncSession = Depends(get_db)) -> list[dict]:
    """Combine live :class:`CameraConfig` registry with persisted records."""
    from app.camera.registry import all_cameras

    persisted = {r.channel: r for r in (await db.execute(select(CameraRecord))).scalars().all()}
    out: list[dict] = []
    for cfg in all_cameras():
        rec = persisted.get(cfg.channel)
        if rec is not None:
            out.append(_record_to_status(rec))
        else:
            out.append(
                {
                    "channel": cfg.channel,
                    "name": cfg.channel,
                    "zone": cfg.zone,
                    "ip_address": None,
                    "rtsp_configured": bool(cfg.rtsp_url),
                    "enabled": True,
                    "online": False,
                    "last_frame_age_s": None,
                    "last_error": None,
                }
            )
    seen = {r["channel"] for r in out}
    for r in persisted.values():
        if r.channel not in seen:
            out.append(_record_to_status(r))
    return out


class CameraDiscoveryRequest(BaseModel):
    cidr: str | None = None
    onvif_port: int = 80
    timeout_s: float = 1.5


@router.post("/discover")
async def camera_discover(req: CameraDiscoveryRequest) -> dict:
    """Best-effort ONVIF discovery (TCP port-scan within a CIDR).

    A real ONVIF discovery would use SSDP/WS-Discovery on UDP 3702, which
    requires a multicast-friendly network. We do a light TCP probe of the
    ONVIF port — sufficient to tell operators "yes this candidate is
    reachable" while keeping the deploy footprint minimal. Returns the list
    of reachable hosts.
    """
    if not req.cidr:
        return {"discovered": [], "note": "no cidr supplied"}
    try:
        import ipaddress

        net = ipaddress.ip_network(req.cidr, strict=False)
    except Exception:
        raise HTTPException(400, "invalid cidr")

    targets = [str(h) for h in list(net.hosts())[:256]]
    discovered: list[dict] = []

    async def probe(host: str) -> None:
        try:
            fut = asyncio.open_connection(host, req.onvif_port)
            reader, writer = await asyncio.wait_for(fut, timeout=req.timeout_s)
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
            discovered.append({"host": host, "onvif_port": req.onvif_port})
        except Exception:
            return

    sem = asyncio.Semaphore(64)

    async def run(host: str) -> None:
        async with sem:
            await probe(host)

    await asyncio.gather(*(run(h) for h in targets))
    return {"discovered": discovered, "count": len(discovered)}


@router.get("/health")
async def camera_health(db: AsyncSession = Depends(get_db)) -> dict:
    rows = await camera_list(db)
    online = sum(1 for r in rows if r["online"])
    return {
        "online": online,
        "offline": len(rows) - online,
        "total": len(rows),
        "channels": rows,
    }


class TestStreamRequest(BaseModel):
    rtsp_url: str
    timeout_s: float = 4.0


@router.post("/test-stream")
async def test_stream(req: TestStreamRequest) -> dict:
    """Open an RTSP URL just long enough to confirm a frame arrives.

    Falls back to a TCP-only handshake when OpenCV is missing.
    """
    try:
        import cv2  # type: ignore
    except Exception:
        cv2 = None

    started = time.time()
    if cv2 is None:
        try:
            from urllib.parse import urlparse

            u = urlparse(req.rtsp_url)
            host = u.hostname
            port = u.port or 554
            if not host:
                raise HTTPException(400, "missing host in rtsp url")
            await asyncio.wait_for(asyncio.open_connection(host, port), timeout=req.timeout_s)
            return {"ok": True, "method": "tcp-handshake", "elapsed_s": round(time.time() - started, 3)}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _probe() -> tuple[bool, str | None]:
        cap = cv2.VideoCapture(req.rtsp_url, cv2.CAP_FFMPEG)
        try:
            ok, frame = cap.read()
            return bool(ok and frame is not None), None if ok else "no-frame"
        finally:
            cap.release()

    try:
        ok, err = await asyncio.wait_for(asyncio.to_thread(_probe), timeout=req.timeout_s)
        return {"ok": ok, "error": err, "elapsed_s": round(time.time() - started, 3)}
    except asyncio.TimeoutError:
        return {"ok": False, "error": "timeout", "elapsed_s": round(time.time() - started, 3)}


@router.post("/{channel}/reconnect")
async def camera_reconnect(channel: str) -> dict:
    """Signal the live :class:`CameraManager` to drop its current capture."""
    from app.camera.runtime import camera_manager

    if camera_manager is None:
        return {"ok": False, "reason": "camera manager not running"}
    await camera_manager.request_reconnect(channel)
    return {"ok": True, "channel": channel}


class CameraDetectionIn(BaseModel):
    cart_id: str
    x: float
    y: float
    confidence: float = 0.9
    channel: str | None = None
    tag_id: int | None = None


@router.post("/detection")
async def push_detection(payload: CameraDetectionIn) -> dict:
    """Inject a camera detection from an external CV service.

    The localizer will fuse this with the next BLE-derived position.  Any
    upstream sensor (eg. a separate ML inference container) that produces
    world coordinates can call this endpoint instead of running OpenCV in the
    backend itself.
    """
    from app.camera.state import CameraFix, push_fix
    import time as _time

    await push_fix(
        CameraFix(
            cart_id=payload.cart_id,
            cam_x=float(payload.x),
            cam_y=float(payload.y),
            confidence=max(0.0, min(0.99, float(payload.confidence))),
            camera_channel=payload.channel,
            tag_id=payload.tag_id,
            ts=_time.time(),
        )
    )
    return {"ok": True, "cart_id": payload.cart_id}


@router.get("/{channel}/stream")
async def mjpeg_stream(channel: str, fps: int = Query(default=10, ge=1, le=30)) -> StreamingResponse:
    """MJPEG multipart streaming.

    Browsers can render this directly via ``<img src="…/stream">``. We pace the
    output to ``fps`` so a few clients don't saturate the camera capture
    pipeline — frames are pulled from the same JPEG snapshot the manager keeps
    in memory.
    """
    from app.camera.runtime import camera_manager

    if camera_manager is None:
        raise HTTPException(503, "cameras disabled")

    delay = 1.0 / fps
    boundary = b"--frame"

    async def generator():
        while True:
            jpeg = await camera_manager.latest_frame_jpeg(channel)
            if jpeg:
                yield boundary + b"\r\n"
                yield b"Content-Type: image/jpeg\r\n"
                yield f"Content-Length: {len(jpeg)}\r\n\r\n".encode()
                yield jpeg
                yield b"\r\n"
            await asyncio.sleep(delay)

    return StreamingResponse(
        generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store"},
    )
