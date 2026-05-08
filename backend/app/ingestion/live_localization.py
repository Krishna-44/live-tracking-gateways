"""Live BLE-over-MQTT ingestion → localization → DB → websocket bridge.

Bundles incoming :class:`BleObservation` rows by cart, runs them through the
existing :class:`Localizer`, persists position via :func:`persist_cart_state`,
and broadcasts ``cart_update`` events. Designed to coexist with — or fully
replace — the simulator: when both run, the latest accepted position wins.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict

from sqlalchemy import select

from app.database.models import BeaconSignal, Cart, Gateway
from app.ingestion.minew_parser import BleObservation
from app.services.cart_service import persist_cart_state
from app.services.localization_service import Localizer
from app.websocket.broadcaster import broadcast_cart_update

log = logging.getLogger(__name__)


class LiveLocalizationBridge:
    """Buffers BLE observations and runs the localization engine on a fixed cadence.

    Carts are matched by ``beacon_id == beacon_mac`` (case-insensitive). Unknown
    beacons are dropped silently to avoid creating ghost rows.
    """

    def __init__(self, session_factory, *, tick_seconds: float = 1.0) -> None:
        self.session_factory = session_factory
        self.tick_seconds = tick_seconds
        self.localizer = Localizer()
        self._buffer: dict[str, list[BleObservation]] = defaultdict(list)
        self._lock = asyncio.Lock()
        self._packets_processed = 0
        self._last_tick = 0.0

    @property
    def metrics(self) -> dict[str, float]:
        return {
            "packets_processed": float(self._packets_processed),
            "last_tick_age_s": max(0.0, time.time() - self._last_tick) if self._last_tick else 0.0,
            "buffered_beacons": float(len(self._buffer)),
        }

    async def on_observation(self, obs: BleObservation) -> None:
        async with self._lock:
            self._buffer[obs.beacon_mac.upper()].append(obs)

    async def run(self, stop_event: asyncio.Event) -> None:
        while not stop_event.is_set():
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=self.tick_seconds)
            except asyncio.TimeoutError:
                pass
            if stop_event.is_set():
                break
            await self._tick()

    async def _tick(self) -> None:
        async with self._lock:
            buffer = self._buffer
            self._buffer = defaultdict(list)
        if not buffer:
            return
        self._last_tick = time.time()

        async with self.session_factory() as session:
            carts_by_beacon: dict[str, Cart] = {}
            carts = (await session.execute(select(Cart))).scalars().all()
            for c in carts:
                if c.beacon_id:
                    carts_by_beacon[c.beacon_id.upper()] = c

            gateways = (await session.execute(select(Gateway))).scalars().all()
            gw_list = [
                {"gateway_id": g.gateway_id, "x": g.x, "y": g.y, "zone": g.zone}
                for g in gateways
            ]

            for beacon_mac, observations in buffer.items():
                cart = carts_by_beacon.get(beacon_mac)
                if cart is None:
                    continue
                latest_per_gw: dict[str, BleObservation] = {}
                for o in observations:
                    prev = latest_per_gw.get(o.gateway_id)
                    if prev is None or o.timestamp > prev.timestamp:
                        latest_per_gw[o.gateway_id] = o
                from app.scanner.gateway_scanner import scanner as rf_scanner

                for o in latest_per_gw.values():
                    self.localizer.feed_external_rssi(cart.cart_id, o.gateway_id, o.rssi)
                    rf_scanner.record(o.gateway_id, o.beacon_mac, o.rssi)
                    session.add(
                        BeaconSignal(
                            cart_id_ref=cart.id,
                            gateway_id=o.gateway_id,
                            rssi=o.rssi,
                            noise=0.0,
                            quality=0.0,
                        )
                    )
                self._packets_processed += len(observations)

                state = self.localizer.localize(cart, gw_list)
                await persist_cart_state(session, cart, state)
                await broadcast_cart_update(state)

            await session.commit()
