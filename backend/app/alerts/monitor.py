from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from sqlalchemy import func, select

from app.alerts.alert_engine import create_alert
from app.config import settings
from app.database.models import Cart, CongestionEvent, Gateway, Truck


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AlertDeduper:
    def __init__(self, min_interval_s: float = 30.0) -> None:
        self.min_interval_s = min_interval_s
        self._last: dict[str, float] = {}

    def should_emit(self, key: str, *, now_s: float) -> bool:
        last = self._last.get(key)
        if last is not None and (now_s - last) < self.min_interval_s:
            return False
        self._last[key] = now_s
        return True


async def run_alert_monitor(session_factory, stop_event: asyncio.Event) -> None:
    """
    Periodic rule-based monitor for:
    - beacon offline (cart not updated recently)
    - gateway offline
    - truck overstayed (inside too long)
    - congestion detected (too many carts in same zone)
    """
    dedupe = AlertDeduper(min_interval_s=45.0)
    idle_since: dict[str, float] = {}
    while not stop_event.is_set():
        try:
            async with session_factory() as session:
                now = _utcnow()
                now_s = now.timestamp()

                # Beacon offline (no updates recently)
                carts = (await session.execute(select(Cart))).scalars().all()
                for c in carts:
                    if not c.updated_at:
                        continue
                    age_s = (now - c.updated_at).total_seconds()
                    if age_s > 20 and dedupe.should_emit(f"cart_offline:{c.cart_id}", now_s=now_s):
                        await create_alert(
                            session,
                            "beacon_offline",
                            "high",
                            f"{c.cart_id} has not updated for {int(age_s)}s",
                            c.cart_id,
                        )

                    # Signal instability
                    if c.signal_quality < 0.25 and dedupe.should_emit(
                        f"signal_instability:{c.cart_id}", now_s=now_s
                    ):
                        await create_alert(
                            session,
                            "signal_instability",
                            "medium",
                            f"{c.cart_id} signal instability (quality={c.signal_quality:.2f})",
                            c.cart_id,
                        )

                    # Idle too long
                    if c.speed < 0.08:
                        started = idle_since.get(c.cart_id)
                        idle_since[c.cart_id] = started if started is not None else now_s
                        idle_s = now_s - idle_since[c.cart_id]
                        if idle_s > 60 and dedupe.should_emit(f"idle_too_long:{c.cart_id}", now_s=now_s):
                            await create_alert(
                                session,
                                "cart_idle_too_long",
                                "medium",
                                f"{c.cart_id} idle for {int(idle_s)}s in {c.current_zone}",
                                c.cart_id,
                            )
                    else:
                        idle_since.pop(c.cart_id, None)

                    # Unauthorized zone access (simple policy)
                    restricted = {"Machine Line B"}
                    if c.current_zone in restricted:
                        # deterministic pseudo-policy: even-numbered carts allowed
                        is_even = c.cart_id[-1].isdigit() and (int(c.cart_id[-1]) % 2 == 0)
                        if not is_even and dedupe.should_emit(f"unauth:{c.cart_id}:{c.current_zone}", now_s=now_s):
                            await create_alert(
                                session,
                                "unauthorized_zone_access",
                                "high",
                                f"{c.cart_id} unauthorized in {c.current_zone}",
                                c.cart_id,
                            )

                    # Abnormal movement
                    if c.speed > settings.max_speed_mps * 1.2 and dedupe.should_emit(
                        f"abnormal_speed:{c.cart_id}", now_s=now_s
                    ):
                        await create_alert(
                            session,
                            "abnormal_movement",
                            "high",
                            f"{c.cart_id} abnormal speed {c.speed:.2f} m/s",
                            c.cart_id,
                        )

                # Gateway offline
                gateways = (await session.execute(select(Gateway))).scalars().all()
                for g in gateways:
                    if g.status != "online" and dedupe.should_emit(f"gw_offline:{g.gateway_id}", now_s=now_s):
                        await create_alert(
                            session,
                            "gateway_offline",
                            "high",
                            f"{g.gateway_id} is offline (zone: {g.zone})",
                            g.gateway_id,
                        )

                # Truck overstayed
                trucks = (await session.execute(select(Truck))).scalars().all()
                for t in trucks:
                    if t.current_status != "inside" or not t.entry_time:
                        continue
                    age_s = (now - t.entry_time).total_seconds()
                    if age_s > 180 and dedupe.should_emit(f"truck_overstayed:{t.truck_id}", now_s=now_s):
                        await create_alert(
                            session,
                            "truck_overstayed",
                            "medium",
                            f"{t.truck_id} overstayed inside factory ({int(age_s)}s)",
                            t.truck_id,
                        )

                # Congestion detection (simple): carts per zone threshold
                rows = (
                    (
                        await session.execute(
                            select(Cart.current_zone, func.count(Cart.id)).group_by(Cart.current_zone)
                        )
                    )
                    .all()
                )
                for zone, cnt in rows:
                    if not zone:
                        continue
                    if cnt >= 6 and dedupe.should_emit(f"congestion:{zone}", now_s=now_s):
                        severity = "high" if cnt >= 10 else "medium"
                        session.add(CongestionEvent(zone=zone, severity=severity, cart_count=int(cnt)))
                        await create_alert(
                            session,
                            "congestion_detected",
                            severity,
                            f"Congestion in {zone}: {int(cnt)} carts",
                            zone,
                        )

                await session.commit()
        except Exception:
            # Don't crash the platform on monitoring issues.
            pass

        await asyncio.sleep(5.0)

