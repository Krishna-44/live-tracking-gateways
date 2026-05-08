from app.websocket.live_bridge import cart_state_to_live, live_manager
from app.websocket.manager import manager


async def broadcast_cart_update(state: dict) -> None:
    await manager.broadcast({"type": "cart_update", "data": state})
    try:
        await live_manager.broadcast(cart_state_to_live(state))
    except Exception:
        pass


async def broadcast_alert(alert: dict) -> None:
    await manager.broadcast({"type": "alert", "data": alert})


async def broadcast_analytics(metrics: dict) -> None:
    await manager.broadcast({"type": "analytics", "data": metrics})


async def broadcast_health(health: dict) -> None:
    await manager.broadcast({"type": "health", "data": health})


async def broadcast_truck_update(state: dict) -> None:
    await manager.broadcast({"type": "truck_update", "data": state})


async def broadcast_truck_gate(event: dict) -> None:
    await manager.broadcast({"type": "truck_gate", "data": event})


async def broadcast_gateway_health(payload: dict) -> None:
    await manager.broadcast({"type": "gateway_health", "data": payload})


async def broadcast_system_health(payload: dict) -> None:
    await manager.broadcast({"type": "system_health", "data": payload})


async def broadcast_camera_update(payload: dict) -> None:
    await manager.broadcast({"type": "camera_update", "data": payload})


async def broadcast_camera_detection(payload: dict) -> None:
    await manager.broadcast({"type": "camera_detection", "data": payload})


async def broadcast_ingestion_metrics(payload: dict) -> None:
    await manager.broadcast({"type": "ingestion_metrics", "data": payload})

