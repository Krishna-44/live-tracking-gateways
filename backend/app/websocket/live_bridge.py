"""Live (dashboard-shaped) WebSocket connection set.

Mirrors the legacy ``/ws`` connection manager but is dedicated to the
single-file dashboard which expects *flat* messages — i.e. ``{type: ...,
beacon_mac: ...}`` rather than the typed ``{type, data}`` envelope used by the
React frontend.  The legacy ``/ws`` channel keeps working unchanged.
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Iterable

from fastapi import WebSocket


class LiveConnectionManager:
    def __init__(self) -> None:
        self.active: set[WebSocket] = set()
        self._queues: dict[WebSocket, asyncio.Queue[dict]] = {}
        self._sender_tasks: dict[WebSocket, asyncio.Task] = {}
        self._last_seen_s: dict[WebSocket, float] = {}

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.active.add(ws)
        self._last_seen_s[ws] = time.time()
        q: asyncio.Queue[dict] = asyncio.Queue(maxsize=2000)
        self._queues[ws] = q
        self._sender_tasks[ws] = asyncio.create_task(self._sender(ws, q))

    def disconnect(self, ws: WebSocket) -> None:
        self.active.discard(ws)
        self._last_seen_s.pop(ws, None)
        q = self._queues.pop(ws, None)
        task = self._sender_tasks.pop(ws, None)
        if task:
            task.cancel()
        if q:
            while not q.empty():
                try:
                    q.get_nowait()
                except Exception:
                    break

    def connection_count(self) -> int:
        return len(self.active)

    async def _sender(self, ws: WebSocket, q: asyncio.Queue[dict]) -> None:
        try:
            while True:
                payload = await q.get()
                await ws.send_text(json.dumps(payload))
        except asyncio.CancelledError:
            return
        except Exception:
            self.disconnect(ws)

    async def broadcast(self, payload: dict) -> None:
        for ws in list(self.active):
            q = self._queues.get(ws)
            if q is None:
                continue
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                self.disconnect(ws)

    async def broadcast_many(self, payloads: Iterable[dict]) -> None:
        for p in payloads:
            await self.broadcast(p)


live_manager = LiveConnectionManager()


def cart_state_to_live(state: dict) -> dict:
    """Translate an internal Localizer state dict into the dashboard shape."""
    from app.api.dashboard_compat import zone_slug

    return {
        "type": "cart_update",
        "beacon_mac": state.get("beacon_id") or state.get("beacon_mac") or state.get("cart_id"),
        "cart_id": state.get("cart_id"),
        "zone_id": zone_slug(state.get("current_zone")),
        "zone_name": state.get("current_zone"),
        "x": state.get("x"),
        "y": state.get("y"),
        "speed": state.get("speed"),
        "confidence": state.get("confidence_score"),
        "signal_quality": state.get("signal_quality"),
        "battery": state.get("battery", 100),
        "gateway_id": state.get("gateway_assignment"),
        "last_rssi": state.get("last_rssi"),
        "updated_at": state.get("updated_at"),
        "fusion_source": state.get("fusion_source", "ble"),
        "camera_confidence": state.get("camera_confidence"),
        "camera_channel": state.get("camera_channel"),
        "tag_id": state.get("tag_id"),
    }
