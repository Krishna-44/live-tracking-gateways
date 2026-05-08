from __future__ import annotations

import asyncio
import time

from fastapi import WebSocket


class ConnectionManager:
    def __init__(self) -> None:
        self.active: set[WebSocket] = set()
        self._queues: dict[WebSocket, asyncio.Queue[dict]] = {}
        self._sender_tasks: dict[WebSocket, asyncio.Task] = {}
        self._last_seen_s: dict[WebSocket, float] = {}

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.active.add(ws)
        self._last_seen_s[ws] = time.time()
        q: asyncio.Queue[dict] = asyncio.Queue(maxsize=500)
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

    def mark_seen(self, ws: WebSocket) -> None:
        self._last_seen_s[ws] = time.time()

    def connection_count(self) -> int:
        return len(self.active)

    def disconnect_stale(self, *, max_age_s: float) -> int:
        now = time.time()
        stale = [ws for ws, ts in self._last_seen_s.items() if (now - ts) > max_age_s]
        for ws in stale:
            self.disconnect(ws)
        return len(stale)

    async def _sender(self, ws: WebSocket, q: asyncio.Queue[dict]) -> None:
        try:
            while True:
                payload = await q.get()
                await ws.send_json(payload)
        except asyncio.CancelledError:
            return
        except Exception:
            self.disconnect(ws)

    async def broadcast(self, payload: dict) -> None:
        for ws in list(self.active):
            q = self._queues.get(ws)
            if not q:
                self.disconnect(ws)
                continue
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                # Backpressure protection: disconnect slow clients.
                self.disconnect(ws)


manager = ConnectionManager()

