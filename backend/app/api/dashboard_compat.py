"""Dashboard ↔ backend compatibility translation.

The single-file ``dashboard/index.html`` was authored against a slightly
different REST/WS contract than the original FastAPI backend exposed.  This
module bridges the two without rewriting either side:

REST shape adjustments
======================
* ``GET /carts``                     → flat array of ``{beacon_mac, zone_id, …}``
* ``GET /carts/{mac}``               → single cart in the same shape
* ``GET /history/{mac}?hours=N``     → array of zone transitions
* ``GET /zones`` is already an array
* ``GET /zones/analytics``           → ``{occupancy, throughput_24h}``
* ``GET /readyz``                    → ``{api: ok, redis: ok|down, …}``

WebSocket
=========
* ``/ws/live`` emits flat-shaped cart updates and ``{type:"ready"}`` on connect.
  Internal ``cart_update`` events from :mod:`app.websocket.broadcaster` are
  fanned out here in the dashboard's expected shape.

Zone naming
===========
The dashboard uses lowercase slugs (``loading``, ``mla`` …) while the backend
uses capitalised names (``Loading``, ``Machine Line A`` …). We translate both
ways via :data:`ZONE_NAME_TO_SLUG`/`ZONE_SLUG_TO_NAME`.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.database.db import SessionLocal
from app.database.models import Cart, Gateway, Zone
from app.repository import analytics_repo, cart_repo


ZONE_NAME_TO_SLUG: dict[str, str] = {
    "Loading": "loading",
    "Machine Line A": "mla",
    "Machine Line B": "mlb",
    "Packing": "packing",
    "Warehouse": "warehouse",
    "Dispatch": "dispatch",
    "Transit": "aisle",
}
ZONE_SLUG_TO_NAME: dict[str, str] = {v: k for k, v in ZONE_NAME_TO_SLUG.items()}


def zone_slug(name: str | None) -> str | None:
    if not name:
        return None
    return ZONE_NAME_TO_SLUG.get(str(name), str(name).lower().replace(" ", "_"))


def zone_name(slug: str | None) -> str | None:
    if not slug:
        return None
    return ZONE_SLUG_TO_NAME.get(slug, slug)


def cart_to_dashboard(c: Cart) -> dict[str, Any]:
    """Translate a backend ``Cart`` row to the dashboard's flat shape."""
    return {
        "beacon_mac": c.beacon_id,
        "cart_id": c.cart_id,
        "zone_id": zone_slug(c.current_zone),
        "zone_name": c.current_zone,
        "x": c.x,
        "y": c.y,
        "battery": getattr(c, "battery", None) or 100,
        "confidence": c.confidence_score,
        "signal_quality": c.signal_quality,
        "speed": c.speed,
        "gateway_id": c.gateway_assignment,
        "last_rssi": getattr(c, "last_rssi", None),
        "status": getattr(c, "status", "active"),
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


router = APIRouter(tags=["dashboard"])


@router.get("/readyz")
async def readyz() -> dict[str, Any]:
    """Liveness/readiness probe consumed by the dashboard.

    Returns ``200`` always (FastAPI is up if this responds) and reports the
    health of optional subsystems so the dashboard can colour the topbar pill.
    """
    from app.cache.redis_client import redis_health

    redis_ok = await redis_health()
    return {"api": "ok", "redis": "ok" if redis_ok else "down"}


@router.get("/zones/analytics")
async def zones_analytics() -> dict[str, dict[str, int]]:
    occupancy_raw = await analytics_repo.zone_occupancy()
    throughput_raw = await analytics_repo.throughput_24h()
    occupancy = {zone_slug(k) or k: v for k, v in occupancy_raw.items()}
    throughput = {zone_slug(k) or k: v for k, v in throughput_raw.items()}
    return {"occupancy": occupancy, "throughput_24h": throughput}


def _zone_to_dashboard(z: Zone) -> dict[str, Any]:
    return {
        "id": zone_slug(z.name) or z.name,
        "name": z.name,
        "x1": z.x1,
        "y1": z.y1,
        "x2": z.x2,
        "y2": z.y2,
    }


# Override original ``/zones`` shape: dashboard expects an array of zones
# (the legacy router wraps in `{items: []}` in some deploys).
zones_compat = APIRouter(prefix="/zones", tags=["dashboard"])


@zones_compat.get("")
async def list_zones_compat() -> list[dict[str, Any]]:
    async with SessionLocal() as s:
        rows = (await s.execute(select(Zone))).scalars().all()
        return [_zone_to_dashboard(z) for z in rows]


# Override `/carts` to return a flat list using dashboard fields.
carts_compat = APIRouter(prefix="/carts", tags=["dashboard"])


@carts_compat.get("")
async def list_carts_compat() -> list[dict[str, Any]]:
    rows = await cart_repo.list_all()
    return [cart_to_dashboard(c) for c in rows]


@carts_compat.get("/{mac}")
async def get_cart_compat(mac: str) -> dict[str, Any]:
    cart = await cart_repo.get_by_beacon(mac)
    if cart is None:
        cart = await cart_repo.get_by_cart_id(mac)
    if cart is None:
        raise HTTPException(404, "cart not found")
    return cart_to_dashboard(cart)


history_compat = APIRouter(prefix="/history", tags=["dashboard"])


@history_compat.get("/{mac}")
async def history_by_mac(mac: str, hours: int = Query(24, ge=1, le=168)) -> list[dict[str, Any]]:
    rows = await cart_repo.history_by_beacon(mac, hours=hours)
    if not rows:
        cart = await cart_repo.get_by_beacon(mac)
        if cart is None:
            cart = await cart_repo.get_by_cart_id(mac)
        if cart is not None:
            rows = await cart_repo.history_by_cart_id(cart.cart_id, hours=hours)
    for r in rows:
        r["from_zone"] = zone_slug(r.get("from_zone")) or r.get("from_zone")
        r["to_zone"] = zone_slug(r.get("to_zone")) or r.get("to_zone")
    return rows


# WebSocket compatibility — dashboard subscribes to /ws/live and expects flat
# cart messages (no `{type, data}` wrapper), with `{type: "ready"}` as the first
# message after connect.
ws_compat = APIRouter(tags=["dashboard"])


@ws_compat.websocket("/ws/live")
async def ws_live(ws: WebSocket):
    from app.websocket.live_bridge import live_manager

    await live_manager.connect(ws)
    try:
        await ws.send_text(json.dumps({"type": "ready"}))
        async with SessionLocal() as s:
            carts = (await s.execute(select(Cart))).scalars().all()
            for c in carts:
                payload = cart_to_dashboard(c)
                payload["type"] = "cart_update"
                await ws.send_text(json.dumps(payload))
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        live_manager.disconnect(ws)


def install_dashboard_compat(app) -> None:
    """Mount the compatibility routers, replacing any conflicting predecessors.

    FastAPI keeps the *first* matching route, so we register these routers at
    application startup and any pre-existing ``/carts``/``/zones`` handlers are
    expected to live elsewhere (legacy paths). To make absolutely sure the
    dashboard wins, this also walks ``app.router.routes`` and removes any
    duplicate handlers for the exact paths we override.
    """
    targets = {
        ("GET", "/carts"),
        ("GET", "/carts/{cart_id}"),
        ("GET", "/zones"),
        ("GET", "/history/{cart_id}"),
    }
    keep = []
    for route in list(app.router.routes):
        try:
            methods = getattr(route, "methods", None) or set()
            path = getattr(route, "path", None)
        except Exception:
            keep.append(route)
            continue
        signature = {(m, path) for m in methods}
        if signature & targets:
            continue
        keep.append(route)
    app.router.routes[:] = keep

    app.include_router(router)
    app.include_router(zones_compat)
    app.include_router(carts_compat)
    app.include_router(history_compat)
    app.include_router(ws_compat)
