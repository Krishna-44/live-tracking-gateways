"""Provisioning REST APIs.

Industrial RTLS deployments need an admin surface that operators use to
register cameras, beacons, lane edits, and so on without touching the code.
This module exposes Pydantic-validated CRUD endpoints under ``/admin/*``.

All write operations broadcast a websocket event so connected clients can
refresh their view without polling.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.database.models import Cart, Gateway
from app.database.models_extra import (
    CameraRecord,
    GeoFence,
    GeometryBlueprint,
    TagAssignment,
)
from app.websocket.broadcaster import manager


async def _broadcast(kind: str, payload: Any) -> None:
    await manager.broadcast({"type": "admin_update", "data": {"kind": kind, "payload": payload}})


# ---------------------------------------------------------------- cameras


class CameraIn(BaseModel):
    channel: str
    name: str | None = None
    rtsp_url: str | None = None
    ip_address: str | None = None
    onvif_port: int | None = None
    username: str | None = None
    password: str | None = None
    zone: str | None = None
    gateway_id: str | None = None
    floor_x: float = 0.0
    floor_y: float = 0.0
    floor_w: float = 20.0
    floor_h: float = 20.0
    pixel_w: int = Field(default=1280, ge=64, le=8192)
    pixel_h: int = Field(default=720, ge=64, le=8192)
    enabled: bool = True
    group_name: str | None = None


class CameraOut(CameraIn):
    id: int
    online: bool
    last_frame_at: str | None
    last_error: str | None
    calibration: dict | None


def _camera_to_out(c: CameraRecord) -> dict[str, Any]:
    return {
        "id": c.id,
        "channel": c.channel,
        "name": c.name,
        "rtsp_url": c.rtsp_url,
        "ip_address": c.ip_address,
        "onvif_port": c.onvif_port,
        "username": c.username,
        "zone": c.zone,
        "gateway_id": c.gateway_id,
        "floor_x": c.floor_x,
        "floor_y": c.floor_y,
        "floor_w": c.floor_w,
        "floor_h": c.floor_h,
        "pixel_w": c.pixel_w,
        "pixel_h": c.pixel_h,
        "enabled": c.enabled,
        "online": c.online,
        "last_frame_at": c.last_frame_at.isoformat() if c.last_frame_at else None,
        "last_error": c.last_error,
        "group_name": c.group_name,
        "calibration": c.calibration,
    }


cameras = APIRouter(prefix="/admin/cameras", tags=["provisioning"])


@cameras.get("")
async def list_cameras(db: AsyncSession = Depends(get_db)) -> list[dict[str, Any]]:
    rows = (await db.execute(select(CameraRecord))).scalars().all()
    return [_camera_to_out(r) for r in rows]


@cameras.post("")
async def create_camera(payload: CameraIn, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    existing = (
        await db.execute(select(CameraRecord).where(CameraRecord.channel == payload.channel))
    ).scalars().first()
    if existing is not None:
        raise HTTPException(409, f"channel '{payload.channel}' already exists")
    rec = CameraRecord(**payload.model_dump(exclude={"password"}), password=payload.password)
    db.add(rec)
    await db.commit()
    await db.refresh(rec)
    out = _camera_to_out(rec)
    await _broadcast("camera_added", out)
    return out


@cameras.put("/{channel}")
async def update_camera(
    channel: str, payload: CameraIn, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    rec = (
        await db.execute(select(CameraRecord).where(CameraRecord.channel == channel))
    ).scalars().first()
    if rec is None:
        raise HTTPException(404, "not found")
    for k, v in payload.model_dump().items():
        setattr(rec, k, v)
    await db.commit()
    await db.refresh(rec)
    out = _camera_to_out(rec)
    await _broadcast("camera_updated", out)
    return out


@cameras.delete("/{channel}")
async def delete_camera(channel: str, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    rec = (
        await db.execute(select(CameraRecord).where(CameraRecord.channel == channel))
    ).scalars().first()
    if rec is None:
        raise HTTPException(404, "not found")
    await db.delete(rec)
    await db.commit()
    await _broadcast("camera_deleted", {"channel": channel})
    return {"ok": True, "channel": channel}


# ---------------------------------------------------------------- gateways


class GatewayIn(BaseModel):
    gateway_id: str
    zone: str
    x: float
    y: float
    status: str = "online"
    packet_rate: float = 0.0
    signal_range: float = 12.0


gateways_router = APIRouter(prefix="/admin/gateways", tags=["provisioning"])


@gateways_router.post("")
async def create_gateway(payload: GatewayIn, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    existing = (
        await db.execute(select(Gateway).where(Gateway.gateway_id == payload.gateway_id))
    ).scalars().first()
    if existing is not None:
        raise HTTPException(409, f"gateway '{payload.gateway_id}' already exists")
    rec = Gateway(**payload.model_dump())
    db.add(rec)
    await db.commit()
    await _broadcast("gateway_added", payload.model_dump())
    return payload.model_dump()


@gateways_router.put("/{gateway_id}")
async def update_gateway(
    gateway_id: str, payload: GatewayIn, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    rec = (
        await db.execute(select(Gateway).where(Gateway.gateway_id == gateway_id))
    ).scalars().first()
    if rec is None:
        raise HTTPException(404, "not found")
    for k, v in payload.model_dump().items():
        setattr(rec, k, v)
    await db.commit()
    await _broadcast("gateway_updated", payload.model_dump())
    return payload.model_dump()


@gateways_router.delete("/{gateway_id}")
async def delete_gateway(gateway_id: str, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    rec = (
        await db.execute(select(Gateway).where(Gateway.gateway_id == gateway_id))
    ).scalars().first()
    if rec is None:
        raise HTTPException(404, "not found")
    await db.delete(rec)
    await db.commit()
    await _broadcast("gateway_deleted", {"gateway_id": gateway_id})
    return {"ok": True, "gateway_id": gateway_id}


# ---------------------------------------------------------------- tag assignments


class TagAssignmentIn(BaseModel):
    tag_family: str = Field(default="apriltag")
    tag_id: int
    cart_id: str
    notes: str | None = None


tags = APIRouter(prefix="/admin/tags", tags=["provisioning"])


@tags.get("")
async def list_tags(db: AsyncSession = Depends(get_db)) -> list[dict[str, Any]]:
    rows = (await db.execute(select(TagAssignment))).scalars().all()
    return [
        {
            "id": r.id,
            "tag_family": r.tag_family,
            "tag_id": r.tag_id,
            "cart_id": r.cart_id,
            "notes": r.notes,
        }
        for r in rows
    ]


@tags.post("")
async def assign_tag(payload: TagAssignmentIn, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    cart = (
        await db.execute(select(Cart).where(Cart.cart_id == payload.cart_id))
    ).scalars().first()
    if cart is None:
        raise HTTPException(404, "cart not found")
    rec = TagAssignment(**payload.model_dump())
    db.add(rec)
    await db.commit()
    await db.refresh(rec)
    out = {
        "id": rec.id,
        "tag_family": rec.tag_family,
        "tag_id": rec.tag_id,
        "cart_id": rec.cart_id,
        "notes": rec.notes,
    }
    await _broadcast("tag_assigned", out)
    return out


@tags.delete("/{tag_id}")
async def unassign_tag(tag_id: int, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    rec = (
        await db.execute(select(TagAssignment).where(TagAssignment.id == tag_id))
    ).scalars().first()
    if rec is None:
        raise HTTPException(404, "not found")
    await db.delete(rec)
    await db.commit()
    await _broadcast("tag_unassigned", {"id": tag_id})
    return {"ok": True, "id": tag_id}


# ---------------------------------------------------------------- beacons


class BeaconIn(BaseModel):
    cart_id: str
    beacon_id: str
    x: float = 5.0
    y: float = 5.0
    current_zone: str = "Loading"
    direction: str = "idle"


beacons = APIRouter(prefix="/admin/beacons", tags=["provisioning"])


@beacons.post("")
async def register_beacon(payload: BeaconIn, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    existing = (
        await db.execute(select(Cart).where(Cart.cart_id == payload.cart_id))
    ).scalars().first()
    if existing:
        raise HTTPException(409, "cart_id already exists")
    cart = Cart(
        cart_id=payload.cart_id,
        beacon_id=payload.beacon_id,
        x=payload.x,
        y=payload.y,
        current_zone=payload.current_zone,
        direction=payload.direction,
        speed=0.0,
        confidence_score=0.5,
        signal_quality=0.5,
        gateway_assignment="",
        is_active=True,
    )
    db.add(cart)
    await db.commit()
    await _broadcast("beacon_registered", payload.model_dump())
    return payload.model_dump()


# ---------------------------------------------------------------- geofences


class GeofenceIn(BaseModel):
    name: str
    zone_id: str
    severity: str = "medium"
    message: str | None = None
    enabled: bool = True


geofences = APIRouter(prefix="/admin/geofences", tags=["provisioning"])


@geofences.get("")
async def list_geofences(db: AsyncSession = Depends(get_db)) -> list[dict[str, Any]]:
    rows = (await db.execute(select(GeoFence))).scalars().all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "zone_id": r.zone_id,
            "severity": r.severity,
            "message": r.message,
            "enabled": r.enabled,
        }
        for r in rows
    ]


@geofences.post("")
async def create_geofence(payload: GeofenceIn, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    rec = GeoFence(**payload.model_dump())
    db.add(rec)
    await db.commit()
    await db.refresh(rec)
    out = {
        "id": rec.id,
        "name": rec.name,
        "zone_id": rec.zone_id,
        "severity": rec.severity,
        "message": rec.message,
        "enabled": rec.enabled,
    }
    await _broadcast("geofence_added", out)
    return out


@geofences.delete("/{gf_id}")
async def delete_geofence(gf_id: int, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    rec = (await db.execute(select(GeoFence).where(GeoFence.id == gf_id))).scalars().first()
    if rec is None:
        raise HTTPException(404, "not found")
    await db.delete(rec)
    await db.commit()
    await _broadcast("geofence_deleted", {"id": gf_id})
    return {"ok": True, "id": gf_id}


# ---------------------------------------------------------------- blueprints (geometry)


class BlueprintIn(BaseModel):
    name: str
    width: float = 60.0
    height: float = 40.0
    polygons: dict
    obstacles: dict
    walls: dict
    lanes: dict | None = None


blueprints = APIRouter(prefix="/admin/blueprints", tags=["provisioning"])


@blueprints.post("")
async def upload_blueprint(payload: BlueprintIn, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    rec = GeometryBlueprint(**payload.model_dump())
    db.add(rec)
    await db.commit()
    await db.refresh(rec)
    out = {"id": rec.id, "name": rec.name}
    await _broadcast("blueprint_uploaded", out)
    return out


@blueprints.get("")
async def list_blueprints(db: AsyncSession = Depends(get_db)) -> list[dict[str, Any]]:
    rows = (await db.execute(select(GeometryBlueprint))).scalars().all()
    return [
        {"id": r.id, "name": r.name, "width": r.width, "height": r.height}
        for r in rows
    ]


def routers() -> list[APIRouter]:
    return [cameras, gateways_router, tags, beacons, geofences, blueprints]
