"""Backpressure-aware coalescing broadcaster.

Some workloads (cart updates at 30+ Hz × N carts) flood the websocket fanout
with redundant messages — the dashboard only needs the *latest* state per
cart per render frame. This module batches updates by cart_id, dropping older
messages when a newer one arrives, and emits at a configurable maximum
frequency.

It's used as an opt-in helper; the legacy ``broadcast_*`` paths still work.
"""

from __future__ import annotations

import asyncio
import time
from typing import Awaitable, Callable


class CoalescingBroadcaster:
    def __init__(self, send: Callable[[dict], Awaitable[None]], *, min_interval_s: float = 0.05) -> None:
        self.send = send
        self.min_interval_s = min_interval_s
        self._latest: dict[str, dict] = {}
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()

    async def submit(self, key: str, payload: dict) -> None:
        async with self._lock:
            self._latest[key] = payload

    async def run(self, stop_event: asyncio.Event) -> None:
        while not stop_event.is_set():
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=self.min_interval_s)
            except asyncio.TimeoutError:
                pass
            if stop_event.is_set():
                break
            async with self._lock:
                pending = list(self._latest.values())
                self._latest.clear()
            for payload in pending:
                try:
                    await self.send(payload)
                except Exception:
                    continue
