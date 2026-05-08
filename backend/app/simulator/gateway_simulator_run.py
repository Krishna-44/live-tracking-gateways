from __future__ import annotations

import asyncio
import random
import time

from sqlalchemy import select

from app.config import settings
from app.database.models import Gateway, GatewayMetric
from app.websocket.broadcaster import broadcast_gateway_health


async def run_gateway_simulation(session_factory, stop_event: asyncio.Event) -> None:
    """Simulate packet fluctuation, occasional offline, persist gateway_metrics."""
    while not stop_event.is_set():
        async with session_factory() as session:
            gateways = (await session.execute(select(Gateway))).scalars().all()
            payload: list[dict] = []
            for g in gateways:
                if random.random() < 0.015:
                    g.status = "offline"
                elif g.status == "offline" and random.random() < 0.35:
                    g.status = "online"

                base = 4.0 + random.uniform(-1.5, 2.5)
                if g.status != "online":
                    g.packet_rate = max(0.0, g.packet_rate * 0.85)
                    sq = 0.05
                else:
                    g.packet_rate = max(0.5, min(25.0, (g.packet_rate or base) * 0.85 + random.uniform(0.5, 3.0)))
                    sq = round(random.uniform(0.55, 0.98), 3)

                session.add(
                    GatewayMetric(
                        gateway_id=g.gateway_id,
                        packet_rate=g.packet_rate,
                        signal_quality=sq,
                        online=g.status == "online",
                    )
                )
                payload.append(
                    {
                        "gateway_id": g.gateway_id,
                        "zone": g.zone,
                        "x": g.x,
                        "y": g.y,
                        "status": g.status,
                        "packet_rate": round(g.packet_rate, 3),
                        "signal_quality": sq,
                        "signal_range": getattr(g, "signal_range", 12.0) or 12.0,
                    }
                )

            await session.commit()
            await broadcast_gateway_health({"gateways": payload, "ts": time.time()})

        await asyncio.sleep(max(0.5, settings.simulation_tick_seconds))
