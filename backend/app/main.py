import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import alerts, analytics, carts, gateways, heatmap, health, history, playback, trucks, zones
from app.api import calibration as calibration_api
from app.api import camera_ops, dashboard_compat, gateway_rf, geometry as geometry_api
from app.api import replay_engine as replay_api
from app.camera.manager import CameraManager
from app.camera.runtime import set_camera_manager
from app.config import settings
from app.database.db import SessionLocal, engine
from app.database.migrate import ensure_sqlite_schema
from app.database.models import Base
from app.database.models_extra import (  # noqa: F401  (registers tables on Base.metadata)
    CameraDetectionRow,
    CameraRecord,
    FusedPosition,
    FusionMetric,
    GatewayScanResult,
    GeoFence,
    GeometryBlueprint,
    RfCalibrationSnapshot,
    TagAssignment,
)
from app.database.seed import seed_data
from app.alerts.monitor import run_alert_monitor
from app.diagnostics import router as diagnostics_router
from app.ingestion.live_localization import LiveLocalizationBridge
from app.ingestion.mqtt_subscriber import MqttSubscriber
from app.observability import counter_inc, gauge_set, install_observability
from app.provisioning import routers as provisioning_routers
from app.services.analytics_service import compute_metrics
from sqlalchemy import func, select

from app.database.models import Cart, Gateway, SystemHealth, Truck
from app.simulator.cart_simulator import run_simulation
from app.simulator.gateway_simulator_run import run_gateway_simulation
from app.simulator.truck_simulator import run_truck_simulation
from app.utils.logger import configure_logging
from app.websocket.broadcaster import (
    broadcast_analytics,
    broadcast_camera_update,
    broadcast_ingestion_metrics,
    broadcast_system_health,
)
from app.websocket.manager import manager
from app.cache import redis_client

configure_logging()
_stop = asyncio.Event()
_tasks: list[asyncio.Task] = []
_camera_manager: CameraManager | None = None
_mqtt_subscriber: MqttSubscriber | None = None
_live_bridge: LiveLocalizationBridge | None = None


async def _analytics_loop() -> None:
    while not _stop.is_set():
        async with SessionLocal() as s:
            m = await compute_metrics(s)
            await s.commit()
            await broadcast_analytics(m)
        await asyncio.sleep(3)


async def _ws_sweeper_loop() -> None:
    while not _stop.is_set():
        manager.disconnect_stale(max_age_s=60.0)
        await asyncio.sleep(10.0)


async def _system_telemetry_loop() -> None:
    """Persist SystemHealth rows and broadcast `system_health` websocket events."""
    import random

    while not _stop.is_set():
        async with SessionLocal() as s:
            active_carts = (await s.execute(select(func.count(Cart.id)))).scalar_one() or 0
            cpu = round(max(5.0, min(95.0, 18.0 + random.uniform(-4, 6))), 2)
            memory = round(max(10.0, min(92.0, 42.0 + random.uniform(-5, 8))), 2)
            ws_n = manager.connection_count()
            row = SystemHealth(cpu=cpu, memory=memory, ws_clients=ws_n, active_carts=int(active_carts))
            s.add(row)
            await s.commit()
            await broadcast_system_health(
                {
                    "status": "ok",
                    "cpu": cpu,
                    "memory": memory,
                    "ws_clients": ws_n,
                    "active_carts": int(active_carts),
                }
            )
        await asyncio.sleep(2.0)


async def _camera_placeholder_loop() -> None:
    """Heartbeat for the camera channel when no real RTSP cameras are configured.

    The :class:`CameraManager` (when enabled) publishes richer ``camera_update``
    events with detection details; this loop keeps the panel alive in
    simulator-only deploys.
    """
    channels = ["CAM-GATE-NORTH", "CAM-DISPATCH-WEST", "CAM-WAREHOUSE-EAST"]
    i = 0
    while not _stop.is_set():
        if not settings.cameras_enabled:
            ch = channels[i % len(channels)]
            i += 1
            await broadcast_camera_update(
                {
                    "channel": ch,
                    "status": "standby",
                    "fusion_ready": True,
                    "message": "Camera fusion pipeline standby; BLE RTLS live.",
                }
            )
        await asyncio.sleep(8.0)


async def _ingestion_metrics_loop() -> None:
    while not _stop.is_set():
        if _mqtt_subscriber or _live_bridge:
            payload = {}
            if _mqtt_subscriber:
                payload["mqtt"] = _mqtt_subscriber.metrics
            if _live_bridge:
                payload["bridge"] = _live_bridge.metrics
            await broadcast_ingestion_metrics(payload)
        await asyncio.sleep(5.0)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _camera_manager, _mqtt_subscriber, _live_bridge
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await ensure_sqlite_schema(conn)
    async with SessionLocal() as s:
        await seed_data(s)
    _tasks.append(asyncio.create_task(run_simulation(SessionLocal, _stop)))
    _tasks.append(asyncio.create_task(run_truck_simulation(SessionLocal, _stop)))
    _tasks.append(asyncio.create_task(run_gateway_simulation(SessionLocal, _stop)))
    _tasks.append(asyncio.create_task(run_alert_monitor(SessionLocal, _stop)))
    _tasks.append(asyncio.create_task(_analytics_loop()))
    _tasks.append(asyncio.create_task(_ws_sweeper_loop()))
    _tasks.append(asyncio.create_task(_system_telemetry_loop()))
    _tasks.append(asyncio.create_task(_camera_placeholder_loop()))
    _tasks.append(asyncio.create_task(_ingestion_metrics_loop()))

    if settings.mqtt_enabled:
        _live_bridge = LiveLocalizationBridge(SessionLocal, tick_seconds=settings.simulation_tick_seconds)
        _mqtt_subscriber = MqttSubscriber(
            host=settings.mqtt_host,
            port=settings.mqtt_port,
            topic=settings.mqtt_topic,
            username=settings.mqtt_username,
            password=settings.mqtt_password,
        )
        _tasks.append(asyncio.create_task(_live_bridge.run(_stop)))
        _tasks.append(asyncio.create_task(_mqtt_subscriber.run(_live_bridge.on_observation, _stop)))

    if settings.cameras_enabled:
        _camera_manager = CameraManager(fps=settings.camera_fps)
        set_camera_manager(_camera_manager)
        _tasks.append(asyncio.create_task(_camera_manager.run(_stop)))

    yield
    _stop.set()
    for t in _tasks:
        t.cancel()
    # Graceful: wait briefly for tasks to wind down then close redis.
    try:
        await asyncio.wait_for(asyncio.gather(*_tasks, return_exceptions=True), timeout=5.0)
    except asyncio.TimeoutError:
        pass
    try:
        await redis_client.close()
    except Exception:
        pass
    set_camera_manager(None)


