"""Async MQTT subscriber for BLE gateway packets.

Connects to a Mosquitto broker (or any MQTT 3.1/5 broker), subscribes to a
configurable topic pattern, deduplicates packets, and feeds parsed
observations to a callback. Designed to coexist with the cart simulator: when
``MQTT_ENABLED=false`` (the default) the subscriber is never started and the
rest of the system runs on simulated data.

Uses ``aiomqtt`` if installed, otherwise logs a warning and yields.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Awaitable, Callable

from app.ingestion.dedup import PacketDeduper
from app.ingestion.minew_parser import BleObservation, parse

log = logging.getLogger(__name__)

ObservationCallback = Callable[[BleObservation], Awaitable[None]]


class MqttSubscriber:
    def __init__(
        self,
        *,
        host: str,
        port: int,
        topic: str,
        client_id: str = "rtls-backend",
        username: str | None = None,
        password: str | None = None,
        keepalive: int = 30,
    ) -> None:
        self.host = host
        self.port = port
        self.topic = topic
        self.client_id = client_id
        self.username = username
        self.password = password
        self.keepalive = keepalive
        self.dedup = PacketDeduper(ttl_s=12.0)
        self._packets_in = 0
        self._packets_dropped_dup = 0
        self._packets_dropped_parse = 0

    @property
    def metrics(self) -> dict[str, int]:
        return {
            "packets_in": self._packets_in,
            "packets_deduped": self._packets_dropped_dup,
            "packets_unparseable": self._packets_dropped_parse,
            "dedup_cache_size": len(self.dedup),
        }

    async def run(self, on_observation: ObservationCallback, stop_event: asyncio.Event) -> None:
        try:
            import aiomqtt  # type: ignore
        except Exception:
            log.warning("aiomqtt not installed; MQTT ingestion disabled")
            await stop_event.wait()
            return

        backoff = 1.0
        while not stop_event.is_set():
            try:
                client_kwargs: dict = {
                    "hostname": self.host,
                    "port": self.port,
                    "identifier": self.client_id,
                    "keepalive": self.keepalive,
                }
                if self.username:
                    client_kwargs["username"] = self.username
                if self.password:
                    client_kwargs["password"] = self.password

                async with aiomqtt.Client(**client_kwargs) as client:
                    log.info("MQTT connected to %s:%s topic=%s", self.host, self.port, self.topic)
                    backoff = 1.0
                    await client.subscribe(self.topic)
                    async for message in client.messages:
                        if stop_event.is_set():
                            break
                        try:
                            payload = bytes(message.payload) if message.payload else b""
                            observations = parse(payload)
                            if not observations:
                                self._packets_dropped_parse += 1
                                continue
                            for obs in observations:
                                self._packets_in += 1
                                if self.dedup.is_duplicate(
                                    obs.gateway_id, obs.beacon_mac, obs.sequence, obs.rssi, obs.timestamp
                                ):
                                    self._packets_dropped_dup += 1
                                    continue
                                await on_observation(obs)
                        except Exception:
                            log.exception("error handling MQTT message")
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.warning("MQTT loop error (%s); reconnecting in %.1fs", e, backoff)
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=backoff)
                except asyncio.TimeoutError:
                    pass
                backoff = min(30.0, backoff * 1.7)
