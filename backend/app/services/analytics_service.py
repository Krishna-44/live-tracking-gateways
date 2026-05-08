from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Analytics, Cart, CongestionEvent, Gateway, Truck


async def compute_metrics(session: AsyncSession) -> dict:
    total = (await session.execute(select(func.count(Cart.id)))).scalar_one()
    idle = (await session.execute(select(func.count(Cart.id)).where(Cart.speed < 0.1))).scalar_one()
    avg_conf = (await session.execute(select(func.avg(Cart.confidence_score)))).scalar() or 0.0
    avg_sig = (await session.execute(select(func.avg(Cart.signal_quality)))).scalar() or 0.0
    gw_rate = (await session.execute(select(func.avg(Gateway.packet_rate)))).scalar() or 0.0
    gw_online = (
        await session.execute(select(func.count(Gateway.id)).where(Gateway.status == "online"))
    ).scalar_one()
    gw_total = (await session.execute(select(func.count(Gateway.id)))).scalar_one()

    active_trucks = (
        await session.execute(select(func.count(Truck.id)).where(Truck.current_status == "inside"))
    ).scalar_one()
    avg_turnaround = (
        await session.execute(select(func.avg(Truck.trip_duration)).where(Truck.trip_duration > 0))
    ).scalar() or 0.0

    # Zone occupancy
    zone_rows = (await session.execute(select(Cart.current_zone, func.count(Cart.id)).group_by(Cart.current_zone))).all()
    congestion_zones = sum(1 for z, c in zone_rows if z and c >= 6)

    # Congestion events rolling count (last 15 min) - SQLite: julianday diff.
    recent_congestion = (
        await session.execute(
            select(func.count(CongestionEvent.id)).where(
                (func.julianday("now") - func.julianday(CongestionEvent.started_at)) * 1440 < 15
            )
        )
    ).scalar_one()

    metrics = {
        "active_carts": int(total),
        "idle_carts": int(idle),
        "confidence_avg": round(float(avg_conf), 3),
        "signal_quality_avg": round(float(avg_sig), 3),
        "gateway_packet_rate": round(float(gw_rate), 3),
        "gateway_online_rate": round(float(gw_online / max(1, gw_total)), 3),
        "throughput": int(total - idle),
        "active_trucks": int(active_trucks),
        "truck_turnaround_avg_s": round(float(avg_turnaround), 2),
        "congestion_zones": int(congestion_zones),
        "recent_congestion_events_15m": int(recent_congestion),
    }

    for z, c in zone_rows:
        if z:
            metrics[f"zone_occ_{str(z).replace(' ', '_')}"] = int(c)

    for k, v in metrics.items():
        session.add(Analytics(metric=k, value=float(v)))
    return metrics

