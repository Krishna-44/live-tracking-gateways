import asyncio
import random

from sqlalchemy import select

from app.config import settings
from app.database.models import Cart, Gateway
from app.paths.lane_graph import GRAPH, nearest_node, neighbors
from app.scanner.gateway_scanner import scanner as rf_scanner
from app.services.cart_service import persist_cart_state
from app.services.localization_service import Localizer
from app.simulator.gateway_simulator import gateway_scores
from app.websocket.broadcaster import broadcast_cart_update


def _next_waypoint(cart_id: str, current_node_id: str, history: dict[str, str]) -> str:
    """Pick a neighbouring lane node, biased to keep walking forward."""
    candidates = [n.id for n in neighbors(current_node_id)]
    if not candidates:
        return current_node_id
    last = history.get(cart_id)
    forward = [c for c in candidates if c != last]
    pick_pool = forward or candidates
    return random.choice(pick_pool)


async def run_simulation(session_factory, stop_event: asyncio.Event) -> None:
    localizer = Localizer()
    targets: dict[str, str] = {}
    last_node: dict[str, str] = {}

    while not stop_event.is_set():
        async with session_factory() as session:
            carts = (await session.execute(select(Cart))).scalars().all()
            gateways = (await session.execute(select(Gateway))).scalars().all()
            gw = [{"gateway_id": g.gateway_id, "x": g.x, "y": g.y, "zone": g.zone} for g in gateways]

            for c in carts:
                target_id = targets.get(c.cart_id)
                if not target_id or target_id not in GRAPH.nodes:
                    target_id = nearest_node(c.x, c.y).id
                    targets[c.cart_id] = target_id

                target = GRAPH.nodes[target_id]
                dx = target.x - c.x
                dy = target.y - c.y
                d = (dx * dx + dy * dy) ** 0.5
                if d < 0.6:
                    nxt = _next_waypoint(c.cart_id, target_id, last_node)
                    last_node[c.cart_id] = target_id
                    targets[c.cart_id] = nxt
                    target = GRAPH.nodes[nxt]
                    dx = target.x - c.x
                    dy = target.y - c.y
                    d = (dx * dx + dy * dy) ** 0.5 or 1.0

                step = min(settings.max_speed_mps * 0.45, d)
                vx = (dx / d) * step + random.uniform(-0.18, 0.18)
                vy = (dy / d) * step + random.uniform(-0.18, 0.18)
                c.x = max(0, min(60, c.x + vx))
                c.y = max(0, min(40, c.y + vy))
                c.speed = (vx * vx + vy * vy) ** 0.5

                state = localizer.localize(c, gw)
                rf_samples = getattr(localizer, "_last_raw_scores", {}) or {}
                for gid, rssi in rf_samples.items():
                    rf_scanner.record(gid, c.beacon_id, rssi)
                if rf_samples:
                    state["last_rssi"] = round(max(rf_samples.values()), 1)
                await persist_cart_state(session, c, state)
                await broadcast_cart_update(state)

            await session.commit()
        await asyncio.sleep(settings.simulation_tick_seconds)
