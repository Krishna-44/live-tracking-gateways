"""Packet deduplication for BLE gateway ingestion.

Multiple gateways can broadcast the same BLE advertisement on the same air
slot, and gateway batch APIs can replay packets on reconnect. We deduplicate
by ``(gateway_id, beacon_mac, sequence)`` with a TTL ring buffer.

Falls back to ``(gateway_id, beacon_mac, rssi_bucket, ts_bucket)`` when the
sequence number is missing.
"""

from __future__ import annotations

import time
from collections import OrderedDict


class PacketDeduper:
    def __init__(self, *, ttl_s: float = 12.0, max_size: int = 50_000) -> None:
        self.ttl_s = ttl_s
        self.max_size = max_size
        self._seen: "OrderedDict[tuple, float]" = OrderedDict()

    def _gc(self, now: float) -> None:
        cutoff = now - self.ttl_s
        while self._seen:
            key, ts = next(iter(self._seen.items()))
            if ts >= cutoff:
                break
            self._seen.popitem(last=False)
        while len(self._seen) > self.max_size:
            self._seen.popitem(last=False)

    def is_duplicate(
        self,
        gateway_id: str,
        beacon_mac: str,
        sequence: int | None,
        rssi: float,
        timestamp: float | None = None,
    ) -> bool:
        now = time.time()
        if sequence is not None:
            key = ("seq", gateway_id, beacon_mac, int(sequence))
        else:
            key = (
                "approx",
                gateway_id,
                beacon_mac,
                int(round(rssi)),
                int((timestamp or now) // 0.5),
            )
        self._gc(now)
        if key in self._seen:
            self._seen.move_to_end(key)
            return True
        self._seen[key] = now
        return False

    def __len__(self) -> int:
        return len(self._seen)
