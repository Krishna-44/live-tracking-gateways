from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import MovementEvent, Truck, TruckHistory
from app.websocket.broadcaster import broadcast_truck_gate, broadcast_truck_update


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


async def persist_truck_state(session: AsyncSession, truck: Truck, state: dict) -> None:
    prev_status = truck.current_status
    prev_zone = truck.assigned_zone

    truck.x = float(state["x"])
    truck.y = float(state["y"])
    truck.speed = float(state.get("speed", 0.0))
    truck.confidence_score = float(state.get("confidence_score", 0.8))
    truck.assigned_zone = str(state.get("assigned_zone", truck.assigned_zone))
    truck.current_location = str(state.get("current_location", truck.current_location or truck.assigned_zone))
    truck.current_status = str(state.get("current_status", truck.current_status))

    session.add(
        TruckHistory(
            truck_id_ref=truck.id,
            x=truck.x,
            y=truck.y,
            zone=truck.assigned_zone,
            status=truck.current_status,
            confidence=truck.confidence_score,
        )
    )

    # Gate logic: outside <-> inside transitions are treated as gate events.
    if prev_status != truck.current_status:
        now = _utcnow()
        if prev_status == "outside" and truck.current_status == "inside":
            truck.entry_time = truck.entry_time or now
            session.add(
                MovementEvent(
                    asset_kind="truck",
                    asset_id=truck.truck_id,
                    event_type="gate_entry",
                    from_zone=prev_zone or "outside",
                    to_zone=truck.assigned_zone,
                    speed=truck.speed,
                    confidence=truck.confidence_score,
                )
            )
            await broadcast_truck_gate(
                {
                    "truck_id": truck.truck_id,
                    "plate_number": truck.plate_number,
                    "event": "entry",
                    "at": now.isoformat(),
                }
            )

        if prev_status == "inside" and truck.current_status == "outside":
            truck.exit_time = now
            if truck.entry_time:
                truck.trip_duration = max(0.0, (truck.exit_time - truck.entry_time).total_seconds())
            session.add(
                MovementEvent(
                    asset_kind="truck",
                    asset_id=truck.truck_id,
                    event_type="gate_exit",
                    from_zone=prev_zone or truck.assigned_zone,
                    to_zone="outside",
                    speed=truck.speed,
                    confidence=truck.confidence_score,
                )
            )
            await broadcast_truck_gate(
                {
                    "truck_id": truck.truck_id,
                    "plate_number": truck.plate_number,
                    "event": "exit",
                    "at": now.isoformat(),
                    "trip_duration_s": truck.trip_duration,
                }
            )

    await broadcast_truck_update(
        {
            "truck_id": truck.truck_id,
            "plate_number": truck.plate_number,
            "driver_name": truck.driver_name,
            "cargo_type": truck.cargo_type,
            "x": truck.x,
            "y": truck.y,
            "speed": truck.speed,
            "confidence_score": truck.confidence_score,
            "entry_time": truck.entry_time.isoformat() if truck.entry_time else None,
            "exit_time": truck.exit_time.isoformat() if truck.exit_time else None,
            "current_status": truck.current_status,
            "current_location": truck.current_location,
            "trip_duration": truck.trip_duration,
            "assigned_zone": truck.assigned_zone,
        }
    )

