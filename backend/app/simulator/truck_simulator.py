from __future__ import annotations

import asyncio
import random

from sqlalchemy import select

from app.config import settings
from app.database.models import Truck
from app.services.truck_service import persist_truck_state


GATE_XY = (58.0, 38.0)
INSIDE_XY = (48.0, 28.0)
DISPATCH_XY = (48.0, 10.0)


def _step_towards(x: float, y: float, tx: float, ty: float, step: float) -> tuple[float, float, float]:
    dx = tx - x
    dy = ty - y
    dist = (dx * dx + dy * dy) ** 0.5 or 1.0
    ux, uy = dx / dist, dy / dist
    nx = x + ux * min(step, dist)
    ny = y + uy * min(step, dist)
    return nx, ny, min(step, dist)


async def run_truck_simulation(session_factory, stop_event: asyncio.Event) -> None:
    """
    Simple but realistic gate cycle:
    outside -> gate -> inside(dispatch) -> gate -> outside.
    """
    while not stop_event.is_set():
        async with session_factory() as session:
            trucks = (await session.execute(select(Truck))).scalars().all()
            for t in trucks:
                step = random.uniform(0.6, 1.8)
                if t.current_status == "outside":
                    # occasionally enter factory
                    if random.random() < 0.12:
                        nx, ny, moved = _step_towards(t.x, t.y, GATE_XY[0], GATE_XY[1], step)
                        status = "inside" if (abs(nx - GATE_XY[0]) < 0.8 and abs(ny - GATE_XY[1]) < 0.8) else "outside"
                        assigned = "Gate" if status == "outside" else "Gate"
                        loc = "gate_approach" if status == "outside" else "gate"
                    else:
                        nx, ny, moved = t.x, t.y, 0.0
                        status = "outside"
                        assigned = "outside"
                        loc = "outside"
                else:
                    # inside: bounce between dispatch and inside
                    target = DISPATCH_XY if random.random() < 0.5 else INSIDE_XY
                    nx, ny, moved = _step_towards(t.x, t.y, target[0], target[1], step)
                    status = "inside"
                    assigned = "Dispatch" if target == DISPATCH_XY else "Warehouse"
                    loc = assigned.lower()
                    # occasionally exit via gate
                    if random.random() < 0.06:
                        nx, ny, moved = _step_towards(nx, ny, GATE_XY[0], GATE_XY[1], step)
                        if abs(nx - GATE_XY[0]) < 0.9 and abs(ny - GATE_XY[1]) < 0.9:
                            status = "outside"
                            assigned = "outside"
                            loc = "outside"

                state = {
                    "x": max(0.0, min(60.0, nx)),
                    "y": max(0.0, min(40.0, ny)),
                    "speed": moved / max(settings.simulation_tick_seconds, 0.1),
                    "confidence_score": round(random.uniform(0.75, 0.95), 3),
                    "current_status": status,
                    "assigned_zone": assigned,
                    "current_location": loc,
                }
                await persist_truck_state(session, t, state)

            await session.commit()

        await asyncio.sleep(settings.simulation_tick_seconds)