app = FastAPI(title=settings.app_name, lifespan=lifespan)
install_observability(app)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if "*" in settings.cors_origin_list else settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
for r in [
    carts.router,
    trucks.router,
    zones.router,
    alerts.router,
    analytics.router,
    gateways.router,
    history.router,
    playback.router,
    heatmap.router,
    health.router,
    camera_ops.router,
    gateway_rf.router,
    calibration_api.router,
    replay_api.router,
    geometry_api.router,
    diagnostics_router,
]:
    app.include_router(r)
for r in provisioning_routers():
    app.include_router(r)

dashboard_compat.install_dashboard_compat(app)

_static_dir = Path(__file__).resolve().parent / "static" / "dashboard"
if _static_dir.exists():
    app.mount("/dashboard", StaticFiles(directory=str(_static_dir), html=True), name="dashboard")


@app.websocket("/ws")
async def ws(ws: WebSocket):
    await manager.connect(ws)
    # Initial resync snapshot so reconnects recover state.
    async with SessionLocal() as s:
        carts_rows = (await s.execute(select(Cart))).scalars().all()
        trucks_rows = (await s.execute(select(Truck))).scalars().all()
        gateways_rows = (await s.execute(select(Gateway))).scalars().all()
        await ws.send_json(
            {
                "type": "snapshot",
                "data": {
                    "carts": [
                        {
                            "cart_id": c.cart_id,
                            "beacon_id": c.beacon_id,
                            "x": c.x,
                            "y": c.y,
                            "current_zone": c.current_zone,
                            "direction": c.direction,
                            "speed": c.speed,
                            "confidence_score": c.confidence_score,
                            "signal_quality": c.signal_quality,
                            "gateway_assignment": c.gateway_assignment,
                            "status": c.status,
                            "updated_at": c.updated_at.isoformat() if c.updated_at else None,
                        }
                        for c in carts_rows
                    ],
                    "trucks": [
                        {
                            "truck_id": t.truck_id,
                            "plate_number": t.plate_number,
                            "driver_name": t.driver_name,
                            "cargo_type": t.cargo_type,
                            "entry_time": t.entry_time.isoformat() if t.entry_time else None,
                            "exit_time": t.exit_time.isoformat() if t.exit_time else None,
                            "current_status": t.current_status,
                            "current_location": t.current_location,
                            "trip_duration": t.trip_duration,
                            "assigned_zone": t.assigned_zone,
                            "x": t.x,
                            "y": t.y,
                            "speed": t.speed,
                            "confidence_score": t.confidence_score,
                            "updated_at": t.updated_at.isoformat() if t.updated_at else None,
                        }
                        for t in trucks_rows
                    ],
                    "gateways": [
                        {
                            "gateway_id": g.gateway_id,
                            "zone": g.zone,
                            "x": g.x,
                            "y": g.y,
                            "status": g.status,
                            "packet_rate": g.packet_rate,
                            "signal_range": getattr(g, "signal_range", 12.0) or 12.0,
                        }
                        for g in gateways_rows
                    ],
                },
            }
        )
    try:
        while True:
            await ws.receive_text()
            manager.mark_seen(ws)
    except WebSocketDisconnect:
        manager.disconnect(ws)


@app.get("/system-health")
async def system_health():
    return {"status": "ok", "ws_clients": manager.connection_count()}


@app.get("/ingestion/metrics")
async def ingestion_metrics():
    return {
        "mqtt": _mqtt_subscriber.metrics if _mqtt_subscriber else None,
        "bridge": _live_bridge.metrics if _live_bridge else None,
        "mqtt_enabled": settings.mqtt_enabled,
        "cameras_enabled": settings.cameras_enabled,
    }


@app.get("/camera/list")
async def camera_list():
    from app.camera.registry import all_cameras
    return [
        {
            "channel": c.channel,
            "zone": c.zone,
            "rtsp_configured": bool(c.rtsp_url),
            "floor": [c.floor_x, c.floor_y, c.floor_w, c.floor_h],
        }
        for c in all_cameras()
    ]


@app.get("/camera/{channel}/snapshot")
async def camera_snapshot(channel: str):
    if not _camera_manager:
        raise HTTPException(503, "cameras disabled")
    jpeg = await _camera_manager.latest_frame_jpeg(channel)
    if not jpeg:
        raise HTTPException(404, "no frame available")
    return Response(content=jpeg, media_type="image/jpeg")


def run() -> None:
    uvicorn.run("app.main:app", host=settings.api_host, port=settings.api_port, reload=False)

